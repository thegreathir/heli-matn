"""Contextual joins fitted to the pen trajectories of the source collection."""

import json
from copy import deepcopy
from pathlib import Path

import numpy as np

from .clearance import profiles
from .curate import groups
from .persian import _entry, _exit


def _refresh_gaps(model, ids):
    """Recompute closed-edge clearance for bodies replaced or added in recut()."""
    pen = model.P.pen + 48
    second = {}
    for b in model.bodies.values():
        if b.groups[0].endswith((".isol", ".init")):
            _, second[b.id] = profiles(b.strokes, b.advance, pen)
    for key in ("ـ.medi", "ـ.repeat"):
        bar = model.other[key]
        name = "uni0640" if key == "ـ.medi" else "uni0640.repeat"
        _, second[name] = profiles(bar.strokes, bar.advance, pen)
    right = np.array(list(second.values()))
    targets = list(second)
    for name in ids:
        b = model.bodies[name]
        if not b.groups[-1].endswith((".isol", ".fina")):
            continue
        left, _ = profiles(b.strokes, b.advance, pen)
        needed = np.max(right - left, axis=1)
        for target, value in zip(targets, needed):
            if value > 0:
                model.gaps[name, target] = int(np.ceil(value / 80)) * 80
            else:
                model.gaps.pop((name, target), None)


def _tooth_context(review, pattern, body):
    """Replace only the alternate leading into an open tooth."""
    model = review.model
    base = review.get(pattern).id
    (alt,) = (
        name
        for _, target, right, name in model.contexts
        if target == base and right == "BEH.medi"
    )
    assert body.groups == groups(pattern)
    body.id = alt
    model.bodies[alt] = body


def _trim_diagonal(body):
    """Keep the detached slash within the established ascent and nib radius."""
    line = body.strokes[-1]
    # Both recorded strokes run from their high tip toward the baseline.
    limit = 2900
    i = np.flatnonzero(line[:, 1] <= limit)[0]
    if i:
        start, end = line[i - 1 : i + 1]
        tip = start + (end - start) * (limit - start[1]) / (end[1] - start[1])
        body.strokes[-1] = np.vstack((tip, line[i:]))


