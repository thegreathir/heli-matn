"""Collect glyph candidates from the harvest split of BOTH databases and rank them."""

from __future__ import annotations

import pickle
from collections import defaultdict
from multiprocessing import Pool

import numpy as np
from scipy.spatial import cKDTree

from . import WORK
from .data import by_key
from .outline import GlyphGeom, Params, candidate_geometry
from .segment import SegmentError, segment
from .split import split

_ARC = None
_R2 = False


def _seg(key):
    try:
        return key, segment(by_key()[key], arc_table=_ARC, r2=_R2), None
    except SegmentError as e:
        return key, None, str(e)


def _init(arc, r2):
    global _ARC, _R2
    _ARC, _R2 = arc, r2


def collect(keys, arc_table=None, workers=28, r2=False):
    lib = defaultdict(list)
    failed, gaps = [], []
    with Pool(workers, initializer=_init, initargs=(arc_table, r2)) as p:
        for key, res, err in p.imap(_seg, keys, chunksize=8):
            if res is None:
                failed.append((key, err))
                continue
            cands, g = res
            for c in cands:
                lib[c.key].append(c)
            gaps += [(key,) + x for x in g]
    return dict(lib), failed, gaps


def learn_arc_table(lib, min_n=3):
    table, ratios = {}, []
    for k, cs in lib.items():
        cs = sorted(cs, key=lambda c: c.quality)[:max(min_n, len(cs) // 2)]
        if len(cs) >= min_n:
            L = [c.info["arc"] if "arc" in c.info else float(np.sum(np.hypot(*np.diff(c.main, axis=0).T)))
                 for c in cs if len(c.main) > 1]
            if L:
                table[k] = float(np.median(L))
                ref = float(np.median([c.info.get("ref_arc", 0) for c in cs]))
                if ref > 0:
                    ratios.append(table[k] / ref)
    table["__global__"] = float(np.median(ratios)) if ratios else 1.0
    return table


def learn_spacing(gaps, prior=2.5, lam=2.0, lo=-8.0, hi=14.0):
    """Ridge fit: gap = L[right glyph] + R[left glyph] (+ space if across a word space).

    Returns (L, R, space_px). Uses gaps inside words and across spaces jointly.
    """
    from scipy.sparse import lil_matrix
    from scipy.sparse.linalg import lsqr
    gaps = [g for g in gaps if -25 < g[3] < 120]
    Lk = sorted({g[1] for g in gaps})
    Rk = sorted({g[2] for g in gaps})
    idx = {("L", k): i for i, k in enumerate(Lk)} | {("R", k): len(Lk) + i for i, k in enumerate(Rk)}
    sp = len(idx)
    n = sp + 1
    A = lil_matrix((len(gaps) + n, n))
    y = np.zeros(len(gaps) + n)
    for r, (_, a, b, v, across) in enumerate(gaps):
        A[r, idx[("L", a)]] = 1
        A[r, idx[("R", b)]] = 1
        if across:
            A[r, sp] = 1
        y[r] = np.clip(v, -15, 25) if not across else v
    for j in range(sp):
        A[len(gaps) + j, j] = np.sqrt(lam)
        y[len(gaps) + j] = np.sqrt(lam) * prior
    A[len(gaps) + sp, sp] = 0.01  # space is data-driven
    x = lsqr(A.tocsr(), y)[0]
    L = {k: float(np.clip(x[idx[("L", k)]], lo, hi)) for k in Lk}
    R = {k: float(np.clip(x[idx[("R", k)]], lo, hi)) for k in Rk}
    return L, R, float(x[sp])


def estimate_scale(lib, target_alef=620.0):
    hs = [c.baseline - c.main[:, 1].min() for key in ("ا.isol", "ا.fina") for c in lib.get(key, [])]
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


def rank_candidates(cands, P: Params, top_quality=0.7, max_pool=60):
    """Best-first by typicality (chamfer medoid) among structurally valid, good-quality ones."""
    cands = sorted(cands, key=lambda c: c.quality)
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
    q = np.array([c.quality for c in pool])
    score = D.mean(1) / (np.median(D) + 1e-9) + 0.25 * q / (np.median(q) + 1e-9)
    return [pool[i] for i in np.argsort(score)]


def _rank_job(args):
    k, v, P = args
    return k, rank_candidates(v, P)


def _rank_job_anatomy(args):
    from .anatomy import rank
    k, v, P, alef_px = args
    ranked, rep = rank(v, lambda c: candidate_geometry(c, P).strokes, alef_px=alef_px)
    return k, ranked, rep


def harvest(save=True, em_rounds=2, r2=False, name="library", ranker="medoid"):
    """r2=True: round-2 segmentation (baseline-touching main path, pen-lift joining)."""
    keys, _ = split()
    lib, failed, gaps = collect(keys, r2=r2)
    table = None
    for _ in range(em_rounds):
        table = learn_arc_table(lib)
        lib, failed, gaps = collect(keys, arc_table=table, r2=r2)
    P = Params()
    P.scale, alef_px = estimate_scale(lib)
    L, R, space = learn_spacing(gaps)
    P.lsb, P.rsb, P.space_px = L, R, space
    rank_report = {}
    with Pool(28) as p:
        if ranker == "anatomy":
            ranked = {}
            for k, r, rep in p.imap_unordered(_rank_job_anatomy, [(k, v, P, alef_px) for k, v in lib.items()]):
                ranked[k], rank_report[k] = r, rep
        else:
            ranked = dict(p.map(_rank_job, [(k, v, P) for k, v in lib.items()]))
    lib_out = {"ranked": ranked, "params": P, "alef_px": alef_px, "failed": failed,
               "rank_report": rank_report, "all": lib if ranker == "anatomy" else None, "gaps": gaps,
               "arc_table": table, "n_gaps": len(gaps),
               "n_space_gaps": sum(1 for g in gaps if g[4]),
               "counts": {k: len(v) for k, v in lib.items()}, "r2": r2, "name": name}
    if save:
        WORK.mkdir(exist_ok=True)
        with open(WORK / f"{name}.pkl", "wb") as f:
            pickle.dump(lib_out, f)
    return lib_out


_LIBS: dict = {}


def load_library(name="library"):
    if name not in _LIBS:
        with open(WORK / f"{name}.pkl", "rb") as f:
            _LIBS[name] = pickle.load(f)
    return _LIBS[name]
