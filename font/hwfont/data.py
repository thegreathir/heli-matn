"""Access to BOTH committed handwriting collections (v1 and v2).

Each archive ``handwriting-data/<fingerprint>/collection.sqlite3.gz`` is
decompressed once into ``work/`` and verified with the same rules as
``collector/server.py``: the dataset fingerprint is recomputed from the prompt
files, the published submission must carry that fingerprint, every sample's
text must equal its prompt, and the PNG / stroke SHA-256 digests must match.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import shutil
import sqlite3
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from PIL import Image

from . import REPO, WORK

WIDTH, HEIGHT = 1000, 420
BASELINE_Y = 285.6
PROMPT_DIR = REPO / "prompt"

DATASETS = {
    "v1": ("farsi_words_1000.json", "farsi_words_metadata.json"),
    "v2": ("farsi_words_v2.json", "farsi_words_v2_metadata.json"),
}


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


@lru_cache(maxsize=None)
def prompts(dataset: str):
    """Return (fingerprint, {id: metadata}) for a built-in dataset."""
    words_file, meta_file = DATASETS[dataset]
    metadata = json.loads((PROMPT_DIR / meta_file).read_bytes())
    words = json.loads((PROMPT_DIR / words_file).read_bytes())
    items = [{"id": m["id"], "text": m["word"]} for m in metadata]
    if [p["text"] for p in items] != words or len({p["id"] for p in items}) != len(items):
        raise ValueError(f"Prompt files of {dataset} disagree")
    version = "sha256-" + hashlib.sha256(_json_bytes(items)).hexdigest()
    return version, {m["id"]: m for m in metadata}


def database_path(dataset: str):
    version, _ = prompts(dataset)
    src = REPO / "handwriting-data" / version / "collection.sqlite3.gz"
    if not src.exists():
        raise FileNotFoundError(f"Missing archive for {dataset}: {src}")
    dst = WORK / f"{dataset}-{version[7:15]}.sqlite3"
    if not dst.exists():
        WORK.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".tmp")
        with gzip.open(src, "rb") as fin, open(tmp, "wb") as fout:
            shutil.copyfileobj(fin, fout)
        tmp.rename(dst)
    return dst


@dataclass
class Sample:
    key: str                 # globally unique, e.g. "v2:1093"
    dataset: str             # "v1" | "v2"
    id: int                  # prompt id inside its dataset
    text: str
    png: bytes = field(repr=False)
    strokes: list = field(repr=False)  # list[list[dict]], exact consecutive duplicates removed
    baseline_y: float = BASELINE_Y
    category: str = "words"
    raw_points: int = 0

    def image(self) -> Image.Image:
        return flatten(Image.open(io.BytesIO(self.png)))

    def points(self):
        return [np.array([[p["x"], p["y"]] for p in s], dtype=float) for s in self.strokes]

    def pressures(self):
        return [np.array([p.get("pressure", 0.5) or 0.5 for p in s], dtype=float) for s in self.strokes]


def flatten(img: Image.Image) -> Image.Image:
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


@lru_cache(maxsize=None)
def load_dataset(dataset: str) -> tuple[Sample, ...]:
    version, meta = prompts(dataset)
    conn = sqlite3.connect(f"file:{database_path(dataset)}?mode=ro", uri=True)
    try:
        sub = conn.execute("SELECT dataset_version FROM submission").fetchone()
        if sub is None or sub[0] != version:
            raise ValueError(f"{dataset}: database dataset version mismatch")
        out = []
        for pid, text, png, strokes, ih, sh in conn.execute(
                "SELECT prompt_id, text, png, strokes, image_sha256, strokes_sha256 "
                "FROM samples ORDER BY prompt_id"):
            if hashlib.sha256(png).hexdigest() != ih or hashlib.sha256(strokes).hexdigest() != sh:
                raise ValueError(f"{dataset}:{pid} failed hash verification")
            if pid not in meta or meta[pid]["word"] != text:
                raise ValueError(f"{dataset}:{pid} text mismatch")
            record = json.loads(strokes)
            raw = [s for s in record["strokes"] if s]
            out.append(Sample(f"{dataset}:{pid}", dataset, pid, text, png,
                              [_dedupe(s) for s in raw],
                              float(record.get("baselineY", BASELINE_Y)),
                              meta[pid].get("category", "words"),
                              sum(len(s) for s in raw)))
    finally:
        conn.close()
    if len(out) != len(meta):
        raise ValueError(f"{dataset}: incomplete collection ({len(out)}/{len(meta)})")
    return tuple(out)


@lru_cache(maxsize=1)
def load_samples() -> tuple[Sample, ...]:
    """All samples from both databases, v1 first."""
    return load_dataset("v1") + load_dataset("v2")


@lru_cache(maxsize=1)
def by_key() -> dict[str, Sample]:
    return {s.key: s for s in load_samples()}


def verify_report() -> dict:
    rep = {}
    for ds in DATASETS:
        version, meta = prompts(ds)
        ss = load_dataset(ds)
        raw = sum(s.raw_points for s in ss)
        kept = sum(len(st) for s in ss for st in s.strokes)
        rep[ds] = {"fingerprint": version, "samples": len(ss), "prompts": len(meta),
                   "raw_points": raw, "duplicate_points_removed": raw - kept,
                   "duplicate_fraction": round((raw - kept) / max(raw, 1), 4),
                   "strokes": sum(len(s.strokes) for s in ss)}
    return rep
