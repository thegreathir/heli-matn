"""Shared-body checks on the shipped font (encoded letter glyphs are body + mark composites).

Resolver parity for the round-4 architecture is tested in test_round4.py."""

from pathlib import Path

import numpy as np
import pytest
from fontTools.ttLib import TTFont

from hwfont import OUTPUT
from hwfont.build import gname
from hwfont.shaping import shaper

TTF = OUTPUT / "HeliMatnHand.ttf"
pytestmark = pytest.mark.skipif(not TTF.exists(), reason="font not built yet")


@pytest.fixture(scope="module")
def font():
    return TTFont(str(TTF))


def _components(font, name):
    g = font["glyf"][name]
    return [c.glyphName for c in g.components] if g.isComposite() else []


def test_beh_family_shares_one_body(font):
    """بر and یر (and تر, نر, پر, ثر) use the identical initial body component; only marks differ."""
    names = [gname(ch, "init") for ch in "بیتنپث"]
    bodies = {_components(font, n)[0] for n in names}
    assert len(bodies) == 1 and next(iter(bodies)).startswith("body.BEH.init")
    marks = [tuple(_components(font, n)[1:]) for n in names]
    assert len(set(marks)) == len(marks)


def test_other_groups_share_bodies(font):
    for letters, form in (("جچحخ", "medi"), ("سش", "init"), ("رزژ", "fina"), ("صض", "isol"), ("وؤ", "fina"),
                          ("یئ", "fina")):
        bodies = {_components(font, gname(ch, form))[0] for ch in letters}
        assert len(bodies) == 1, (letters, form, bodies)


def test_kaf_round_before_alef_stem_elsewhere():
    sh = shaper(str(TTF))
    first = lambda t: [g.name for g in sh.shape_line(t) if g.cluster == 0][0]
    assert first("کا") != first("کب")
