import pytest

from hwfont import data, segment


@pytest.fixture(scope="module")
def samples():
    return {s.id: s for s in data.load_samples()}


def test_collection_complete_and_split(samples):
    assert len(samples) == 1100
    harvest, hold = data.split()
    assert len(hold) == 110 and len(harvest) == 990
    assert not set(harvest) & set(hold)


@pytest.mark.parametrize("pid,keys", [
    (1, ["ک.init", "ت.medi", "ا.fina", "ب.isol"]),
    (5, ["پ.init", "د.fina", "ر.isol"]),
    (8, ["ش.init", "ر.fina", "ا.isol", "ی.init", "ط.fina"]),
])
def test_units_match_metadata(samples, pid, keys):
    assert [u.key for u in segment.build_units(samples[pid].meta)] == keys


def test_lam_alef_is_a_unit(samples):
    s = next(s for s in samples.values() if "لا" in s.text)
    keys = [u.key for u in segment.build_units(s.meta)]
    assert any(k.startswith("لا.") for k in keys)


def test_every_word_segments(samples):
    for s in samples.values():
        cands = segment.segment(s)
        assert len(cands) == len(segment.build_units(s.meta))
        for c in cands:
            assert (c.entry is not None) == c.key.endswith((".medi", ".fina"))
            assert (c.exit is not None) == c.key.endswith((".init", ".medi"))
