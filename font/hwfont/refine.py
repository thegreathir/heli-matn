"""Reproducible capture and curve trials on top of the v43 review.

Distances are in collector pixels. Apply these to a fresh v43 model, before
stroking the centre lines, so the pen width and OpenType joins stay intact.
"""

from copy import deepcopy

import numpy as np

from .curate import Review


def curves(review, bowl=0, mim=0, waw=0, slash=0):
    scale = review.scale
    if bowl:
        # Final jim after a tooth (شطرنج, تشریح). Ease the return sweep
        # towards the preceding letter, leaving the entry and head alone.
        stroke = review.get("نج").strokes[-1]
        t = np.clip((np.linspace(0, 1, len(stroke)) - 0.48) / 0.52, 0, 1)
        stroke[:, 0] += scale * bowl * t * t * (3 - 2 * t)
        stroke[:, 1] -= scale * bowl * 0.19 * np.sin(np.pi * t) ** 2
    if mim:
        # Both reviewed heads are the same 34-point cut of اجتماعی.
        for left, target, right, alt in review.model.contexts:
            if (
                target in (review.get("همـ").id, review.get("کمـ").id)
                and right == "ALEF.fina"
            ):
                head = review.model.bodies[alt].strokes[-1]
                assert len(head) == 34
                t = np.clip(np.minimum(np.arange(34), 33 - np.arange(34)) / 8, 0, 1)
                weight = (t * t * (3 - 2 * t))[:, None]
                head += (
                    (head - np.array([10.0, 2.0]) * scale) * weight * [mim, 0.6 * mim]
                )
    if waw:
        # Open the compact eye of و. Return to the original descending tip.
        eye = review.get("و").strokes[0]
        t = np.clip((np.arange(len(eye)) - 10) / 8, 0, 1)
        eye += (
            (eye - np.array([10.0, 8.0]) * scale)
            * (1 - t * t * (3 - 2 * t))[:, None]
            * waw
        )
    if slash:
        # Compare shorter captured diagonals against the detached slash
        # shared by کنـ, کتـ and کیـ. Keep the lower end near the stem.
        line = review.get("کبـ").strokes[-1]
        line += (line[-1] - line) * slash


def apply(model, library, settings):
    review = Review(model, library)
    for pattern, key, start in settings.get("captures", []):
        review.put(pattern, review.capture(key, start))
    curves(review, **settings.get("curves", {}))
    if "tatweel" in settings:
        kashida = model.other["ـ.medi"]
        factor = settings["tatweel"]
        kashida.advance = round(kashida.advance * factor)
        for line in kashida.strokes:
            line[:, 0] *= factor
    for name, i, side, dx, dy in settings.get("anchors", []):
        review.move(model.bodies[name], i, side, dx, dy)
    for name, x, y in settings.get("marks", []):
        for line in model.marks[name].strokes:
            line += np.array([x, y]) * review.scale
    if settings.get("angular"):
        # The writer often sweeps through the first tooth of یخ. Keep
        # the v43 tooth but take the angular head and return from v1:189.
        pair = review.get("نج")
        source = review.capture("v1:189", 0, 2)
        tooth = pair.strokes[0]
        delta = tooth[-1] - source.strokes[0][-1]
        pair.strokes = [tooth] + [s + delta for s in source.strokes]
        pair.source += "+v1:189"
        review.move(pair, 0, "below", -13, -14)
        review.move(pair, 1, "below", 5, -3)
    if settings.get("compact"):
        line = review.get("م").strokes[0]
        t = np.clip((20 - np.arange(len(line))) / 7, 0, 1)
        line += (np.array([23.0, 25.0]) * review.scale - line) * (0.27 * t[:, None])
    if settings.get("gap"):
        for prev in ("ا", "ـا"):
            yeh = deepcopy(review.get("ی"))
            yeh.advance += round(settings["gap"] * review.scale)
            review.alternate("ی", yeh, prev=prev)
    if settings.get("corner"):
        # Shorten the leading flick of the angular head so it cannot
        # touch the tooth, especially when rasterized at small sizes.
        pair = review.get("نج")
        pair.strokes[1] = pair.strokes[1][10:]
    if settings.get("shoulder"):
        edge = review.get("ـت").strokes[0]
        # Enter the bowl with a small rising shoulder, preserving the join.
        t = np.linspace(0, 1, 11)
        edge[:11, 1] += settings["shoulder"] * review.scale * np.sin(t * np.pi) ** 2
    _spacing_and_symbols(review, library, settings)
    _contexts(review, settings)
    _refit(review, settings)
    if "persian" in settings:
        from .persian import revise
        revise(review, settings["persian"])
    if "joins" in settings:
        from .joins import revise
        revise(review, settings["joins"])


