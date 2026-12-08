"""Build a font version from the harvested library, render DB words, and score similarity."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import OUTPUT
from .build import build
from .data import load_samples, split
from .harvest import load_library
from .metrics import compare
from .outline import Params, candidate_geometry
from .shaping import Shaper


def make_font(version: str, P: Params | None = None, choice: dict | None = None, out_dir: Path | None = None,
              space_px=22.0):
    """choice: {key: index into ranked candidates}; default = top-ranked."""
    lib = load_library()
    if P is None:
        P = Params(scale=lib["scale"])
    choice = choice or {}
    geoms = {k: candidate_geometry(v[choice.get(k, 0)], P) for k, v in lib["ranked"].items() if v}
    out_dir = out_dir or OUTPUT / "iterations" / version
    path = out_dir / "HeliMatnHand.ttf"
    info = build(geoms, P, path, alef_height_units=620, version=version.lstrip("v") or "0", space_px=space_px)
    return path, P, info


def render_word(shaper: Shaper, text: str, P: Params):
    return shaper.render(text, px_per_unit=1.0 / P.scale, pad=24)


def similarity(font_path: Path, P: Params, ids=None):
    sh = Shaper(font_path)
    ss = {s.id: s for s in load_samples()}
    if ids is None:
        _, ids = split()
    rows = []
    for i in ids:
        m = compare(ss[i].image(), render_word(sh, ss[i].text, P))
        rows.append({"id": i, "text": ss[i].text, **m})
    agg = {k: float(np.mean([r[k] for r in rows])) for k in ("similarity", "chamfer_px", "iou")}
    agg["width_ratio_median"] = float(np.median([r["width_ratio"] for r in rows]))
    return agg, rows
