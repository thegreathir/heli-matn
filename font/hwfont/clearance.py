"""Spacing between unconnected glyphs, including across zero-width controls."""

import numpy as np


def profiles(strokes, advance, pen, step=20):
    """Horizontal envelope of a round pen swept along the captured paths."""
    radius = pen / 2
    rows = np.arange(-2200, 3401, step)
    lo = np.full(len(rows), 10000.0)
    hi = -lo
    for stroke in strokes:
        # The harvest is resampled, but accessory strokes can be quite sparse.
        length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(stroke, axis=0), axis=1))]
        samples = np.linspace(0, length[-1], int(length[-1] / step) + 2)
        x, y = (np.interp(samples, length, axis) for axis in stroke.T)
        indices = np.rint((y - rows[0]) / step).astype(int)
        for offset in range(-int(radius / step + 1), int(radius / step + 1) + 1):
            idx = np.clip(indices + offset, 0, len(rows) - 1)
            width = np.sqrt(np.maximum(0, radius**2 - (y - rows[idx]) ** 2))
            np.minimum.at(lo, idx, x - width)
            np.maximum.at(hi, idx, x + width - advance)
    return lo, hi


def disconnected(model):
    # In RTL the first body's left edge faces the second body's right edge.
    # Only closed ends are eligible, so this cannot pull a cursive join apart.
    first, second = {}, {}
    for b in model.bodies.values():
        l, r = profiles(b.strokes, b.advance, model.P.pen + 48)
        if b.groups[-1].endswith((".isol", ".fina")):
            first[b.id] = l
        if b.groups[0].endswith((".isol", ".init")):
            second[b.id] = r
    for key in ("ـ.medi", "ـ.repeat"):
        bar = model.other[key]
        lo, hi = profiles(bar.strokes, bar.advance, model.P.pen + 48)
        name = "uni0640" if key == "ـ.medi" else "uni0640.repeat"
        first[name], second[name] = lo, hi
    right = np.array(list(second.values()))
    gaps = {}
    for name, left in first.items():
        needed = np.max(right - left, axis=1)
        for target, value in zip(second, needed):
            if name.startswith("uni0640") and target.startswith("uni0640"):
                continue
            if value > 0:
                gaps[name, target] = int(np.ceil(value / 80)) * 80
    return gaps
