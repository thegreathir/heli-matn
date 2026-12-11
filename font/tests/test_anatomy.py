import numpy as np

from hwfont.anatomy import _has_loop, teeth
from hwfont.segment import Candidate


def _cand(path, baseline=100.0):
    path = np.asarray(path, float)
    return Candidate("x.init", "t:1", "x", [path], path, None, None, baseline, 0.0, {"roles": ["body"]})


def test_loop_detection_small_loop():
    t = np.linspace(0, 2 * np.pi, 30)
    loop = np.c_[50 + 3 * np.cos(t), 95 + 3 * np.sin(t)]
    path = np.vstack([np.c_[np.linspace(70, 53, 10), np.full(10, 100)], loop, np.c_[np.linspace(50, 30, 10), np.full(10, 100)]])
    assert _has_loop(path)


def test_no_loop_for_tooth():
    up = np.c_[np.full(10, 50.0), np.linspace(100, 85, 10)]
    down = np.c_[np.linspace(50, 42, 10), np.linspace(85, 100, 10)]
    path = np.vstack([np.c_[np.linspace(70, 50, 10), np.full(10, 100.0)], up, down, np.c_[np.linspace(42, 30, 10), np.full(10, 100.0)]])
    assert not _has_loop(path)


def test_teeth_counter():
    x = np.linspace(100, 0, 200)
    one = np.c_[x, 100 - 10 * np.exp(-((x - 50) ** 2) / 20)]
    two = np.c_[x, 100 - 10 * np.exp(-((x - 30) ** 2) / 20) - 10 * np.exp(-((x - 70) ** 2) / 20)]
    assert teeth(_cand(one)) == 1
    assert teeth(_cand(two)) == 2
