from hwfont.textnorm import normalize, score
from hwfont.shaping import bidi_runs


def test_normalize_variants():
    assert normalize("كتاب") == normalize("کتاب")
    assert normalize("علي") == normalize("علی")
    assert normalize("حتماً") == normalize("حتما")
    assert normalize("می‌روم", "drop") == "میروم"
    assert normalize("می‌روم", "space") == "می روم"


def test_score_exact_and_cer():
    m = score(["کتاب", "دست"], ["کتاب", "دسب"])
    assert m["exact"] == 0.5
    assert abs(m["cer"] - 1 / 7) < 1e-9


def test_bidi_runs():
    runs = bidi_runs("نسخه‌ی 2.5 روی iPad Pro اجرا")
    assert ("2.5", "ltr") in runs
    assert ("iPad Pro", "ltr") in runs
    assert runs[0][1] == "rtl"
