"""Unit and HTTP integration tests for the collector server dataset selection."""

import base64
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server


V1_EXPECTED_VERSION = "sha256-6ded9a4dc47de962b517b765ca792d47c77bd84336112a996be8e9ebf530a624"


def make_test_png_b64():
    img = Image.new("RGBA", (server.WIDTH, server.HEIGHT), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.line([(200, 260), (400, 260)], fill=(23, 28, 25, 255), width=6)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def make_test_strokes():
    return [[
        {"x": 200.0, "y": 260.0, "t": 1700000000000.0, "pressure": 0.5},
        {"x": 400.0, "y": 260.0, "t": 1700000000100.0, "pressure": 0.5},
    ]]


def http_json(url, payload=None):
    if payload is None:
        with urlopen(url) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    data = json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name) / "data"

    def tearDown(self):
        self.tmp.cleanup()

    def test_v1_fingerprint_invariant(self):
        c1 = server.Collection(self.data_dir, "v1")
        self.assertEqual(len(c1.prompts), 1100)
        self.assertEqual(c1.version, V1_EXPECTED_VERSION)

    def test_v2_distinct_and_disjoint_from_v1(self):
        c1 = server.Collection(self.data_dir, "v1")
        c2 = server.Collection(self.data_dir, "v2")
        self.assertEqual(len(c2.prompts), 1100)
        self.assertNotEqual(c2.version, c1.version)
        self.assertNotEqual(c1.database, c2.database)
        self.assertEqual({p["text"] for p in c1.prompts} & {p["text"] for p in c2.prompts}, set())

    def test_custom_json_plain_and_object_formats(self):
        plain = Path(self.tmp.name) / "plain.json"
        plain.write_text(json.dumps(["سلام", "رفت و آمد", "۱۲٬۵۰۰"], ensure_ascii=False), encoding="utf-8")
        c_plain = server.Collection(self.data_dir, str(plain))
        self.assertEqual([p["id"] for p in c_plain.prompts], [1, 2, 3])
        self.assertEqual([p["text"] for p in c_plain.prompts], ["سلام", "رفت و آمد", "۱۲٬۵۰۰"])

        objs = Path(self.tmp.name) / "objs.json"
        objs.write_text(json.dumps([
            {"id": 10, "word": "چرا؟"},
            {"id": 20, "text": "خیلـــی خوب"},
        ], ensure_ascii=False), encoding="utf-8")
        c_objs = server.Collection(self.data_dir, str(objs))
        self.assertEqual([p["id"] for p in c_objs.prompts], [10, 20])
        self.assertEqual([p["text"] for p in c_objs.prompts], ["چرا؟", "خیلـــی خوب"])

        with self.assertRaises(ValueError):
            server.Collection(self.data_dir, "nonexistent_dataset")

    def test_serve_v2_upload_verify_export(self):
        collection = server.Collection(self.data_dir, "v2")
        collection.initialize()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        srv.collection = collection
        port = srv.server_port
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            status, ds = http_json(f"{base}/api/dataset")
            self.assertEqual(status, 200)
            self.assertEqual(set(ds.keys()), {"version", "width", "height", "baselineY", "prompts"})
            self.assertEqual(ds["version"], collection.version)

            token = "a" * 32
            # Reject mismatched dataset version
            code, err = http_json(f"{base}/api/upload/start", {
                "version": V1_EXPECTED_VERSION, "token": token, "ids": [1],
            })
            self.assertEqual(code, 409)
            self.assertIn("different dataset version", err["error"])

            # Upload 2 samples to v2
            png_b64 = make_test_png_b64()
            strokes = make_test_strokes()
            p1, p2 = ds["prompts"][0], ds["prompts"][10]
            code, res = http_json(f"{base}/api/upload/start", {
                "version": ds["version"], "token": token, "ids": [p1["id"], p2["id"]],
            })
            self.assertEqual(code, 200)
            self.assertEqual(res["received"], [])

            for p in (p1, p2):
                code, res = http_json(f"{base}/api/upload/sample", {
                    "version": ds["version"], "token": token,
                    "id": p["id"], "text": p["text"], "png": png_b64, "strokes": strokes,
                })
                self.assertEqual(code, 200)
                self.assertTrue(res["saved"])

            code, fin = http_json(f"{base}/api/upload/finish", {
                "version": ds["version"], "token": token,
            })
            self.assertEqual(code, 200)
            self.assertEqual(fin["count"], 2)

            self.assertEqual(collection.verify(), 2)
            self.assertFalse(server.Collection(self.data_dir, "v1").database.exists())

            export_dir = Path(self.tmp.name) / "export-v2"
            manifest_path = collection.export(export_dir)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["datasetVersion"], ds["version"])
            self.assertEqual(manifest["count"], 2)
            self.assertTrue((export_dir / "images" / f"{p1['id']}.png").is_file())
            self.assertTrue((export_dir / "strokes" / f"{p2['id']}.json").is_file())
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
