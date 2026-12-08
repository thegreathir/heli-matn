"""Checks against the final built font (output/HeliMatnHand.ttf)."""

import subprocess
import sys

import pytest
from fontTools.ttLib import TTFont

from hwfont import OUTPUT
from hwfont.data import load_samples
from hwfont.shaping import Shaper

FONT = OUTPUT / "HeliMatnHand.ttf"
pytestmark = pytest.mark.skipif(not FONT.exists(), reason="final font not built yet")


@pytest.fixture(scope="module")
def font():
    return TTFont(FONT)


@pytest.fixture(scope="module")
def shaper():
    return Shaper(FONT)


def test_font_loads_and_resaves(font, tmp_path):
    font.save(tmp_path / "x.ttf")
    assert font["head"].unitsPerEm == 1000
    assert "GSUB" in font and "GDEF" in font


def test_ots_sanitize():
    ots = pytest.importorskip("ots")
    r = ots.sanitize(str(FONT), "/dev/null", capture_output=True)
    assert r.returncode == 0, r.stderr


def test_all_collected_characters_are_handwritten(font):
    cmap = font.getBestCmap()
    chars = {ch for s in load_samples() for ch in s.text} - {"\u200c"}
    for ch in chars:
        assert ord(ch) in cmap, ch
        assert not cmap[ord(ch)].startswith("vz."), ch


def test_every_database_word_shapes_to_handwritten_glyphs(shaper):
    for s in load_samples():
        for g in shaper.shape(s.text):
            assert not g.name.startswith("vz."), (s.text, g.name)
            assert g.name != ".notdef", (s.text, g.name)


def test_fallback_only_for_uncollected(font):
    cmap = font.getBestCmap()
    for ch in "AZaz09۰۹،؛؟":
        assert cmap[ord(ch)].startswith("vz."), ch
    persian = "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی"
    for ch in persian:
        assert not cmap[ord(ch)].startswith("vz."), ch


def test_contextual_forms_applied(shaper):
    names = [g.name for g in shaper.shape("ببب")]
    assert names == ["uni0628.fina", "uni0628.medi", "uni0628.init"]  # visual order L->R


def test_lam_alef_ligature(shaper):
    names = [g.name for g in shaper.shape("لا")]
    assert names == ["uni0644_uni0627.isol"]
    names = [g.name for g in shaper.shape("بلا")]
    assert "uni0644_uni0627.fina" in names


def test_arabic_yeh_kaf_aliases(font):
    cmap = font.getBestCmap()
    assert cmap[0x064A] == cmap[0x06CC]
    assert cmap[0x0643] == cmap[0x06A9]


def test_joins_on_baseline(font):
    """Joining forms must touch the baseline at their join edges (no gaps)."""
    from fontTools.pens.recordingPen import RecordingPen
    gs = font.getGlyphSet()
    hmtx = font["hmtx"]
    for name in font.getGlyphOrder():
        if not name.endswith((".init", ".medi")) or name.startswith("vz."):
            continue
        # exit point at x=0, y=0 must be inside ink: test the pen covers (0, 0)
        from fontTools.pens.pointInsidePen import PointInsidePen
        p = PointInsidePen(gs, (0, 0))
        gs[name].draw(p)
        assert p.getResult(), name
