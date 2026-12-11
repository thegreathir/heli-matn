"""Map handwritten pen strokes onto glyph units (ported from v5, extended).

Per sample (canvas px, y down):

1. Units come from ``units.build_units`` (contextual letters, لا ligatures,
   tanwin attached, digits / punctuation as symbols, kashida as connectors).
2. The text is shaped with Vazirmatn (layout prior only, bidi-aware so digit
   runs are left-to-right) to get the expected horizontal layout.
3. Strokes (in writing order) are labelled by a DP as the body of connected
   component k (monotone in k) or as an accessory. NEW: two passes - after the
   first pass the reference->handwriting x-mapping is refitted piecewise from
   the labelled component extents, which matters for 3-5 word sentences.
4. Each component's main stroke is cut into units at join points.
5. Accessories (dots, bars, madda, hamza, symbol parts) attach to units.

Also returns the measured gaps between consecutive components (inside a word
and across word spaces) for spacing / side-bearing learning.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import VAZIR_DIR
from .data import Sample
from .shaping import shaper
from .units import HIGH_ENTRY, Unit, build_units

REF_FONT = VAZIR_DIR / "Vazirmatn-Regular.ttf"


@dataclass
class Candidate:
    key: str
    sample: str                        # sample key, e.g. "v2:17"
    text: str
    strokes: list                      # list of (N,2) arrays, px
    main: np.ndarray                   # the unit's piece of the main stroke
    entry: np.ndarray | None           # join point on the right (from previous letter)
    exit: np.ndarray | None            # join point on the left (to next letter)
    baseline: float                    # local writing baseline (px)
    quality: float                     # lower is better
    info: dict = field(default_factory=dict)


class SegmentError(Exception):
    pass


_SKEL: dict = {}


def _glyph_skeleton(name):
    """Half the outline perimeter of the glyph's main contours (dots/small marks excluded)."""
    if name not in _SKEL:
        from fontTools.pens.boundsPen import BoundsPen
        from fontTools.pens.perimeterPen import PerimeterPen
        from fontTools.pens.recordingPen import DecomposingRecordingPen, RecordingPen
        from fontTools.ttLib import TTFont
        if "__gs__" not in _SKEL:
            _SKEL["__gs__"] = TTFont(str(REF_FONT)).getGlyphSet()
        gs = _SKEL["__gs__"]
        rec = DecomposingRecordingPen(gs)
        gs[name].draw(rec)
        contours, cur = [], []
        for op, args in rec.value:
            cur.append((op, args))
            if op in ("closePath", "endPath"):
                contours.append(cur)
                cur = []
        total = 0.0
        for c in contours:
            r = RecordingPen()
            r.value = c
            bp = BoundsPen(None)
            r.replay(bp)
            if bp.bounds is None:
                continue
            x0, y0, x1, y1 = bp.bounds
            if max(x1 - x0, y1 - y0) < 260:  # dots / small marks (2048 upem)
                continue
            p = PerimeterPen(None)
            r.replay(p)
            total += p.value / 2.0
        _SKEL[name] = total
    return _SKEL[name]


def reference_layout(text, units):
    """Visual x-interval and skeleton length of every unit (Vazirmatn, bidi-aware)."""
    sh = shaper(str(REF_FONT))
    glyphs = sh.shape_line(text)
    total = sum(g.advance for g in glyphs)
    owner = {}
    for ui, u in enumerate(units):
        for ci in u.chars:
            owner[ci] = ui
    iv = [[math.inf, -math.inf] for _ in units]
    arc = [0.0 for _ in units]
    for g in glyphs:
        ui = owner.get(g.cluster)
        if ui is None or g.advance == 0:
            continue
        iv[ui][0] = min(iv[ui][0], g.x)
        iv[ui][1] = max(iv[ui][1], g.x + g.advance)
        arc[ui] += _glyph_skeleton(g.name)
    for k, v in enumerate(iv):
        if not math.isfinite(v[0]):
            v[:] = iv[k - 1] if k else [0, 1]
    for k, u in enumerate(units):
        if arc[k] <= 0:
            arc[k] = max(150.0, iv[k][1] - iv[k][0])
    return np.array(iv, dtype=float), float(total), np.array(arc)


def _arclen(a):
    if len(a) < 2:
        return 0.0
    return float(np.sum(np.hypot(*np.diff(a, axis=0).T)))


