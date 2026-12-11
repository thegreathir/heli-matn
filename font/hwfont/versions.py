"""Reproducible drivers for each font version (what was changed and why)."""

from __future__ import annotations

import copy
import json

from . import WORK


def _save(name, description, cfg, notes=""):
    p = WORK / f"conf_{name}.json"
    p.write_text(json.dumps({"description": description, "cfg": cfg, "notes": notes}, ensure_ascii=False,
                            indent=1))
    return p


def prepare_v2():
    from .optimize import optimize
    cfg, _ = optimize(out_name="opt_v2")
    return _save("v2", "Candidate selection by visual similarity on harvest samples (coordinate descent, 3 sweeps) "
                       "+ global tuning: pen 6.5px, smoothing 0.6, connector 7px, space 16px", cfg)


def prepare_v4():
    from .ocr_select import ocr_select
    cfg, rep = ocr_select({}, words_per=4)
    notes = ("v2/v3 showed that choosing candidates purely by pixel similarity trades legibility for overlap. "
             "v4 starts again from v1 (the most typical candidate of every form) and changes a form only when "
             "Astra reads validation pseudo-words with the alternative clearly better (at least 2 fewer edits) "
             "and harvest visual similarity drops by no more than 0.01. Validation pseudo-words come from a "
             "separate seed and never overlap the test suites. Weak characters on the diagnosis set: "
             + ", ".join(f"{c} {r:.0%}" for c, r in rep["weak_chars"].items())
             + f". Forms changed ({len(rep['changed'])}): " + " ".join(rep["changed"]) + ".")
    return _save("v4", "v1 + OCR-guided candidate choice for the weakest characters (validation pseudo-words, "
                       "visual guard)", cfg, notes)


def prepare_v5():
    from . import optimize as O
    base = json.loads((WORK / "conf_v4.json").read_text())["cfg"]
    grid = dict(O.GRID)
    grid.pop("pen_px")
    O.GRID = grid
    cfg, _ = O.optimize(start={"choice": base.get("choice", {}), "params": {"pen_px": 5.5}}, sweeps=0,
                        reselect=False, out_name="opt_v5")
    notes = ("Keeps every v4 glyph choice and tunes only global geometry on harvest samples (pen fixed at 5.5 px): "
             "smoothing, side-bearing gain/offset, word space, join easing, dot scale and the connector into "
             "ح-family heads. Tuned values: " + ", ".join(f"{k}={v}" for k, v in cfg["params"].items()) + ".")
    return _save("v5", "v4 glyphs + global geometry tuning only (no candidate swaps)", cfg, notes)


def prepare_v6(base="v5"):
    from .ocr_select import guarded_visual
    cfg0 = json.loads((WORK / f"conf_{base}.json").read_text())["cfg"]
    cfg, rep = guarded_visual(cfg0)
    notes = (f"Starts from {base}. A form may switch to a visually better candidate (harvest similarity gain of "
             f"at least 0.01) only if Astra reads validation pseudo-words with it at least as well as with the "
             f"current glyph. {rep['proposals']} proposals, {len(rep['accepted'])} accepted: "
             + " ".join(rep["accepted"]) + ".")
    return _save("v6", f"{base} + visual candidate swaps guarded by OCR on validation pseudo-words", cfg, notes)


def prepare_v7(base="v5"):
    from .ocr_select import guarded_visual
    cfg0 = json.loads((WORK / f"conf_{base}.json").read_text())["cfg"]
    cfg, rep = guarded_visual(cfg0, min_gain=0.015, words_per=8, harvest_per=4)
    notes = (f"v6 raised similarity but held-out CER went from 12.5% to 15.1%: a 4-pseudo-word guard is too noisy. "
             f"v7 repeats from {base} with a stricter guard: visual gain >= 0.015, and each swap must not "
             f"increase Astra edits on 8 validation pseudo-words plus 4 real harvest words containing the form "
             f"(held-out data untouched). {rep['proposals']} proposals, {len(rep['accepted'])} accepted: "
             + " ".join(rep["accepted"]) + ".")
    return _save("v7", f"{base} + visual swaps with a stricter OCR guard (pseudo-words + harvest words)", cfg, notes)


