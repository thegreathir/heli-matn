"""Accept contextual body variants only when they improve similarity on harvest samples of that context."""

from __future__ import annotations

import copy
import json
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

from . import WORK
from .build import fill_missing
from .compose import compose_all, group_of
from .context import neighbour_class, side
from .data import by_key
from .fastrender import render
from .harvest import load_library
from .metrics import compare
from .split import split
from .units import build_units

_G: dict = {}


def _init(base, full):
    _G["base"], _G["full"] = base, full


def _job(args):
    vid, keys, samples, P = args
    base = _G["base"]
    with_v = dict(base)
    for k in keys:
        with_v[k] = _G["full"][k]
    a, b = [], []
    for s in samples:
        smp = by_key()[s]
        img = smp.image()
        a.append(compare(img, render(smp.text, base, P))["similarity"])
        b.append(compare(img, render(smp.text, with_v, P))["similarity"])
    return vid, float(np.mean(a)), float(np.mean(b)), len(samples)


def select_variants(cfg, min_gain=0.003, max_samples=30, log=print):
    lib = load_library(cfg.get("library", "library_r3"))
    P = copy.deepcopy(lib["params"])
    for k, v in cfg.get("params", {}).items():
        setattr(P, k, v)
    base, _ = compose_all(lib, P, cfg.get("body_choice"), cfg.get("mark_choice"))
    full, rep = compose_all(lib, P, cfg.get("body_choice"), cfg.get("mark_choice"), "auto")
    fill_missing(base)
    variant_keys = defaultdict(list)
    for k in full:
        if "@" in k:
            b, cls = k.split("@")
            variant_keys[(group_of(b), cls)].append(k)
    harvest, _ = split()
    occ = defaultdict(list)
    for s in harvest:
        units = build_units(by_key()[s].text)
        for i, u in enumerate(units):
            sd = side(u.form)
            if not sd:
                continue
            j = i + 1 if sd == "next" else i - 1
            if 0 <= j < len(units) and units[j].comp == u.comp:
                cls = neighbour_class(units[j].text)
                if cls:
                    occ[(group_of(u.key), cls)].append(s)
    rng = np.random.default_rng(0)
    jobs = []
    for vid, keys in variant_keys.items():
        ss = sorted(set(occ.get(vid, [])))
        if len(ss) < 5:
            continue
        if len(ss) > max_samples:
            ss = list(rng.choice(ss, max_samples, replace=False))
        jobs.append((vid, keys, ss, P))
    with Pool(28, initializer=_init, initargs=(base, full)) as p:
        res = p.map(_job, jobs, chunksize=1)
    accepted, report = [], {}
    for vid, a, b, n in sorted(res, key=lambda r: r[1] - r[2]):
        ok = b - a > min_gain
        report[f"{vid[0]}@{vid[1]}"] = {"base": round(a, 4), "variant": round(b, 4), "gain": round(b - a, 4),
                                       "n": n, "accepted": ok, **rep["variants"].get(f"{vid[0]}@{vid[1]}", {})}
        if ok:
            accepted.append(list(vid))
    log(f"{len(accepted)} of {len(res)} variants accepted")
    (WORK / "variant_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=float))
    return accepted, report
