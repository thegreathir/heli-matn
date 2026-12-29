"""Contextual recuts for the screen-text review, applied to the v99 model."""

import json
from copy import deepcopy
from pathlib import Path

import numpy as np

from .clearance import disconnected
from .curate import groups


def _entry(body, amount):
    """Lengthen the connection on the right without stretching the head."""
    body.advance += amount
    body.strokes[0] = np.vstack(([body.advance, 0], body.strokes[0]))
    return body


def _exit(body, amount):
    """Add room to the left of the last head, translating all attachments."""
    body.advance += amount
    for stroke in body.strokes:
        stroke[:, 0] += amount
    for component in body.comps:
        for anchor in component.values():
            anchor[0] += amount
    body.strokes[len(body.groups) - 1] = np.vstack(
        (body.strokes[len(body.groups) - 1], [0, 0])
    )
    return body


def revise(r, version):
    # Frozen measurements in 1000 UPM font units. Anchors are relative to
    # the recut components, and edge offsets are relative to those anchors.
    path = Path(__file__).with_name(f"positioning_v{int(version)}.json")
    settings = json.loads(path.read_text())
    m = r.model
    m.overhang = {(a, b, c): gap for a, b, c, gap in settings.get("overhang", [])}
    # Use the distinct high entry of ain and a whole medial jim. The short
    # cuts of v2:105 allocated the jim head to ain and the next tooth to jim.
    tooth = r.get("ـبـ")
    aj = r.put("عجـ", r.combine(r.get("عـ"), r.get("ـجـ")))
    r.put("عجبـ", r.combine(aj, tooth))
    r.put("عجبت", r.combine(aj, r.get("ـبت")))
    # Keep three adjacent lower marks in reading order. Give the first
    # rise space after the descending tip of jim.
    r.put(
        "حببـ",
        r.combine(
            _exit(deepcopy(r.get("حـ")), 120),
            _exit(deepcopy(tooth), 90),
            _exit(deepcopy(tooth), 70),
        ),
    )
    r.put("ـبی", r.combine(tooth, r.get("ـی")))
    # A second medial rise from the next letter was inside v2:947's yeh.
    loop = deepcopy(r.get("ـفـ"))
    loop.strokes[0] *= [1.15, 1.20]
    loop.advance = round(loop.advance * 1.15)
    loop.comps[0]["above"] *= [1.15, 1.20]
    r.put("سفتـ", r.combine(r.get("سـ"), loop, tooth))
    # Reuse the pen's open loop, enlarging its counter without changing weight.
    feh = deepcopy(r.get("فـ"))
    feh.strokes[0] *= [1.25, 1.22]
    feh.advance = round(feh.advance * 1.25)
    feh.comps[0]["above"] *= [1.25, 1.22]
    ft = r.put("فتـ", r.combine(feh, tooth))
    r.move(ft, 1, "above", -4, -7)

    # Restore the peaks lost inside longer runs. Use an open loop before
    # sin and separate the feh from a preceding heh.
    medial_feh = _entry(deepcopy(r.get("ـفـ")), 110)
    r.put("ـفتـ", r.combine(medial_feh, tooth))
    r.put("ـبفه", r.combine(tooth, medial_feh, r.get("ـه")))
    r.put("فتمـ", r.combine(ft, r.get("ـمـ")))
    r.put("میسـ", r.combine(r.get("متـ"), r.get("ـسـ")))
    r.put("ـفسـ", r.combine(medial_feh, r.get("ـسـ")))
    r.put("ـسمـ", r.combine(r.get("ـسـ"), r.get("ـمـ")))
    r.put("ـملـ", r.combine(r.get("ـمـ"), r.get("ـلـ")))
    r.put("بست", r.combine(r.get("بـ"), r.get("ـسـ"), r.get("ـت")))
    # The last two cuts in v1:339 include the next rise and a flat exit.
    # Build the skeleton once regardless of the two detached marks.
    kaf = _entry(deepcopy(r.get("ـکـ")), 140)
    kaf.strokes[-1] = r.get("شکـ").strokes[-1].copy() + [0, 150]
    kaf.source += "+v2:951"
    r.put("بکنـ", r.combine(r.get("بـ"), kaf, tooth))
    r.put("ـکنـ", r.combine(kaf, tooth))

    r.alternate("سکـ", r.combine(r.get("سـ"), kaf), nxt="ـم")

    # Reserve medial kaf + heh before any other ligature can consume kaf.
    # Initial kaf already has the upright form in all three captured runs.
    for end in ("ـه", "ـهـ"):
        pattern = "ـک" + end[1:]
        r.put(pattern, r.combine(kaf, r.get(end)))
        m.priority.add(groups(pattern))

    # Use a genuine separate mim loop after each tooth, including within
    # ligatures. The old final pair shared a single peak between both letters.
    mim = _entry(deepcopy(r.get("ـم")), 132)
    vid = m.variants["م.fina", "TOOTH"]
    m.bodies[vid] = deepcopy(mim)
    m.bodies[vid].id = vid
    for start in ("بـ", "ـبـ"):
        r.put(start[:-1] + "م", r.combine(r.get(start), mim))
    # The open bowl projects nearly an em to the right of its entry.
    # Tuck the return under the head to keep it inside the joined run.
    jim = r.get("ـج")
    for line in jim.strokes:
        line[:, 0] -= np.maximum(0, line[:, 0] - 390) * 0.50
    r.move(jim, 0, "below", -7, 0)

    # Protect the start of the heh from a preceding descending tail,
    # and the compact mim from the upright of a following final kaf.
    _entry(r.get("ـهمـ"), 150)
    r.put("ـمک", r.combine(_exit(deepcopy(r.get("ـمـ")), 150), r.get("ـک")))

    # Add a little space after a compact mim only if the following body
    # begins with a medial tooth, even when either side is a ligature.
    for pattern in ("همـ", "ـهمـ", "کمـ"):
        r.alternate(pattern, _exit(deepcopy(r.get(pattern)), 210), nxt="ـبـ")
    r.put("ـین", r.combine(tooth, r.get("ـن")))
    r.put("ـشه", r.combine(r.get("ـسـ"), r.get("ـه")))

    # Two qaf bars are slightly wider than two medial advances. Reserve
    # one pen clearance before the next loop. Keep the dots on their side.
    _entry(r.get("ـفـ"), 86)
    # The captured Persian four protrudes on both sides in digit runs.
    four = m.other["۴.isol"]
    for line in four.strokes:
        line[:, 0] += 90
    four.advance += 160
    m.other["۰.isol"].advance += 60

    m.other["۵.isol"].advance += 80

    # Bring the initial gaf hook toward its own stem.
    r.get("گو").strokes[-1] += [-480, -220]

    # Lam-alef variants are ligatures too. Preserve both components for
    # mark-to-ligature even when the default body was replaced by calt.
    for b in m.bodies.values():
        if b.groups[0].startswith("LAMALEF.") and len(b.comps) == 1:
            b.comps.append(deepcopy(b.comps[0]))

    # Two medial bars must both clear the rising return of a final ain.
    double = deepcopy(r.get("ـسییـ"))
    for index in (1, 2):
        r.move(double, index, "below", 9, 13)
    r.alternate("ـسییـ", double, nxt="ـع")

    for bid, i, mark, dx, dy in settings.get("anchors", []):
        c = m.bodies[bid].comps[i]
        c[mark] = c.get(mark, c[m.marks[mark].kind]) + [dx, dy]

    m.gaps = disconnected(m)
    for a, b, name, dx, dy in settings.get("offsets", []):
        m.offsets.setdefault((a, b), {})[name] = (dx, dy)
    for a, b, gap in settings.get("gaps", []):
        m.gaps[a, b] = gap
