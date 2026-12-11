"""OCR-guided candidate selection (validation data only; test suites are never used).

1. Validation pool: pseudo-words from a different seed than the test suite,
   disjoint from the test suite and from all prompts.
2. Diagnose: OCR a validation sample rendered with the current font, find the
   characters Astra misreads most.
3. For every contextual form of those characters, render validation words
   containing the form with each of the top-K candidates and OCR them.
4. Switch a form to the most legible candidate only if it is clearly more
   legible AND its visual similarity on harvest samples drops by <= max_vis_drop.
"""

from __future__ import annotations

import copy
import json
import random

import numpy as np
from collections import defaultdict

from PIL import Image

from . import WORK
from .analysis import char_errors
from .build import fill_missing
from .data import HEIGHT, WIDTH, by_key, load_samples
from .fastrender import render
from .harvest import load_library
from .ocr.astra import Astra
from .ocr.score import character_errors
from .outline import candidate_geometry
from .render import png_bytes
from .select import Optimizer
from .split import split
from .textgen import LETTERS, pseudo_words
from .units import keys as unit_keys


def validation_pool(n=6000, seed=999):
    test = set(pseudo_words())
    prompts = {s.text for s in load_samples()}
    rnd = random.Random(seed)
    out, seen = [], set()
    while len(out) < n:
        w = "".join(rnd.choice(LETTERS) for _ in range(rnd.randint(3, 6)))
        if w in test or w in prompts or w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


