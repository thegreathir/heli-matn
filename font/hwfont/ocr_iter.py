"""v6: OCR-guided refinement on top of v5.  python -m hwfont.ocr_iter v5 v6"""

import json
import sys

from . import OUTPUT, WORK
from .evaluate import make_font, similarity
from .harvest import load_library
from .iterate import log_version
from .ocr_select import refine, weak_forms
from .outline import Params
from .shaping import Shaper

PKEYS = ("pen_px", "smooth_sigma", "side_px", "join_flatten_px", "dot_scale", "bearing_gain",
         "bearing_offset", "connector_px")


def main(src="v5", dst="v6", top=16):
    lib = load_library()
    state = json.loads((WORK / f"iter_state_{src}.json").read_text())
    P = Params(scale=lib["scale"], lsb=lib["lsb"], rsb=lib["rsb"])
    for k, v in state["params"].items():
        setattr(P, k, v)
    choice = state["choice"]
    ocr = json.loads((OUTPUT / "iterations" / src / "ocr.json").read_text())
    sh = Shaper(OUTPUT / "iterations" / src / "HeliMatnHand.ttf")
    weak, base = weak_forms(ocr, sh, top=top)
    print(f"[{dst}] base string CER {base:.3f}; weak forms: " + ", ".join(f"{k}(+{d:.2f},n={n})" for k, d, n in weak),
          flush=True)
    choice, report = refine(choice, P, [k for k, _, _ in weak], K=4, n_words=8)
    path, _, info = make_font(dst, P, choice)
    agg, rows = similarity(path, P)
    log_version(dst, {"description": f"OCR-guided refinement of the {len(weak)} weakest forms of {src} "
                                     f"(score = 0.6*(1-CER) + 0.4*similarity on harvest words)",
                      "holdout_similarity": agg, "build": info,
                      "params": {k: getattr(P, k) for k in ("scale",) + PKEYS},
                      "weak_forms": weak, "refine_report": report, "rows": rows})
    (WORK / f"iter_state_{dst}.json").write_text(json.dumps(
        {"choice": choice, "params": {k: getattr(P, k) for k in PKEYS}}, ensure_ascii=False))
    print(f"[{dst}] similarity={agg['similarity']:.4f} chamfer={agg['chamfer_px']:.2f}px", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
