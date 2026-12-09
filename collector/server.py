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
from urllib.parse import parse_qs, urlsplit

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

BUILTIN_DATASETS = {
    "v1": {
        "id": "v1",
        "label": "v1 — Original Persian Words",
        "description": "Original 1,100 single-word Persian prompt dataset.",
        "words": ROOT / "farsi_words_1000.json",
        "metadata": ROOT / "farsi_words_metadata.json",
        "expected_count": 1100,
    },
    "v2": {
        "id": "v2",
        "label": "v2 — Extended Persian (Numerals, Punctuation, Expressions, Sentences)",
        "description": "1,100 prompts disjoint from v1 covering Persian numerals, punctuation, tatweel, contextual repetitions, multi-word expressions, and short sentences.",
        "words": ROOT / "farsi_words_v2.json",
        "metadata": ROOT / "farsi_words_v2_metadata.json",
        "expected_count": None,
    },
}
DEFAULT_SERVE_DATASET = "v2"
DEFAULT_CLI_DATASET = "v1"


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def parse_id_spec(spec, valid_ids):
    """Parse an ID range expression like '1-50,120,200-220' into sorted unique IDs."""
    selected = set()
    for part in (token.strip() for token in spec.split(",")):
        if not part:
            continue
        if "-" in part:
            pieces = part.split("-", 1)
            try:
                start, end = int(pieces[0]), int(pieces[1])
            except ValueError as error:
                raise ValueError(f"Invalid ID range: {part!r}") from error
            if start < 1 or end < start:
                raise ValueError(f"Invalid ID range: {part!r}")
            for prompt_id in range(start, end + 1):
                if prompt_id not in valid_ids:
                    raise ValueError(f"Prompt ID {prompt_id} does not exist in this dataset.")
                selected.add(prompt_id)
        else:
            try:
                prompt_id = int(part)
            except ValueError as error:
                raise ValueError(f"Invalid prompt ID: {part!r}") from error
            if prompt_id not in valid_ids:
                raise ValueError(f"Prompt ID {prompt_id} does not exist in this dataset.")
            selected.add(prompt_id)
    if not selected:
        raise ValueError("ID filter matched zero prompts.")
    return sorted(selected)


def load_prompt_source(dataset_spec):
    """Load prompts and optional UI metadata from a built-in dataset ID or a custom JSON path."""
    if dataset_spec in BUILTIN_DATASETS:
        entry = BUILTIN_DATASETS[dataset_spec]
        metadata = json.loads(entry["metadata"].read_bytes())
        words = json.loads(entry["words"].read_bytes())
        if not isinstance(metadata, list) or not isinstance(words, list):
            raise ValueError(f"Dataset {dataset_spec!r} files must be JSON lists.")
        prompts = [{"id": item["id"], "text": item["word"]} for item in metadata]
        expected = entry["expected_count"]
        if ((expected is not None and len(words) != expected)
                or not words
                or [p["text"] for p in prompts] != words
                or len({p["id"] for p in prompts}) != len(words)
                or any(type(p["id"]) is not int or p["id"] < 1 or not isinstance(p["text"], str) or not p["text"]
                       for p in prompts)):
            raise ValueError(f"Dataset {dataset_spec!r} prompt files disagree or contain invalid entries.")
        prompt_categories = {
            item["id"]: item["category"]
            for item in metadata
            if isinstance(item.get("category"), str) and item["category"]
        }
        return {
            "id": entry["id"],
            "label": entry["label"],
            "description": entry["description"],
            "prompts": prompts,
            "prompt_categories": prompt_categories,
        }

    path = Path(dataset_spec)
    if not path.is_file():
        known = ", ".join(sorted(BUILTIN_DATASETS))
        raise ValueError(f"Unknown dataset {dataset_spec!r}. Use one of ({known}) or a path to a JSON file.")
    raw = json.loads(path.read_bytes())
    if isinstance(raw, dict) and isinstance(raw.get("prompts"), list):
        raw = raw["prompts"]
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"Custom dataset {path} must be a non-empty JSON list.")

    prompts = []
    prompt_categories = {}
    if all(isinstance(item, str) for item in raw):
        for idx, text in enumerate(raw, start=1):
            if not text:
                raise ValueError(f"Custom dataset {path} contains an empty prompt at index {idx}.")
            prompts.append({"id": idx, "text": text})
    elif all(isinstance(item, dict) for item in raw):
        for idx, item in enumerate(raw, start=1):
            prompt_id = item.get("id", idx)
            text = item.get("text", item.get("word"))
            if type(prompt_id) is not int or prompt_id < 1 or not isinstance(text, str) or not text:
                raise ValueError(f"Custom dataset {path} has an invalid entry at index {idx}.")
            prompts.append({"id": prompt_id, "text": text})
            if isinstance(item.get("category"), str) and item["category"]:
                prompt_categories[prompt_id] = item["category"]
        if len({p["id"] for p in prompts}) != len(prompts):
            raise ValueError(f"Custom dataset {path} contains duplicate prompt IDs.")
    else:
        raise ValueError(f"Custom dataset {path} must be a list of strings or prompt objects.")

    return {
        "id": f"custom:{path.stem}",
        "label": path.name,
        "description": f"Custom prompt list loaded from {path}",
        "prompts": prompts,
        "prompt_categories": prompt_categories,
    }