def prepare_v8():
    p5 = json.loads((WORK / "conf_v5.json").read_text())["cfg"]["params"]
    notes = ("Eye inspection of the v5 glyph table found segmentation defects rather than bad choices: "
             "ث.init lost its dots (the writer's three-dot loop is longer than the tooth and was taken as the "
             "letter body), and ح/ج/خ/چ finals carried stray strokes (pen lifts inside a connected group: only "
             "the longest stroke was cut into letters). Round-2 segmentation (harvest r2): the main path must "
             "touch the writing line, and pen-lifted pieces of a group are joined into one path with lifts "
             "preferred as cut points. Result: 0 failed samples (was 2) and no structurally invalid candidates "
             "in the ranked pools. Glyphs are the top-ranked round-2 candidates with v5's tuned geometry.")
    return _save("v8", "Round-2 segmentation (baseline-touching main path, pen-lift joining) + v5 geometry",
                 {"library": "library_r2", "params": p5}, notes)


def prepare_v9():
    from .harvest import load_library
    base = json.loads((WORK / "conf_v5.json").read_text())["cfg"]
    lib = load_library(base.get("library", "library"))
    choice = base.get("choice", {})
    defective = [f for f, cs in lib["ranked"].items()
                 if cs[min(choice.get(f, 0), len(cs) - 1)].info.get("unit_penalty", 0) > 0]
    stray = ["ح.fina", "ج.fina"]  # pen-lift stray strokes found by eye on the v5 glyph table
    override = {f: ["library_r2", 0] for f in defective + stray}
    cfg = {**base, "override": override}
    notes = ("v8 (all round-2 glyphs) was cleaner by eye but less legible (held-out CER 18.9%): many medial "
             "forms got shorter and some spacing got tighter. v9 keeps v5 and replaces only the forms whose v5 "
             "glyph is structurally defective, taking the top round-2 candidate instead: forms missing their "
             "expected dots ("
             + " ".join(defective) + "; this explains Astra's frequent ش→س and ژ→ر errors) and the ح/ج finals "
             "with stray pen-lift strokes (" + " ".join(stray) + ").")
    return _save("v9", "v5 + round-2 glyphs only for the 9 structurally defective forms (missing dots, stray strokes)",
                 cfg, notes)


def prepare_v9_ocrselect():
    from .ocr_select import ocr_select
    base = json.loads((WORK / "conf_v8.json").read_text())["cfg"]
    cfg, rep = ocr_select(base, top_chars=10, K=3, words_per=4)
    notes = ("v4's OCR-guided procedure applied to the round-2 library (v8): 150 validation pseudo-words "
             "diagnose the weakest characters, then each of their forms may switch to a candidate that Astra reads "
             "with at least 2 fewer edits, if harvest visual similarity drops by no more than 0.01. Weak: "
             + ", ".join(f"{c} {r:.0%}" for c, r in rep["weak_chars"].items())
             + f". Forms changed ({len(rep['changed'])}): " + " ".join(rep["changed"]) + ".")
    return _save("v9", "v8 + OCR-guided candidate choice for the weakest characters", cfg, notes)


def prepare_v3():
    from . import optimize as O
    grid = dict(O.GRID)
    grid.pop("pen_px")
    O.GRID = grid
    cfg, _ = O.optimize(start={"params": {"pen_px": 5.5}}, out_name="opt_v3")
    notes = ("v2 showed that maximising pixel similarity alone picked a 6.5 px pen, but the collector draws with a "
             "constant 5.5 px pen (`collector/app.js`, lineWidth = 5.5). Thicker strokes fill the writer's small "
             "three-dot loops and medial م, and Astra CER on held-out text rose from 12.3% to 19.0%. v3 repeats the "
             "selection with the pen fixed at the real 5.5 px.")
    return _save("v3", "Visual candidate selection + tuning with the pen fixed at the collector's real 5.5 px",
                 cfg, notes)


