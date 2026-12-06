"""Serve the local collector and verify or export its completed collection."""

import argparse
import base64
import binascii
from contextlib import closing
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.parse import urlsplit

from PIL import Image, UnidentifiedImageError


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WIDTH, HEIGHT = 1000, 420
BASELINE_Y = 285.6
MAX_REQUEST_BYTES = 8 * 1024 * 1024
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


class RequestError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Collection:
    def __init__(self, data_dir):
        metadata = json.loads((ROOT / "farsi_words_metadata.json").read_bytes())
        words = json.loads((ROOT / "farsi_words_1000.json").read_bytes())
        self.prompts = [{"id": item["id"], "text": item["word"]} for item in metadata]
        self.by_id = {prompt["id"]: prompt for prompt in self.prompts}
        if (len(words) != 1100 or [p["text"] for p in self.prompts] != words
                or len(self.by_id) != len(words)
                or any(type(p["id"]) is not int or p["id"] < 1 for p in self.prompts)):
            raise ValueError("The two project prompt files must describe the same 1,100 prompts in order.")
        self.version = "sha256-" + digest(json_bytes(self.prompts))
        self.dataset = {
            "version": self.version, "width": WIDTH, "height": HEIGHT,
            "baselineY": BASELINE_Y, "prompts": self.prompts,
        }
        self.database = data_dir.resolve() / self.version / "collection.sqlite3"

    def connect(self):
        connection = sqlite3.connect(self.database, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self):
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.executescript("""
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS submission (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    token TEXT NOT NULL,
                    dataset_version TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS samples (
                    prompt_id INTEGER PRIMARY KEY,
                    text TEXT NOT NULL,
                    png BLOB NOT NULL,
                    strokes BLOB NOT NULL,
                    image_sha256 TEXT NOT NULL,
                    strokes_sha256 TEXT NOT NULL
                );
            """)

    def verified_samples(self, db, decode_images=False):
        rows = {row["prompt_id"]: row for row in db.execute("SELECT * FROM samples")}
        if rows.keys() != self.by_id.keys():
            raise RequestError("The host needs exactly one sample for every prompt.", 409)
        for prompt in self.prompts:
            row = rows[prompt["id"]]
            if (row["text"] != prompt["text"] or digest(row["png"]) != row["image_sha256"]
                    or digest(row["strokes"]) != row["strokes_sha256"]):
                raise RequestError(f"Stored sample {prompt['id']} failed verification.", 409)
            if decode_images:
                verify_png(row["png"])
                stroke_data = json.loads(row["strokes"])
                if stroke_data.get("baselineY", BASELINE_Y) != BASELINE_Y:
                    raise RequestError(f"Stored sample {prompt['id']} has an invalid baseline.", 409)
                verify_strokes(stroke_data["strokes"])
            yield row

    def submit(self, action, body):
        if not isinstance(body, dict) or body.get("version") != self.version:
            raise RequestError("The host is serving a different dataset version.", 409)
        token = body.get("token")
        if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{32}", token):
            raise RequestError("Invalid submission token.")

        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = db.execute("SELECT * FROM submission").fetchone()
            if state is None:
                if action != "start":
                    raise RequestError("Start the submission first.", 409)
                db.execute("INSERT INTO submission VALUES (1, ?, ?, NULL)", (token, self.version))
            elif state["token"] != token or state["dataset_version"] != self.version:
                raise RequestError("This dataset already has a submission from a different browser session.", 409)

            completed_at = state["completed_at"] if state else None
            if action == "start":
                received = [row[0] for row in db.execute("SELECT prompt_id FROM samples")]
                return {"received": received, "completedAt": completed_at}
            if action == "sample":
                if completed_at:
                    raise RequestError("The host already completed this collection.", 409)
                self.save_sample(db, body)
                return {"saved": True}

            count = sum(1 for _ in self.verified_samples(db))
            if completed_at is None:
                completed_at = datetime.now(timezone.utc).isoformat()
                db.execute("UPDATE submission SET completed_at = ? WHERE singleton = 1", (completed_at,))
            return {"count": count, "completedAt": completed_at}

    def save_sample(self, db, body):
        prompt_id = body.get("id")
        prompt = self.by_id.get(prompt_id) if type(prompt_id) is int else None
        if prompt is None or prompt["text"] != body.get("text"):
            raise RequestError("Sample ID and text must match a project prompt.")
        try:
            png = base64.b64decode(body.get("png"), validate=True)
        except (TypeError, ValueError, binascii.Error) as error:
            raise RequestError("Sample image must be base64-encoded PNG.") from error
        verify_png(png)
        strokes = body.get("strokes")
        verify_strokes(strokes)
        stroke_record = {
            "id": prompt_id, "text": prompt["text"], "width": WIDTH, "height": HEIGHT,
            "baselineY": BASELINE_Y, "strokes": strokes,
        }
        stroke_data = json_bytes(stroke_record)
        image_hash, strokes_hash = digest(png), digest(stroke_data)
        existing = db.execute(
            "SELECT image_sha256, strokes_sha256 FROM samples WHERE prompt_id = ?", (prompt_id,)
        ).fetchone()
        if existing:
            if tuple(existing) == (image_hash, strokes_hash):
                return
            # Pre-baseline uploads can still retry the same sample during a rollout.
            del stroke_record["baselineY"]
            legacy_hash = digest(json_bytes(stroke_record))
            if tuple(existing) != (image_hash, legacy_hash):
                raise RequestError(f"Sample {prompt_id} differs from the existing upload.", 409)
            return
        db.execute("INSERT INTO samples VALUES (?, ?, ?, ?, ?, ?)",
                   (prompt_id, prompt["text"], png, stroke_data, image_hash, strokes_hash))

    def completed_state(self, db):
        state = db.execute("SELECT dataset_version, completed_at FROM submission").fetchone()
        if not state or state["dataset_version"] != self.version or not state["completed_at"]:
            raise RequestError("There is no completed collection for this dataset.", 409)
        return state

    def verify(self):
        with closing(self.connect()) as db:
            self.completed_state(db)
            return sum(1 for _ in self.verified_samples(db, decode_images=True))

    def export(self, destination):
        destination = destination.resolve()
        if destination.exists():
            raise FileExistsError(f"Export destination already exists: {destination}")
        with closing(self.connect()) as db:
            state = self.completed_state(db)
            with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
                output = Path(temporary) / "export"
                (output / "images").mkdir(parents=True)
                (output / "strokes").mkdir()
                samples = []
                for row in self.verified_samples(db):
                    prompt_id = row["prompt_id"]
                    image_path = f"images/{prompt_id}.png"
                    strokes_path = f"strokes/{prompt_id}.json"
                    (output / image_path).write_bytes(row["png"])
                    (output / strokes_path).write_bytes(row["strokes"])
                    samples.append({
                        **self.by_id[prompt_id], "image": image_path, "strokes": strokes_path,
                        "imageSha256": row["image_sha256"], "strokesSha256": row["strokes_sha256"],
                    })
                manifest = {
                    "schemaVersion": 1, "datasetVersion": self.version,
                    "completedAt": state["completed_at"], "count": len(samples),
                    "baselineY": BASELINE_Y, "samples": samples,
                }
                (output / "manifest.json").write_text(
                    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                output.rename(destination)
        return destination / "manifest.json"


def verify_png(data):
    try:
        with Image.open(io.BytesIO(data), formats=("PNG",)) as image:
            if image.size != (WIDTH, HEIGHT) or getattr(image, "is_animated", False):
                raise RequestError("Sample image must be a single PNG at the collector dimensions.")
            image.verify()
        with Image.open(io.BytesIO(data), formats=("PNG",)) as image:
            rgba = image.convert("RGBA")
            white = Image.new("RGBA", image.size, "white")
            white.alpha_composite(rgba)
            if white.convert("RGB").getextrema() == ((255, 255),) * 3:
                raise RequestError("Sample image is blank.")
    except (OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise RequestError("Sample image is not a readable PNG.") from error


def verify_strokes(strokes):
    if not isinstance(strokes, list) or not strokes:
        raise RequestError("Sample needs at least one stroke.")
    bounds = {
        "x": (0, WIDTH), "y": (0, HEIGHT), "t": (0, 1e15), "pressure": (0, 1),
        "tiltX": (-90, 90), "tiltY": (-90, 90),
        "altitudeAngle": (0, 1.571), "azimuthAngle": (0, 6.284),
    }
    required = {"x", "y", "t"}
    for stroke in strokes:
        if not isinstance(stroke, list) or not stroke:
            raise RequestError("Each stroke needs at least one point.")
        last_time = 0
        for point in stroke:
            if not isinstance(point, dict) or not required <= point.keys() <= bounds.keys():
                raise RequestError("Invalid stroke point.")
            for key, value in point.items():
                lower, upper = bounds[key]
                if type(value) not in (int, float) or not lower <= value <= upper:
                    raise RequestError(f"Invalid stroke point field: {key}.")
            if point["t"] < last_time:
                raise RequestError("Stroke point timestamps are out of order.")
            last_time = point["t"]


class Handler(BaseHTTPRequestHandler):
    def send_bytes(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload, status=200):
        self.send_bytes(json_bytes(payload), "application/json; charset=utf-8", status)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/dataset":
            self.send_json(self.server.collection.dataset)
        elif path in STATIC:
            name, content_type = STATIC[path]
            self.send_bytes((HERE / name).read_bytes(), content_type)
        else:
            self.send_error(404)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in {"/api/upload/start", "/api/upload/sample", "/api/upload/finish"}:
            self.send_error(404)
            return
        try:
            if self.headers.get_content_type() != "application/json":
                raise RequestError("Expected JSON.", 415)
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError as error:
                raise RequestError("Invalid request length.") from error
            if not 0 < size <= MAX_REQUEST_BYTES:
                raise RequestError("Invalid request size.", 413)
            try:
                body = json.loads(self.rfile.read(size))
            except (ValueError, UnicodeError, RecursionError) as error:
                raise RequestError("Invalid JSON.") from error
            response = self.server.collection.submit(path.rsplit("/", 1)[1], body)
        except RequestError as error:
            self.send_json({"error": str(error)}, error.status)
        except sqlite3.Error as error:
            self.log_error("%s", error)
            self.send_json({"error": "The host could not save the submission."}, 500)
        else:
            self.send_json(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "handwriting-data")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("verify")
    commands.add_parser("export").add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        collection = Collection(args.data_dir)
        if args.command == "serve":
            collection.initialize()
            with ThreadingHTTPServer((args.host, args.port), Handler) as server:
                server.collection = collection
                print(f"Collector listening at http://{args.host}:{server.server_port}", flush=True)
                print(f"Host database: {collection.database}", flush=True)
                server.serve_forever()
        elif not collection.database.is_file():
            parser.error(f"No host database found at {collection.database}")
        elif args.command == "verify":
            print(f"Verified {collection.verify()} complete samples in {collection.database}")
        else:
            print(collection.export(args.destination))
    except KeyboardInterrupt:
        pass
    except (RequestError, OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
