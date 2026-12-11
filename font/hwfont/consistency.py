"""Consistency post-checks for round-4 fonts -> output/CONSISTENCY.md.

1. Twin check: random letter strings and their dot/hamza twins (same body groups) must shape to the same
   body glyphs (marks ignored); contrast pairs (ک/گ, ا/آ) must not.
2. Cross-spelling fidelity: for every body n-gram, how far the chosen body is from the handwritten
   instances of EACH spelling that it serves. Consistency stays absolute; this only documents where the
   writer's own shapes vary with the dots.
"""

from __future__ import annotations

import random
from collections import defaultdict

import numpy as np

from . import OUTPUT, font2
from .anatomy import _cloud, chamfer
from .outline import candidate_geometry
from .textgen import LETTERS
from .units import build_units

TWINS = ["بپتثنیئ", "جچحخ", "دذ", "رزژ", "سش", "صض", "طظ", "عغ", "فق", "وؤ", "اأ"]


def twin_check(ttf, n=4000, seed=7):
    from fontTools.ttLib import TTFont
    from .shaping import shaper
    tt = TTFont(str(ttf))
    marks = {g for g, c in tt["GDEF"].table.GlyphClassDef.classDefs.items() if c == 3}
    hb = shaper(str(ttf))
    bodies = lambda t: [g.name for g in hb.shape_line(t) if g.name not in marks]
    rnd = random.Random(seed)
    tested = bad = 0
    for _ in range(n):
        t = "".join(rnd.choice(LETTERS) for _ in range(rnd.randint(2, 6)))
        u = "".join(next((rnd.choice(g) for g in TWINS if ch in g), ch) for ch in t)
        if [font2.unit_group(x) for x in build_units(t)] != [font2.unit_group(x) for x in build_units(u)]:
            continue
        tested += 1
        bad += bodies(t) != bodies(u)
    contrast = [(a, b, bodies(a) != bodies(b)) for a, b in [("کا", "گا"), ("کس", "گس"), ("آ", "ا"), ("بآ", "با")]]
    return tested, bad, contrast


def cross_spelling(M, lib, cfg, min_inst=3):
    alef_px = lib["alef_px"]
    inst = font2.ngram_instances(lib["all"], cfg.get("ngram_max_n", font2.MAX_N))
    rows = []
    for key, bid in M.ngrams.items():
        body = M.bodies[bid]
        bc = _cloud(body.strokes, step=6.0)
        by_sp = defaultdict(list)
        for run in inst.get(key, []):
            by_sp["".join(c.key.rsplit(".", 1)[0] for c in run)].append(run)
        if len(by_sp) < 2:
            continue
        fid = {}
        for sp, runs in by_sp.items():
            if len(runs) < min_inst:
                continue
            ds = []
            for run in runs[:20]:
                ps = font2.ngram_pseudo(run, alef_px)
                g = candidate_geometry(ps, M.P, key_l=run[-1].key, key_r=run[0].key)
                ds.append(chamfer(bc, _cloud(g.strokes, step=6.0)))
            fid[sp] = (float(np.median(ds)), len(runs))
        if len(fid) >= 2:
            med = np.median([v[0] for v in fid.values()])
            rows.append((key, bid, fid, med))
    return rows


def write_report(version, ttf, M, lib, cfg):
    tested, bad, contrast = twin_check(ttf)
    rows = cross_spelling(M, lib, cfg)
    S = M.P.scale
    L = [f"# Consistency report ({version})", "",
         "## 1. Twin check (font)", "",
         f"Random letter strings vs. their dot/hamza twins with the same body groups: **{tested}** pairs tested, "
         f"**{bad}** with different body glyphs (marks ignored).", "",
         "Contrast pairs that must use different bodies: " +
         ", ".join(f"`{a}`/`{b}` {'different ✔' if ok else 'SAME ✘'}" for a, b, ok in contrast), "",
         "## 2. Cross-spelling fidelity (body n-grams that serve several spellings)", "",
         "Median distance (px, aligned chamfer in glyph space) from the chosen shared body to the handwritten "
         "instances of each spelling. A spelling noticeably above the others (> 1.3× the median) is marked ⚠: "
         "it still uses the shared body (consistency is absolute), and the report shows where the writer's own "
         "shapes vary.", "",
         "| n-gram (body groups) | shared body | spellings: distance px (instances) |", "|---|---|---|"]
    flagged = 0
    for key, bid, fid, med in sorted(rows, key=lambda r: -sum(v[1] for v in r[2].values()))[:60]:
        cells = []
        for sp, (dist, n) in sorted(fid.items(), key=lambda kv: -kv[1][1]):
            warn = dist > 1.3 * med
            flagged += warn
            cells.append(f"`{sp}` {dist / S:.1f} ({n}){' ⚠' if warn else ''}")
        L.append(f"| {' '.join(key)} | `{bid}` | " + ", ".join(cells) + " |")
    L += ["", f"{len(rows)} n-grams serve two or more spellings with at least 3 instances each; "
          f"{flagged} spelling cells flagged in the table above."]
    (OUTPUT / "CONSISTENCY.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"twins_tested": tested, "twins_bad": bad, "contrast": contrast, "ngrams_multi": len(rows),
            "flagged": flagged}
