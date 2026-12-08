"""Versioned iteration loop: v0 (Vazirmatn) .. vN, logging metrics per version."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from . import OUTPUT, VAZIR_DIR, WORK
from .data import load_samples, split
from .evaluate import make_font, similarity
from .harvest import harvest, load_library
from .metrics import compare
from .outline import Params
from .shaping import Shaper

ITER = OUTPUT / "iterations"


def log_version(version, info: dict):
    d = ITER / version
    d.mkdir(parents=True, exist_ok=True)
    (d / "metrics.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
    summary = ITER / "summary.json"
    allv = json.loads(summary.read_text()) if summary.exists() else {}
    allv[version] = {k: v for k, v in info.items() if k != "rows"}
    summary.write_text(json.dumps(allv, ensure_ascii=False, indent=1))


def v0_baseline(P: Params):
    """Vazirmatn at matched letter size: the similarity floor / OCR ceiling."""
    vz = Shaper(VAZIR_DIR / "Vazirmatn-Bold.ttf")
    from fontTools.ttLib import TTFont
    from fontTools.pens.boundsPen import BoundsPen
    f = TTFont(VAZIR_DIR / "Vazirmatn-Bold.ttf")
    bp = BoundsPen(f.getGlyphSet())
    f.getGlyphSet()["uni0627"].draw(bp)
    k = 620 / bp.bounds[3]
    ss = {s.id: s for s in load_samples()}
    _, hold = split()
    rows = [{"id": i, **compare(ss[i].image(), vz.render(ss[i].text, px_per_unit=k / P.scale, pad=24))}
            for i in hold]
    agg = {m: float(np.mean([r[m] for r in rows])) for m in ("similarity", "chamfer_px", "iou")}
    return agg, k


def run(versions=("v0", "v1", "v2", "v3", "v4"), workers=24):
    from .select import Optimizer
    t0 = time.time()
    lib = load_library() if (WORK / "library.pkl").exists() else None
    if lib is None:
        harvest()
        lib = load_library()
    P = Params(scale=lib["scale"], lsb=lib.get("lsb", {}), rsb=lib.get("rsb", {}))
    state_path = WORK / "iter_state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"choice": {}, "params": {}}
    for k, v in state.get("params", {}).items():
        setattr(P, k, v)
    choice = state["choice"]

    def save_state():
        state_path.write_text(json.dumps({"choice": choice, "params": {
            k: getattr(P, k) for k in ("pen_px", "smooth_sigma", "side_px", "join_flatten_px", "dot_scale",
                                       "bearing_gain", "bearing_offset", "connector_px")}},
            ensure_ascii=False))

    def finish(version, desc, extra=None):
        path, _, info = make_font(version, P, choice)
        agg, rows = similarity(path, P)
        out = {"description": desc, "holdout_similarity": agg, "build": info, "params": {
            k: getattr(P, k) for k in ("scale", "pen_px", "smooth_sigma", "side_px", "join_flatten_px",
                                        "dot_scale", "bearing_gain", "bearing_offset", "connector_px")}, "elapsed_s": round(time.time() - t0), "rows": rows}
        out.update(extra or {})
        log_version(version, out)
        save_state()
        print(f"[{version}] {desc}: similarity={agg['similarity']:.4f} chamfer={agg['chamfer_px']:.2f}px "
              f"iou={agg['iou']:.3f}", flush=True)
        return path

    if "v0" in versions:
        agg, k = v0_baseline(P)
        log_version("v0", {"description": "Vazirmatn Bold at matched alef height (reference)",
                           "holdout_similarity": agg, "vazir_scale": k})
        print(f"[v0] Vazirmatn: similarity={agg['similarity']:.4f} chamfer={agg['chamfer_px']:.2f}px", flush=True)
    if "v1" in versions:
        choice = {}
        finish("v1", "Harvest with arc-length EM segmentation; most typical candidate per form")
    opt = None
    if any(v in versions for v in ("v2", "v3", "v4", "v5")):
        opt = Optimizer(P, workers=workers)
    if "v2" in versions:
        # pen width is fixed to the collector's real ink width (5.5 px); not tuned
        best = opt.tune(choice, {"smooth_sigma": [0.0, 0.6, 1.2, 2.0],
                                 "bearing_gain": [0.5, 0.75, 1.0, 1.25],
                                 "bearing_offset": [-1.0, 0.0, 1.0, 2.0],
                                 "join_flatten_px": [0.0, 3.0, 6.0],
                                 "dot_scale": [0.8, 1.0, 1.2]},
                        opt.harvest_ids[::3])
        finish("v2", "Learned per-form side bearings (ridge fit of real gaps) + global tuning of "
                     "smoothing, bearing gain/offset, join easing, dot size", {"tune_score_harvest": best})
    if "v3" in versions:
        choice, n = opt.select(choice, K=6, max_words=16, sweeps=2)
        finish("v3", "Per-form candidate selection by similarity on harvest words (coordinate descent)",
               {"forms_changed": n})
    if "v4" in versions:
        best = opt.tune(choice, {"bearing_offset": [P.bearing_offset - 0.5, P.bearing_offset, P.bearing_offset + 0.5],
                                 "smooth_sigma": sorted({max(0.0, P.smooth_sigma - 0.3), P.smooth_sigma, P.smooth_sigma + 0.3})},
                        opt.harvest_ids[::3])
        choice, n = opt.select(choice, K=10, max_words=24, sweeps=1)
        finish("v4", "Re-tune after selection; wider candidate pool (K=10)", {"forms_changed": n})
    if "v5" in versions:
        # Round 2: re-harvested library (hah-family high joins + connector, dot-free reference arc
        # lengths with bounded EM, structural dot/bar filtering), then tune + select again.
        choice = {}
        opt.tune(choice, {"bearing_gain": [0.75, 1.0, 1.25], "bearing_offset": [-1.0, 0.0, 1.0],
                          "connector_px": [2.0, 4.0, 6.0]}, opt.harvest_ids[::3])
        choice, n = opt.select(choice, K=8, max_words=16, sweeps=2)
        finish("v5", "Round 2 harvest (hah-family joins, dot-free reference arcs, structural filter) "
                     "+ tuning + similarity selection", {"forms_changed": n})
    if opt:
        opt.close()
    return P, choice
