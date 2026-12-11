"""Glyph-candidate selection and global parameter tuning on the HARVEST split only.

Coordinate descent: for each form, try its top-K ranked candidates and keep the
one that maximises mean visual similarity of harvest samples containing the
form (the candidates' own source samples are excluded, so a candidate is never
judged on the word it was cut from). Held-out samples are never touched here.
"""

from __future__ import annotations

import copy
import random
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .build import fill_missing
from .data import by_key
from .fastrender import render
from .harvest import load_library
from .metrics import compare
from .outline import Params, candidate_geometry
from .split import split
from .units import keys as unit_keys

_S: dict = {}


def _init(name="library"):
    _S["lib"] = load_library(name)
    _S["imgs"] = {}
    _S["geo"] = {}


def _img(k):
    im = _S["imgs"].get(k)
    if im is None:
        im = _S["imgs"][k] = by_key()[k].image()
    return im


def _geom(key, ci, P, pkey):
    ck = (key, ci, pkey)
    g = _S["geo"].get(ck)
    if g is None:
        cands = _S["lib"]["ranked"][key]
        g = _S["geo"][ck] = candidate_geometry(cands[min(ci, len(cands) - 1)], P)
    return g


def _pkey(P):
    return (P.pen_px, P.smooth_sigma, P.side_px, P.join_flatten_px, P.dot_scale, P.bearing_gain,
            P.bearing_offset, P.connector_px, P.space_px, P.scale)


def _score(args):
    key, ci, choice, samples, P = args
    pk = _pkey(P)
    if len(_S["geo"]) > 20000:
        _S["geo"].clear()
    geoms = {k: _geom(k, choice.get(k, 0), P, pk) for k in _S["lib"]["ranked"]}
    if key is not None:
        geoms[key] = _geom(key, ci, P, pk)
    fill_missing(geoms)
    vals = [compare(_img(s), render(by_key()[s].text, geoms, P))["similarity"] for s in samples]
    return key, ci, float(np.mean(vals)), len(vals)


class Optimizer:
    def __init__(self, P: Params, workers=28, seed=0, library="library"):
        self.lib = load_library(library)
        self.P = copy.deepcopy(P)
        self.harvest, _ = split()
        self.by_form = defaultdict(list)
        for k in self.harvest:
            for f in set(unit_keys(by_key()[k].text)):
                self.by_form[f].append(k)
        self.rnd = random.Random(seed)
        self.pool = ProcessPoolExecutor(workers, initializer=_init, initargs=(library,))

    def close(self):
        self.pool.shutdown()

    def select(self, choice, K=8, max_samples=14, sweeps=1, log=print):
        choice = dict(choice)
        forms = sorted(self.lib["ranked"], key=lambda k: -len(self.by_form.get(k, [])))
        changed_total = 0
        for sweep in range(sweeps):
            jobs = []
            for k in forms:
                cands = self.lib["ranked"][k][:K]
                if len(cands) < 2:
                    continue
                srcs = {c.sample for c in cands}
                ss = [s for s in self.by_form.get(k, []) if s not in srcs]
                if len(ss) < 2:
                    continue
                ss = self.rnd.sample(ss, min(max_samples, len(ss)))
                for ci in range(len(cands)):
                    jobs.append((k, ci, choice, ss, self.P))
            res = defaultdict(dict)
            for k, ci, v, _ in self.pool.map(_score, jobs, chunksize=4):
                res[k][ci] = v
            changed = 0
            for k, opts in res.items():
                best = max(opts, key=opts.get)
                cur = choice.get(k, 0)
                if best != cur and opts[best] > opts.get(cur, -1) + 0.002:
                    choice[k] = best
                    changed += 1
            changed_total += changed
            log(f"  selection sweep {sweep + 1}: {changed} forms changed")
        return choice, changed_total

    def propose(self, choice, K=8, max_samples=14):
        """Visual score of every top-K candidate per form: {form: {ci: sim}}."""
        jobs = []
        for k in sorted(self.lib["ranked"]):
            cands = self.lib["ranked"][k][:K]
            if len(cands) < 2:
                continue
            srcs = {c.sample for c in cands}
            ss = [s for s in self.by_form.get(k, []) if s not in srcs]
            if len(ss) < 2:
                continue
            ss = self.rnd.sample(ss, min(max_samples, len(ss)))
            for ci in sorted(set(range(len(cands))) | {choice.get(k, 0)}):
                jobs.append((k, ci, choice, ss, self.P))
        res = defaultdict(dict)
        for k, ci, v, _ in self.pool.map(_score, jobs, chunksize=4):
            res[k][ci] = v
        return res

    def score(self, choice, samples, P=None):
        P = P or self.P
        chunks = [samples[i::28] for i in range(28)]
        out = list(self.pool.map(_score, [(None, 0, choice, c, P) for c in chunks if c]))
        return float(sum(v * n for _, _, v, n in out) / sum(n for *_, n in out))

    def tune(self, choice, grid, samples, log=print):
        best = self.score(choice, samples)
        for name, values in grid.items():
            cur = getattr(self.P, name)
            scores = {}
            for v in values:
                setattr(self.P, name, v)
                scores[v] = self.score(choice, samples)
            vb = max(scores, key=scores.get)
            if scores[vb] > best + 1e-4:
                best = scores[vb]
                setattr(self.P, name, vb)
            else:
                setattr(self.P, name, cur)
            log(f"  tune {name} -> {getattr(self.P, name)} (sim {best:.4f}); tried "
                + ", ".join(f"{k}:{s:.4f}" for k, s in scores.items()))
        return best