def _resample(a, step=1.5):
    if len(a) < 2:
        return a.copy()
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(a, axis=0).T))])
    if d[-1] < step:
        return a[[0, -1]].copy()
    t = np.arange(0, d[-1], step)
    t = np.append(t, d[-1])
    return np.stack([np.interp(t, d, a[:, 0]), np.interp(t, d, a[:, 1])], axis=1)


def label_strokes(strokes, comp_iv, word_w, n_long, comp_symbol):
    """DP over strokes in time order. Returns (labels, cost); label = comp index or -1."""
    n, K = len(strokes), len(comp_iv)
    feats = []
    for a in strokes:
        x0, x1 = a[:, 0].min(), a[:, 0].max()
        ext = max(np.ptp(a[:, 0]), np.ptp(a[:, 1]))
        feats.append((x0, x1, (x0 + x1) / 2, ext))

    def body_cost(i, k):
        x0, x1, cx, ext = feats[i]
        a, b = comp_iv[k]
        m = 0.2 * (b - a) + 6
        outside = max(0, (a - m) - x0) + max(0, x1 - (b + m))
        c = 2.0 * outside / max(x1 - x0, 4) + 2.0 * abs(cx - (a + b) / 2) / word_w
        if not comp_symbol[k]:
            if ext < 8:
                c += 5
            elif ext < 16:
                c += 1.5
        return c

    def acc_cost(i, use_long):
        ext = feats[i][3]
        if ext < 12:
            return 0.0
        if ext < 30:
            return 0.3 + 0.7 * (ext - 12) / 18
        return 0.9 if use_long else 1.5 + (ext - 30) / 8

    INF = math.inf
    states = {(-1, True, 0): (0.0, [])}
    for i in range(n):
        nxt = {}

        def push(st, cost, path):
            if cost < nxt.get(st, (INF,))[0]:
                nxt[st] = (cost, path)

        for (k, has, l), (cost, path) in states.items():
            ext = feats[i][3]
            if ext >= 30 and l < n_long:
                push((k, has, l + 1), cost + acc_cost(i, True), path + [-1])
            else:
                push((k, has, l), cost + acc_cost(i, False), path + [-1])
            if k >= 0:
                push((k, True, l), cost + body_cost(i, k), path + [k])
            if has and k + 1 < K:
                push((k + 1, True, l), cost + body_cost(i, k + 1), path + [k + 1])
        states = nxt
    best = min(((c, p) for (k, has, l), (c, p) in states.items() if k == K - 1 and has),
               default=None, key=lambda t: t[0])
    if best is None:
        raise SegmentError("cannot label strokes")
    return best[1], best[0] / max(1, n)


def local_baseline(points):
    """Weighted median y of near-horizontal motion."""
    if len(points) < 3:
        return float(np.median(points[:, 1]))
    d = np.diff(points, axis=0)
    w = np.abs(d[:, 0]) * (np.abs(d[:, 1]) < 0.6 * np.abs(d[:, 0]) + 1e-9)
    y = (points[1:, 1] + points[:-1, 1]) / 2
    if w.sum() < 1e-6:
        return float(np.median(points[:, 1]))
    o = np.argsort(y)
    cw = np.cumsum(w[o])
    return float(y[o][np.searchsorted(cw, cw[-1] / 2)])


