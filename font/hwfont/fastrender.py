"""Fast text rendering straight from glyph geometries (no font build).

Used inside optimisation loops. Mirrors what HarfBuzz does with the built font:
RTL paragraph, units laid right-to-left, LTR digit runs left-to-right, word
spaces using the learned space width.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from .shaping import bidi_runs
from .units import build_units


def layout(text, geoms, P):
    """Return [(geom, x_origin_units)] with x decreasing leftwards from 0."""
    from .context import variant_key
    units = build_units(text)
    owner, resolved = {}, {}
    for ui, u in enumerate(units):
        owner[u.chars[0]] = u
        prev = units[ui - 1].text if ui > 0 and units[ui - 1].comp == u.comp else None
        nxt = units[ui + 1].text if ui + 1 < len(units) and units[ui + 1].comp == u.comp else None
        resolved[u.chars[0]] = variant_key(u.key, prev, nxt, geoms)
    space = P.space_px * P.scale
    placed, x = [], 0.0
    for start, seg, d in bidi_runs(text):
        items = []
        for k, ch in enumerate(seg):
            i = start + k
            if ch == " ":
                items.append((None, space))
            elif i in owner:
                g = geoms.get(resolved[i])
                if g is not None:
                    items.append((g, g.advance))
        if d == "rtl":
            for g, adv in items:
                x -= adv
                if g is not None:
                    placed.append((g, x))
        else:
            w = sum(a for _, a in items)
            cx = x - w
            for g, adv in items:
                if g is not None:
                    placed.append((g, cx))
                cx += adv
            x -= w
    return placed, -x


def render(text, geoms, P, pad=20):
    placed, _ = layout(text, geoms, P)
    s = 1.0 / P.scale
    pen = P.pen_px
    pts_all = [np.asarray(st) + [ox, 0] for g, ox in placed for st in g.strokes if len(st)]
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
