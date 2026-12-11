"""Letter anatomy: body/mark split, structural signatures, unbiased typicality.

* ``split_body_marks``: the body is the letter's pen path (plus secondary strokes
  that cross the writing line, and the ط/ظ stem); marks are strokes entirely above
  or below the line (dots, the ک slash, the گ hook, hamza, madda, tanwin).
* ``signature``: discrete structure of a body (teeth, loop, ascender, descender,
  number of body strokes) used to discard atypical candidates by majority vote.
* ``rank``: modal-signature filter, then a chamfer medoid over ALL remaining
  candidates (no quality truncation); quality is only a weak tiebreak.
"""

from __future__ import annotations

import random

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks
from scipy.spatial import cKDTree

STEM_LETTERS = set("طظ")


def split_body_marks(c, alef_px=22.7):
    """Indices of body strokes and mark strokes ({'above': [...], 'below': [...]}) of a candidate."""
    roles = c.info.get("roles") or (["body"] + ["mark"] * (len(c.strokes) - 1))
    body, above, below = [], [], []
    for i, (s, r) in enumerate(zip(c.strokes, roles)):
        if r == "body":
            body.append(i)
            continue
        h = c.baseline - s[:, 1]
        ext = max(np.ptp(s[:, 0]), np.ptp(s[:, 1])) if len(s) > 1 else 0
        if c.key[0] in STEM_LETTERS and np.ptp(s[:, 1]) > 0.5 * alef_px:
            body.append(i)
        elif h.min() > 3:
            above.append(i)
        elif h.max() < -2:
            below.append(i)
        elif ext < 12:
            (above if h.mean() > 0 else below).append(i)
        else:
            body.append(i)
    return body, {"above": above, "below": below}


def _segments_cross(p1, p2, q1, q2):
    d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = d(q1, q2, p1), d(q1, q2, p2), d(p1, p2, q1), d(p1, p2, q2)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _has_loop(path, close_tol=1.5, min_gap=10.0):
    """True if the pen path crosses itself (or nearly closes on itself), i.e. draws a closed loop.

    Small loops (this writer's medial م, ه, ف heads are only ~5-8 px across) must count, so the test
    is geometric (segment self-intersection) rather than a distance threshold on a long arc.
    """
    if len(path) < 6:
        return False
    p = path[:: max(1, len(path) // 80)]
    n = len(p)
    for i in range(n - 1):
        for j in range(i + 3, n - 1):
            if _segments_cross(p[i], p[i + 1], p[j], p[j + 1]):
                return True
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    tree = cKDTree(p)
    for i, j in tree.query_pairs(close_tol):
        if abs(s[j] - s[i]) > min_gap:
            return True
    return False


def teeth(c, prom=3.0):
    m = c.main
    if len(m) < 5:
        return 0
    h = gaussian_filter1d(c.baseline - m[:, 1], 1.5)
    return int(len(find_peaks(np.r_[-1e9, h, -1e9], prominence=prom)[0]))


def signature(c, alef_px=22.7, splitter=None):
    """(teeth, closed loop, number of body strokes).

    Height flags (ascender / descender) were dropped after v10: thresholds on continuous heights
    split candidates arbitrarily (e.g. tooth height), and the majority side was the short teeth,
    which OCR then failed to see. Height is left to the medoid, which picks a typical height.
    """
    body, _ = (splitter or split_body_marks)(c, alef_px)
    return (teeth(c), _has_loop(c.main), len(body))


def mark_signature(c, alef_px=22.7):
    _, marks = split_body_marks(c, alef_px)
    return (len(marks["above"]) > 0, len(marks["below"]) > 0)


def _cloud(strokes, step=1.0):
    pts = []
    for s in strokes:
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


def medoid_order(clouds, quality=None, w_q=0.1):
    n = len(clouds)
    if n <= 2:
        return list(range(n)), np.zeros(n)
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            D[i, j] = D[j, i] = chamfer(clouds[i], clouds[j])
    score = D.mean(1) / (np.median(D) + 1e-9)
    if quality is not None:
        q = np.asarray(quality)
        score = score + w_q * q / (np.median(q) + 1e-9)
    order = list(np.argsort(score))
    return order, D


def rank(cands, geom_fn, alef_px=22.7, max_pool=150, seed=0, splitter=None, sig_fn=None):
    """Return (ranked candidates, report). geom_fn(c) -> list of strokes in glyph space."""
    valid = [c for c in cands if c.info.get("unit_penalty", 0) == 0]
    pool = valid if len(valid) >= 3 else list(cands)
    sigs = [(sig_fn(c) if sig_fn else signature(c, alef_px, splitter)) for c in pool]
    counts: dict = {}
    for s in sigs:
        counts[s] = counts.get(s, 0) + 1
    modal = max(counts, key=counts.get)
    kept = [c for c, s in zip(pool, sigs) if s == modal]
    if len(kept) < 3:
        kept = pool
    if len(kept) > max_pool:
        kept = random.Random(seed).sample(kept, max_pool)
    clouds = []
    for c in kept:  # typicality of the BODY only: marks (e.g. the long ک slash) must not dominate
        g = geom_fn(c)
        body, _ = (splitter or split_body_marks)(c, alef_px)
        clouds.append(_cloud([g[i] for i in body if i < len(g)] or g, step=6.0))
    order, _ = medoid_order(clouds, [c.quality for c in kept])
    report = {"n": len(cands), "valid": len(valid), "modal": list(modal), "modal_n": counts[modal],
              "signatures": {str(k): v for k, v in sorted(counts.items(), key=lambda t: -t[1])[:6]}}
    return [kept[i] for i in order], report