def cut_main(main, bounds_x, base_y, comp_w, arc_fracs=None, w_x=2.5, w_arc=3.0, w_y=None, w_dir=None,
             breaks=None, w_break=1.5):
    """Choose len(bounds_x) monotone cut indices along `main`."""
    m = len(bounds_x)
    if m == 0:
        return [], 0.0
    n = len(main)
    if n < 2 * (m + 1):
        raise SegmentError("main stroke too short")
    d = np.diff(main, axis=0)
    dx = np.concatenate([[d[0, 0]], d[:, 0]])
    dy = np.concatenate([[d[0, 1]], d[:, 1]])
    seg = np.hypot(dx, dy) + 1e-6
    leftward = -dx / seg
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(main, axis=0).T))])
    s = s / max(s[-1], 1e-6)
    cost_pt = np.zeros((m, n))
    w_y = w_y if w_y is not None else [1.0] * m
    w_dir = w_dir if w_dir is not None else [0.8] * m
    for j, bx in enumerate(bounds_x):
        cost_pt[j] = (w_x * np.abs(main[:, 0] - bx) / max(comp_w, 20)
                      + w_y[j] * np.abs(main[:, 1] - base_y) / 12.0
                      + w_dir[j] * (1 - leftward))
        if arc_fracs is not None:
            cost_pt[j] += w_arc * np.abs(s - arc_fracs[j])
        for b in breaks or []:
            cost_pt[j, max(0, b - 1):b + 1] -= w_break  # pen lifts are natural letter boundaries
    min_gap = max(2, n // (4 * (m + 1)))
    INF = math.inf
    dp = np.full((m, n), INF)
    arg = np.zeros((m, n), dtype=int)
    dp[0, min_gap:n - min_gap] = cost_pt[0, min_gap:n - min_gap]
    for j in range(1, m):
        best, bi = INF, -1
        for p in range(n):
            q = p - min_gap
            if q >= 0 and dp[j - 1, q] < best:
                best, bi = dp[j - 1, q], q
            if p < n - min_gap and bi >= 0:
                dp[j, p] = best + cost_pt[j, p]
                arg[j, p] = bi
    p = int(np.argmin(dp[m - 1]))
    if not math.isfinite(dp[m - 1, p]):
        raise SegmentError("no cut solution")
    total = dp[m - 1, p]
    cuts = [p]
    for j in range(m - 1, 0, -1):
        p = arg[j, p]
        cuts.append(p)
    return cuts[::-1], float(total / m)


def _refit_mapping(strokes, labels, comp_ref, K):
    """Piecewise-linear ref-x -> hand-x map from labelled component extents."""
    xs_ref, xs_hand = [], []
    for k in range(K):
        pts = [strokes[i] for i, l in enumerate(labels) if l == k]
        if not pts:
            continue
        p = np.concatenate(pts)
        xs_ref += [comp_ref[k][0], comp_ref[k][1]]
        xs_hand += [p[:, 0].min(), p[:, 0].max()]
    o = np.argsort(xs_ref)
    xr, xh = np.array(xs_ref)[o], np.maximum.accumulate(np.array(xs_hand)[o])
    return lambda v: np.interp(v, xr, xh)


def segment(sample: Sample, arc_table: dict | None = None, passes: int = 2, r2: bool = False):
    """Return (candidates, gaps). gaps: list of (right_key, left_key, gap_px, across_space)."""
    units = build_units(sample.text)
    strokes = sample.points()
    if not units or not strokes:
        raise SegmentError("empty")
    K = max(u.comp for u in units) + 1
    ref_iv, ref_total, ref_arc = reference_layout(sample.text, units)
    ref_arc_raw = ref_arc.copy()
    if arc_table:
        ratios = [arc_table[u.key] / ref_arc[i] for i, u in enumerate(units)
                  if u.key in arc_table and ref_arc[i] > 0]
        g = arc_table.get("__global__", np.median(ratios) if ratios else 1.0)
        ref_arc = np.array([np.clip(arc_table.get(u.key, ref_arc[i] * g), 0.6 * ref_arc[i] * g,
                                    1.6 * ref_arc[i] * g) for i, u in enumerate(units)])
    allpts = np.concatenate(strokes)
    hx0, hx1 = allpts[:, 0].min(), allpts[:, 0].max()
    word_w = max(hx1 - hx0, 10)
    comp_ref = np.array([[min(ref_iv[i][0] for i, u in enumerate(units) if u.comp == k),
                          max(ref_iv[i][1] for i, u in enumerate(units) if u.comp == k)] for k in range(K)])
    comp_symbol = [all(units[i].kind == "symbol" for i, u in enumerate(units) if u.comp == k) for k in range(K)]
    rx0, rx1 = comp_ref.min(), comp_ref.max()
    to_hw = lambda xr: hx0 + (xr - rx0) / max(rx1 - rx0, 1) * word_w
    n_long = sum(u.long_acc for u in units)
    labels, label_cost = label_strokes(strokes, to_hw(comp_ref), word_w, n_long, comp_symbol)
    for _ in range(passes - 1):
        if K < 2:
            break
        to_hw = _refit_mapping(strokes, labels, comp_ref, K)
        labels, label_cost = label_strokes(strokes, to_hw(comp_ref), word_w, n_long, comp_symbol)

    body_pts = [strokes[i] for i, l in enumerate(labels) if l >= 0]
    word_base = local_baseline(np.concatenate([_resample(b) for b in body_pts]))

    unit_strokes = {i: [] for i in range(len(units))}
    unit_roles = {i: [] for i in range(len(units))}
    unit_main, unit_join, unit_x, unit_parts = {}, {}, {}, {}
    cut_costs, pending_long, extra_acc = [], [], []
    comp_x = {}
    for k in range(K):
        cu = [i for i, u in enumerate(units) if u.comp == k]
        bodies = [i for i, l in enumerate(labels) if l == k]
        main_i = max(bodies, key=lambda i: _arclen(strokes[i]))
        path = [main_i]
        if r2 and not comp_symbol[k]:
            # round 2: the main path must touch the writing line (a dot loop drawn above the
            # line is an accessory, never the letter body) ...
            touching = [i for i in bodies if strokes[i][:, 1].max() >= word_base - 6]
            if touching:
                main_i = max(touching, key=lambda i: _arclen(strokes[i]))
                extra_acc += [i for i in bodies if i not in touching]
                path = [main_i]
                # ... and pen lifts inside a connected group are joined into one path
                if len(cu) > 1:
                    seq = sorted(i for i in touching
                                 if max(np.ptp(strokes[i][:, 0]), np.ptp(strokes[i][:, 1])) >= 10)
                    cxs = [strokes[i][:, 0].mean() for i in seq]
                    if (len(seq) > 1 and main_i in seq
                            and all(cxs[j + 1] < cxs[j] + 5 for j in range(len(seq) - 1))):
                        path = seq
        parts_rs = [_resample(strokes[i]) for i in path]
        main = np.concatenate(parts_rs)
        breaks = [int(b) for b in np.cumsum([len(p) for p in parts_rs])[:-1]]
        bp = np.concatenate([strokes[i] for i in bodies])
        comp_x[k] = (bp[:, 0].min(), bp[:, 0].max())
        cx0, cx1 = main[:, 0].min(), main[:, 0].max()
        crx0, crx1 = comp_ref[k]
        loc = lambda xr: cx0 + (xr - crx0) / max(crx1 - crx0, 1) * (cx1 - cx0)
        bounds = [loc(ref_iv[cu[j]][0]) for j in range(len(cu) - 1)]
        base_y = local_baseline(main) if len(cu) > 1 else word_base
        if len(cu) > 1:
            arcs = np.array([ref_arc[u] for u in cu])
            fr = np.cumsum(arcs)[:-1] / max(arcs.sum(), 1e-6)
            high = [units[cu[j + 1]].text[0] in HIGH_ENTRY for j in range(len(cu) - 1)]
            wy = [0.15 if h else 1.0 for h in high]
            wd = [0.2 if h else 0.8 for h in high]
            cuts, cc = cut_main(main, bounds, 0.5 * base_y + 0.5 * word_base, cx1 - cx0, fr, w_y=wy, w_dir=wd,
                                breaks=breaks)
            cut_costs.append(cc)
        else:
            cuts = []
        edges = [0] + cuts + [len(main) - 1]
        for j, ui in enumerate(cu):
            e0, e1 = edges[j], edges[j + 1]
            piece = main[e0:e1 + 1]
            parts, s0 = [], e0
            for b in breaks:
                if e0 < b <= e1:
                    parts.append(main[s0:b])
                    s0 = b
            parts.append(main[s0:e1 + 1])
            if len(parts) > 1:
                parts = [p for p in parts if len(p) > 1] or parts[:1]
            unit_parts[ui] = parts
            unit_main[ui] = piece
            unit_strokes[ui].extend(parts)
            unit_roles[ui].extend(["body"] * len(parts))
            entry = parts[0][0] if j > 0 else None
            exitp = parts[-1][-1] if j < len(cu) - 1 else None
            unit_join[ui] = (entry, exitp)
            unit_x[ui] = (piece[:, 0].min(), piece[:, 0].max())
        for i in bodies:
            if i in path or i in extra_acc:
                continue
            a = strokes[i]
            longs = [u for u in cu if units[u].long_acc > 0]
            if longs and a[:, 1].max() < word_base - 6 and max(np.ptp(a[:, 0]), np.ptp(a[:, 1])) >= 20:
                pending_long.append(i)
                continue
            cx = (a[:, 0].min() + a[:, 0].max()) / 2
            ui = min(cu, key=lambda u: 0 if unit_x[u][0] <= cx <= unit_x[u][1]
                     else min(abs(cx - unit_x[u][0]), abs(cx - unit_x[u][1])))
            unit_strokes[ui].append(a)
            unit_roles[ui].append("body2")

    join_y = [p[1] for e, x in unit_join.values() for p in (e, x) if p is not None]
    if join_y:
        word_base = float(np.median(join_y))

    acc_pen = 0.0
    acc_kind = [{"above": 0, "below": 0, "long": 0} for _ in units]
    acc_ids = [i for i, l in enumerate(labels) if l < 0] + pending_long + extra_acc
    for i in acc_ids:
        a = strokes[i]
        ext = max(np.ptp(a[:, 0]), np.ptp(a[:, 1]))
        if ext >= 20:
            lo = a[np.argmax(a[:, 1])]
            cx, cy = lo[0], a[:, 1].mean()
        else:
            cx, cy = a[:, 0].mean(), a[:, 1].mean()
        above = cy < word_base - 4

        def fit(ui):
            u = units[ui]
            x0, x1 = unit_x[ui]
            dist = 0 if x0 - 6 <= cx <= x1 + 6 else min(abs(cx - x0), abs(cx - x1))
            if u.kind == "symbol":
                ok = True
            elif ext >= 20 and u.long_acc > 0:
                ok = True
            elif ext >= 30:
                ok = False
            elif above:
                ok = u.above > 0 or u.long_acc > 0
            else:
                ok = u.below > 0
            return dist / word_w + (0 if ok else 1.0)

        ui = min(range(len(units)), key=fit)
        acc_pen += fit(ui)
        unit_strokes[ui].append(a)
        if ext >= 20 and units[ui].long_acc > 0:
            acc_kind[ui]["long"] += 1
            unit_roles[ui].append("long")
        elif above:
            acc_kind[ui]["above"] += 1
            unit_roles[ui].append("above")
        else:
            acc_kind[ui]["below"] += 1
            unit_roles[ui].append("below")

    quality = label_cost + (np.mean(cut_costs) if cut_costs else 0) + acc_pen
    cands = []
    for ui, u in enumerate(units):
        entry, exitp = unit_join[ui]
        k = acc_kind[ui]
        upen = 0.0
        if u.kind == "letter":
            upen += 1.5 * ((u.above > 0) != (k["above"] > 0))
            upen += 1.5 * ((u.below > 0) != (k["below"] > 0))
            if u.text[0] in HIGH_ENTRY and u.form in ("medi", "fina"):
                if np.ptp(unit_main[ui][:, 1]) < 7:
                    upen += 2.0
            upen += 1.0 * (u.long_acc > 0 and k["long"] == 0 and len(unit_strokes[ui]) == 1)
        cands.append(Candidate(u.key, sample.key, sample.text, unit_strokes[ui], unit_main[ui],
                               entry, exitp, word_base, float(quality + upen),
                               {"unit": ui, "n_units": len(units), "acc": k, "unit_penalty": upen,
                                "comp": u.comp, "word": u.word, "kind": u.kind,
                                "ref_arc": float(ref_arc_raw[ui]), "n_parts": len(unit_parts[ui]),
                                "arc": float(sum(_arclen(p) for p in unit_parts[ui])),
                                "roles": list(unit_roles[ui]),
                                "prev": units[ui - 1].text if ui > 0 and units[ui - 1].comp == u.comp else None,
                                "next": units[ui + 1].text if ui + 1 < len(units) and units[ui + 1].comp == u.comp
                                else None}))

    # gaps between consecutive components, measured between ink extents of the components
    gaps = []
    for k in range(K - 1):
        right_u = [i for i, u in enumerate(units) if u.comp == k][-1]
        left_u = [i for i, u in enumerate(units) if u.comp == k + 1][0]
        across = units[right_u].word != units[left_u].word
        if units[right_u].kind == "symbol" and units[left_u].kind == "symbol":
            # digit runs are LTR: the logical next unit is visually on the right
            g = comp_x[k + 1][0] - comp_x[k][1]
            gaps.append((units[left_u].key, units[right_u].key, float(g), across))
        else:
            g = comp_x[k][0] - comp_x[k + 1][1]
            gaps.append((units[right_u].key, units[left_u].key, float(g), across))
    return cands, gaps
