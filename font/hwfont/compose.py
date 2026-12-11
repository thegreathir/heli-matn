"""Composed glyphs: a body shared by all letters of a rasm group plus letter-specific marks.

* Bodies are pooled across the group (e.g. initial ب پ ت ث ن ی ئ share one tooth), chosen
  by the anatomy ranking (modal signature + body-only medoid).
* Marks (dots, ک slash, گ hook, hamza, madda, tanwin) are chosen per letter form: the
  typical mark shape (medoid among candidates with the modal stroke count), placed at the
  median offset from a body anchor measured over that letter's own samples.
"""

from __future__ import annotations

import random
from collections import Counter

import numpy as np

from .anatomy import _cloud, chamfer, medoid_order, rank, split_body_marks
from .outline import GlyphGeom, candidate_geometry
from .units import ABOVE, BELOW, LONG_ACC

BEH = "بپتثنیئ"
GROUP_DEFS = [
    ("BEH", BEH, ("init", "medi")),
    ("BEHF", "بپتث", ("fina", "isol")),
    ("JIM", "جچحخ", ("init", "medi", "fina", "isol")),
    ("DAL", "دذ", ("fina", "isol")),
    ("RA", "رزژ", ("fina", "isol")),
    ("SIN", "سش", ("init", "medi", "fina", "isol")),
    ("SAD", "صض", ("init", "medi", "fina", "isol")),
    ("TA", "طظ", ("init", "medi", "fina", "isol")),
    ("AIN", "عغ", ("init", "medi", "fina", "isol")),
    ("FEH", "فق", ("init", "medi")),
    ("KAF", "کگ", ("init", "medi", "fina", "isol")),
    ("WAW", "وؤ", ("fina", "isol")),
    ("YEHF", "یئ", ("fina", "isol")),
]
ALEF_GROUP = ("ALEF", ["ا", "آ", "أ", "اً"], ("fina", "isol"))
LAMALEF_GROUP = ("LAMALEF", ["لا", "لآ", "لأ", "لاً"], ("fina", "isol"))


def group_of(key):
    text, form = key.rsplit(".", 1)
    for name, members, forms in GROUP_DEFS:
        if len(text) == 1 and text in members and form in forms:
            return f"{name}.{form}"
    for name, members, forms in (ALEF_GROUP, LAMALEF_GROUP):
        if text in members and form in forms:
            return f"{name}.{form}"
    return f"{text}.{form}"  # own group


def expected_marks(key):
    text, form = key.rsplit(".", 1)
    ch = text[1] if text.startswith("ل") and len(text) > 1 else text[0]  # lam-alef: the alef's marks
    above = ABOVE.get(ch, 0) > 0 or (ch in LONG_ACC and ch != "ط") or "\u064b" in text
    below = BELOW.get(ch, 0) > 0 or (ch == "ی" and form in ("init", "medi"))
    if ch == "ئ":
        below = False
    return {"above": bool(above), "below": bool(below)}


def _anchor(strokes, kind):
    pts = np.concatenate(strokes)
    cx = (pts[:, 0].min() + pts[:, 0].max()) / 2
    if kind == "above":
        return np.array([cx, pts[:, 1].max()])
    return np.array([cx, min(pts[:, 1].min(), 0.0)])


def _body_geom(c, P, alef_px):
    g = candidate_geometry(c, P)
    body, marks = split_body_marks(c, alef_px)
    bs = [g.strokes[i] for i in body if i < len(g.strokes)]
    return g, bs, {k: [g.strokes[i] for i in v if i < len(g.strokes)] for k, v in marks.items()}


def choose_mark(cands, P, kind, alef_px, seed=0):
    """(shape strokes centred on their centroid, median offset from the body anchor) for one mark group."""
    items = []
    for c in cands:
        if c.info.get("unit_penalty", 0) > 0:
            continue
        _, bs, ms = _body_geom(c, P, alef_px)
        m = ms[kind]
        if not m or not bs:
            continue
        pts = np.concatenate(m)
        ctr = pts.mean(0)
        items.append((len(m), [s - ctr for s in m], ctr - _anchor(bs, kind)))
    if not items:
        return None
    modal = Counter(n for n, _, _ in items).most_common(1)[0][0]
    pool = [it for it in items if it[0] == modal]
    off = np.median(np.array([it[2] for it in items]), axis=0)
    if len(pool) > 120:
        pool = random.Random(seed).sample(pool, 120)
    order, _ = medoid_order([_cloud(it[1], step=0.5 * P.scale) for it in pool])
    return pool[order[0]][1], off, {"n": len(items), "modal_strokes": modal}


