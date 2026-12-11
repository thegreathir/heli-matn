from hwfont.charset import EXPECTED_DB_CHARSET
from hwfont.data import load_samples
from hwfont.textgen import MIXED, suites


def test_unseen_suites_disjoint_and_in_charset():
    prompts = {s.text for s in load_samples()}
    s = suites()
    assert [len(s[k]) for k in ("pseudo", "phrases", "sentences", "numeric")] == [80, 50, 20, 30]
    for name, texts in s.items():
        assert len(set(texts)) == len(texts)
        for t in texts:
            assert t not in prompts, (name, t)
            assert set(t) <= EXPECTED_DB_CHARSET, (name, t)


def test_mixed_needs_fallback():
    assert all(set(t) - EXPECTED_DB_CHARSET for t in MIXED)
