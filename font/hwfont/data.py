"""Access to the committed handwriting collection.

The database is decompressed once into ``work/`` and verified with the same
rules as ``collector/server.py`` (dataset fingerprint + per-sample SHA-256).
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import random
import shutil
import sqlite3
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from PIL import Image

from . import REPO, WORK

WIDTH, HEIGHT = 1000, 420
BASELINE_Y = 285.6


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


@lru_cache(maxsize=1)
def prompts():
    metadata = json.loads((REPO / "farsi_words_metadata.json").read_bytes())
    words = json.loads((REPO / "farsi_words_1000.json").read_bytes())
    items = [{"id": m["id"], "text": m["word"]} for m in metadata]
    if [p["text"] for p in items] != words:
        raise ValueError("Prompt files disagree")
    version = "sha256-" + hashlib.sha256(_json_bytes(items)).hexdigest()
    return version, {m["id"]: m for m in metadata}


def database_path():
    version, _ = prompts()
    src = REPO / "handwriting-data" / version / "collection.sqlite3.gz"
    dst = WORK / "collection.sqlite3"
    if not dst.exists():
        WORK.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".tmp")
        with gzip.open(src, "rb") as fin, open(tmp, "wb") as fout:
            shutil.copyfileobj(fin, fout)
        tmp.rename(dst)
    return dst


@dataclass
class Sample:
    id: int
    text: str
    png: bytes
    strokes: list  # list[list[dict]] with exact consecutive duplicates removed
    meta: dict = field(repr=False)

    def image(self) -> Image.Image:
        return _flatten(Image.open(io.BytesIO(self.png)))

    def points(self):
        return [np.array([[p["x"], p["y"]] for p in s], dtype=float) for s in self.strokes]


def _flatten(img: Image.Image) -> Image.Image:
    img = img.convert("RGBA")
    white = Image.new("RGBA", img.size, "white")
    white.alpha_composite(img)
    return white.convert("L")


def _dedupe(stroke):
    out = [stroke[0]]
    for p in stroke[1:]:
        if p != out[-1]:
            out.append(p)
    return out


@lru_cache(maxsize=1)
def load_samples() -> tuple[Sample, ...]:
    version, meta = prompts()
    conn = sqlite3.connect(f"file:{database_path()}?mode=ro", uri=True)
    sub = conn.execute("SELECT dataset_version FROM submission").fetchone()
    if sub[0] != version:
        raise ValueError("Database dataset version mismatch")
    out = []
    for pid, text, png, strokes, ih, sh in conn.execute(
            "SELECT prompt_id, text, png, strokes, image_sha256, strokes_sha256 FROM samples ORDER BY prompt_id"):
        if hashlib.sha256(png).hexdigest() != ih or hashlib.sha256(strokes).hexdigest() != sh:
            raise ValueError(f"Sample {pid} failed hash verification")
        if meta[pid]["word"] != text:
            raise ValueError(f"Sample {pid} text mismatch")
        record = json.loads(strokes)
        out.append(Sample(pid, text, png, [_dedupe(s) for s in record["strokes"]], meta[pid]))
    conn.close()
    if len(out) != 1100:
        raise ValueError("Incomplete collection")
    return tuple(out)


def form_keys(meta) -> list[str]:
    """Contextual glyph keys like 'ب.init' for each base character in a word."""
    keys = []
    for c in meta["characters"]:
        if c["role"] != "base" or c["character"] == "\u200c":
            continue
        keys.append(f"{c['character']}.{c['contextual_form']}")
    return keys


@lru_cache(maxsize=1)
def split(holdout_fraction=0.10, seed=1403, min_harvest=3):
    """Deterministic harvest/held-out split that keeps >= min_harvest examples per form."""
    samples = load_samples()
    counts = {}
    for s in samples:
        for k in set(form_keys(s.meta)):
            counts[k] = counts.get(k, 0) + 1
    order = list(samples)
    random.Random(seed).shuffle(order)
    target = round(len(samples) * holdout_fraction)
    holdout = []
    for s in order:
        if len(holdout) >= target:
            break
        keys = set(form_keys(s.meta))
        if all(counts[k] - 1 >= min_harvest for k in keys):
            holdout.append(s.id)
            for k in keys:
                counts[k] -= 1
    hold = set(holdout)
    harvest = [s.id for s in samples if s.id not in hold]
    return sorted(harvest), sorted(hold)
