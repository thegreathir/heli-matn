"""Learned contextual alternates.

This writer changes some letter shapes depending on the neighbour (e.g. initial ک/گ is
round before ا/ل and a short stem with a separate slash elsewhere). For each body (rasm
group form) the candidates are split by the neighbour's class: the NEXT letter for initial
and medial forms, the PREVIOUS letter for final forms. A class gets its own body variant when
its typical body differs clearly from the default body.

One resolver (``variant_key``) is used by the fast renderer and by the calt feature
generator, so optimisation and the built font use the same rule.
"""

from __future__ import annotations

import numpy as np

from .anatomy import _cloud, chamfer, rank, split_body_marks
from .outline import candidate_geometry

CLASSES = {
    "ALEFLAM": "اآأل", "TOOTH": "بپتثنیئ", "SIN": "سش", "SAD": "صض", "TA": "طظ", "AIN": "عغ",
    "FEH": "فق", "KAF": "کگ", "MIM": "م", "HEH": "ه", "JIM": "جچحخ", "DAL": "دذ", "RA": "رزژ",
    "WAW": "وؤ",
}
CLASS_OF = {ch: name for name, chars in CLASSES.items() for ch in chars}


def side(form):
    return "next" if form in ("init", "medi") else "prev" if form == "fina" else None


def neighbour_class(text):
    return CLASS_OF.get(text[0]) if text else None


def variant_key(key, prev_text, next_text, available):
    """Resolve the glyph key for a unit given its neighbours inside the connected group."""
    form = key.rsplit(".", 1)[1]
    s = side(form)
    if s is None:
        return key
    cls = neighbour_class(next_text if s == "next" else prev_text)
    if cls and f"{key}@{cls}" in available:
        return f"{key}@{cls}"
    return key


def discover(pool, P, alef_px, default, min_n=8, ratio=1.0):
    """Return {class: (ranked candidates, stats)} for classes whose typical body differs from `default`."""
    form = pool[0].key.rsplit(".", 1)[1]
    s = side(form)
    if s is None:
        return {}
    by = {}
    for c in pool:
        cls = neighbour_class(c.info.get(s))
        if cls:
            by.setdefault(cls, []).append(c)

    def body_cloud(c):
        g = candidate_geometry(c, P).strokes
        body, _ = split_body_marks(c, alef_px)
        return _cloud([g[i] for i in body if i < len(g)] or g, step=6.0)

    d_cloud = body_cloud(default)
    out = {}
    for cls, cs in by.items():
        if len(cs) < min_n:
            continue
        ranked, rep = rank(cs, lambda c: candidate_geometry(c, P).strokes, alef_px=alef_px)
        med = ranked[0]
        m_cloud = body_cloud(med)
        spread = float(np.median([chamfer(m_cloud, body_cloud(c)) for c in ranked[1:16]])) if len(ranked) > 2 else 1e9
        dist = chamfer(m_cloud, d_cloud)
        stats = {"n": len(cs), "dist": round(dist, 1), "spread": round(spread, 1), "ratio": round(dist / spread, 2)}
        if dist > ratio * spread:
            out[cls] = (ranked, stats)
    return out
