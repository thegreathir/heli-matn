import base64
import io
import json
import sqlite3
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image, PngImagePlugin

from ocr import ocr


class CharacterErrorRateTests(unittest.TestCase):
    def test_persian_spelling_variants(self):
        self.assertEqual(ocr.character_error_rate("لذت‌بخش", "لذت بخش"), 0)
        self.assertEqual(ocr.character_error_rate("یک ۱۲۳", "ﻳَـك ١٢٣"), 0)
        self.assertEqual(ocr.character_error_rate("آهنگ", "ا\u0653هنگ"), 0)

    def test_counts_edits(self):
        self.assertEqual(ocr.character_error_rate("کتاب", "کباب"), 0.25)
        self.assertEqual(ocr.character_error_rate("کتاب", "کتاب!"), 0.25)
        self.assertEqual(ocr.character_error_rate("کتاب", "کتاب کتاب!"), 1.25)
        self.assertEqual(ocr.character_error_rate("کتاب", ""), 1)
        self.assertGreater(ocr.character_error_rate("آهنگ", "اهنگ"), 0)

    def test_empty_reference_is_invalid(self):
        with self.assertRaises(ValueError):
            ocr.character_error_rate(" ‌ ", "کتاب")


class RequestTests(unittest.TestCase):
    def test_sqlite_reference_and_png_metadata_stay_local(self):
        reference = "DATABASE_REFERENCE_SENTINEL"
        image_metadata = "PNG_METADATA_SENTINEL"
        data = io.BytesIO()
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", image_metadata)
        Image.new("RGB", (24, 24), "black").save(data, format="PNG", pnginfo=metadata)
        client = Mock()
        client.responses.create.return_value = SimpleNamespace(status="completed", output_text=" ")

        with TemporaryDirectory() as folder:
            database = Path(folder) / "samples.sqlite3"
            db = sqlite3.connect(database)
            with db:
                db.execute("CREATE TABLE samples (prompt_id INTEGER, text TEXT, png BLOB)")
                db.execute("INSERT INTO samples VALUES (1, ?, ?)", (reference, data.getvalue()))
            db.close()
            samples = ocr.load_samples(database, [1])

        with redirect_stdout(io.StringIO()) as output:
            ocr.benchmark(client, samples, model="gpt-6.1-terra")

        client.responses.create.assert_called_once()
        request = client.responses.create.call_args.kwargs
        message, = request["input"]
        content, = message["content"]
        self.assertEqual(content["type"], "input_image")
        self.assertEqual(content["detail"], "high")
        self.assertEqual(request["model"], "gpt-6.1-terra")
        self.assertFalse(request["store"])
        self.assertEqual(request["instructions"], "Transcribe the Persian handwriting. Return only the text.")
        self.assertNotIn(reference, json.dumps(request))
        encoded_png = content["image_url"].removeprefix("data:image/png;base64,")
        with Image.open(io.BytesIO(base64.b64decode(encoded_png, validate=True))) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.getpixel((0, 0)), (0, 0, 0))
            self.assertEqual(image.info, {})
        self.assertIn(reference, output.getvalue())
        self.assertIn("Corpus CER 100.00%", output.getvalue())

    def test_corpus_rate_weights_by_reference_length(self):
        client = Mock()
        client.responses.create.side_effect = [
            SimpleNamespace(status="completed", output_text=""),
            SimpleNamespace(status="completed", output_text="کتاب"),
        ]
        data = io.BytesIO()
        Image.new("RGB", (24, 24), "black").save(data, format="PNG")
        png = data.getvalue()
        with redirect_stdout(io.StringIO()) as output:
            ocr.benchmark(client, [(1, "ب", png), (2, "کتاب", png)], model="gpt-6.2-sol")
        self.assertIn("Corpus CER 20.00% (1 edits / 5 reference characters, 2 images)", output.getvalue())


if __name__ == "__main__":
    unittest.main()