class RequestError(Exception):
    def __init__(self, message, status=400, code=None):
        super().__init__(message)
        self.status = status
        self.code = code


class Collection:
    def __init__(self, data_dir, dataset_spec=DEFAULT_CLI_DATASET, *, active_category=None, active_ids=None):
        loaded = load_prompt_source(dataset_spec)
        self.dataset_id = loaded["id"]
        self.label = loaded["label"]
        self.description = loaded["description"]
        self.prompts = loaded["prompts"]
        self.prompt_categories = loaded["prompt_categories"]
        self.by_id = {prompt["id"]: prompt for prompt in self.prompts}

        # Version hash is strictly over canonical (id, text) pairs so v1 stays byte-for-byte invariant.
        self.version = "sha256-" + digest(json_bytes(self.prompts))

        # Preserve category order of first appearance
        seen_cats = []
        for p in self.prompts:
            cat = self.prompt_categories.get(p["id"])
            if cat and cat not in seen_cats:
                seen_cats.append(cat)
        self.categories = seen_cats

        selected_ids = None
        if active_category is not None:
            if active_category not in self.categories:
                avail = ", ".join(self.categories) if self.categories else "none"
                raise ValueError(f"Unknown category {active_category!r} for dataset {self.dataset_id!r} (available: {avail}).")
            selected_ids = [p["id"] for p in self.prompts if self.prompt_categories.get(p["id"]) == active_category]
        if active_ids is not None:
            parsed = parse_id_spec(active_ids, self.by_id.keys())
            if selected_ids is not None:
                parsed_set = set(parsed)
                selected_ids = [pid for pid in selected_ids if pid in parsed_set]
                if not selected_ids:
                    raise ValueError("The combined --category and --ids filters matched zero prompts.")
            else:
                selected_ids = parsed
        self.active_ids = selected_ids

        ui_prompts = []
        for p in self.prompts:
            row = {"id": p["id"], "text": p["text"]}
            cat = self.prompt_categories.get(p["id"])
            if cat:
                row["category"] = cat
            ui_prompts.append(row)

        self.dataset = {
            "id": self.dataset_id,
            "label": self.label,
            "description": self.description,
            "version": self.version,
            "width": WIDTH,
            "height": HEIGHT,
            "baselineY": BASELINE_Y,
            "prompts": ui_prompts,
            "categories": self.categories,
        }
        if self.active_ids is not None:
            self.dataset["activeIds"] = self.active_ids
        self.database = data_dir.resolve() / self.version / "collection.sqlite3"
        self._initialized = False

    def summary(self):
        return {
            "id": self.dataset_id,
            "label": self.label,
            "description": self.description,
            "version": self.version,
            "count": len(self.prompts),
            "categories": self.categories,
            "hasDatabase": self.database.is_file(),
        }

    def connect(self):
        connection = sqlite3.connect(self.database, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self):
        if self._initialized and self.database.is_file():
            return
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
        self._initialized = True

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
        self.initialize()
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
                    "schemaVersion": 1, "datasetId": self.dataset_id, "datasetVersion": self.version,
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
        parsed = urlsplit(self.path)
        path = parsed.path
        if path == "/api/datasets":
            self.send_json({
                "default": self.server.default_dataset_id,
                "pinned": self.server.pinned,
                "datasets": [c.summary() for c in self.server.collections.values()],
            })
        elif path == "/api/dataset":
            params = parse_qs(parsed.query)
            dataset_id = params.get("id", [self.server.default_dataset_id])[0]
            collection = self.server.collections.get(dataset_id)
            if collection is None:
                self.send_json({"error": f"Unknown dataset: {dataset_id}"}, 404)
            else:
                self.send_json(collection.dataset)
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
            version = body.get("version") if isinstance(body, dict) else None
            collection = self.server.collections_by_version.get(version)
            if collection is None:
                raise RequestError("The host is serving a different dataset version.", 409)
            response = collection.submit(path.rsplit("/", 1)[1], body)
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


