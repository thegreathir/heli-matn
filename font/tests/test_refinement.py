"""v99 geometry, reproducibility of the evaluation and the visual-only CLI."""

import json
from collections import Counter
from inspect import signature

import numpy as np
import pytest
from scipy.ndimage import binary_fill_holes, label

from hwfont import iterate
from hwfont.comparison import ROOT, examples, sample
from hwfont.data import by_key
from hwfont.releases import release_path
from hwfont.review import mark_overlaps
from hwfont.shaping import StackRenderer
from hwfont.split import split


def candidate():
    return release_path("v99")


def test_sample_is_frozen_and_stratified():
    frozen = json.loads((ROOT / "random.json").read_text())
    selected = sample(frozen["seed"])
    assert selected == frozen["keys"]
    assert set(selected) <= set(split()[1])
    assert Counter(k[:2] for k in selected) == {"v1": 20, "v2": 20}
    assert {by_key()[k].category for k in selected} == {
        by_key()[k].category for k in split()[1]
    }
    keys, unseen = examples()
    assert len(set(keys)) == 75 and len(set(unseen)) == 15
    assert set(unseen).isdisjoint(s.text for s in by_key().values())


def test_default_version_is_visual_only(monkeypatch):
    from hwfont.__main__ import main

    assert signature(iterate.run_version).parameters["ocr"].default is False
    calls = []

    def run(*args, **kw):
        calls.append(kw["ocr"])
        return {}

    monkeypatch.setattr(iterate, "run_version", run)
    monkeypatch.setattr("sys.argv", ["hwfont", "version", "v99"])
    main()
    assert calls == [False]


@pytest.mark.parametrize(
    "text,components,holes",
    [
        ("هما", 1, 3),
        ("کما", 2, 1),
        ("دو", 2, 1),
        ("ای", 2, 0),
        ("رای", 3, 0),
        ("حج", 2, 1),
        ("حجج", 3, 1),
        ("تاریخ", 6, 0),
        ("چرخ", 5, 1),
        ("بچرخ", 5, 0),
        ("مجهز", 3, 4),
        ("تصحیح", 3, 3),
        ("عشقم", 3, 2),
    ],
)
def test_heads_and_separate_strokes(text, components, holes):
    ink = np.asarray(StackRenderer(candidate()).render(text, 0.08)) < 128
    assert label(ink, np.ones((3, 3)))[1] == components
    regions, _ = label(binary_fill_holes(ink) & ~ink)
    # Ignore isolated one- or two-pixel raster gaps at 80 ppem.
    assert sum(np.bincount(regions.ravel())[1:] >= 3) == holes


@pytest.mark.parametrize("size", [16, 20, 32, 40, 55, 80])
def test_harvest_mark_clearance(size):
    keys = split()[0]
    from hwfont.comparison import CONTRASTS, stimuli

    texts = (
        [by_key()[k].text for k in keys]
        + CONTRASTS
        + [t for group in stimuli().values() for t in group]
    )
    assert not [
        t for t, hits in zip(texts, mark_overlaps(candidate(), texts, size)) if hits
    ]


def test_unaffected_contexts_retain_their_marks():
    for word in ("تگتس", "ترمثض", "ترزظظ", "کثر", "غبس"):
        old, new = [
            np.array(StackRenderer(path).render(word, 0.04), dtype=int)
            for path in (release_path("v43"), candidate())
        ]
        np.testing.assert_allclose(old, new, atol=3, rtol=0)


def test_repeat_advance_breaks_at_spaces():
    hb = StackRenderer(candidate())
    glyphs = sorted(hb.shape_line("تـــا بـه"), key=lambda g: g.cluster)
    run = [g for g in glyphs if g.name.startswith("uni0640")]
    assert [g.name for g in run] == [
        "uni0640",
        "uni0640.repeat",
        "uni0640.repeat",
        "uni0640",
    ]
    assert 0 < run[1].advance == run[2].advance < run[0].advance == run[3].advance
    ink = np.asarray(hb.render("تـــا", 0.08)) < 128
    assert label(ink, np.ones((3, 3)))[1] == 2


def test_body_rendering_removes_only_marks():
    from hwfont.fidelity import Bodies

    renderer = Bodies(candidate())
    for pair in [("تژ", "بر"), ("چرخ", "جرح"), ("نگین", "بگین")]:
        a, b = [np.asarray(renderer.render(t, 0.08)) for t in pair]
        np.testing.assert_array_equal(a, b)
    for text in ("آ", "ک", "گ", "۱۲۳", "۳٫۵"):
        np.testing.assert_array_equal(
            renderer.render(text, 0.08), StackRenderer(candidate()).render(text, 0.08)
        )


def test_special_zhe_anchor_preserves_ordinary_ra_and_ze():
    hb = StackRenderer(candidate())
    old = StackRenderer(release_path("v43"))
    for t in ["تر", "تز"]:
        assert [(g.name, g.x_offset, g.y_offset) for g in hb.shape_line(t)] == [
            (g.name, g.x_offset, g.y_offset) for g in old.shape_line(t)
        ]
    assert (
        next(g.y_offset for g in hb.shape_line("تژ") if g.name == "mark.uni0698.fina")
        > 400
    )
