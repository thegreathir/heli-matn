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
PROMPT_DIR = ROOT / "prompt"
WIDTH, HEIGHT = 1000, 420
BASELINE_Y = 285.6
MAX_REQUEST_BYTES = 8 * 1024 * 1024
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
BUILTIN_DATASETS = {
    "v1": (PROMPT_DIR / "farsi_words_1000.json", PROMPT_DIR / "farsi_words_metadata.json", 1100),
    "v2": (PROMPT_DIR / "farsi_words_v2.json", PROMPT_DIR / "farsi_words_v2_metadata.json", None),
}
DEFAULT_DATASET = "v1"


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_prompts(dataset_spec):
    """Load ordered (id, text) prompts from a built-in dataset name or custom JSON file."""
    if dataset_spec in BUILTIN_DATASETS:
        words_path, meta_path, expected_count = BUILTIN_DATASETS[dataset_spec]
        metadata = json.loads(meta_path.read_bytes())
        words = json.loads(words_path.read_bytes())
        if not isinstance(metadata, list) or not isinstance(words, list):
            raise ValueError(f"Dataset {dataset_spec!r} files must be JSON lists.")
        prompts = [{"id": item["id"], "text": item["word"]} for item in metadata]
        if ((expected_count is not None and len(words) != expected_count)
                or not words
                or [p["text"] for p in prompts] != words
                or len({p["id"] for p in prompts}) != len(words)
                or any(type(p["id"]) is not int or p["id"] < 1 or not isinstance(p["text"], str) or not p["text"]
                       for p in prompts)):
            raise ValueError(f"Dataset {dataset_spec!r} prompt files disagree or contain invalid entries.")
        return prompts

    path = Path(dataset_spec)
    if not path.is_file():
        known = ", ".join(sorted(BUILTIN_DATASETS))
        raise ValueError(f"Unknown dataset {dataset_spec!r}. Use one of ({known}) or a JSON file path.")
    raw = json.loads(path.read_bytes())
    if isinstance(raw, dict) and isinstance(raw.get("prompts"), list):
        raw = raw["prompts"]
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"Custom dataset {path} must be a non-empty JSON list.")
    if all(isinstance(item, str) for item in raw):
        if any(not item for item in raw):
            raise ValueError(f"Custom dataset {path} contains an empty prompt.")
        return [{"id": idx, "text": text} for idx, text in enumerate(raw, start=1)]
    if all(isinstance(item, dict) for item in raw):
        prompts = []
        for idx, item in enumerate(raw, start=1):
            prompt_id = item.get("id", idx)
            text = item.get("text", item.get("word"))
            if type(prompt_id) is not int or prompt_id < 1 or not isinstance(text, str) or not text:
                raise ValueError(f"Custom dataset {path} has an invalid entry at index {idx}.")
            prompts.append({"id": prompt_id, "text": text})
        if len({p["id"] for p in prompts}) != len(prompts):
            raise ValueError(f"Custom dataset {path} contains duplicate prompt IDs.")
        return prompts
    raise ValueError(f"Custom dataset {path} must be a list of strings or prompt objects.")


class RequestError(Exception):
    def __init__(self, message, status=400, code=None):
        super().__init__(message)
        self.status = status
        self.code = code