def _spacing_and_symbols(review, library, settings):
    model = review.model
    if settings.get("symbols"):
        from .outline import candidate_geometry

        for symbol, index, source in settings["symbols"]:
            key = symbol + ".isol"
            candidate = library["ranked"][key][index]
            assert candidate.sample == source
            model.other[key] = candidate_geometry(candidate, model.P)
    for char, dx, dy, stretch in settings.get("metrics", []):
        g = model.other[char + ".isol"]
        g.advance += round(dx * review.scale)
        for stroke in g.strokes:
            stroke[:, 1] = stroke[:, 1] * stretch + dy * review.scale
    if settings.get("space"):
        model.P.space_px = settings["space"]


def _contexts(review, settings):
    model = review.model
    if settings.get("diagonals"):
        # Move the detached second stroke away from the preceding upper
        # marks in ژاکت, کشمکش and پژوهشگر.
        for pat, x, y in [("کت", -10, 7), ("ـمکـ", -9, 6), ("ـگر", -8, 9)]:
            review.get(pat).strokes[-1] += np.array([x, y]) * review.scale
    if settings.get("clearance"):
        for pat, prev, amount in [("ح", "ـر", 6), ("با", None, 4)]:
            for left, target, right, alt in model.contexts:
                if target != review.get(pat).id:
                    continue
                body = model.bodies[alt]
                if prev and left == "RA.fina":
                    body.advance += round(amount * review.scale)
                elif not prev and right == "AIN.isol":
                    review.move(body, 0, "below", amount, 0)
    if settings.get("separate"):
        for prev in ("حـ", "ـحـ"):
            # Two adjacent high entries in حج used to draw both heads on
            # top of one another. Use the same angular cut after either.
            jim = deepcopy(review.get("ـح"))
            jim.strokes = [s.copy() for s in review.get("نج").strokes[1:]]
            jim.advance = round(36 * review.scale)
            jim.strokes.insert(
                0, np.array([[jim.advance, 0.0], [26 * review.scale, 0.0]])
            )
            jim.source = "v1:189"
            review.alternate("ـح", jim, prev=prev)
        for prev, target, nxt, x, y in [
            ("آ", "بـ", None, 3 if settings.get("before_mim") else 0, -10),
            (None, "فـ", "ـک", 4, -9),
            (None, "فـ", "ـکـ", 4, -9),
            (None, "ن", "گـ", 1, -3),
            (None, "س", "گـ", 2, -2),
        ]:
            variant = deepcopy(review.get(target))
            review.move(variant, 0, "above", x, y)
            review.alternate(target, variant, prev=prev, nxt=nxt)
        for left, target, right, alt in model.contexts:
            if target == review.get("ح").id and left == "RA.fina":
                model.bodies[alt].advance += round(6 * review.scale)
    if settings.get("before_sin"):
        variant = deepcopy(review.get("بـ"))
        review.move(variant, 0, "above", 0, -4)
        review.alternate("بـ", variant, nxt="ـسـ")
    if settings.get("local_teh"):
        # Only move the second upper mark in متخصص when a jim-family
        # head is adjacent. Most mim-tooth joins have room at the source.
        variant = deepcopy(review.get("متـ"))
        review.move(variant, 1, "above", 7, -1)
        review.alternate("متـ", variant, nxt="ـحـ")
        if settings.get("before_mim"):
            review.alternate("متـ", deepcopy(variant), nxt="ـمـ")


