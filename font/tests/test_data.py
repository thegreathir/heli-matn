from collections import Counter

from hwfont.charset import EXPECTED_DB_CHARSET, all_aliases, db_charset, font_codepoints
from hwfont.data import load_dataset, load_samples, prompts
from hwfont.split import split
from hwfont.units import build_units, contextual_forms, keys


def test_both_databases_verified():
    assert prompts("v1")[0].startswith("sha256-6ded9a4d")
    assert prompts("v2")[0].startswith("sha256-964e321d")
    assert len(load_dataset("v1")) == 1100 and len(load_dataset("v2")) == 1100
    ks = [s.key for s in load_samples()]
    assert len(ks) == len(set(ks)) == 2200


def test_charset_and_aliases():
    assert db_charset() == EXPECTED_DB_CHARSET and len(EXPECTED_DB_CHARSET) == 57
    al = all_aliases()
    assert not set(al) & EXPECTED_DB_CHARSET
    assert len(font_codepoints()) == 57 + len(al) == 215
    assert al["\u064a"] == "ی" and al["\u0643"] == "ک"
    assert "٤" not in al and "\u0629" not in al and "\u0625" not in al


def test_forms_match_metadata():
    fm = {"isolated": "isol", "initial": "init", "medial": "medi", "final": "fina"}
    for s in load_samples():
        f = contextual_forms(s.text)
        for c in prompts(s.dataset)[1][s.id]["characters"]:
            if c["role"] == "base" and c.get("contextual_form") in fm:
                assert f[c["index"]] == fm[c["contextual_form"]], (s.key, s.text)


def test_units():
    assert keys("کتاب") == ["ک.init", "ت.medi", "ا.fina", "ب.isol"]
    assert keys("سلام") == ["س.init", "لا.fina", "م.isol"]
    assert keys("لطفاً") == ["ل.init", "ط.medi", "ف.medi", "اً.fina"]
    assert keys("۱۲٫۵٪") == ["۱.isol", "۲.isol", "٫.isol", "۵.isol", "٪.isol"]
    u = build_units("خیلـــی خوب")
    assert [x.key for x in u][:4] == ["خ.init", "ی.medi", "ل.medi", "ـ.medi"]
    assert u[-1].word == 1


def test_split_disjoint_and_covering():
    harvest, hold = split()
    assert len(hold) == 220 and not set(harvest) & set(hold)
    assert sum(k.startswith("v1") for k in hold) == 110
    by = {s.key: s for s in load_samples()}
    c = Counter(k for h in harvest for k in set(keys(by[h].text)))
    allk = {k for s in load_samples() for k in keys(s.text)}
    assert all(c[k] >= 1 for k in allk)
    cats = {by[h].category for h in hold if h.startswith("v2")}
    assert len(cats) >= 6