def recut(review):
    """Reuse intact joins. Capture indices refer to the harvest split only."""
    r = review
    m = r.model
    # Use the same consecutive pen cuts for both joining positions.
    # The open initial has room for the full-length handwritten slash.
    # Inside a run, keep the shorter slash above the neighboring dots.
    initial = r.capture("v1:505", 0, 3)
    initial.strokes[-1] = r.capture("v1:339", 0, 3).strokes[-1].copy() + [165, 247]
    initial.source += "+v1:339"
    _trim_diagonal(initial)
    r.put("بکنـ", initial)
    old = r.get("ـکنـ")
    medial = r.capture("v1:505", 1, 2)
    x = medial.strokes[0][:, 0].max() - old.strokes[0][:, 0].max()
    medial.strokes[-1] = old.strokes[1].copy() + [x, 0]
    medial.strokes[-1] += [-325, 1225]
    medial.source += "+v2:951"
    _trim_diagonal(medial)
    r.put("ـکنـ", medial)

    # The handwritten final loop includes its own lead. Use the intact
    # two-letter run when available and the same ending across a boundary.
    r.put("ـبم", r.capture("v1:893", 3, 2))
    mim = _entry(r.capture("v1:893", 4), 115)
    mim.id = m.variants["م.fina", "TOOTH"]
    m.bodies[mim.id] = mim
    r.put("بم", r.combine(r.capture("v1:505", 0), mim))

    # Replace tooth-swallowing BEH.medi + final shortcuts with intact
    # tooth-bearing captures so connected ی/ب/ت/ن/پ keeps its peak.
    r.put("ـین", r.capture("v2:45", 3, 2))
    r.put("ـیف", r.capture("v2:506", 1, 2))
    r.put("ـیو", r.capture("v1:834", 2, 2))
    r.put("ـبلو", r.combine(r.get("ـبـ"), r.get("ـلو")))
    for pattern in ("همـ", "ـهمـ", "کمـ"):
        _tooth_context(r, pattern, _exit(deepcopy(r.get(pattern)), 85))

    # Contextual compact ـین after any م.medi (which already supplies an
    # 85-unit exit), preserving all three peaks without connector bloat.
    compact_yen = deepcopy(r.get("ـین"))
    for stroke in compact_yen.strokes:
        stroke[:, 0] *= 0.88
    for comp in compact_yen.comps:
        for point in comp.values():
            point[0] *= 0.88
    compact_yen.advance = round(compact_yen.advance * 0.88)
    r.alternate("ـین", compact_yen, prev="ـمـ")

    # Contextual right-shouldered final ب/ت/پ/ث after any medial tooth so
    # a preceding tooth does not blend into a flat bowl entry (عیب، ببیب).
    r.alternate("ـب", r.capture("v2:532", 13), prev="ـبـ")

    # The two teeth following the jim family need enough room for two
    # consecutive detached bars. Trim only the flat ends of the connectors.
    pair = r.get("حببـ")
    for i, dx in enumerate((100, 100, 50)):
        pair.strokes[i][:, 0] -= dx
        for point in pair.comps[i].values():
            point[0] -= dx
    pair.advance -= 100
    for i, x in ((1, pair.strokes[2][0, 0]), (2, 0)):
        stroke = pair.strokes[i]
        pair.strokes[i] = np.vstack((stroke[stroke[:, 0] > x], [x, 0]))
    pair.strokes[1][:, 1] *= 1.18
    first = pair.comps[1]
    for name in (
        "mark.uni0626.medi",
        "mark.uni062B.medi",
        "mark.uni062A.medi",
        "mark.uni06CC.medi",
    ):
        first[name] = first.get(name, first[m.marks[name].kind]) + [50, 0]

    r.put("ـبیـ", r.capture("v1:1095", 6, 2))

    # Centre common detached marks on their new strokes.
    r.move(r.get("بکنـ"), 0, "above", 2, -7)
    r.move(r.get("بکنـ"), 0, "below", 7, 0)
    r.move(r.get("ـبم"), 0, "below", 9, 0)
    r.move(r.get("ـکنـ"), 1, "below", 8, 0)
    r.move(r.get("بکنـ"), 2, "below", 7, 0)

    _refresh_gaps(
        m,
        [
            r.get("ـین").id,
            r.get("ـیف").id,
            r.get("ـیو").id,
            r.get("ـبلو").id,
            compact_yen.id,
            m.contexts[-1][3],
        ],
    )


def fit_strokes(body, sx, sy):
    """Adjust pen paths around the baseline, retaining the original nib width."""
    points = np.vstack(body.strokes)
    center = np.array([(points[:, 0].max() + points[:, 0].min()) / 2, 0])
    for stroke in body.strokes:
        stroke[:] = (stroke - center) * [sx, sy] + center


def revise(review, version):
    """Apply the measured adjustments once, after the shared v100 review."""
    recut(review)
    model = review.model
    path = Path(__file__).with_name(f"positioning_v{int(version)}.json")
    settings = json.loads(path.read_text())
    for name, sx, sy in settings["strokes"]:
        fit_strokes(model.bodies.get(name) or model.marks[name], sx, sy)
    for name, i, mark, x, y in settings["anchors"]:
        comp = model.bodies[name].comps[i]
        comp[mark] = comp.get(mark, comp[model.marks[mark].kind]) + [x, y]
    # A closed edge can require less clearance than its default. These
    # replace previous values, whereas mark origins above are deltas.
    for a, b, gap in settings["gaps"]:
        if gap:
            model.gaps[a, b] = gap
        else:
            model.gaps.pop((a, b), None)
    for a, b, c, gap in settings["overhang"]:
        model.overhang[a, b, c] = gap
    for a, b, mark, x, y in settings["offsets"]:
        if x or y:
            model.offsets.setdefault((a, b), {})[mark] = (x, y)
        else:
            del model.offsets[a, b][mark]
            if not model.offsets[a, b]:
                del model.offsets[a, b]
