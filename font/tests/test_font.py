"""Font-level checks. Run against output/HeliMatnHand.ttf (the shipped font)."""

import subprocess
from pathlib import Path

import numpy as np
import pytest
from fontTools.ttLib import TTFont

from hwfont import OUTPUT
from hwfont.charset import EXPECTED_DB_CHARSET, all_aliases, font_codepoints
from hwfont.data import load_samples
from hwfont.render import renderer
from hwfont.shaping import shaper

TTF = OUTPUT / "HeliMatnHand.ttf"
pytestmark = pytest.mark.skipif(not TTF.exists(), reason="font not built yet")


@pytest.fixture(scope="module")
def font():
    return TTFont(str(TTF))


def test_cmap_is_exactly_db_charset_plus_aliases(font):
    cmap = font.getBestCmap()
    assert set(cmap) == font_codepoints()
    assert len(cmap) == 215
    for ch in EXPECTED_DB_CHARSET:
        assert ord(ch) in cmap
    for ch in "ABCabc0123456789?.,!;:()" + "٤٥٦\u0625\u0629":
        assert ord(ch) not in cmap, ch


def test_aliases_reuse_existing_glyphs(font):
    cmap = font.getBestCmap()
    db_glyphs = {cmap[ord(c)] for c in EXPECTED_DB_CHARSET}
    gsub = font["GSUB"].table
    reachable = set(db_glyphs)
    for lookup in gsub.LookupList.Lookup:
        for st in lookup.SubTable:
            if getattr(st, "mapping", None):
                for v in st.mapping.values():
                    reachable |= set(v) if isinstance(v, list) else {v}
            if hasattr(st, "ligatures"):
                for ligs in st.ligatures.values():
                    reachable |= {l.LigGlyph for l in ligs}
    glyf = font["glyf"]
    for a in all_aliases():
        name = cmap[ord(a)]
        if name in reachable:
            continue
        # e.g. lam-alef presentation forms: a composite made only of components the database text uses
        g = glyf[name]
        assert g.isComposite() and all(c.glyphName in reachable for c in g.components), (hex(ord(a)), name)


def test_no_vazirmatn_glyphs(font):
    assert not [n for n in font.getGlyphOrder() if n.startswith("vz")]
    names = " ".join(r.toUnicode() for r in font["name"].names)
    assert "Heli Matn Hand" in names


def test_every_prompt_shapes_without_notdef():
    sh = shaper(str(TTF))
    bad = [s.key for s in load_samples() if any(g.gid == 0 for g in sh.shape_line(s.text))]
    assert not bad, bad[:10]


def test_arabic_yeh_kaf_shape_like_persian():
    sh = shaper(str(TTF))
    for a, b in [("كيك", "کیک"), ("يكي", "یکی"), ("علي", "علی")]:
        assert [g.name for g in sh.shape_line(a)] == [g.name for g in sh.shape_line(b)]


def test_presentation_forms_render_like_shaped_text():
    r = renderer(str(TTF))
    for pres, text in [("\ufe91\ufe8e", "با"), ("\ufefb", "لا"), ("\ufb8f\ufe98", "کت")]:
        a = np.asarray(r.render(pres, 0.05))
        b = np.asarray(r.render(text, 0.05))
        if text == "کت":  # different contextual forms; just ensure ink exists
            assert (a < 128).sum() > 0
            continue
        assert a.shape == b.shape and np.abs(a.astype(int) - b.astype(int)).max() < 2


def test_ots_sanitize():
    if not Path("/usr/bin/ots-sanitize").exists():
        pytest.skip("ots-sanitize unavailable")
    out = subprocess.run(["ots-sanitize", str(TTF), "/tmp/hmh-ots.ttf"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_woff2_roundtrip():
    w = TTF.with_suffix(".woff2")
    assert w.exists()
    f = TTFont(str(w))
    assert f.flavor == "woff2" and set(f.getBestCmap()) == font_codepoints()