def _refit(review, settings):
    """Corrections after the v71 contextual alternates have been installed."""
    model = review.model
    scale = review.scale
    if "repeat" in settings:
        # One long sweep followed by shorter extensions. Keep both ends on the join.
        repeat = deepcopy(model.other["ـ.medi"])
        factor = settings["repeat"] / settings["tatweel"]
        repeat.advance = round(repeat.advance * factor)
        for line in repeat.strokes:
            line[:, 0] *= factor
        model.other["ـ.repeat"] = repeat

    if "heh" in settings:
        # Recut the two eyes of ه while preserving the reviewed م before alef.
        head = review.capture(*settings["heh"])
        for left, target, right, alt in model.contexts:
            if target == review.get("همـ").id and right == "ALEF.fina":
                body = model.bodies[alt]
                mim = deepcopy(review.get("ـمـ"))
                mim.strokes = body.strokes[-1:]
                review.model.bodies[alt] = review.combine(head, mim)
                review.model.bodies[alt].id = alt

    if "jim" in settings:
        # A folded-back entry in v1:499 left almost zero advance and
        # superimposed the preceding head. Reuse a complete medial loop.
        jim = review.put("ـجـ", review.capture(*settings["jim"]))
        review.put("ـحیـ", review.combine(jim, review.get("ـبـ")))
        review.put("ـهز", review.capture("v2:47", 6, 2))

    if "return" in settings:
        # After ra the tip of the bowl needs to pass *under* the tail.
        # Lower only the end of the return so that the gap can close.
        delta, drop, *tip = settings["return"]
        for left, target, right, alt in model.contexts:
            if left == "RA.fina" and target == review.get("ح").id:
                body = model.bodies[alt]
                body.advance -= round(delta * scale)
                stroke = body.strokes[0]
                start = settings.get("ease", 0.78)
                t = np.clip(
                    (np.linspace(0, 1, len(stroke)) - start) / (1 - start), 0, 1
                )
                stroke[:, 1] -= scale * drop * t * t * (3 - 2 * t)
                if tip:
                    stroke[:, 0] -= scale * tip[0] * t * t * (3 - 2 * t)

    if "qaf" in settings:
        # Open the eye of the qaf between sin and mim without changing
        # either endpoint. The dots stay with their own component.
        for left, target, right, alt in model.contexts:
            if (
                target == review.get("ـقـ").id
                and left == "SIN.medi"
                and right == "م.fina"
            ):
                eye = model.bodies[alt].strokes[0]
                t = np.linspace(0, 1, len(eye))
                eye[:, 1] += settings["qaf"] * scale * np.sin(t * np.pi) ** 2
    if "slash_drop" in settings:
        for left, target, right, alt in model.contexts:
            if target == review.get("کمـ").id and right == "ALEF.fina":
                slash = model.bodies[alt].strokes[1]
                slash -= scale * np.array([4, settings["slash_drop"]])

    for name, sx, sy, dy in settings.get("fit", []):
        body = model.bodies[name]
        body.advance = round(body.advance * sx)
        for line in body.strokes:
            line *= [sx, sy]
            line[:, 1] += dy * scale
        for comp in body.comps:
            for point in comp.values():
                point *= [sx, sy]
                point[1] += dy * scale
    for name, i, side, dx, dy in settings.get("adjust", []):
        review.move(model.bodies[name], i, side, dx, dy)

    if settings.get("before_bowl"):
        # Keep a lower mark outside the following bowl in برج.
        pair = deepcopy(review.get("بر"))
        review.move(pair, 0, "below", *settings["before_bowl"])
        review.alternate("بر", pair, nxt="ح")

    if settings.get("zhe"):
        # Move just the three-dot loop, leaving ordinary re and ze alone.
        for body in model.bodies.values():
            if body.groups == review.get("بر").groups:
                anchor = body.comps[1]
                anchor["mark.uni0698.fina"] = anchor["above"] + scale * np.array(
                    settings["zhe"]
                )
