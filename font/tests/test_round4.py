"""Round-4 checks: resolver parity with HarfBuzz, body consistency (dot/hamza twins), contrast pairs, marks."""

import random

import numpy as np
import pytest
from fontTools.ttLib import TTFont

from hwfont import OUTPUT
from hwfont.textgen import LETTERS, suites
from hwfont.data import load_samples

TTF = OUTPUT / "HeliMatnHand.ttf"
pytestmark = pytest.mark.skipif(not TTF.exists(), reason="font not built yet")

TWINS = ["بپتثنیئ", "جچحخ", "دذ", "رزژ", "سش", "صض", "طظ", "عغ", "فق", "وؤ", "اأ"]


@pytest.fixture(scope="module")
def font():
    return TTFont(str(TTF))


@pytest.fixture(scope="module")
def hb():
    from hwfont.shaping import shaper
    return shaper(str(TTF))


@pytest.fixture(scope="module")
def marks(font):
    gdef = font["GDEF"].table.GlyphClassDef.classDefs
    return {n for n, c in gdef.items() if c == 3}


def _bodies(hb, marks, text):
    return [g.name for g in hb.shape_line(text) if g.name not in marks]


def _model():
    import json
    from hwfont import WORK, font2
    from hwfont.iterate import ITER
    import glob
    cfg = json.loads((OUTPUT / "SHIPPED_CONFIG.json").read_text())
    return font2.model_from_cfg(cfg)[0]


def test_resolver_matches_harfbuzz(hb, marks):
    from hwfont import font2
    from hwfont.font2 import gname
    M = _model()
    texts = [s.text for s in load_samples()] + [t for v in suites().values() for t in v]
    from hwfont.review import WORDS, probes
    texts.extend(WORDS + "میخ مهیج بپیچ کمک کثر عشقم عشفق عشقی".split())
    for bid, text in probes(M):
        assert any(name == bid or name.startswith(bid + ".ctx") for name in _bodies(hb, marks, text))
        texts.append(text)
    bad = []
    for text in texts:
        units, toks = font2.tokens(text, M)
        exp = {}
        for t in toks:
            u = units[t["units"][0]]
            if t["kind"] == "other":
                tx, form = t["id"].rsplit(".", 1)
                exp[u.chars[0]] = "uni0640" if tx == "\u0640" else gname(tx, form)
            else:
                exp[u.chars[0]] = t["id"]
        got = {}
        for g in hb.shape_line(text):
            if g.name in marks or g.name in ("space", "uni200C"):
                continue
            got.setdefault(g.cluster, g.name)
        if got != exp:
            bad.append((text, {k: (exp.get(k), got.get(k)) for k in set(exp) | set(got) if exp.get(k) != got.get(k)}))
    assert not bad, bad[:5]


def test_dot_and_hamza_twins_render_identical_bodies(hb, marks):
    rnd = random.Random(7)
    from hwfont.font2 import unit_group
    from hwfont.units import build_units
    n = 0
    for _ in range(3000):
        t = "".join(rnd.choice(LETTERS) for _ in range(rnd.randint(2, 6)))
        u = "".join(next((rnd.choice(g) for g in TWINS if ch in g), ch) for ch in t)
        if [unit_group(x) for x in build_units(t)] != [unit_group(x) for x in build_units(u)]:
            continue
        n += 1
        assert _bodies(hb, marks, t) == _bodies(hb, marks, u), (t, u)
    assert n > 1500


def test_kaf_gaf_and_madda_are_not_shared(hb, marks):
    for a, b in [("کا", "گا"), ("کس", "گس"), ("بک", "بگ"), ("ک", "گ"), ("آ", "ا"), ("بآ", "با")]:
        assert _bodies(hb, marks, a) != _bodies(hb, marks, b), (a, b)
    for a, b in [("و", "ؤ"), ("ی", "ئ"), ("ا", "أ"), ("بو", "بؤ"), ("بی", "بئ"), ("تا", "تأ")]:
        assert _bodies(hb, marks, a) == _bodies(hb, marks, b), (a, b)


def test_marks_are_the_same_glyph_in_every_context(hb, marks):
    for text, letter_mark in [("تب بت تتت ست", "mark.uni062A"), ("بب پب نب بنب", "mark.uni0628")]:
        names = {g.name for g in hb.shape_line(text) if g.name in marks and g.name.startswith(letter_mark)}
        forms = {n.split(".")[-1] if n.count(".") > 1 else "isol" for n in names}
        assert len(names) == len(forms)  # one mark glyph per (letter, form), nothing else


def test_ligature_marks_land_on_their_own_component(hb, marks):
    # in a harvested ligature, ت's dots must sit left of ب's dot for "بت" (RTL: first letter on the right)
    gs = hb.shape_line("بت")
    pos = {g.name: g.x + g.x_offset for g in gs if g.name in marks}
    tm = [v for k, v in pos.items() if k.startswith("mark.uni062A")]
    bm = [v for k, v in pos.items() if k.startswith("mark.uni0628")]
    assert tm and bm and tm[0] < bm[0]


def test_reviewed_contexts_use_the_same_bodies_for_twins(hb, marks):
    for a, b in [("کبر", "کثر"), ("نگین", "بگین"), ("یعنی", "بعنی"),
                 ("عیس", "غبس"), ("عشقم", "عسفم"), ("شکل", "سکل")]:
        assert _bodies(hb, marks, a) == _bodies(hb, marks, b)
    for word in ("هما", "نگین", "کما", "یعنی", "عشقم", "عیس"):
        assert any(".ctx" in n for n in _bodies(hb, marks, word))
    assert not any(".ctx" in n for n in _bodies(hb, marks, "هم‌ا"))


def test_reviewed_word_structure(hb, marks):
    """Real isolated ink components catch spurious strokes inside a ligature."""
    import freetype
    from scipy.ndimage import label
    from hwfont.review import WORDS
    from hwfont.shaping import StackRenderer

    r = StackRenderer(TTF)
    for word, count in zip(WORDS, [1, 5, 3, 2, 2, 3, 3, 2]):
        mask = np.asarray(r.render(word, 0.08)) < 128
        assert label(mask, np.ones((3, 3)))[1] == count, word

    # A horizontal cut a little above the join crosses two short sin
    # teeth and the taller edge of the bowl, separately from the yeh.
    gid = hb.order.index("body.SIN.fina")
    hb.ft.set_pixel_sizes(0, 160)
    hb.ft.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
    bm = hb.ft.glyph.bitmap
    ink = np.array(bm.buffer).reshape(bm.rows, bm.pitch) > 127
    assert max(label(row)[1] for row in ink[:hb.ft.glyph.bitmap_top]) >= 4


@pytest.mark.parametrize("size", [32, 40, 55, 80])
def test_reviewed_marks_clear_neighbouring_ink(size):
    from hwfont.review import WORDS, mark_overlaps
    texts = WORDS + "بین شکل شکست نمک تغییر آتش تاریخ یخ سیخ هیچ تکذیب کمان کمک بگین".split()
    assert not any(mark_overlaps(TTF, texts, size))