def prepare_v10():
    p5 = json.loads((WORK / "conf_v5.json").read_text())["cfg"]["params"]
    notes = ("Round 3, step 1 (user audit: یر had an extra tooth, ک was round in every context). The old ranking cut "
             "each pool to the 60 most easily segmented candidates and took a chamfer medoid, which favoured easy "
             "contexts and mis-cuts (ی.init: 51 of 60 candidates have one tooth, yet the shipped one had two; ک.init: "
             "153 of 180 samples are stems, yet the shipped one was round). New ranking (anatomy.py): keep only "
             "candidates with the most common structural signature (teeth, loop, ascender, descender, body strokes), "
             "then take the medoid over all of them, with quality only a weak tiebreak. Round-2 segmentation, v5 geometry.")
    return _save("v10", "Round 3: structural-signature filter + unbiased typicality (one glyph per form)",
                 {"library": "library_r3", "params": p5}, notes)


def prepare_v12():
    p5 = json.loads((WORK / "conf_v5.json").read_text())["cfg"]["params"]
    notes = ("Round 3, step 2: letters that share a body (rasm groups, e.g. initial/medial ب پ ت ث ن ی ئ; ج چ ح خ; "
             "س ش; ک گ ...) now use ONE shared body, chosen by the anatomy ranking over the pooled samples of the "
             "group, plus their own marks. Each letter's marks (dots, ک slash, گ hook, hamza, madda, tanwin) are the "
             "typical mark shape of that letter, placed at the median offset from the body measured over the "
             "letter's own samples. Glyphs are TrueType composites (body.* + mark.* components), so بر and یر "
             "literally share the same body outline.")
    return _save("v12", "Shared rasm-group bodies + letter-specific typical marks (composites)",
                 {"library": "library_r3", "params": p5, "compose": True}, notes)


def prepare_v11b():
    p5 = json.loads((WORK / "conf_v5.json").read_text())["cfg"]["params"]
    notes = ("v10 fixed the shapes the user pointed out but held-out CER rose to 20.6%: its structural signature "
             "included height flags (ascender/descender), whose arbitrary thresholds split the tooth letters, and the "
             "majority side was the SHORT teeth. ت/ب/پ/ی teeth became too low and Astra skipped them (ت errors 36 -> 67, "
             "mostly deletions). v11 uses a signature of teeth, closed loop and body-stroke count only; the medoid then "
             "picks a typical height. Still one glyph per form.")
    return _save("v11", "Signature without height flags (teeth, loop, strokes) + unbiased typicality",
                 {"library": "library_r3", "params": p5}, notes)


def prepare_v13():
    from .context_select import select_variants
    base = json.loads((WORK / "conf_v12.json").read_text())["cfg"]
    acc, rep = select_variants(base)
    cfg = {**base, "variants": acc}
    tested = len(rep)
    notes = ("Round 3, step 3: learned contextual alternates. For every shared body, candidates were split by the "
             "class of the neighbouring letter (next letter for initial/medial forms, previous letter for finals); "
             f"{tested} classes whose typical body differs from the default (distance > the class's own spread) were "
             f"tested by fast-render similarity on harvest samples of that context, and {len(acc)} were accepted "
             "(gain > 0.003), e.g. round KAF.init before ا/ل (the user's کا/کلا vs کب/کس example), JIM.medi after a "
             "tooth, BEH.init before ص/م. The font gets them as calt rules generated from the same resolver the fast "
             "renderer uses.")
    return _save("v13", "v12 + learned contextual alternates (calt), accepted per context on harvest samples",
                 cfg, notes)


def prepare_v14():
    base = json.loads((WORK / "conf_v13.json").read_text())["cfg"]
    cfg = copy.deepcopy(base)
    cfg["params"]["space_px"] = 16.0
    notes = ("Audit: words ran together compared with the handwriting. The space width had been tuned on visual "
             "similarity (13 px), which rewards compact renders. Measured directly instead: the writer's median "
             "ink-to-ink gap across a space is 19.5 px (1,101 gaps, IQR 12.6-26.4); the font gives 16.6 px at "
             "space 13 and 20.6 px at space 17, so the space is set to 16 px (gap ~19.6 px).")
    return _save("v14", "v13 + word space set from measured handwriting gaps (16 px)", cfg, notes)


