"""OCR engines behind a common ``recognize(images) -> list[str]`` interface."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


def crop_ink(img: Image.Image, pad: int = 24, threshold: int = 200) -> Image.Image:
    """Grayscale, crop to the ink bounding box, add white padding."""
    g = img.convert("L")
    a = np.asarray(g)
    ys, xs = np.nonzero(a < threshold)
    if len(xs):
        g = g.crop((max(0, xs.min() - 2), max(0, ys.min() - 2), xs.max() + 3, ys.max() + 3))
    return ImageOps.expand(g, border=pad, fill=255)


class Engine:
    name = "base"

    def recognize(self, images: list[Image.Image]) -> list[str]:
        raise NotImplementedError


class Tesseract(Engine):
    name = "tesseract"

    def __init__(self, psm: int = 7, workers: int = 16):
        self.psm, self.workers = psm, workers

    def _one(self, img):
        with tempfile.NamedTemporaryFile(suffix=".png") as f:
            crop_ink(img).save(f.name)
            r = subprocess.run(["tesseract", f.name, "-", "-l", "fas", "--psm", str(self.psm)],
                               capture_output=True, text=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
            return r.stdout.strip()

    def recognize(self, images):
        with ThreadPoolExecutor(self.workers) as ex:
            return list(ex.map(self._one, images))


ENGINES = {"tesseract": Tesseract}


def get(name: str) -> Engine:
    if name not in ENGINES:
        # Lazy import of heavy engines.
        from . import heavy  # noqa: F401
    return ENGINES[name]()
