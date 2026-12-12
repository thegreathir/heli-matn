"""Hand-reviewed changes over the v19 harvest. Tatweel at a pattern edge
denotes an open join, never a literal character to include in a substitution.
All selections are keyed by rasm, regardless of the spelling used here.
"""
from __future__ import annotations

from copy import deepcopy
import numpy as np

from . import font2
from .data import by_key
from .segment import _resample
from .units import build_units


def groups(pattern):
    return tuple(font2.unit_group(u) for u in build_units(pattern) if u.kind == "letter")


class Review:
    def __init__(self, model, lib):
        self.model = model
        self.scale = model.P.scale
        self.samples = font2.by_sample(lib["all"])
        self.alef = lib["alef_px"]

    def get(self, pattern):
        key = groups(pattern)
        return self.model.bodies[self.model.single[key[0]] if len(key) == 1 else self.model.ngrams[key]]

    def remove(self, patterns):
        # Let the regular longest-match lookup use shorter clean pieces.
        for pattern in patterns.split():
            del self.model.bodies[self.model.ngrams.pop(groups(pattern))]

    def capture(self, key, start, count=1, *, cuts=None, keep=None):
        """Re-cut harvest units from the original, deduplicated pen samples.
        cuts = (stroke index, inclusive point boundaries, extra strokes per unit).
        keep maps relative units to the indices of retained segmented strokes.
        """
        run = deepcopy(self.samples[key][start:start + count])
        assert len(run) == count and len({c.info["comp"] for c in run}) == 1
        if cuts:
            stroke, bounds, extras = cuts
            paths = by_key()[key].points()
            assert len(bounds) == count + 1
            for i, c in enumerate(run):
                a, b = bounds[i:i+2]
                c.main = _resample(paths[stroke][a:b+1])
                if c.entry is None and c.exit is not None:
                    c.baseline = paths[stroke][b, 1]
                c.strokes = [c.main] + [paths[j] for j in extras.get(i, [])]
                c.info.update(n_parts=1, roles=["body"] + ["long"] * (len(c.strokes)-1))
                if c.entry is not None:
                    c.entry = c.main[0]
                if c.exit is not None:
                    c.exit = c.main[-1]
        for i, indices in (keep or {}).items():
            c = run[i]
            c.strokes = [c.strokes[j] for j in indices]
            c.info["roles"] = [c.info["roles"][j] for j in indices]
            c.info["n_parts"] = sum(j < c.info["n_parts"] for j in indices)
        gs = tuple(font2.group_of(c.key) for c in run)
        if count == 1:
            return font2.single_body(run[0], self.model.P, self.alef, "", gs)
        return font2.ngram_body(font2.ngram_pseudo(run, self.alef), run, self.model.P, "", gs)

    def combine(self, *pieces):
        """Keep each piece's joining ends and translate all its GPOS anchors with it."""
        total = sum(b.advance for b in pieces)
        x = total
        strokes, comps = [], []
        for b in pieces:
            x -= b.advance
            strokes.extend(s + [x, 0] for s in b.strokes)
            comps.extend({k: xy + [x, 0] for k, xy in c.items()} for c in b.comps)
        return font2.Body("", strokes, total, comps, sum((b.groups for b in pieces), ()),
                          "+".join(b.source for b in pieces))

    def put(self, pattern, body):
        key = groups(pattern)
        assert key == body.groups, (pattern, key, body.groups)
        if len(key) == 1:
            bid = self.model.single[key[0]]
        else:
            bid = self.model.ngrams.setdefault(key, "ng." + font2.ascii_id(pattern))
        body.id = bid
        self.model.bodies[bid] = body
        return body

    def move(self, body, component, side, x, y):
        body.comps[component][side] += np.array([x, y]) * self.scale

    def clean(self):
        # In these runs a dot bar was segmented as the final dal, a neighbour
        # was included, or a stem was lost. A new cut is safer than erasing ink.
        self.remove("ـبخشید ینجا یختنـ ـخشید سفید کشید ـنجر ـنگل ـفید ـشید منجـ قهـ ضطـ")
        self.remove("بکنیـ کثیـ ـگین ـگفـ")
        # Other runs have intact main paths. Keep only the reviewed accessory
        # (kaf slash or gaf hook), then recompute component anchors.
        for pattern, key, start, unit in [
            ("بکنـ", "v1:339", 0, 1), ("کنسـ", "v1:681", 0, 0),
            ("کفش", "v2:506", 4, 0), ("کفـ", "v2:506", 4, 0),
            ("گفـ", "v2:536", 8, 0), ("گذ", "v1:586", 5, 0),
        ]:
            self.put(pattern, self.capture(key, start, len(groups(pattern)), keep={unit: (0, 2)}))
        for pattern in "پهن ـیست قیق قیمـ لیت ـعی یف ـیف".split():
            b = self.get(pattern)
            # These detached pieces are the last stroke in the pseudo-candidate.
            assert len(b.strokes) == len(b.groups) + 1
            b.strokes.pop()
            b.comps = [font2.anchors([s]) for s in b.strokes]
        # بگیریم has an unambiguous hook, unlike بحث‌برانگیز where the
        # neighbouring ث loop and a dot were both attached to گ.
        for n, pat, ends in [(2, "نگـ", [0, 11, 31]), (3, "نگیـ", [0, 11, 31, 47]),
                             (4, "نگیز", [0, 11, 31, 47, 57])]:
            self.put(pat, self.capture("v1:295", 0, n, cuts=(0, ends, {1: [2]})))
        self.remove("گشـ")
        self.put("کمـ", self.capture("v2:951", 4, 2))

    def letters(self):
        c = self.capture
        self.put("ـبـ", c("v1:767", 1))
        self.put("ـس", c("v1:302", 2, cuts=(0, [30, 79], {})))
        self.put("ـم", c("v1:697", 2))
        self.put("ـمـ", c("v1:534", 3))
        self.put("کـ", c("v1:450", 0))
        self.put("گـ", c("v1:586", 5, keep={0: (0, 2)}))
        self.put("همـ", c("v2:534", 5, 2))
        self.put("کمـ", self.combine(c("v2:951", 4), c("v1:534", 3)))
        self.put("که", c("v1:61", 0, 2, cuts=(0, [0, 9, 19], {0: [1]})))
        self.put("کبـ", c("v1:450", 0, 2))
        kbr = self.put("کبر", c("v1:414", 3, 3))
        self.move(kbr, 1, "below", 12, -3)
        self.put("ـعنی", c("v1:844", 2, 3))
        self.put("یعنـ", self.combine(self.get("یـ"), c("v1:844", 2, 2)))
        self.remove("تمـ مجـ مسـ بشـ ستـ ـستـ ـسقـ")

    def alternate(self, pattern, replacement, *, prev=None, nxt=None):
        original = self.get(pattern)
        assert (prev or nxt) and original.groups == replacement.groups
        key = original.id + ".ctx" + str(len(self.model.contexts))
        replacement.id = key
        self.model.bodies[key] = replacement
        self.model.contexts.append((groups(prev)[-1] if prev else None, original.id,
                                    groups(nxt)[0] if nxt else None, key))

    def contextual(self):
        c = self.capture
        # Preserve the high loop of همین before an ascender, with the
        # compact mim of اجتماعی and enough room for its head.
        self.alternate("همـ", self.combine(c("v1:167", 0), c("v1:534", 3)), nxt="ـا")
        self.alternate("کمـ", self.combine(c("v1:450", 0), c("v1:534", 3)), nxt="ـا")
        # A narrow first tooth crowded the right side of medial ain.
        self.alternate("یعنـ", self.combine(c("v1:295", 0, cuts=(0, [0, 12], {})),
                                           c("v1:844", 2, 2)), nxt="ـی")
        # The tooth before a sin must have its own space and dot position.
        ay = deepcopy(self.get("عیـ"))
        self.move(ay, 1, "below", 12, 0)
        self.alternate("عیـ", ay, nxt="ـس")
        # The join into a mim has very little room between the two heads.
        # Read the last/first components even when the neighbouring token
        # contains several letters. The more specific rule comes first.
        q = deepcopy(self.get("ـقـ"))
        self.move(q, 0, "above", 1, -5)
        self.alternate("ـقـ", q, prev="ـشـ", nxt="ـم")
        ash = self.combine(self.get("عـ"), self.get("ـشـ"))
        self.move(ash, 1, "above", 0, -4)
        self.alternate("عشـ", ash, nxt="ـقـ")
        # The shared sin shape can lose teeth in a long flat join.
        self.remove("شنا ـمک")
        self.put("ـمک", self.combine(self.get("ـمـ"), self.get("ـک")))
        self.put("ـییـ", self.combine(self.get("ـیـ"), self.get("ـیـ")))
        self.put("ـییر", self.combine(self.get("ـیـ"), self.get("ـیر")))
        self.put("تغییر", self.combine(self.get("تـ"), c("v1:844", 2), self.get("ـییر")))

    def marks(self):
        # گچ is a rare clean example of both pieces of the three-dot mark
        # inside a final bowl. Keep its relative position, including the dot.
        source = self.samples["v2:216"][1]
        _, body, marks = font2._body_geom(source, self.model.P, self.alef)
        anchor = font2.anchors(body)["below"]
        m = self.model.marks["mark.uni0686.fina"]
        m.strokes = [s - anchor for s in marks["below"]]
        m.info = {"source": "v2:216", "unit": 1}
        # Preserve the right-to-left order of crowded lower marks. Letter
        # group anchors are shared by all their spellings, including twins.
        for b in self.model.bodies.values():
            for i, (a, z) in enumerate(zip(b.groups, b.groups[1:])):
                if a in ("BEH.init", "BEH.medi") and z == "BEH.medi":
                    right, left = b.comps[i]["below"], b.comps[i+1]["below"]
                    # The writer offsets a medial bar about 10 px left.
                    spread = max(0, 23*self.scale - (right[0] - left[0]))
                    right[0] += spread * 0.75
                    left[0] -= spread * 0.25
                if a in ("BEH.init", "BEH.medi") and z == "JIM.fina":
                    # In پیچ the three clusters sit side by side, only the
                    # final cluster inside the bowl.
                    x = b.comps[i+1]["below"][0]
                    for j in range(i, -1, -1):
                        if not b.groups[j].startswith("BEH."):
                            break
                        pt = b.comps[j]["below"]
                        x = max(x + (29 if j == i else 21)*self.scale, pt[0])
                        pt[:] = [x, -self.scale * 0.5]
        for pattern, i, dx, dy in [
            ("نگیـ", 2, 10, -2), ("نگیز", 2, 9, 0), ("نگـ", 0, 5, 0),
            ("کبـ", 1, 7, 0), ("با", 0, 11, 0), ("ـییر", 0, 5, 0),
            ("تغییر", 2, 5, 0),
        ]:
            self.move(self.get(pattern), i, "below", dx, dy)
        for pattern, i, dx, dy in [
            ("نگیـ", 0, 0, -4), ("نگیز", 0, 0, -4), ("با", 0, 7, 0),
            ("شکـ", 0, 13, -7), ("شکسـ", 0, 10, -6), ("ـشکـ", 0, 11, -6),
            ("تکـ", 0, -1, -11), ("کفش", 2, -9, 0), ("کفش", 1, 3, 0),
        ]:
            self.move(self.get(pattern), i, "above", dx, dy)

    def refine(self):
        # Inspected alongside v19. These harvest examples scored better
        # in other occurrences and retain the writer's loop / tooth count.
        for pattern, key, start in [
            ("ر", "v2:185", 2), ("و", "v2:542", 9), ("س", "v2:1014", 2),
            ("ج", "v1:683", 2), ("سـ", "v1:549", 2), ("بـ", "v2:648", 0),
            ("ف", "v2:791", 7), ("ق", "v2:953", 6), ("ص", "v1:351", 3),
            ("مـ", "v1:549", 0), ("ـب", "v2:122", 6),
        ]:
            self.put(pattern, self.capture(key, start))
        # Above the bowl rim the incoming letter has clear space for a
        # lower mark. Moving it farther down would put it on the bowl.
        for pattern, index, dx, dy in [
            ("یخ", 0, -5, 16), ("ـیخ", 0, 3, 12), ("هیچ", 1, 3, 12),
            ("پیچ", 1, 3, 12), ("پیچ", 0, 2, 8),
        ]:
            self.move(self.get(pattern), index, "below", dx, dy)
        for pattern, index, dx, dy in [
            ("ـشکـ", 0, 7, -3), ("قژ", 0, 10, 0), ("قژ", 1, -5, 0),
            ("نک", 0, -5, -9), ("قشـ", 1, -7, -5),
        ]:
            self.move(self.get(pattern), index, "above", dx, dy)

    def reread(self):
        # In یخ‌خرد the initial tooth and final bowl were written with
        # separate pen lifts. The automatic cut used the bowl for both.
        run = deepcopy(self.samples["v2:772"][:2])
        for unit, path in zip(run, by_key()["v2:772"].points()[:2]):
            unit.main = _resample(path)
            unit.strokes = [unit.main]
            unit.info.update(n_parts=1, roles=["body"])
            unit.baseline = 283
        pair = font2.ngram_body(font2.ngram_pseudo(run, self.alef), run, self.model.P, "", groups("یخ"))
        self.put("یخ", pair)
        self.move(pair, 0, "below", 18, 18)
        self.move(pair, 1, "above", -6, 2)
        # Keep the slash closer to its own stem (compare تیر و کمان).
        self.get("کبر").strokes[-1] += [-9*self.scale, -10*self.scale]
        self.get("ج").advance += round(5*self.scale)
        # Keep distinct initial and final kaf slashes in کمک.
        double_kaf = self.combine(self.capture("v1:450", 0), self.get("ـمـ"))
        double_kaf.strokes[1] += [-5*self.scale, -12*self.scale]
        self.alternate("کمـ", double_kaf, nxt="ـک")
        # The lower bar of ی in هیچ was close to the rim at small sizes.
        self.move(self.get("هیچ"), 1, "below", 1, 1)

    def finishes(self):
        # Keep the shorter slash from کمان with the upright kaf before alef.
        kaf = self.capture("v1:450", 0)
        short = self.capture("v2:951", 4)
        kaf.strokes[1] = short.strokes[1] + [kaf.advance - short.advance, 0]
        kaf.source += "+" + short.source
        mim = self.get("ـمـ")
        for prev, target, nxt, alt in self.model.contexts:
            if nxt == "ALEF.fina" and target == self.get("کمـ").id:
                self.model.bodies[alt] = self.combine(kaf, mim)
                self.model.bodies[alt].id = alt
        # قشنگ and آتش: avoid the next long accessory on the writing line.
        self.move(self.get("قشـ"), 1, "above", 5, -6)
        self.move(self.get("تش"), 0, "above", -12, -14)
        self.move(self.get("تش"), 1, "above", -16, 0)
        self.move(self.get("ج"), 0, "below", 3, 0)
        # Ensure the tooth preceding a separately substituted final jim
        # carries its own marks, as in the complete پیچ ligature.
        for pattern in ("بپیـ", "مهیـ", "میـ"):
            prior = deepcopy(self.get(pattern))
            self.move(prior, -1, "below", 25, 15)
            if pattern == "بپیـ":
                self.move(prior, 1, "below", 27, 10)
                self.move(prior, 0, "below", 38, 9)
            self.alternate(pattern, prior, nxt="ـج")


def revise(model, lib, version):
    if version not in range(20, 28):
        raise ValueError(f"Unknown manual review version {version}")
    model.contexts = []
    r = Review(model, lib)
    r.clean()
    if version >= 21:
        r.letters()
    if version >= 22:
        r.contextual()
    if version >= 23:
        r.marks()
    if version >= 24:
        r.refine()
    if version >= 25:
        r.reread()
    if version >= 26:
        r.finishes()
    if version >= 27:
        # In front of a final nun the broad hook looked like a detached
        # mark. Centre the steeper hook of بجنگیم on the gaf stem, with
        # clearance for the independent dot of the first tooth.
        b = deepcopy(r.get("نگیـ"))
        hook = r.capture("v1:829", 3).strokes[1]
        stem = b.strokes[1]
        tip = stem[stem[:, 1].argmax()]
        b.strokes[-1] = hook - hook[hook[:, 1].argmin()] + tip + [0, 12*r.scale]
        b.source += "+v1:829"
        r.move(b, 0, "above", 4, -3)
        r.move(b, 0, "below", 6, 0)
        r.alternate("نگیـ", b, nxt="ـن")
