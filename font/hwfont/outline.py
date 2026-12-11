"""Turn harvested stroke candidates into glyph outlines (font units, y up). Ported from v5."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pathops
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from scipy.ndimage import gaussian_filter1d

from .segment import Candidate
from .units import HIGH_ENTRY


@dataclass
class Params:
    scale: float = 13.0          # font units per canvas px
    pen_px: float = 5.5          # pen diameter in canvas px (collector ink width)
    smooth_sigma: float = 1.2    # gaussian smoothing of stroke points (resampled steps)
    side_px: float = 4.0         # default side bearing for non-joining edges (px)
    join_flatten_px: float = 5.0 # distance over which ends are eased onto the join line
    dot_scale: float = 1.0       # scale of dot strokes around their centroid
    y_shift: dict = field(default_factory=dict)  # per-key vertical offsets (font units)
    lsb: dict = field(default_factory=dict)      # learned left bearings (px)
    rsb: dict = field(default_factory=dict)      # learned right bearings (px)
    bearing_gain: float = 1.0
    bearing_offset: float = 0.0
    connector_px: float = 4.0    # run of the rising join into high-entry letters
    space_px: float = 22.0       # learned word space (px)

    @property
    def pen(self):
        return self.pen_px * self.scale


@dataclass
class GlyphGeom:
    key: str
    strokes: list        # list of (N,2) arrays in font units (y up)
    advance: int
    source: str          # sample key
    body_id: str | None = None   # shared body (rasm group) id when composed
    n_body: int = 0              # the first n_body strokes are the shared body


def _smooth(a, sigma):
    if len(a) < 5 or sigma <= 0:
        return a
    return np.stack([gaussian_filter1d(a[:, 0], sigma, mode="nearest"),
                     gaussian_filter1d(a[:, 1], sigma, mode="nearest")], axis=1)


def _ease(a, end_pt, radius, at_start):
    """Blend points within `radius` of a join end onto a horizontal approach."""
    if radius <= 0 or len(a) < 3:
        return a
    a = a.copy()
    idx = range(len(a)) if at_start else range(len(a) - 1, -1, -1)
    ref = a[0] if at_start else a[-1]
    for i in idx:
        d = np.hypot(*(a[i] - ref))
        if d > radius:
            break
        w = 1 - d / radius
        a[i, 1] = (1 - w) * a[i, 1] + w * end_pt[1]
    return a


def candidate_geometry(c: Candidate, P: Params, key_l: str | None = None, key_r: str | None = None) -> GlyphGeom:
    """Place a candidate in glyph space.

    Horizontal origin: the exit (left join) point for left-joining forms, else the
    left ink edge minus a side bearing. Join points are moved onto y=0 by a linear
    vertical shear so neighbouring glyphs connect.
    """
    S = P.scale
    allp = np.concatenate(c.strokes)
    if c.info.get("kind") == "symbol":
        mx0, mx1 = allp[:, 0].min(), allp[:, 0].max()
    else:
        mx0, mx1 = c.main[:, 0].min(), c.main[:, 0].max()

    def bearing(table, key):
        if key in table:
            return table[key] * P.bearing_gain + P.bearing_offset
        return P.side_px + P.bearing_offset

    x_org = c.exit[0] if c.exit is not None else mx0 - bearing(P.lsb, key_l or c.key)
    high_entry = c.entry is not None and c.key[0] in HIGH_ENTRY and \
        (c.entry[1] < (c.exit[1] if c.exit is not None else c.baseline) - 4)
    lead = P.connector_px if high_entry else 0.0
    x_adv = c.entry[0] + lead if c.entry is not None else mx1 + bearing(P.rsb, key_r or c.key)
    ye = c.entry[1] if c.entry is not None else None
    yx = c.exit[1] if c.exit is not None else None
    base = c.baseline
    if high_entry:
        yb = (lambda x: yx) if yx is not None else (lambda x: base)
    elif ye is not None and yx is not None and abs(c.entry[0] - c.exit[0]) > 1:
        def yb(x):
            t = (x - c.exit[0]) / (c.entry[0] - c.exit[0])
            return yx + t * (ye - yx)
    elif ye is not None:
        yb = lambda x: ye
    elif yx is not None:
        yb = lambda x: yx
    else:
        yb = lambda x: base

    out = []
    for s in c.strokes:
        a = _smooth(s, P.smooth_sigma) if len(s) > 4 else s
        f = np.stack([(a[:, 0] - x_org) * S, (yb(a[:, 0]) - a[:, 1]) * S], axis=1)
        ext = max(np.ptp(a[:, 0]), np.ptp(a[:, 1]))
        if ext < 12 and P.dot_scale != 1.0:
            ctr = f.mean(0)
            f = ctr + (f - ctr) * P.dot_scale
        out.append(f)
    n_parts = c.info.get("n_parts")
    if n_parts:
        ei, xi = 0, n_parts - 1
    else:
        ids = [i for i, s in enumerate(c.strokes) if s is c.main]
        ei = xi = ids[0] if ids else None
    if ei is not None:
        if c.entry is not None and high_entry:
            ex = (c.entry[0] - x_org) * S
            out[ei] = np.vstack([[[ex + lead * S, 0.0]], out[ei]])
        elif c.entry is not None:
            m = out[ei]
            m[0] = [(c.entry[0] - x_org) * S, 0.0]
            m[:] = _ease(m, m[0], P.join_flatten_px * S, True)
        if c.exit is not None:
            m = out[xi]
            m[-1] = [0.0, 0.0]
            m[:] = _ease(m, m[-1], P.join_flatten_px * S, False)
    dy = P.y_shift.get(c.key, 0.0)
    if dy:
        out = [o + [0, dy] for o in out]
    adv = int(round((x_adv - x_org) * S))
    return GlyphGeom(c.key, out, max(adv, 0), c.sample)


def _path_from_polyline(pts):
    """Catmull-Rom cubic path through points."""
    p = pathops.Path()
    p.moveTo(*pts[0])
    if len(pts) == 2:
        p.lineTo(*pts[1])
        return p
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i > 0 else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else pts[i + 1]
        c1 = p1 + (p2 - p0) / 6.0
        c2 = p2 - (p3 - p1) / 6.0
        p.cubicTo(*c1, *c2, *p2)
    return p


def _decimate(a, tol):
    """Ramer-Douglas-Peucker simplification."""
    if len(a) < 3:
        return a
    keep = np.zeros(len(a), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(a) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        seg = a[j] - a[i]
        L = np.hypot(*seg)
        pts = a[i + 1:j]
        if L < 1e-9:
            d = np.hypot(*(pts - a[i]).T)
        else:
            d = np.abs(seg[0] * (pts[:, 1] - a[i, 1]) - seg[1] * (pts[:, 0] - a[i, 0])) / L
        k = int(np.argmax(d))
        if d[k] > tol:
            keep[i + 1 + k] = True
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return a[keep]


def _circle(cx, cy, r):
    k = 0.5523 * r
    p = pathops.Path()
    p.moveTo(cx + r, cy)
    p.cubicTo(cx + r, cy + k, cx + k, cy + r, cx, cy + r)
    p.cubicTo(cx - k, cy + r, cx - r, cy + k, cx - r, cy)
    p.cubicTo(cx - r, cy - k, cx - k, cy - r, cx, cy - r)
    p.cubicTo(cx + k, cy - r, cx + r, cy - k, cx + r, cy)
    p.close()
    return p


def outline(strokes, pen, tol=2.0) -> pathops.Path:
    total = pathops.Path()
    for s in strokes:
        s = np.asarray(s, dtype=float)
        if len(s) == 0:
            continue
        span = np.ptp(s, axis=0).max() if len(s) > 1 else 0
        if len(s) == 1 or span < pen * 0.25:
            total.addPath(_circle(*s.mean(0), pen / 2))
            continue
        pts = _decimate(s, tol)
        path = _path_from_polyline(pts)
        path.stroke(pen, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
        path.convertConicsToQuads()
        total.addPath(path)
    total.simplify(fix_winding=True, keep_starting_points=False)
    return total


def to_ttglyph(path: pathops.Path, glyphset=None):
    pen = TTGlyphPen(glyphset)
    path.draw(Cu2QuPen(pen, max_err=1.0, reverse_direction=True))
    return pen.glyph()
