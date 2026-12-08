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
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import dotenv_values
from openai import APIConnectionError, APIStatusError, OpenAI
from PIL import Image, ImageChops

MODEL = "gpt-6.2-sol"
INSTRUCTIONS = "Transcribe the Persian handwriting. Return only the text."
IMAGE_FORMATS = ("PNG", "JPEG", "WEBP", "GIF")


def create_client():
    keys = ("OPENAI_API_KEY", "OPEN_API_KEY")
    api_key = next((os.environ[key] for key in keys if os.environ.get(key)), None)
    if not api_key:
        local_env = dotenv_values(Path(__file__).with_name(".env"), interpolate=False)
        api_key = next((local_env[key] for key in keys if local_env.get(key)), None)
    if not api_key:
        raise ValueError("Set OPENAI_API_KEY or add it to ocr/.env.")
    return OpenAI(api_key=api_key, timeout=60)


def prepare_image(data):
    with Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as source:
        if getattr(source, "is_animated", False):
            raise ValueError("Use a single-frame image.")
        media_type = Image.MIME[source.format]
        rgba = source.convert("RGBA")

    white = Image.new("RGBA", rgba.size, "white")
    image = Image.alpha_composite(white, rgba).convert("RGB")
    contrast = ImageChops.difference(image, white.convert("RGB")).convert("L")
    bounds = contrast.point(lambda value: 255 if value > 45 else 0).getbbox()
    if bounds is None:
        return data, media_type

    left, top, right, bottom = bounds
    padding = 20
    frame = (
        max(0, left - padding), max(0, top - padding),
        min(image.width, right + padding), min(image.height, bottom + padding),
    )
    if frame == (0, 0, image.width, image.height):
        return data, media_type

    image = image.crop(frame)
    if max(image.size) <= 768:
        image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue(), "image/png"


def transcribe(client, image):
    image, media_type = prepare_image(image)
    encoded_image = base64.b64encode(image).decode("ascii")
    response = client.responses.create(
        model=MODEL,
        instructions=INSTRUCTIONS,
        input=[{
            "role": "user",
            "content": [{
                "type": "input_image",
                "image_url": f"data:{media_type};base64,{encoded_image}",
                "detail": "high",
            }],
        }],
        reasoning={"effort": "low"},
        store=False,
    )
    text = response.output_text.strip()
    if response.status != "completed" or not text:
        raise ValueError("The model did not return a complete transcription.")
    return text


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


def benchmark(client, samples):
    matches = 0
    print("ID\tExpected\tOCR\tExact", flush=True)
    for prompt_id, expected, png in samples:
        actual = transcribe(client, png)
        match = actual == expected
        matches += match
        expected_field = json.dumps(expected, ensure_ascii=False)
        actual_field = json.dumps(actual, ensure_ascii=False)
        print(f"{prompt_id}\t{expected_field}\t{actual_field}\t{'yes' if match else 'no'}", flush=True)
    print(f"Exact matches: {matches}/{len(samples)} ({matches / len(samples):.1%})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    image_parser = commands.add_parser("image", help="transcribe an image file")
    image_parser.add_argument("path", type=Path)
    benchmark_parser = commands.add_parser("benchmark", help="score samples from a collection")
    benchmark_parser.add_argument("database", type=Path)
    benchmark_parser.add_argument("--ids", type=int, nargs="+", required=True)
    args = parser.parse_args()

    try:
        if args.command == "image":
            image = args.path.read_bytes()
            with create_client() as client:
                print(transcribe(client, image))
        else:
            samples = load_samples(args.database, dict.fromkeys(args.ids))
            with create_client() as client:
                benchmark(client, samples)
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
