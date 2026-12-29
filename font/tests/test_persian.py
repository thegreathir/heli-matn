"""Regression proofs for the Persian join and positioning review."""

from io import BytesIO
from itertools import product

import numpy as np
import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from scipy.ndimage import label

from hwfont.audit_persian import ALPHABET, CONTROLS, SIZES, WORDS, pairs, scan
from hwfont.fidelity import Bodies
from hwfont.quality import tooth_profile
from hwfont.releases import internal_version, release_path
from hwfont.shaping import shaper


@pytest.fixture(params=["v100", "v101"])
def ttf(request):
    return release_path(request.param)


def shape(font, text, features=None):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    buf.language = "fa"
    hb.shape(font, buf, features or {})
    return [
        (font.glyph_to_string(i.codepoint), p.x_advance, p.x_offset, p.y_offset)
        for i, p in zip(buf.glyph_infos, buf.glyph_positions)
    ]


def test_version_and_web_font(ttf):
    assert internal_version("v99") == "6.99"
    assert internal_version("v100") == "7.00"
    expected = 7.01 if ttf == release_path("v101") else 7.00
    with TTFont(ttf.with_suffix(".woff2")) as web:
        assert web["name"].getDebugName(5) == f"Version {expected:.2f}"
        assert web["head"].fontRevision == pytest.approx(expected, abs=1e-5)
        web.flavor = None
        data = BytesIO()
        web.save(data)
    a, b = shaper(str(ttf)).hbfont, hb.Font(hb.Face(data.getvalue()))
    for text in WORDS + CONTROLS + pairs():
        assert shape(a, text) == shape(b, text), text


def test_kaf_heh_is_required_with_all_neighbors(ttf):
    font = shaper(str(ttf)).hbfont
    for a, b in product(["", "ـ", *ALPHABET], repeat=2):
        for kaf in ("ک", "ك"):
            text = a + kaf + "ه" + b
            for features in ({}, {"calt": False}):
                names = {g[0] for g in shape(font, text, features)}
                assert names & {
                    "ng.0613",
                    "ng.uni0640uni06A9uni0647uni0640",
                    "ng.uni06A9uni0647",
                    "ng.0602",
                    "ng.0274",
                }, text
    assert "ng.0477" in {g[0] for g in shape(font, "سکا")}
    assert "ng.0613" not in {g[0] for g in shape(font, "سک‌ه")}


@pytest.mark.parametrize("size", SIZES)
def test_joined_ink_and_zwnj(size, ttf):
    f = Bodies(ttf)
    # Includes detached kaf diagonals. The two sides of the ZWNJ stay apart.
    for word, expected in zip(WORDS, [1, 2, 1, 2, 1, 4, 1, 2], strict=True):
        mask = np.asarray(f.render(word, size / 1000)) < 128
        assert label(mask, np.ones((3, 3)))[1] == expected, word
    assert not list(scan(ttf, WORDS + CONTROLS, size))
    for a, b in [
        ("عجیبی", "غچیپی"),
        ("شفته", "سقیه"),
        ("نکنم", "بکیم"),
        ("سکه", "شکه"),
    ]:
        np.testing.assert_array_equal(
            f.render(a, size / 1000), f.render(b, size / 1000)
        )


def test_non_joiner_preserves_break_and_uses_local_clearance(ttf):
    font = shaper(str(ttf)).hbfont
    for text in ("این‌که", "آن‌که", "من‌که", "این‌گونه"):
        run = shape(font, text)
        assert ("space", 0, 0, 0) in run
        assert sum(g[1] for g in run) > sum(
            g[1] for g in shape(font, text, {"dist": False})
        )
        assert all(g[1] == 0 for g in run if g[0].startswith("mark."))
    # Keep the adjustments internal to each word on both sides of a space.
    assert shape(font, "این که") == shape(font, "که") + shape(font, " ") + shape(
        font, "این"
    )
    assert shape(font, "این‌که")[0][1] > shape(font, "که")[0][1]
    assert shape(font, "اینکه") != shape(font, "این‌که")


def test_recut_tooth_counts(ttf):
    f = shaper(str(ttf))
    # Sin has three rises, feh one loop, the shared medial tooth one.
    for bid, n in [
        ("ng.0188", 5),
        ("ng.0368", 2),
        ("ng.0051", 3),
        ("ng.0493", 4),
        ("ng.0357", 2),
    ]:
        assert len(tooth_profile(f, bid)) == n
    assert not list(scan(ttf, pairs(), 24))


def test_bowl_clearance_only_before_deep_returns(ttf):
    font = shaper(str(ttf)).hbfont

    def yeh(text):
        return next(
            y for name, _, _, y in shape(font, text) if name == "mark.uni06CC.medi"
        )

    assert yeh("لیگ") > -200
    assert yeh("لیج") < yeh("لیگ") - 400
    for size in SIZES:
        assert not list(scan(ttf, ["لیگ", "لیج", "لیع", "چیچر", "خیچر"], size))


def test_return_clearance_and_ligature_mark_variants(ttf):
    probes = [
        "ب\u200cکج",
        "غ\u200cکن",
        "م\u200cیآ",
        "بخ\u200cؤ",
        "پلأک",
        "هشت\u200cتایی",
        "اشباح",
        "تأثیرگذار",
        "تأثتژ",
        "تمثثل",
    ]
    for size in SIZES:
        assert not list(scan(ttf, probes, size))


