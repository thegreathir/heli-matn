"""Transcribe a handwriting image or evaluate images from the collector."""

import argparse
import base64
import gzip
import io
import json
import os
import shutil
import sqlite3
import sys
import unicodedata
from contextlib import closing, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import dotenv_values
from openai import APIConnectionError, APIStatusError, OpenAI
from PIL import Image, ImageChops

DEFAULT_MODEL = "gpt-6.2-astra"
INSTRUCTIONS = "Transcribe the Persian handwriting. Return only the text."
IMAGE_FORMATS = ("PNG", "JPEG", "WEBP", "GIF")
PERSIAN_CHARACTERS = str.maketrans(
    "يك٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "یک01234567890123456789",
)
IGNORED_CHARACTERS = (
    "\u200c\u0640"  # Zero-width non-joiner and tatweel.
    "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670"  # Arabic vowel marks.
)


def create_client():
    keys = ("OPENAI_API_KEY", "OPEN_API_KEY")
    api_key = next((os.environ[key] for key in keys if os.environ.get(key)), None)
    if not api_key:
        local_env = dotenv_values(Path(__file__).with_name(".env"), interpolate=False)
        api_key = next((local_env[key] for key in keys if local_env.get(key)), None)
    if not api_key:
        raise ValueError("Set OPENAI_API_KEY or add it to ocr/.env.")
    return OpenAI(api_key=api_key, timeout=60)


def prepare_image(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as source:
        if getattr(source, "is_animated", False):
            raise ValueError("Use a single-frame image.")
        rgba = source.convert("RGBA")

    white = Image.new("RGBA", rgba.size, "white")
    image = Image.alpha_composite(white, rgba).convert("RGB")
    contrast = ImageChops.difference(image, white.convert("RGB")).convert("L")
    bounds = contrast.point(lambda value: 255 if value > 45 else 0).getbbox()
    if bounds is not None:
        left, top, right, bottom = bounds
        padding = 20
        frame = (
            max(0, left - padding), max(0, top - padding),
            min(image.width, right + padding), min(image.height, bottom + padding),
        )
        if frame != (0, 0, image.width, image.height):
            image = image.crop(frame)
            if max(image.size) <= 768:
                image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
    image.info.clear()
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def transcribe(
    image: bytes, *, model: str = DEFAULT_MODEL, client: OpenAI | None = None,
) -> str:
    """Read Persian handwriting from an image and return the model's text."""
    encoded_image = base64.b64encode(prepare_image(image)).decode("ascii")
    client_context = nullcontext(client) if client is not None else create_client()
    with client_context as api:
        response = api.responses.create(
            model=model,
            instructions=INSTRUCTIONS,
            input=[{
                "role": "user",
                "content": [{
                    "type": "input_image",
                    "image_url": f"data:image/png;base64,{encoded_image}",
                    "detail": "high",
                }],
            }],
            reasoning={"effort": "low"},
            store=False,
        )
    if response.status != "completed":
        raise ValueError("The model did not return a complete transcription.")
    return response.output_text.strip()


def _normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(PERSIAN_CHARACTERS)
    return "".join(
        char for char in text if not char.isspace() and char not in IGNORED_CHARACTERS
    )


def _character_errors(expected: str, actual: str) -> tuple[int, int]:
    reference = _normalize_text(expected)
    prediction = _normalize_text(actual)
    if not reference:
        raise ValueError("The reference must contain at least one scored character.")

    previous = list(range(len(reference) + 1))
    for row, predicted_char in enumerate(prediction, start=1):
        current = [row]
        for column, reference_char in enumerate(reference, start=1):
            current.append(min(
                previous[column] + 1,
                current[-1] + 1,
                previous[column - 1] + (reference_char != predicted_char),
            ))
        previous = current
    return previous[-1], len(reference)


def character_error_rate(expected: str, actual: str) -> float:
    """Return Persian-normalized edit distance divided by reference length."""
    edits, length = _character_errors(expected, actual)
    return edits / length


def read_samples(database, ids):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        samples = []
        for prompt_id in ids:
            sample = db.execute(
                "SELECT text, png FROM samples WHERE prompt_id = ?", (prompt_id,)
            ).fetchone()
            if sample is None:
                raise ValueError(f"Sample {prompt_id} not found in the collection.")
            samples.append((prompt_id, *sample))
    return samples


def load_samples(database, ids):
    if database.suffix != ".gz":
        return read_samples(database, ids)
    with TemporaryDirectory() as directory:
        unpacked = Path(directory) / "collection.sqlite3"
        with gzip.open(database, "rb") as source, unpacked.open("wb") as target:
            shutil.copyfileobj(source, target)
        return read_samples(unpacked, ids)


def benchmark(client, samples, *, model):
    total_edits = 0
    total_characters = 0
    print("ID\tReference\tOCR\tEdits\tReference characters\tCER", flush=True)
    for prompt_id, expected, png in samples:
        actual = transcribe(png, model=model, client=client)
        edits, characters = _character_errors(expected, actual)
        total_edits += edits
        total_characters += characters
        expected_field = json.dumps(expected, ensure_ascii=False)
        actual_field = json.dumps(actual, ensure_ascii=False)
        print(f"{prompt_id}\t{expected_field}\t{actual_field}\t{edits}\t{characters}\t"
              f"{edits / characters:.1%}", flush=True)
    print(f"Corpus CER {total_edits / total_characters:.2%} "
          f"({total_edits} edits / {total_characters} reference characters, {len(samples)} images)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    image_parser = commands.add_parser("image", help="transcribe an image file")
    image_parser.add_argument("path", type=Path)
    image_parser.add_argument("--model", default=DEFAULT_MODEL)
    benchmark_parser = commands.add_parser("benchmark", help="score samples from a collection")
    benchmark_parser.add_argument("database", type=Path)
    benchmark_parser.add_argument("--ids", type=int, nargs="+", required=True)
    benchmark_parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()

    try:
        if args.command == "image":
            print(transcribe(args.path.read_bytes(), model=args.model))
        else:
            samples = load_samples(args.database, dict.fromkeys(args.ids))
            with create_client() as client:
                benchmark(client, samples, model=args.model)
    except APIStatusError as error:
        print(f"OCR request failed with HTTP {error.status_code} ({type(error).__name__}).", file=sys.stderr)
        return 1
    except APIConnectionError as error:
        print(f"OCR could not reach the OpenAI API ({type(error).__name__}).", file=sys.stderr)
        return 1
    except (OSError, EOFError, ValueError, sqlite3.Error, Image.DecompressionBombError) as error:
        print(f"OCR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