def compose_all(lib, P, body_choice=None, mark_choice=None, variants=None):
    """Return (geoms, report). geoms: key -> GlyphGeom with body_id / n_body set.

    variants: None (no contextual alternates), "auto" (all discovered), or a list of
    [group, class] pairs to include. Variant glyphs get keys like "ک.init@ALEFLAM".
    """
    body_choice = body_choice or {}
    mark_choice = mark_choice or {}
    alef_px = lib["alef_px"]
    allc = lib["all"]
    groups: dict[str, list] = {}
    for key in allc:
        groups.setdefault(group_of(key), []).append(key)
    bodies, report = {}, {"groups": {}, "marks": {}}
    for gname, keys in groups.items():
        pool = [c for k in keys for c in allc[k]]
        if gname.startswith(("۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹", "،", "؛", "؟", "٪", "٫", "٬", "ـ")):
            continue
        ranked, rep = rank(pool, lambda c: candidate_geometry(c, P).strokes, alef_px=alef_px)
        idx = min(body_choice.get(gname, 0), len(ranked) - 1)
        bodies[gname] = ranked[idx]
        report["groups"][gname] = {"members": keys, "pool": len(pool), "kept": len(ranked),
                                   "chosen_from": ranked[idx].key, "sample": ranked[idx].sample,
                                   "modal": rep["modal"]}
    # contextual body variants per group
    from .context import discover
    var_bodies = {}
    report["variants"] = {}
    if variants:
        wanted = None if variants == "auto" else {tuple(v) for v in variants}
        for gname, keys in groups.items():
            if gname not in bodies:
                continue
            pool = [c for k in keys for c in allc[k]]
            found = discover(pool, P, alef_px, bodies[gname])
            for cls, (ranked, stats) in found.items():
                report["variants"][f"{gname}@{cls}"] = stats
                if wanted is None or (gname, cls) in wanted:
                    var_bodies[(gname, cls)] = ranked[0]
    geoms = {}
    for key, cands in allc.items():
        gname = group_of(key)
        for (vg, cls), VB in var_bodies.items():
            if vg == gname:
                geoms[f"{key}@{cls}"] = _compose_one(key, cands, VB, P, alef_px, mark_choice, gname + "." + cls)
        if gname not in bodies:
            ranked = lib["ranked"][key]
            geoms[key] = candidate_geometry(ranked[0], P)
            continue
        geoms[key] = _compose_one(key, cands, bodies[gname], P, alef_px, mark_choice, gname, report)
    return geoms, report


_MARK_CACHE: dict = {}


def _compose_one(key, cands, B, P, alef_px, mark_choice, body_id, report=None):
    _, bstrokes, _ = _body_geom(B, P, alef_px)
    g0 = candidate_geometry(B, P)
    strokes = list(bstrokes)
    exp = expected_marks(key)
    mrep = {}
    for kind in ("above", "below"):
        if not exp[kind]:
            continue
        ck = (key, kind, (mark_choice or {}).get(f"{key}:{kind}", 0), P.scale, P.pen_px, P.smooth_sigma, P.dot_scale)
        if ck not in _MARK_CACHE:
            _MARK_CACHE[ck] = choose_mark(cands, P, kind, alef_px, seed=ck[2])
        mk = _MARK_CACHE[ck]
        if mk is None:
            mrep[kind] = "none found"
            continue
        shape, off, info = mk
        pos = _anchor(bstrokes, kind) + off
        strokes += [s + pos for s in shape]
        mrep[kind] = {**info, "offset_px": (off / P.scale).round(1).tolist()}
    if report is not None:
        report["marks"][key] = mrep
    return GlyphGeom(key, strokes, g0.advance, B.sample, body_id=body_id, n_body=len(bstrokes))
