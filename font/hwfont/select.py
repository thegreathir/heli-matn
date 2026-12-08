"""Iterative glyph-candidate selection and global parameter tuning."""

from __future__ import annotations

import random
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .data import load_samples, split
from .fastrender import render_keys, word_keys
from .harvest import load_library
from .metrics import compare
from .outline import Params, candidate_geometry

_STATE = {}


def _init(scale, params):
    lib = load_library()
    P = Params(**params)
    ss = {s.id: s for s in load_samples()}
    _STATE.update(lib=lib, P=P, ss=ss, imgs={}, keys={i: word_keys(s.meta) for i, s in ss.items()})


def _img(i):
    im = _STATE["imgs"].get(i)
    if im is None:
        im = _STATE["imgs"][i] = _STATE["ss"][i].image()
    return im


def _score_option(args):
    """Mean similarity of `words` when `key` uses candidate index `ci` on top of `choice`."""
    key, ci, choice, words, params = args
    lib, ss = _STATE["lib"], _STATE["ss"]
    P = Params(**params) if params else _STATE["P"]
    geoms = {k: candidate_geometry(lib["ranked"][k][choice.get(k, 0)], P) for k in _needed(words)}
    if key is not None:
        geoms[key] = candidate_geometry(lib["ranked"][key][ci], P)
    vals = [compare(_img(i), render_keys(_STATE["keys"][i], geoms, P))["similarity"] for i in words]
    return key, ci, float(np.mean(vals))


def _needed(words):
    ks = set()
    for i in words:
        ks.update(_STATE["keys"][i])
    return ks


def params_dict(P: Params):
    return {k: getattr(P, k) for k in ("scale", "pen_px", "smooth_sigma", "side_px", "join_flatten_px",
                                        "dot_scale", "bearing_gain", "bearing_offset", "connector_px")} | {
        "y_shift": dict(P.y_shift), "lsb": dict(P.lsb), "rsb": dict(P.rsb)}


class Optimizer:
    def __init__(self, P: Params, workers=24, seed=0):
        self.lib = load_library()
        self.P = P
        self.ss = {s.id: s for s in load_samples()}
        self.harvest_ids, self.hold_ids = split()
        self.keys = {i: word_keys(s.meta) for i, s in self.ss.items()}
        self.by_key = defaultdict(list)
        for i in self.harvest_ids:
            for k in set(self.keys[i]):
                self.by_key[k].append(i)
        self.rnd = random.Random(seed)
        self.pool = ProcessPoolExecutor(workers, initializer=_init, initargs=(P.scale, params_dict(P)))

    def close(self):
        self.pool.shutdown()

    def select(self, choice: dict, K=6, max_words=16, sweeps=1, log=print):
        """Coordinate descent: for each form, pick the candidate maximising similarity on
        harvest words containing it (excluding the competing candidates' source words)."""
        choice = dict(choice)
        keys = sorted(self.lib["ranked"], key=lambda k: -len(self.by_key.get(k, [])))
        params = params_dict(self.P)
        changed_total = 0
        for sweep in range(sweeps):
            jobs = []
            for k in keys:
                cands = self.lib["ranked"][k][:K]
                if len(cands) < 2:
                    continue
                srcs = {c.sample_id for c in cands}
                words = [i for i in self.by_key.get(k, []) if i not in srcs]
                if len(words) < 2:
                    continue
                words = self.rnd.sample(words, min(max_words, len(words)))
                for ci in range(len(cands)):
                    jobs.append((k, ci, choice, words, params))
            results = defaultdict(dict)
            for k, ci, v in self.pool.map(_score_option, jobs, chunksize=4):
                results[k][ci] = v
            changed = 0
            for k, opts in results.items():
                best = max(opts, key=opts.get)
                if best != choice.get(k, 0) and opts[best] > opts.get(choice.get(k, 0), -1) + 0.002:
                    choice[k] = best
                    changed += 1
            changed_total += changed
            log(f"  sweep {sweep + 1}: {changed} forms changed")
        return choice, changed_total

    def score(self, choice, ids, P: Params | None = None):
        params = params_dict(P or self.P)
        chunks = [ids[i::24] for i in range(24)]
        res = list(self.pool.map(_score_option, [(None, 0, choice, c, params) for c in chunks if c]))
        n = [len(c) for c in chunks if c]
        return float(sum(v * m for (_, _, v), m in zip(res, n)) / sum(n))

    def tune(self, choice, grid: dict, ids, log=print):
        """Greedy one-parameter-at-a-time search on similarity over `ids`."""
        best = self.score(choice, ids)
        for name, values in grid.items():
            cur = getattr(self.P, name)
            scores = {}
            for v in values:
                setattr(self.P, name, v)
                scores[v] = self.score(choice, ids)
            v_best = max(scores, key=scores.get)
            if scores[v_best] > best + 1e-4:
                best = scores[v_best]
                setattr(self.P, name, v_best)
            else:
                setattr(self.P, name, cur)
            log(f"  {name}: {getattr(self.P, name)} (sim {best:.4f}) tried {{{', '.join(f'{k}: {s:.4f}' for k, s in scores.items())}}}")
        return best
