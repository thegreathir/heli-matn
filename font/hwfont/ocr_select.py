"""OCR-guided candidate refinement for the forms the judge struggles with most."""

from __future__ import annotations

import random
from collections import defaultdict

import numpy as np

from .build import key_split
from .data import load_samples, split
from .fastrender import render_keys, word_keys
from .harvest import load_library
from .judge import engine
from .metrics import compare
from .outline import candidate_geometry
from .shaping import Shaper
from .textnorm import levenshtein, normalize


def name_to_key(name: str):
    if name.startswith(("vz.", ".notdef", "space", "uni200C", "uni0640")):
        return None
    base, _, form = name.partition(".")
    chars = "".join(chr(int(p[3:], 16)) for p in base.split("_"))
    return f"{chars}.{form or 'isol'}"


def text_keys(shaper: Shaper, text):
    return [k for k in (name_to_key(g.name) for g in shaper.shape(text)) if k]


def cer1(ref, hyp):
    r, h = normalize(ref, "drop"), normalize(hyp, "drop")
    return levenshtein(r, h) / max(1, len(r))


def weak_forms(ocr_res: dict, shaper: Shaper, top=15, min_n=3):
    """Forms whose strings get a higher judge CER than the overall font CER."""
    per = defaultdict(list)
    allc = []
    for suite in ("db_holdout", "pseudo", "phrases"):
        for r in ocr_res[suite]["rows"]:
            c = cer1(r["ref"], r["hyp"])
            allc.append(c)
            for k in set(text_keys(shaper, r["ref"])):
                per[k].append(c)
    base = float(np.mean(allc))
    ranked = sorted(((np.mean(v) - base, k, len(v)) for k, v in per.items() if len(v) >= min_n), reverse=True)
    return [(k, d, n) for d, k, n in ranked[:top]], base


def refine(choice: dict, P, keys, K=4, n_words=8, alpha=0.6, seed=0, log=print):
    """For each weak key try its top-K candidates; score = alpha*(1-CER) + (1-alpha)*similarity."""
    lib = load_library()
    ss = {s.id: s for s in load_samples()}
    harvest_ids, _ = split()
    wk = {i: word_keys(ss[i].meta) for i in harvest_ids}
    rnd = random.Random(seed)
    e = engine()
    choice = dict(choice)
    report = {}
    for key in keys:
        cands = lib["ranked"].get(key, [])[:K]
        if len(cands) < 2:
            continue
        srcs = {c.sample_id for c in cands}
        words = [i for i in harvest_ids if key in wk[i] and i not in srcs]
        if len(words) < 2:
            continue
        words = rnd.sample(words, min(n_words, len(words)))
        base_geoms = {k: candidate_geometry(lib["ranked"][k][choice.get(k, 0)], P)
                      for i in words for k in wk[i]}
        scores = {}
        for ci, c in enumerate(cands):
            g = dict(base_geoms)
            g[key] = candidate_geometry(c, P)
            imgs = [render_keys(wk[i], g, P) for i in words]
            hyps = e.recognize(imgs)
            cer = float(np.mean([cer1(ss[i].text, h) for i, h in zip(words, hyps)]))
            sim = float(np.mean([compare(ss[i].image(), im)["similarity"] for i, im in zip(words, imgs)]))
            scores[ci] = (alpha * (1 - min(cer, 1)) + (1 - alpha) * sim, cer, sim)
        cur = choice.get(key, 0)
        cur = cur if cur in scores else 0
        best = max(scores, key=lambda ci: scores[ci][0])
        if best != cur and scores[best][0] > scores[cur][0] + 0.01:
            choice[key] = best
        report[key] = {"tried": {ci: v for ci, v in scores.items()}, "chosen": choice.get(key, 0)}
        log(f"  {key}: " + ", ".join(f"#{ci} cer={v[1]:.2f} sim={v[2]:.2f}" for ci, v in scores.items())
            + f" -> {choice.get(key, 0)}")
    return choice, report
