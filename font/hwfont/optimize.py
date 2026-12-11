"""Harvest-only optimisation passes that produce version configs (choice + params)."""

from __future__ import annotations

import json

from . import WORK
from .harvest import load_library
from .select import Optimizer
from .split import split

SCALARS = ("pen_px", "smooth_sigma", "side_px", "join_flatten_px", "dot_scale", "bearing_gain",
           "bearing_offset", "connector_px", "space_px")

GRID = {
    "pen_px": [4.5, 5.0, 5.5, 6.0, 6.5],
    "smooth_sigma": [0.6, 1.2, 2.0, 3.0],
    "bearing_gain": [0.6, 0.8, 1.0, 1.2],
    "bearing_offset": [-2.0, -1.0, 0.0, 1.0, 2.0],
    "space_px": [10.0, 13.0, 16.0, 19.0, 22.0, 26.0],
    "join_flatten_px": [2.0, 5.0, 8.0],
    "dot_scale": [0.8, 1.0, 1.2],
    "connector_px": [2.0, 4.0, 7.0],
}


def tuning_samples(n=360, seed=3):
    import random
    harvest, _ = split()
    return random.Random(seed).sample(list(harvest), n)


def optimize(start: dict | None = None, sweeps=2, tune=True, K=8, out_name="opt", log=print, reselect=True,
             library="library"):
    import copy
    lib = load_library(library)
    P = copy.deepcopy(lib["params"])
    start = start or {}
    for k, v in start.get("params", {}).items():
        setattr(P, k, v)
    opt = Optimizer(P, library=library)
    try:
        samples = tuning_samples()
        choice = dict(start.get("choice", {}))
        log(f"start harvest-sim {opt.score(choice, samples):.4f}")
        if sweeps:
            choice, _ = opt.select(choice, K=K, sweeps=sweeps, log=log)
            log(f"after selection harvest-sim {opt.score(choice, samples):.4f}")
        if tune:
            opt.tune(choice, GRID, samples, log=log)
            if reselect:
                choice, _ = opt.select(choice, K=K, sweeps=1, log=log)
        final = opt.score(choice, samples)
        log(f"final harvest-sim {final:.4f}")
        cfg = {"choice": choice, "params": {k: getattr(opt.P, k) for k in SCALARS}, "library": library}
    finally:
        opt.close()
    (WORK / f"{out_name}.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1))
    return cfg, final
