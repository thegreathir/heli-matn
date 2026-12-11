"""Round-4 selection passes on harvest data (fast renderer = the font's own resolver)."""

from __future__ import annotations

import copy
import json
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

from . import WORK, font2
from .context import CLASS_OF, side
from .data import by_key
from .harvest import load_library
from .metrics import compare
from .split import split

_G: dict = {}


def _init(M):
    _G["M"] = M


def _sim(M, keys):
    return float(np.mean([compare(by_key()[k].image(), font2.render(by_key()[k].text, M))["similarity"] for k in keys]))


def _variant_job(args):
    vk, keys = args
    M = _G["M"]
    base = copy.copy(M)
    base.variants = {}
    test = copy.copy(M)
    test.variants = {vk: M.variants[vk]}
    return vk, _sim(base, keys), _sim(test, keys), len(keys)


def candidate_variant_list(lib, cfg, min_n=8):
    allc = lib["all"]
    counts = defaultdict(int)
    for key, cs in allc.items():
        g = font2.group_of(key)
        s = side(g.rsplit(".", 1)[1])
        if not s:
            continue
        for c in cs:
            cls = CLASS_OF.get((c.info.get(s) or " ")[0])
            if cls:
                counts[(g, cls)] += 1
    return [list(k) for k, n in counts.items() if n >= min_n]