def _canvas(img):
    W, H = max(WIDTH, img.width + 60), max(HEIGHT, img.height + 60)
    c = Image.new("L", (W, H), 255)
    c.paste(img, ((W - img.width) // 2, (H - img.height) // 2))
    return png_bytes(c)


def geoms_for(lib, cfg):
    P = copy.deepcopy(lib["params"])
    for k, v in cfg.get("params", {}).items():
        setattr(P, k, v)
    choice = cfg.get("choice", {})
    g = {k: candidate_geometry(c[min(choice.get(k, 0), len(c) - 1)], P) for k, c in lib["ranked"].items() if c}
    return g, P


def ocr_select(cfg, n_diag=150, top_chars=14, K=4, words_per=5, max_vis_drop=0.01, min_gain=2,
               astra=None, log=print):
    astra = astra or Astra()
    lib = load_library(cfg.get("library", "library"))
    cfg = copy.deepcopy(cfg)
    choice = dict(cfg.get("choice", {}))
    geoms, P = geoms_for(lib, cfg)
    fill_missing(geoms)
    pool = validation_pool()
    diag = pool[:n_diag]
    preds = astra.transcribe_many([_canvas(render(w, geoms, P)) for w in diag])
    err, tot, _ = char_errors(list(zip(diag, preds)))
    rates = {c: err[c] / tot[c] for c in tot if tot[c] >= 3}
    weak = sorted(rates, key=lambda c: -rates[c])[:top_chars]
    log("weak characters: " + ", ".join(f"{c}:{rates[c]:.0%}" for c in weak))

    by_form = defaultdict(list)
    for w in pool[n_diag:]:
        for k in set(unit_keys(w)):
            by_form[k].append(w)
    forms = [k for k in lib["ranked"] if k.split(".")[0] in weak and len(lib["ranked"][k]) > 1]
    jobs = []  # (form, ci, word)
    for f in forms:
        words = by_form.get(f, [])[:words_per]
        if len(words) < 3:
            continue
        cur = choice.get(f, 0)
        cis = list(dict.fromkeys([cur] + list(range(min(K, len(lib["ranked"][f]))))))
        for ci in cis:
            g2 = dict(geoms)
            g2[f] = candidate_geometry(lib["ranked"][f][ci], P)
            for w in words:
                jobs.append((f, ci, w, g2))
    log(f"{len(forms)} forms, {len(jobs)} OCR renders")
    preds = astra.transcribe_many([_canvas(render(w, g2, P)) for f, ci, w, g2 in jobs])
    edits = defaultdict(lambda: defaultdict(int))
    for (f, ci, w, _), p in zip(jobs, preds):
        edits[f][ci] += character_errors(w, p)[0]

    # visual guard on harvest samples
    opt = Optimizer(P, library=cfg.get("library", "library"))
    harvest, _ = split()
    report = {}
    try:
        for f, opts in edits.items():
            cur = choice.get(f, 0)
            best = min(opts, key=lambda ci: (opts[ci], ci != cur))
            entry = {"edits": dict(opts), "current": cur, "chosen": cur}
            if best != cur and opts[cur] - opts[best] >= min_gain:
                ss = [s for s in opt.by_form.get(f, [])
                      if s not in {lib["ranked"][f][best].sample, lib["ranked"][f][cur].sample}][:14]
                if len(ss) >= 2:
                    v_cur = opt.score(choice, ss)
                    v_new = opt.score({**choice, f: best}, ss)
                    entry.update(vis_current=v_cur, vis_new=v_new)
                    if v_new >= v_cur - max_vis_drop:
                        choice[f] = best
                        entry["chosen"] = best
            report[f] = entry
    finally:
        opt.close()
    changed = [f for f, e in report.items() if e["chosen"] != e["current"]]
    log(f"OCR-guided changes ({len(changed)}): {changed}")
    cfg["choice"] = choice
    out = {"weak_chars": {c: rates[c] for c in weak}, "report": report, "changed": changed}
    (WORK / "ocr_select_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return cfg, out


def guarded_visual(cfg, min_gain=0.01, words_per=4, harvest_per=0, astra=None, log=print, seed=17):
    """Visual candidate swaps, each validated by Astra on validation pseudo-words."""
    astra = astra or Astra()
    lib = load_library(cfg.get("library", "library"))
    cfg = copy.deepcopy(cfg)
    choice = dict(cfg.get("choice", {}))
    geoms, P = geoms_for(lib, cfg)
    fill_missing(geoms)
    opt = Optimizer(P, seed=seed, library=cfg.get("library", "library"))
    try:
        res = opt.propose(choice)
        form_samples = {f: list(opt.by_form.get(f, [])) for f in res}
    finally:
        opt.close()
    proposals = {}
    for f, opts in res.items():
        cur = choice.get(f, 0)
        best = max(opts, key=opts.get)
        if best != cur and opts[best] >= opts[cur] + min_gain:
            proposals[f] = (cur, best, opts[cur], opts[best])
    log(f"{len(proposals)} visual proposals with gain >= {min_gain}")
    pool = validation_pool()[150:]
    by_form = defaultdict(list)
    for w in pool:
        for k in set(unit_keys(w)):
            by_form[k].append(w)
    jobs = []
    for f, (cur, best, *_r) in proposals.items():
        words = by_form.get(f, [])[-words_per:]
        if len(words) < 3:
            continue
        if harvest_per:
            srcs = {lib["ranked"][f][cur].sample, lib["ranked"][f][best].sample}
            hw = [by_key()[s].text for s in form_samples.get(f, []) if s not in srcs]
            words = words + random.Random(f).sample(hw, min(harvest_per, len(hw)))
        for ci in (cur, best):
            g2 = dict(geoms)
            g2[f] = candidate_geometry(lib["ranked"][f][ci], P)
            for w in words:
                jobs.append((f, ci, w, g2))
    preds = astra.transcribe_many([_canvas(render(w, g2, P)) for f, ci, w, g2 in jobs])
    edits = defaultdict(lambda: defaultdict(int))
    for (f, ci, w, _), p in zip(jobs, preds):
        edits[f][ci] += character_errors(w, p)[0]
    report, accepted = {}, []
    for f, (cur, best, vc, vb) in proposals.items():
        e = edits.get(f)
        ok = e is not None and e[best] <= e[cur]
        report[f] = {"current": cur, "proposed": best, "vis_current": vc, "vis_proposed": vb,
                     "edits": dict(e) if e else None, "accepted": ok}
        if ok:
            choice[f] = best
            accepted.append(f)
    log(f"accepted {len(accepted)}: {accepted}")
    cfg["choice"] = choice
    out = {"proposals": len(proposals), "accepted": accepted, "report": report}
    (WORK / "guarded_visual_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return cfg, out


def ocr_select_bodies(cfg, n_diag=150, top_chars=8, K=3, words_per=4, max_vis_drop=0.005, min_gain=2,
                      astra=None, log=print):
    """Round-3 OCR-guided choice: for the weakest characters, try the top-K shared bodies of their groups."""
    from .anatomy import rank
    from .compose import _compose_one, compose_all, group_of
    from .iterate import make_geoms
    astra = astra or Astra()
    lib = load_library(cfg.get("library", "library_r3"))
    cfg = copy.deepcopy(cfg)
    geoms, P = make_geoms(lib, cfg)
    fill_missing(geoms)
    pool = validation_pool()
    diag = pool[:n_diag]
    preds = astra.transcribe_many([_canvas(render(w, geoms, P)) for w in diag])
    err, tot, _ = char_errors(list(zip(diag, preds)))
    rates = {c: err[c] / tot[c] for c in tot if tot[c] >= 3}
    weak = sorted(rates, key=lambda c: -rates[c])[:top_chars]
    log("weak characters: " + ", ".join(f"{c}:{rates[c]:.0%}" for c in weak))
    allc = lib["all"]
    groups = {}
    for key in allc:
        groups.setdefault(group_of(key), []).append(key)
    target = sorted({group_of(k) for k in allc if k.split(".")[0] in weak and "@" not in k
                     and group_of(k) in groups and not group_of(k)[0] in "۰۱۲۳۴۵۶۷۸۹"})
    by_form = defaultdict(list)
    for w in pool[n_diag:]:
        for k in set(unit_keys(w)):
            by_form[group_of(k)].append(w)
    body_choice = dict(cfg.get("body_choice") or {})
    options = {}
    jobs = []
    for g in target:
        cands = [c for k in groups[g] for c in allc[k]]
        ranked, _ = rank(cands, lambda c: candidate_geometry(c, P).strokes, alef_px=lib["alef_px"])
        words = by_form.get(g, [])[:words_per]
        if len(ranked) < 2 or len(words) < 3:
            continue
        cur = body_choice.get(g, 0)
        for ci in sorted({cur, *range(min(K, len(ranked)))}):
            g2 = dict(geoms)
            for key in groups[g]:
                g2[key] = _compose_one(key, allc[key], ranked[ci], P, lib["alef_px"], cfg.get("mark_choice"), g)
            options[(g, ci)] = g2
            for w in words:
                jobs.append((g, ci, w))
    log(f"{len(target)} groups, {len(jobs)} OCR renders")
    preds = astra.transcribe_many([_canvas(render(w, options[(g, ci)], P)) for g, ci, w in jobs])
    edits = defaultdict(lambda: defaultdict(int))
    for (g, ci, w), p in zip(jobs, preds):
        edits[g][ci] += character_errors(w, p)[0]
    # visual guard on harvest samples (fast render)
    from .metrics import compare
    harvest, _ = split()
    report, changed = {}, []
    for g, opts in edits.items():
        cur = body_choice.get(g, 0)
        best = min(opts, key=lambda ci: (opts[ci], ci != cur))
        entry = {"edits": dict(opts), "current": cur, "chosen": cur}
        if best != cur and opts[cur] - opts[best] >= min_gain:
            ss = [s for s in harvest if any(group_of(k) == g for k in unit_keys(by_key()[s].text))][:20]
            vis = lambda gg: float(np.mean([compare(by_key()[s].image(), render(by_key()[s].text, gg, P))["similarity"]
                                            for s in ss]))
            v_cur, v_new = vis(options[(g, cur)]), vis(options[(g, best)])
            entry.update(vis_current=v_cur, vis_new=v_new)
            if v_new >= v_cur - max_vis_drop:
                body_choice[g] = best
                entry["chosen"] = best
                changed.append(g)
        report[g] = entry
    log(f"bodies changed ({len(changed)}): {changed}")
    cfg["body_choice"] = body_choice
    out = {"weak_chars": {c: rates[c] for c in weak}, "report": report, "changed": changed}
    (WORK / "ocr_body_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return cfg, out
