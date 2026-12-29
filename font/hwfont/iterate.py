"""Versioned font iterations: build, score (visual + Astra OCR), log.

Each version writes config and metrics, plus OCR results only when enabled, and is
summarised in ``output/iterations/summary.json`` and ``output/ITERATIONS.md``.
"""

from __future__ import annotations

import copy
import json
import time
from multiprocessing import Pool

import numpy as np

from . import OUTPUT, WORK
from .build import build
from .data import by_key
from .harvest import load_library
from .metrics import compare
from .outline import Params, candidate_geometry
from .releases import internal_version
from .render import VAZIR, png_bytes, render_like_sample, renderer
from .split import split
from .textgen import suites

ITER = OUTPUT / "iterations"


def make_geoms(lib, cfg):
    P: Params = copy.deepcopy(lib["params"])
    for k, v in cfg.get("params", {}).items():
        setattr(P, k, v)
    if cfg.get("compose"):
        from .compose import compose_all
        geoms, _ = compose_all(lib, P, cfg.get("body_choice"), cfg.get("mark_choice"), cfg.get("variants"))
        return geoms, P
    choice = cfg.get("choice", {})
    geoms = {}
    for key, cands in lib["ranked"].items():
        if not cands:
            continue
        c = cands[min(choice.get(key, 0), len(cands) - 1)]
        geoms[key] = candidate_geometry(c, P)
    # per-form overrides from another library: {form: [library name, candidate index]}
    for key, (libname, ci) in cfg.get("override", {}).items():
        other = load_library(libname)["ranked"][key]
        geoms[key] = candidate_geometry(other[min(ci, len(other) - 1)], P)
    return geoms, P


def font_path(version):
    return WORK / "fonts" / f"HeliMatnHand-{version}.ttf"


def build_version(version, cfg, lib=None):
    if cfg.get("round") == 4:
        from . import font2
        M, P = font2.model_from_cfg(cfg)
        info = font2.build(M, font_path(version), version=internal_version(version), woff2=False)
        return P, info
    lib = lib or load_library(cfg.get("library", "library"))
    geoms, P = make_geoms(lib, cfg)
    info = build(geoms, P, font_path(version), version=f"6.{version.lstrip('v') or 0}", woff2=False)
    return P, info


# ---------------- visual scoring (multiprocess)
_R = None
_PPU = None


def _init(path, ppu):
    global _R, _PPU
    _R, _PPU = renderer(path), ppu


def _vis(key):
    s = by_key()[key]
    img = _R.render(s.text, _PPU, pad=20)
    m = compare(s.image(), img)
    m["key"] = key
    return m


def score_visual(path, ppu, keys, workers=28):
    with Pool(workers, initializer=_init, initargs=(str(path), ppu)) as p:
        rows = p.map(_vis, keys, chunksize=4)
    agg = {k: float(np.mean([r[k] for r in rows])) for k in ("similarity", "chamfer_px", "iou")}
    by_ds = {}
    for ds in ("v1", "v2"):
        rr = [r for r in rows if r["key"].startswith(ds)]
        if rr:
            by_ds[ds] = {k: float(np.mean([r[k] for r in rr])) for k in ("similarity", "chamfer_px", "iou")}
    by_cat = {}
    ss = by_key()
    for r in rows:
        by_cat.setdefault(ss[r["key"]].category, []).append(r["similarity"])
    return {"summary": agg, "by_dataset": by_ds,
            "by_category": {k: float(np.mean(v)) for k, v in sorted(by_cat.items())}, "rows": rows}


# ---------------- OCR scoring
def ocr_items(path, ppu, include_holdout=True):
    r = renderer(str(path))
    items = []
    if include_holdout:
        _, hold = split()
        for k in hold:
            s = by_key()[k]
            items.append({"id": k, "text": s.text, "group": f"db_{s.dataset}",
                          "png": png_bytes(render_like_sample(r, s.text, ppu))})
    for name, texts in suites().items():
        for i, t in enumerate(texts):
            items.append({"id": f"{name}:{i}", "text": t, "group": name,
                          "png": png_bytes(render_like_sample(r, t, ppu))})
    return items


def score_ocr(path, ppu):
    from .evaluate import ocr_suite
    res = ocr_suite(ocr_items(path, ppu))
    s = res["summary"]
    rows = res["rows"]
    from .ocr.score import summarize
    db = [(x["text"], x["ocr"]) for x in rows if x["group"].startswith("db_")]
    unseen = [(x["text"], x["ocr"]) for x in rows if not x["group"].startswith("db_")]
    s["db_holdout"] = summarize(db)
    s["unseen"] = summarize(unseen)
    return res


# ---------------- logging
def _load_summary():
    p = ITER / "summary.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _save_summary(summ):
    ITER.mkdir(parents=True, exist_ok=True)
    (ITER / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1))
    write_markdown(summ)


