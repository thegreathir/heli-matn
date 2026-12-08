"""Fast word rendering straight from glyph geometries (no font build).

Used inside optimisation loops. The layout mirrors what HarfBuzz does with the
built font for Persian text: units right-to-left, each glyph's origin at the
running pen position, advances accumulated leftwards.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from .data import Sample
from .segment import build_units


def word_keys(meta) -> list[str]:
    return [u.key for u in build_units(meta)]


def layout(keys, geoms, P, space_units=0.0):
    """Return list of (geom, x_origin_units) with x increasing leftwards handled by caller."""
    placed, x = [], 0.0
    for k in keys:
        g = geoms.get(k)
        if g is None:
            continue
        x += g.advance
        placed.append((g, -x))  # glyph origin (left edge) in units, word starts at 0 going left
    return placed, x


def render_keys(keys, geoms, P, pad=24):
    placed, total = layout(keys, geoms, P)
    s = 1.0 / P.scale
    pen = P.pen_px
    pts_all = [np.asarray(st) + [ox, 0] for g, ox in placed for st in g.strokes]
    if not pts_all:
        return Image.new("L", (10, 10), 255)
    allp = np.concatenate(pts_all)
    x0, x1 = allp[:, 0].min(), allp[:, 0].max()
    y0, y1 = allp[:, 1].min(), allp[:, 1].max()
    W = int((x1 - x0) * s + 2 * pad + pen)
    H = int((y1 - y0) * s + 2 * pad + pen)
    im = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(im)
    r = pen / 2
    for st in pts_all:
        q = [((p[0] - x0) * s + pad, (y1 - p[1]) * s + pad) for p in st]
        if len(q) > 1:
            d.line(q, fill=0, width=int(round(pen)), joint="curve")
        for (px, py) in (q[0], q[-1]):
            d.ellipse([px - r, py - r, px + r, py + r], fill=0)
    return im


def render_sample(sample: Sample, geoms, P):
    return render_keys(word_keys(sample.meta), geoms, P)