def build_server(host, port, data_dir, *, dataset=None, category=None, ids=None):
    if dataset is not None or category is not None or ids is not None:
        target = dataset or DEFAULT_SERVE_DATASET
        collection = Collection(data_dir, target, active_category=category, active_ids=ids)
        collection.initialize()
        collections = {collection.dataset_id: collection}
        default_id = collection.dataset_id
        pinned = True
    else:
        collections = {}
        for key in BUILTIN_DATASETS:
            c = Collection(data_dir, key)
            collections[c.dataset_id] = c
        default_id = DEFAULT_SERVE_DATASET
        collections[default_id].initialize()
        pinned = False

    server = ThreadingHTTPServer((host, port), Handler)
    server.collections = collections
    server.collections_by_version = {c.version: c for c in collections.values()}
    server.default_dataset_id = default_id
    server.pinned = pinned
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "handwriting-data")
    parser.add_argument("--dataset", default=None,
                        help="Dataset ID (v1, v2) or path to a custom prompts JSON file.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("datasets", help="List built-in prompt datasets and host database paths.")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--category", default=None, help="Focus capture on a single prompt category.")
    serve.add_argument("--ids", default=None, help="Focus capture on specific prompt IDs (e.g. 1-50,120).")
    commands.add_parser("verify")
    commands.add_parser("export").add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "datasets":
            for key in BUILTIN_DATASETS:
                c = Collection(args.data_dir, key)
                status = "present" if c.database.is_file() else "not created"
                cats = f" categories=[{', '.join(c.categories)}]" if c.categories else ""
                print(f"{c.dataset_id}: {len(c.prompts)} prompts | {c.version} | db={c.database} ({status}){cats}")
            return

        if args.command == "serve":
            with build_server(args.host, args.port, args.data_dir,
                              dataset=args.dataset, category=args.category, ids=args.ids) as server:
                print(f"Collector listening at http://{args.host}:{server.server_port}", flush=True)
                for c in server.collections.values():
                    marker = " (default)" if c.dataset_id == server.default_dataset_id else ""
                    subset = f" [active subset: {len(c.active_ids)} prompts]" if c.active_ids is not None else ""
                    print(f"Dataset {c.dataset_id}{marker}: {len(c.prompts)} prompts{subset} -> {c.database}", flush=True)
                server.serve_forever()
            return

        collection = Collection(args.data_dir, args.dataset or DEFAULT_CLI_DATASET)
        if not collection.database.is_file():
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
