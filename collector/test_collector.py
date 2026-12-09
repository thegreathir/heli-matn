"""Unit and HTTP integration tests for the multi-dataset collector server."""

import base64
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw

import sys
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
        self.assertEqual(c1.dataset_id, "v1")

    def test_v2_loads_with_categories_and_distinct_version(self):
        c1 = server.Collection(self.data_dir, "v1")
        c2 = server.Collection(self.data_dir, "v2")
        self.assertEqual(len(c2.prompts), 1100)
        self.assertNotEqual(c2.version, c1.version)
        self.assertEqual(c2.dataset_id, "v2")
        self.assertIn("forms", c2.categories)
        self.assertIn("numerals", c2.categories)
        self.assertIn("punctuation", c2.categories)
        self.assertIn("tatweel", c2.categories)
        self.assertIn("repetitions", c2.categories)
        self.assertIn("sentences", c2.categories)
        self.assertNotEqual(c1.database, c2.database)

    def test_v1_and_v2_are_disjoint(self):
        c1 = server.Collection(self.data_dir, "v1")
        c2 = server.Collection(self.data_dir, "v2")
        v1_texts = {p["text"] for p in c1.prompts}
        v2_texts = {p["text"] for p in c2.prompts}
        self.assertEqual(v1_texts & v2_texts, set())

    def test_custom_json_plain_and_object_formats(self):
        plain = Path(self.tmp.name) / "plain.json"
        plain.write_text(json.dumps(["سلام", "رفت و آمد", "۱۲٬۵۰۰"], ensure_ascii=False), encoding="utf-8")
        c_plain = server.Collection(self.data_dir, str(plain))
        self.assertEqual([p["id"] for p in c_plain.prompts], [1, 2, 3])
        self.assertEqual([p["text"] for p in c_plain.prompts], ["سلام", "رفت و آمد", "۱۲٬۵۰۰"])

        objs = Path(self.tmp.name) / "objs.json"
        objs.write_text(json.dumps([
            {"id": 10, "word": "چرا؟", "category": "q"},
            {"id": 20, "text": "خیلـــی خوب", "category": "t"},
        ], ensure_ascii=False), encoding="utf-8")
        c_objs = server.Collection(self.data_dir, str(objs))
        self.assertEqual([p["id"] for p in c_objs.prompts], [10, 20])
        self.assertEqual(c_objs.categories, ["q", "t"])

    def test_category_and_ids_filtering_preserves_version(self):
        c_full = server.Collection(self.data_dir, "v2")
        c_num = server.Collection(self.data_dir, "v2", active_category="numerals")
        self.assertEqual(c_num.version, c_full.version)
        self.assertTrue(c_num.active_ids)
        self.assertLess(len(c_num.active_ids), len(c_full.prompts))

        c_ids = server.Collection(self.data_dir, "v2", active_ids="1-5,10,12-13")
        self.assertEqual(c_ids.version, c_full.version)
        self.assertEqual(c_ids.active_ids, [1, 2, 3, 4, 5, 10, 12, 13])

        with self.assertRaises(ValueError):
            server.Collection(self.data_dir, "v2", active_category="nonexistent")
        with self.assertRaises(ValueError):
            server.Collection(self.data_dir, "v2", active_ids="9999")

    def test_multi_dataset_http_upload_verify_export(self):
        srv = server.build_server("127.0.0.1", 0, self.data_dir)
        port = srv.server_port
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            status, listing = http_json(f"{base}/api/datasets")
            self.assertEqual(status, 200)
            self.assertEqual(listing["default"], "v2")
            self.assertFalse(listing["pinned"])
            self.assertEqual({d["id"] for d in listing["datasets"]}, {"v1", "v2"})

            status, ds2 = http_json(f"{base}/api/dataset?id=v2")
            self.assertEqual(status, 200)
            self.assertEqual(ds2["id"], "v2")

            status, ds1 = http_json(f"{base}/api/dataset?id=v1")
            self.assertEqual(status, 200)
            self.assertEqual(ds1["version"], V1_EXPECTED_VERSION)

            # Reject unknown version
            token = "a" * 32
            code, err = http_json(f"{base}/api/upload/start", {
                "version": "sha256-0000", "token": token, "ids": [1],
            })
            self.assertEqual(code, 409)
            self.assertIn("different dataset version", err["error"])

            # Upload 2 samples to v2
            png_b64 = make_test_png_b64()
            strokes = make_test_strokes()
            p1, p2 = ds2["prompts"][0], ds2["prompts"][10]
            code, res = http_json(f"{base}/api/upload/start", {
                "version": ds2["version"], "token": token, "ids": [p1["id"], p2["id"]],
            })
            self.assertEqual(code, 200)
            self.assertEqual(res["received"], [])

            for p in (p1, p2):
                code, res = http_json(f"{base}/api/upload/sample", {
                    "version": ds2["version"], "token": token,
                    "id": p["id"], "text": p["text"], "png": png_b64, "strokes": strokes,
                })
                self.assertEqual(code, 200)
                self.assertTrue(res["saved"])

            code, fin = http_json(f"{base}/api/upload/finish", {
                "version": ds2["version"], "token": token,
            })
            self.assertEqual(code, 200)
            self.assertEqual(fin["count"], 2)

            # Verify v2 DB succeeded and v1 DB was never even created
            c2 = server.Collection(self.data_dir, "v2")
            c1 = server.Collection(self.data_dir, "v1")
            self.assertEqual(c2.verify(), 2)
            self.assertFalse(c1.database.exists())

            # Export v2
            export_dir = Path(self.tmp.name) / "export-v2"
            manifest_path = c2.export(export_dir)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["datasetId"], "v2")
            self.assertEqual(manifest["datasetVersion"], ds2["version"])
            self.assertEqual(manifest["count"], 2)
            self.assertTrue((export_dir / "images" / f"{p1['id']}.png").is_file())
            self.assertTrue((export_dir / "strokes" / f"{p2['id']}.json").is_file())
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=5)

    def test_pinned_server_with_category_subset(self):
        srv = server.build_server("127.0.0.1", 0, self.data_dir, dataset="v2", category="tatweel")
        port = srv.server_port
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            _, listing = http_json(f"{base}/api/datasets")
            self.assertTrue(listing["pinned"])
            self.assertEqual(len(listing["datasets"]), 1)
            _, ds = http_json(f"{base}/api/dataset")
            self.assertEqual(ds["id"], "v2")
            self.assertIn("activeIds", ds)
            self.assertGreater(len(ds["activeIds"]), 0)
            self.assertLess(len(ds["activeIds"]), len(ds["prompts"]))
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
