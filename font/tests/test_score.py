import pytest

from hwfont.ocr.score import character_error_rate as cer, summarize


def test_persian_spelling_variants():
    assert cer("لذت‌بخش", "لذت بخش") == 0
    assert cer("یک ۱۲۳", "ﻳَـك ١٢٣") == 0
    assert cer("آهنگ", "ا\u0653هنگ") == 0


def test_counts_edits():
    assert cer("کتاب", "کباب") == 0.25
    assert cer("کتاب", "کتاب!") == 0.25
    assert cer("کتاب", "") == 1
    assert cer("کتاب", "کتاب کتاب!") == 1.25


def test_empty_reference_invalid():
    with pytest.raises(ValueError):
        cer(" \u200c ", "کتاب")


def test_summary_space_and_words():
    s = summarize([("رفت و آمد", "رفت وآمد"), ("کتاب", "کتاب")])
    assert s["cer"] == 0 and s["exact"] == 1.0
    assert s["space_cer"] > 0 and s["wer"] > 0