def prepare_v15():
    from .ocr_select import ocr_select_bodies
    base = json.loads((WORK / "conf_v14.json").read_text())["cfg"]
    cfg, rep = ocr_select_bodies(base)
    notes = ("Round-3 version of the OCR-guided choice: 150 validation pseudo-words (separate seed, never the test "
             "suites) find the weakest characters (" + ", ".join(f"{c} {r:.0%}" for c, r in rep["weak_chars"].items())
             + "); for each of their shared bodies the top-3 bodies are rendered in validation pseudo-words and "
             "read by Astra; a group switches only with at least 2 fewer edits and harvest visual similarity within "
             f"0.005. Groups changed ({len(rep['changed'])}): " + " ".join(rep["changed"]) + ".")
    return _save("v15", "v14 + OCR-guided shared-body choice for the weakest letters (visual guard)", cfg, notes)


def _p14():
    return json.loads((WORK / "conf_v14.json").read_text())["cfg"]["params"]


def prepare_v16():
    from .select4 import select_variants
    base = {"round": 4, "library": "library_r3", "params": _p14()}
    acc, rep = select_variants(base)
    notes = ("Round 4, step 1: new font architecture. Letters are decomposed in GSUB into a shared body and their own "
             "mark (dots, hamza, tanwin), which GPOS attaches at anchors on the body. Grouping revised with the user: "
             "letters share a body only when they differ by dots or hamza (و/ؤ, ی/ئ, ا/أ, and initial/medial ئ with "
             "the ب tooth), while ک and گ, and آ (madda drawn into the body by this writer) get their own bodies; v15 "
             f"had wrongly merged ک and گ. Contextual variants re-learned on the new bodies: {len(acc)} of {len(rep)} "
             "accepted on harvest samples. No n-grams yet.")
    return _save("v16", "Round 4 architecture: body + dot/hamza marks (GSUB/GPOS), revised grouping (ک≠گ), variants",
                 {**base, "variants": acc}, notes)


def prepare_v17():
    from .select4 import select_variants
    base = {"round": 4, "library": "library_r3", "params": _p14(), "ngram_min": 5}
    acc, rep = select_variants(base)
    notes = ("Round 4, step 2: harvested body n-grams. Every run of 2-5 joined letters in the harvest samples is "
             "a body n-gram instance keyed by its sequence of body groups, with dots and hamza stripped, and "
             "instances are pooled across spellings (a handwritten تب serves بپ, نب, ثب ...). For each n-gram with "
             ">= 5 instances, the body is the medoid of the instances with the most common per-letter structure, "
             "taken whole from one handwritten sample, so the writer's own joins are kept and not re-assembled "
             "from cut letters. The font applies them as mark-ignoring ligatures (longest first); dots and hamza "
             "attach per letter component via mark-to-ligature. Variants for the letters that stay single were "
             f"re-learned: {len(acc)} of {len(rep)} accepted.")
    return _save("v17", "v16 + harvested body n-gram ligatures (>= 5 instances, pooled across spellings)",
                 {**base, "variants": acc}, notes)


def prepare_v18():
    from .select4 import refine_ngrams
    v17 = json.loads((WORK / "conf_v17.json").read_text())["cfg"]
    base = {**v17, "ngram_min": 3}
    choice, changed, tested = refine_ngrams(base)
    notes = ("Round 4, step 3: n-grams with >= 3 instances (coverage of letters inside joined groups: 90% of "
             "held-out, 87% of unseen text), and each n-gram picks among its top-3 typical instances the one whose "
             "body gives the highest fast-render similarity on the harvest words that use it (the cross-spelling "
             f"audit showed some typical picks losing a tooth, e.g. سیخ). {changed} of {tested} n-grams switched.")
    return _save("v18", "v17 + n-grams with >= 3 instances + per-n-gram instance choice by harvest similarity",
                 {**base, "ngram_choice": choice}, notes)


def prepare_v19():
    from .select4 import tune4
    base = json.loads((WORK / "conf_v18.json").read_text())["cfg"]
    lines = []
    cfg, best = tune4(base, log=lambda s: (print(s), lines.append(s)))
    notes = ("Round 4, step 4: global geometry re-tuned for the new model on 300 harvest samples (model rebuilt per "
             "value; space stays at the measured 16 px). " + " ".join(l.strip() for l in lines[1:]))
    return _save("v19", "v18 + geometry re-tuned for the round-4 model (bearings, smoothing, connector)", cfg, notes)