@pytest.mark.parametrize("size", SIZES)
def test_approved_drawings_and_compact_twins(size):
    old, new = [shaper(str(release_path(v))) for v in ("v100", "v101")]
    for word in ["عجیبی", "عجیبه", "شفته", "سکه"]:
        assert shape(old.hbfont, word) == shape(new.hbfont, word)
    from hwfont.shaping import StackRenderer

    renderers = [StackRenderer(release_path(v)) for v in ("v100", "v101")]
    for word in ["عجیبی", "عجیبه", "شفته", "سکه"]:
        np.testing.assert_array_equal(*(r.render(word, size / 1000) for r in renderers))
    f = Bodies(release_path("v101"))
    for a, b in product("نبیپتث", repeat=2):
        for pattern, reference in [("{}ک{}م", "نکنم"), ("ح{}{}بی", "حبیبی")]:
            np.testing.assert_array_equal(
                f.render(pattern.format(a, b), size / 1000),
                f.render(reference, size / 1000),
            )


def test_connected_width_at_capture_scale():
    from hwfont.shaping import StackRenderer

    r = StackRenderer(release_path("v101"))
    for word, low, high in [("نکنم", 62, 72), ("همین", 93, 98), ("بشکنم", 100, 110)]:
        mask = np.asarray(r.render(word, 1 / 27.44247371371634)) < 160
        regions, _ = label(mask, np.ones((3, 3)))
        body = np.argmax(np.bincount(regions.ravel())[1:]) + 1
        assert low <= np.ptp(np.where(regions == body)[1]) + 1 <= high


def test_hem_before_tooth_keeps_rounded_mim():
    """Keep the rounded mim head in همـ before a medial tooth (no extra tooth in همیشه)."""
    ttf = release_path("v101")
    f = shaper(str(ttf))
    assert tooth_profile(f, "ng.0579.ctx51") == tooth_profile(f, "ng.0579")
    with TTFont(ttf) as font:
        base, alt = font["glyf"]["ng.0579"], font["glyf"]["ng.0579.ctx51"]
        assert (alt.yMin, alt.yMax) == (base.yMin, base.yMax)
    bodies = [
        name
        for name, *_ in reversed(shape(f.hbfont, "همیشه"))
        if not name.startswith("mark.")
    ]
    assert bodies == ["ng.0579.ctx51", "body.BEH.medi", "ng.0493"]
    assert [len(tooth_profile(f, gid)) for gid in bodies] == [2, 1, 4]
    words = ["همیشه", "همین", "همیشه‌سبز", "همبستگی", "همنشین", "همپیمان", "همین‌طور"]
    for word in words:
        assert "ng.0579.ctx51" in {g[0] for g in shape(f.hbfont, word)}
    for size in SIZES:
        assert not list(scan(ttf, words, size))


def test_connected_tooth_preserved_across_finals_and_contexts():
    """Connected ی/ب/ت/ن must keep a visible tooth before ن، ف، و and final ب/ت."""
    from scipy.signal import find_peaks

    ttf = release_path("v101")
    f = shaper(str(ttf))
    bod = Bodies(ttf)

    def body_peaks(text):
        arr = np.asarray(bod.render(text, 0.160, pad=20)) < 128
        cols = np.where(arr.any(0))[0]
        arr = arr[:, cols[0] : cols[-1] + 1]
        h = arr.shape[0]
        height = h - np.where(arr.any(0), arr.argmax(0), h)
        peaks, _ = find_peaks(np.r_[-1000, height, -1000], prominence=10, distance=18)
        return [int(height[x - 1]) for x in peaks]

    # Single-glyph peak counts for recut BEH.medi + final joins and contextual alternates.
    assert len(tooth_profile(f, "ng.0359")) == 3
    yen_ctx = next(
        name for name, *_ in shape(f.hbfont, "همین") if name.startswith("ng.0359.ctx")
    )
    assert len(tooth_profile(f, yen_ctx)) == 3
    assert len(tooth_profile(f, "ng.0351")) == 2
    assert len(tooth_profile(f, "ng.0128")) == 3
    behf_ctx = next(
        name
        for name, *_ in shape(f.hbfont, "عیب")
        if name.startswith("body.BEHF.fina.ctx")
    )
    assert len(tooth_profile(f, behf_ctx)) == 2

    # Differential check: inserting connected ی adds a peak (never swallowed).
    for without_yeh, with_yeh in [
        ("همن", "همین"),
        ("ماشن", "ماشین"),
        ("دلنشن", "دلنشین"),
        ("سمن", "سمین"),
        ("لطف", "لطیف"),
        ("سف", "سیف"),
        ("شوه", "شیوه"),
        ("سمو", "سمیو"),
        ("عب", "عیب"),
        ("ببب", "ببیب"),
    ]:
        assert len(body_peaks(with_yeh)) > len(body_peaks(without_yeh)), (
            without_yeh,
            with_yeh,
        )
    probes = [
        "همین",
        "همین‌طور",
        "ماشین",
        "دلنشین",
        "سمین",
        "لطیف",
        "سیف",
        "شیوه",
        "سمیو",
        "عیب",
        "ببیب",
        "کیلو",
    ]
    for size in SIZES:
        assert not list(scan(ttf, probes, size))