def select_variants(cfg, min_gain=0.003, max_samples=30, log=print):
    lib = load_library(cfg.get("library", "library_r3"))
    cands = candidate_variant_list(lib, cfg)
    full_cfg = {**cfg, "variants": cands}
    M, P = font2.model_from_cfg(full_cfg, lib)
    harvest, _ = split()
    occ = defaultdict(list)
    for k in harvest:
        units, toks = font2.tokens(by_key()[k].text, M)
        for t, tok in enumerate(toks):
            if tok["kind"] != "single":
                continue
            s = side(tok["group"].rsplit(".", 1)[1])
            nb = None
            if s == "next" and t + 1 < len(toks) and toks[t + 1]["kind"] != "other":
                nb = units[toks[t + 1]["units"][0]].text
            elif s == "prev" and t > 0 and toks[t - 1]["kind"] != "other":
                nb = units[toks[t - 1]["units"][-1]].text
            cls = CLASS_OF.get(nb[0]) if nb else None
            if cls and (tok["group"], cls) in M.variants:
                occ[(tok["group"], cls)].append(k)
    rng = np.random.default_rng(0)
    jobs = []
    for vk in M.variants:
        ks = sorted(set(occ.get(vk, [])))
        if len(ks) < 5:
            continue
        if len(ks) > max_samples:
            ks = list(rng.choice(ks, max_samples, replace=False))
        jobs.append((vk, ks))
    with Pool(28, initializer=_init, initargs=(M,)) as p:
        res = p.map(_variant_job, jobs, chunksize=1)
    acc, rep = [], {}
    for vk, a, b, n in sorted(res, key=lambda r: r[1] - r[2]):
        ok = b - a > min_gain
        rep[f"{vk[0]}@{vk[1]}"] = {"base": round(a, 4), "variant": round(b, 4), "gain": round(b - a, 4), "n": n,
                                   "accepted": ok}
        if ok:
            acc.append(list(vk))
    log(f"{len(acc)} of {len(res)} tested variants accepted ({len(cands)} candidates)")
    (WORK / "variant_report_r4.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    return acc, rep


def _ngram_topk(args):
    from .anatomy import rank as _rank
    from .outline import candidate_geometry as _cg
    key, runs, P, alef_px, K, max_pool = args
    pseudos = [font2.ngram_pseudo(r, alef_px) for r in runs]
    ranked, _ = _rank(pseudos, lambda c: _cg(c, P).strokes, alef_px=alef_px, splitter=font2._all_body,
                      sig_fn=lambda c: c.info["sig"], max_pool=max_pool)
    out = []
    for c in ranked[:K]:
        out.append(font2.ngram_body(c, runs[next(i for i, q in enumerate(pseudos) if q is c)], P, "", key))
    return key, out


def _ngram_eval(args):
    key, options, keys = args
    M = _G["M"]
    bid = M.ngrams[key]
    scores = []
    for b in options:
        b.id = bid
        old = M.bodies[bid]
        M.bodies[bid] = b
        scores.append(_sim(M, keys))
        M.bodies[bid] = old
    return key, scores


def refine_ngrams(cfg, K=3, max_samples=12, min_gain=0.002, log=print):
    """Choose, per n-gram, among its top-K instances by fast-render similarity on harvest words using it."""
    lib = load_library(cfg.get("library", "library_r3"))
    M, P = font2.model_from_cfg(cfg, lib)
    inst = font2.ngram_instances(lib["all"], cfg.get("ngram_max_n", font2.MAX_N))
    jobs = [(key, inst[key], P, lib["alef_px"], K, cfg.get("ngram_pool", 80)) for key in M.ngrams]
    with Pool(28) as p:
        options = dict(p.map(_ngram_topk, jobs, chunksize=2))
    harvest, _ = split()
    use = defaultdict(list)
    for k in harvest:
        units, toks = font2.tokens(by_key()[k].text, M)
        for t in toks:
            if t["kind"] == "body" and t["id"].startswith("ng."):
                use[t["id"]].append(k)
    inv = {bid: key for key, bid in M.ngrams.items()}
    rng = np.random.default_rng(1)
    ejobs = []
    for bid, ks in use.items():
        ks = sorted(set(ks))
        if len(ks) > max_samples:
            ks = list(rng.choice(ks, max_samples, replace=False))
        key = inv[bid]
        if len(options.get(key, [])) > 1 and len(ks) >= 2:
            ejobs.append((key, options[key], ks))
    with Pool(28, initializer=_init, initargs=(M,)) as p:
        res = p.map(_ngram_eval, ejobs, chunksize=2)
    choice, changed = dict(cfg.get("ngram_choice") or {}), 0
    for key, scores in res:
        best = int(np.argmax(scores))
        if best != 0 and scores[best] > scores[0] + min_gain:
            choice["|".join(key)] = best
            changed += 1
    log(f"n-gram refinement: {changed} of {len(res)} n-grams switched to another instance")
    return choice, changed, len(res)


def _sim_job(keys):
    return [compare(by_key()[k].image(), font2.render(by_key()[k].text, _G["M"]))["similarity"] for k in keys]


def harvest_similarity(M, keys, workers=28):
    chunks = [keys[i::workers] for i in range(workers)]
    with Pool(workers, initializer=_init, initargs=(M,)) as p:
        vals = [v for r in p.map(_sim_job, [c for c in chunks if c]) for v in r]
    return float(np.mean(vals))


def tune4(cfg, grid=None, n=300, seed=4, log=print):
    """Greedy one-parameter-at-a-time tuning of global geometry on harvest samples (model rebuilt per value)."""
    grid = grid or {"bearing_offset": [-1.0, 0.0, 1.0, 2.0], "bearing_gain": [0.8, 1.0, 1.2],
                    "smooth_sigma": [0.6, 1.0], "connector_px": [4.0, 7.0]}
    lib = load_library(cfg.get("library", "library_r3"))
    harvest, _ = split()
    keys = list(np.random.default_rng(seed).choice(list(harvest), n, replace=False))
    cfg = copy.deepcopy(cfg)
    M, _ = font2.model_from_cfg(cfg, lib)
    best = harvest_similarity(M, keys)
    log(f"start {best:.4f}")
    for name, values in grid.items():
        cur = cfg["params"].get(name)
        scores = {}
        for v in values:
            if v == cur:
                scores[v] = best
                continue
            c2 = copy.deepcopy(cfg)
            c2["params"][name] = v
            M2, _ = font2.model_from_cfg(c2, lib)
            scores[v] = harvest_similarity(M2, keys)
        vb = max(scores, key=scores.get)
        if scores[vb] > best + 1e-4:
            best = scores[vb]
            cfg["params"][name] = vb
        log(f"  {name}: {cfg['params'].get(name)} ({best:.4f}) tried " +
            ", ".join(f"{k}:{s:.4f}" for k, s in scores.items()))
    return cfg, best
