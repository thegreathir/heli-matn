"""Collect glyph candidates from the harvest split and pick one per form."""

from __future__ import annotations

import pickle
from collections import defaultdict

import numpy as np
from scipy.spatial import cKDTree

from . import WORK
from .data import load_samples, split
from .outline import GlyphGeom, Params, candidate_geometry
from .segment import SegmentError, segment


def collect(ids=None, arc_table=None, gaps=None):
    ss = {s.id: s for s in load_samples()}
    if ids is None:
        ids, _ = split()
    lib = defaultdict(list)
    failed = []
    for i in ids:
        try:
            cs = segment(ss[i], arc_table=arc_table)
        except SegmentError as e:
            failed.append((i, str(e)))
            continue
        for c in cs:
            lib[c.key].append(c)
        if gaps is not None:
            for a, b in zip(cs, cs[1:]):
                if a.info["comp"] != b.info["comp"]:
                    gaps.append((a.key, b.key, float(a.main[:, 0].min() - b.main[:, 0].max())))
    return dict(lib), failed


def learn_bearings(gaps, prior=2.5, lam=2.0, lo=-6.0, hi=12.0):
    """Ridge fit gap(a, b) = L[a] + R[b] (px, measured between main-stroke extremes).

    a is the glyph on the right of the gap (its left side), b on the left (its right side).
    """
    from scipy.sparse import lil_matrix
    from scipy.sparse.linalg import lsqr
    Lk = sorted({a for a, _, _ in gaps})
    Rk = sorted({b for _, b, _ in gaps})
    idx = {("L", k): i for i, k in enumerate(Lk)} | {("R", k): len(Lk) + i for i, k in enumerate(Rk)}
    n = len(idx)
    A = lil_matrix((len(gaps) + n, n))
    y = np.zeros(len(gaps) + n)
    g = np.clip(np.array([v for _, _, v in gaps]), -15, 20)
    for r, ((a, b, _), v) in enumerate(zip(gaps, g)):
        A[r, idx[("L", a)]] = 1
        A[r, idx[("R", b)]] = 1
        y[r] = v
    for j in range(n):
        A[len(gaps) + j, j] = np.sqrt(lam)
        y[len(gaps) + j] = np.sqrt(lam) * prior
    x = lsqr(A.tocsr(), y)[0]
    L = {k: float(np.clip(x[idx[("L", k)]], lo, hi)) for k in Lk}
    R = {k: float(np.clip(x[idx[("R", k)]], lo, hi)) for k in Rk}
    return L, R


def learn_arc_table(lib, min_n=3):
    """Median handwritten arc length of each form's main piece (good-quality half),
    plus the global px-per-reference-unit ratio under key '__global__'."""
    table, ratios = {}, []
    for k, cs in lib.items():
        cs = sorted(cs, key=lambda c: c.quality)[:max(min_n, len(cs) // 2)]
        if len(cs) >= min_n:
            L = [float(np.sum(np.hypot(*np.diff(c.main, axis=0).T))) for c in cs if len(c.main) > 1]
            if L:
                table[k] = float(np.median(L))
                ref = float(np.median([c.info.get("ref_arc", 0) for c in cs]))
                if ref > 0:
                    ratios.append(table[k] / ref)
    table["__global__"] = float(np.median(ratios)) if ratios else 1.0
    return table


def collect_em(ids=None, rounds=2):
    lib, failed = collect(ids)
    table = None
    gaps = []
    for r in range(rounds):
        table = learn_arc_table(lib)
        lib, failed = collect(ids, arc_table=table, gaps=gaps if r == rounds - 1 else None)
    return lib, failed, table, gaps


def estimate_scale(lib, target_alef=620.0):
    hs = []
    for key in ("ا.isol", "ا.fina"):
        for c in lib.get(key, []):
            m = c.main
            top = m[:, 1].min()
            hs.append(c.baseline - top)
    h = float(np.median(hs))
    return target_alef / h, h


def _cloud(g: GlyphGeom, step=12.0):
    pts = []
    for s in g.strokes:
        s = np.asarray(s)
        if len(s) == 1:
            pts.append(s)
            continue
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(s, axis=0).T))])
        t = np.arange(0, d[-1] + 1e-9, step)
        pts.append(np.stack([np.interp(t, d, s[:, 0]), np.interp(t, d, s[:, 1])], 1))
    return np.concatenate(pts)


def chamfer(a, b):
    ta, tb = cKDTree(a), cKDTree(b)
    return 0.5 * (ta.query(b)[0].mean() + tb.query(a)[0].mean())


def rank_candidates(cands, P: Params, top_quality=0.7, max_pool=40):
    """Return candidates sorted best-first by typicality (medoid) among good-quality ones."""
    cands = sorted(cands, key=lambda c: c.quality)
    # Prefer structurally valid candidates (expected dots / bars present, nothing unexpected)
    valid = [c for c in cands if c.info.get("unit_penalty", 0) == 0]
    if len(valid) >= 3:
        cands = valid
    keep = max(3, int(len(cands) * top_quality))
    pool = cands[:min(keep, max_pool)]
    if len(pool) <= 2:
        return pool
    clouds = [_cloud(candidate_geometry(c, P)) for c in pool]
    n = len(pool)
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            D[i, j] = D[j, i] = chamfer(clouds[i], clouds[j])
    # typicality + mild quality preference
    q = np.array([c.quality for c in pool])
    score = D.mean(1) / (np.median(D) + 1e-9) + 0.25 * q / (np.median(q) + 1e-9)
    order = np.argsort(score)
    return [pool[i] for i in order]


def harvest(P: Params | None = None, save=True, em_rounds=2):
    lib, failed, table, gaps = collect_em(rounds=em_rounds)
    if P is None:
        P = Params()
    P.scale, alef_px = estimate_scale(lib)
    L, R = learn_bearings(gaps)
    ranked = {k: rank_candidates(v, P) for k, v in lib.items()}
    if save:
        WORK.mkdir(exist_ok=True)
        with open(WORK / "library.pkl", "wb") as f:
            pickle.dump({"ranked": ranked, "scale": P.scale, "alef_px": alef_px, "failed": failed,
                         "arc_table": table, "lsb": L, "rsb": R, "n_gaps": len(gaps)}, f)
    return ranked, P, failed


def load_library():
    with open(WORK / "library.pkl", "rb") as f:
        return pickle.load(f)
