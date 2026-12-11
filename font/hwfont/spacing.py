"""Tune the word-space width on multi-word harvest samples only (fast render, composed glyphs)."""

from __future__ import annotations

import copy
from multiprocessing import Pool

import numpy as np

from .build import fill_missing
from .compose import compose_all
from .data import by_key
from .fastrender import render
from .harvest import load_library
from .metrics import compare
from .split import split

_G: dict = {}


def _init(geoms):
    _G["geoms"] = geoms


def _job(args):
    space, keys, P = args
    P = copy.deepcopy(P)
    P.space_px = space
    vals = [compare(by_key()[k].image(), render(by_key()[k].text, _G["geoms"], P))["similarity"] for k in keys]
    return space, float(np.mean(vals))


def tune_space(cfg, grid=(13, 15, 17, 19, 21, 23, 25, 28), n=200, seed=1):
    lib = load_library(cfg.get("library", "library_r3"))
    P = copy.deepcopy(lib["params"])
    for k, v in cfg.get("params", {}).items():
        setattr(P, k, v)
    geoms, _ = compose_all(lib, P, cfg.get("body_choice"), cfg.get("mark_choice"), cfg.get("variants"))
    fill_missing(geoms)
    harvest, _ = split()
    multi = [k for k in harvest if " " in by_key()[k].text]
    rng = np.random.default_rng(seed)
    keys = list(rng.choice(multi, min(n, len(multi)), replace=False))
    chunks = [(s, keys[i::4], P) for s in grid for i in range(4)]
    with Pool(28, initializer=_init, initargs=(geoms,)) as p:
        res = p.map(_job, chunks)
    scores = {s: float(np.mean([v for ss, v in res if ss == s])) for s in grid}
    best = max(scores, key=scores.get)
    # also measure the real gaps between words in these samples for reference
    return best, scores, len(multi)