class Collection:
    def __init__(self, data_dir, dataset_spec=DEFAULT_DATASET):
        self.prompts = load_prompts(dataset_spec)
        self.by_id = {prompt["id"]: prompt for prompt in self.prompts}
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
                CREATE TABLE IF NOT EXISTS upload_attempts (
                    token TEXT PRIMARY KEY,
                    expected_ids TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('pending', 'published', 'superseded'))
                );
                CREATE TABLE IF NOT EXISTS staged_samples (
                    prompt_id INTEGER PRIMARY KEY,
                    text TEXT NOT NULL,
                    png BLOB NOT NULL,
                    strokes BLOB NOT NULL,
                    image_sha256 TEXT NOT NULL,
                    strokes_sha256 TEXT NOT NULL
                );
            """)
            db.execute("BEGIN IMMEDIATE")
            if not any(row["name"] == "expected_ids" for row in db.execute("PRAGMA table_info(submission)")):
                db.execute("ALTER TABLE submission ADD COLUMN expected_ids TEXT")

    def verified_samples(self, rows, expected_ids, decode_images=False):
        rows = {row["prompt_id"]: row for row in rows}
        if rows.keys() != set(expected_ids) or not rows.keys() <= self.by_id.keys():
            raise RequestError("The stored samples do not match the submitted prompt IDs.", 409)
        for prompt in self.prompts:
            row = rows.get(prompt["id"])
            if row is None:
                continue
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
        if action == "start":
            ids = body.get("ids")
            if (not isinstance(ids, list) or len(ids) > len(self.prompts)
                    or any(type(prompt_id) is not int or prompt_id not in self.by_id for prompt_id in ids)
                    or len(set(ids)) != len(ids)):
                raise RequestError("Provide the unique prompt IDs in this submission. Reload the collector if needed.")
            declared_ids = json.dumps(sorted(ids))

        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            attempt = db.execute("SELECT * FROM upload_attempts WHERE token = ?", (token,)).fetchone()
            if attempt is None:
                if action != "start":
                    raise RequestError("Start the submission first.", 409)
                db.execute("UPDATE upload_attempts SET status = 'superseded' WHERE status = 'pending'")
                db.execute("DELETE FROM staged_samples")
                db.execute("INSERT INTO upload_attempts VALUES (?, ?, 'pending')", (token, declared_ids))
                return {"received": [], "completedAt": None}

            status = attempt["status"]
            if status == "superseded":
                raise RequestError("A newer upload replaced this attempt.", 409, "superseded")
            expected_ids = json.loads(attempt["expected_ids"])
            published = status == "published"
            completed_at = self.completed_state(db)["completed_at"] if published else None

            if action == "start":
                if declared_ids != attempt["expected_ids"]:
                    raise RequestError("The prompt IDs differ from the original upload attempt.", 409)
                received = expected_ids if published else [
                    row[0] for row in db.execute("SELECT prompt_id FROM staged_samples ORDER BY prompt_id")
                ]
                return {"received": received, "completedAt": completed_at}
            if action == "sample":
                self.save_sample(db, body, expected_ids, published)
                return {"saved": True}

            if not published:
                for _ in self.verified_samples(db.execute("SELECT * FROM staged_samples"), expected_ids):
                    pass
                completed_at = datetime.now(timezone.utc).isoformat()
                db.execute("DELETE FROM samples")
                db.execute("INSERT INTO samples SELECT * FROM staged_samples")
                db.execute("DELETE FROM staged_samples")
                db.execute("UPDATE upload_attempts SET status = 'superseded' WHERE status = 'published'")
                db.execute("UPDATE upload_attempts SET status = 'published' WHERE token = ?", (token,))
                db.execute("""
                    INSERT OR REPLACE INTO submission
                        (singleton, token, dataset_version, completed_at, expected_ids) VALUES (1, ?, ?, ?, ?)
                """, (token, self.version, completed_at, attempt["expected_ids"]))
            return {"count": len(expected_ids), "completedAt": completed_at}

    def save_sample(self, db, body, expected_ids, published):
        prompt_id = body.get("id")
        prompt = self.by_id[prompt_id] if type(prompt_id) is int and prompt_id in expected_ids else None
        if prompt is None or prompt["text"] != body.get("text"):
            raise RequestError("Sample ID and text must match a prompt in this submission.")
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
        table = "samples" if published else "staged_samples"
        existing = db.execute(f"SELECT image_sha256, strokes_sha256 FROM {table} WHERE prompt_id = ?",
                              (prompt_id,)).fetchone()
        if existing:
            if tuple(existing) != (image_hash, strokes_hash):
                raise RequestError(f"Sample {prompt_id} differs from the existing upload.", 409)
            return
        if published:
            raise RequestError(f"Published sample {prompt_id} is missing.", 409)
        db.execute("INSERT INTO staged_samples VALUES (?, ?, ?, ?, ?, ?)",
                   (prompt_id, prompt["text"], png, stroke_data, image_hash, strokes_hash))

    def completed_state(self, db):
        state = db.execute("SELECT * FROM submission").fetchone()
        if not state or state["dataset_version"] != self.version or not state["completed_at"]:
            raise RequestError("There is no completed collection for this dataset.", 409)
        return state

    def published_samples(self, db, state, decode_images=False):
        # Older receipts represent full collections and predate the expected ID column.
        expected_ids = (json.loads(state["expected_ids"])
                        if "expected_ids" in state.keys() and state["expected_ids"] is not None else self.by_id)
        return self.verified_samples(db.execute("SELECT * FROM samples"), expected_ids, decode_images)

    def verify(self):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            return sum(1 for _ in self.published_samples(db, self.completed_state(db), decode_images=True))

    def export(self, destination):
        destination = destination.resolve()
        if destination.exists():
            raise FileExistsError(f"Export destination already exists: {destination}")
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            state = self.completed_state(db)
            with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
                output = Path(temporary) / "export"
                (output / "images").mkdir(parents=True)
                (output / "strokes").mkdir()
                samples = []
                for row in self.published_samples(db, state):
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
            payload = {"error": str(error)}
            if error.code:
                payload["code"] = error.code
            self.send_json(payload, error.status)
        except sqlite3.Error as error:
            self.log_error("%s", error)
            self.send_json({"error": "The host could not save the submission."}, 500)
        else:
            self.send_json(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "handwriting-data")
    parser.add_argument("--dataset", default=DEFAULT_DATASET,
                        help="Dataset name (v1, v2) or path to a JSON prompt file.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("datasets", help="List built-in prompt datasets and database paths.")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("verify")
    commands.add_parser("export").add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "datasets":
            for key in BUILTIN_DATASETS:
                c = Collection(args.data_dir, key)
                status = "present" if c.database.is_file() else "not created"
                print(f"{key}: {len(c.prompts)} prompts | {c.version} | db={c.database} ({status})")
            return
        collection = Collection(args.data_dir, args.dataset)
        if args.command == "serve":
            collection.initialize()
            with ThreadingHTTPServer((args.host, args.port), Handler) as server:
                server.collection = collection
                print(f"Collector listening at http://{args.host}:{server.server_port}", flush=True)
                print(f"Dataset ({args.dataset}): {len(collection.prompts)} prompts ({collection.version})", flush=True)
                print(f"Host database: {collection.database}", flush=True)
                server.serve_forever()
        elif not collection.database.is_file():
            parser.error(f"No host database found at {collection.database}")
        elif args.command == "verify":
            print(f"Verified {collection.verify()} submitted samples in {collection.database}")
        else:
            print(collection.export(args.destination))
    except KeyboardInterrupt:
        pass
    except (RequestError, OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