def write_markdown(summ):
    # Historical figures only. A visual run must never trigger OCR.
    baseline = OUTPUT / "ocr" / "baseline_handwriting.json"
    base = json.loads(baseline.read_text())["summary"] if baseline.exists() else None
    config = OUTPUT / "SHIPPED_CONFIG.json"
    shipped = json.loads(config.read_text()).get("review", 19) if config.exists() else 19
    L = ["# Heli Matn Hand iteration log", "",
         f"**Shipped version `v{shipped}`** (see [REPORT.md](REPORT.md) for why; visual audit in [AUDIT.md](AUDIT.md), consistency checks in [CONSISTENCY.md](CONSISTENCY.md)).", "",
         "Each version is a complete font. **Visual** = mean similarity to the 220 held-out handwriting "
         "samples (110 from each database; never used to build glyphs). **OCR** = `gpt-6.2-astra` zero-shot "
         "character error rate (lower is better) on the font rendering of the same held-out texts, and on "
         "180 unseen strings (80 pseudo-words, 50 phrases, 20 sentences, 30 numeric strings).", "",
         "From v20 onward reviews are visual. Dashes in OCR columns mean no OCR was run.", "",
         f"Reference: Astra reads the **original held-out handwriting** at "
         f"**{base['all']['cer']:.1%} CER** ({base['all']['exact']:.1%} exact; v1 {base['v1']['cer']:.1%}, "
         f"v2 {base['v2']['cer']:.1%})." if base else "", "",
         "| Version | Change | Visual sim | Chamfer px | IoU | OCR CER held-out | OCR exact held-out | "
         "OCR CER unseen | pseudo | phrases | sentences | numeric | Astra requests (cum.) |",
         "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for v, e in summ.items():
        vis = e.get("visual", {})
        o = e.get("ocr", {})
        f = lambda d, k="cer": f"{d[k]:.1%}" if d else "—"
        L.append(f"| `{v}` | {e['description']} | {vis.get('similarity', float('nan')):.3f} | "
                 f"{vis.get('chamfer_px', float('nan')):.2f} | {vis.get('iou', float('nan')):.3f} | "
                 f"{f(o.get('db_holdout'))} | {f(o.get('db_holdout'), 'exact')} | {f(o.get('unseen'))} | "
                 f"{f(o.get('pseudo'))} | {f(o.get('phrases'))} | {f(o.get('sentences'))} | "
                 f"{f(o.get('numeric'))} | {e.get('ocr_requests_used', '—')} |")
    L.append("")
    for v, e in summ.items():
        if e.get("notes"):
            L += [f"### `{v}`", "", e["notes"], ""]
    (OUTPUT / "ITERATIONS.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def run_version(version, cfg, description, notes="", ocr=False, lib=None):
    t0 = time.time()
    lib = None if cfg.get("round") == 4 else (lib or load_library(cfg.get("library", "library")))
    P, info = build_version(version, cfg, lib)
    return log_version(version, cfg, description, notes, P, info, t0, ocr)


def log_version(version, cfg, description, notes, P, info, t0, ocr=False):
    path = font_path(version)
    ppu = 1.0 / P.scale
    _, hold = split()
    vis = score_visual(path, ppu, list(hold), workers=6)
    d = ITER / version
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.json").write_text(json.dumps({"description": description, "cfg": cfg, "build": info, "notes": notes},
                                              ensure_ascii=False, indent=1, default=str))
    (d / "metrics.json").write_text(json.dumps(vis, ensure_ascii=False, indent=1))
    entry = {"description": description, "visual": vis["summary"], "visual_by_dataset": vis["by_dataset"],
             "visual_by_category": vis["by_category"], "build": {k: v for k, v in info.items() if k != "notes"},
             "fill_notes": info.get("notes", []), "notes": notes}
    if ocr:
        res = score_ocr(path, ppu)
        (d / "ocr.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
        entry["ocr"] = {k: res["summary"][k] for k in ("db_holdout", "unseen", "pseudo", "phrases",
                                                         "sentences", "numeric", "db_v1", "db_v2")
                        if k in res["summary"]}
        from .ocr.astra import Budget
        entry["ocr_requests_used"] = Budget().used
    entry["seconds"] = round(time.time() - t0, 1)
    summ = _load_summary()
    summ[version] = entry
    _save_summary(summ)
    return entry


def run_vazir_reference():
    """Vazirmatn rendering of the same texts (legibility ceiling, not a deliverable)."""
    lib = load_library()
    P = lib["params"]
    from .render import _alef_height
    # same alef height as the handwriting font (620 units at P.scale units/px)
    ppu = (620.0 / P.scale) / (_alef_height(VAZIR) * 1000.0)
    t0 = time.time()
    _, hold = split()
    vis = score_visual(VAZIR, ppu, list(hold))
    res = score_ocr(VAZIR, ppu)
    d = ITER / "ref-vazir"
    d.mkdir(parents=True, exist_ok=True)
    (d / "metrics.json").write_text(json.dumps(vis, ensure_ascii=False, indent=1))
    (d / "ocr.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    from .ocr.astra import Budget
    entry = {"description": "Vazirmatn Regular at matched alef height (legibility ceiling, not shipped)",
             "visual": vis["summary"], "visual_by_dataset": vis["by_dataset"],
             "ocr": {k: res["summary"][k] for k in ("db_holdout", "unseen", "pseudo", "phrases", "sentences",
                                                     "numeric", "db_v1", "db_v2") if k in res["summary"]},
             "ocr_requests_used": Budget().used, "seconds": round(time.time() - t0, 1), "notes": ""}
    summ = _load_summary()
    summ = {"ref-vazir": entry, **{k: v for k, v in summ.items() if k != "ref-vazir"}}
    _save_summary(summ)
    return entry
