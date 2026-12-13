"""Write output/REPORT.md from the logged metrics."""

from __future__ import annotations

import json

from . import OUTPUT
from .evaluate import handwriting_baseline
from .iterate import ITER

FINAL_REASON = {
    "v19": ("Round 4 (v16-v19) reads the handwriting by body shape: letters that differ only by dots or hamza share "
            "one body (consistency is enforced by tests and CONSISTENCY.md), ک/گ and آ keep their own bodies, and "
            "whole joined runs of letters are harvested as body n-grams pooled across spellings (a handwritten تب "
            "serves بپ, نب, ثب), so the writer's own joins are kept. v19 has the highest visual similarity of all "
            "versions (0.686; v15 0.683, v9r 0.658). The OCR safety net holds: held-out CER 15.3%, below the "
            "18.2% Astra scores on the original handwriting, and unseen-text CER 21.5% (v15: 14.2% and 20.4%). "
            "By the user's rule, similarity and consistency decide and OCR is the safety net. v19 is v18 with the "
            "geometry re-tuned; every current value was confirmed, so the font is identical to v18 and v19 adds "
            "the OCR check."),
    "v15": ("Round 3 (v10-v15) rebuilt the letterforms after the user's visual review (یر had an extra tooth; ک "
            "was round everywhere). v15 has the highest visual similarity of all versions (0.683, vs 0.658 for "
            "v9 under the fixed renderer), the best unseen-text CER (20.4%), and held-out CER 14.2%, well below "
            "the 18.2% Astra scores on the original handwriting. It passes the visual audit in AUDIT.md: shared "
            "bodies (بر/یر/تر/نر identical), the stem ک with a separate slash before most letters, the round ک "
            "before ا/ل, medial م with its loop, and word gaps measured from the handwriting. v9r is slightly more "
            "legible on held-out single words (12.6%), but by the user's rule, matching the handwriting wins as "
            "long as held-out CER stays below the handwriting's."),
    "v9": ("v9 has the best held-out legibility of all versions (12.5% CER, the same as v4/v5), well below the "
           "18.2% that Astra scores on the original handwriting. Its visual similarity (0.648) is the highest "
           "among the legible versions; only v2, v3 and v6 score higher, and each paid for it with 2.6 to 6.5 "
           "points of held-out CER. It is also the only legible version without dot-less glyphs: v5's ث, ش and ژ "
           "forms were missing their dots, which shows up as Astra's ثابت→بابت and اثاث→الف. Its unseen-text "
           "CER (22.0%) is within noise of v5's (20.9%): the difference comes from two phrases where Astra "
           "hallucinated whole words (12 and 11 edits)."),
}


def write(final: str):
    s = json.loads((ITER / "summary.json").read_text())
    f = s[final]
    if "ocr" not in f:
        write_visual(final, f, s)
        return
    base = handwriting_baseline()["summary"]
    vz = s.get("ref-vazir", {})
    o, vo = f["ocr"], vz.get("ocr", {})
    pct = lambda d, k="cer": f"{d[k]:.1%}" if d else "—"
    L = [f"# Heli Matn Hand: final report (`{final}`, 2026-12-11)", "",
         "This branch builds an installable OpenType font from the **2,200 Apple Pencil Persian samples in both "
         "committed databases** (v1 `sha256-6ded9a4d…` and v2 `sha256-964e321d…`). Its legibility is measured "
         "with `gpt-6.2-astra` used as a zero-shot OCR, and every iteration is logged.", "",
         "## Headline numbers", "",
         "Held-out = 220 samples (110 per database) never used to build glyphs or tune anything. Unseen = 180 "
         "strings that are not in either database (80 random letter strings, 50 random phrases, 20 sentences, "
         "30 digit/punctuation strings). CER uses the `feat/ocr` Persian normalisation; lower is better.", "",
         f"| Metric | Original handwriting | **Heli Matn Hand `{final}`** | Vazirmatn (printed reference) |",
         "|---|---:|---:|---:|",
         f"| Astra CER, held-out texts | {pct(base['all'])} | **{pct(o['db_holdout'])}** | {pct(vo.get('db_holdout'))} |",
         f"| Astra exact match, held-out | {pct(base['all'], 'exact')} | **{pct(o['db_holdout'], 'exact')}** | "
         f"{pct(vo.get('db_holdout'), 'exact')} |",
         f"| held-out v1 (single words) | {pct(base['v1'])} | **{pct(o['db_v1'])}** | {pct(vo.get('db_v1'))} |",
         f"| held-out v2 (phrases, digits, punctuation) | {pct(base['v2'])} | **{pct(o['db_v2'])}** | "
         f"{pct(vo.get('db_v2'))} |",
         f"| Astra CER, unseen strings (all) | — | **{pct(o['unseen'])}** | {pct(vo.get('unseen'))} |",
         f"| unseen: random letter strings | — | **{pct(o['pseudo'])}** | {pct(vo.get('pseudo'))} |",
         f"| unseen: random phrases | — | **{pct(o['phrases'])}** | {pct(vo.get('phrases'))} |",
         f"| unseen: sentences | — | **{pct(o['sentences'])}** | {pct(vo.get('sentences'))} |",
         f"| unseen: digits and punctuation | — | **{pct(o['numeric'])}** | {pct(vo.get('numeric'))} |",
         f"| Visual similarity to held-out handwriting | 1.000 | **{f['visual']['similarity']:.3f}** | "
         f"{vz.get('visual', {}).get('similarity', float('nan')):.3f} |",
         f"| Aligned chamfer distance (px) | 0 | **{f['visual']['chamfer_px']:.2f}** | "
         f"{vz.get('visual', {}).get('chamfer_px', float('nan')):.2f} |", "",
         "**Astra reads the font better than it reads the original handwriting** on the same held-out texts. "
         "The font also stays legible on text the OCR has never seen: natural sentences and digit or "
         "punctuation strings are read almost perfectly. The clear weak spot is random letter strings: the "
         "printed Vazirmatn reference is read perfectly there, but without vocabulary to lean on, Astra misreads "
         "about two thirds of the characters of this writer's letterforms.", "",
         "## Why this version", "", FINAL_REASON.get(final, ""), "",
         "The complete per-version table, with the change behind each version and the measured effect, is in "
         "[ITERATIONS.md](ITERATIONS.md). Raw predictions are in `iterations/<version>/ocr.json` and per-sample "
         "visual scores in `iterations/<version>/metrics.json`.", "",
         "## What is in the font", "",
         f"- {f['build']['glyphs']} glyphs, all of them handwritten outlines stroked with the collector's "
         f"5.5 px round pen. No Vazirmatn glyph is embedded.",
         f"- **Body + mark architecture:** {f['build'].get('bodies', '?')} shared single bodies (letters that differ "
         "only by dots or hamza share one: ب پ ت ث ن ی ئ initial/medial, ج چ ح خ, س ش, و ؤ, ی ئ, ا أ ...), "
         f"{f['build'].get('marks', '?')} mark glyphs (dots, hamza, tanwin) attached by GPOS, and "
         f"{f['build'].get('ngrams', '?')} harvested body n-gram ligatures for joined runs of 2-5 letters. ک and گ, "
         "and آ, have their own bodies.",
         f"- **Contextual alternates (`calt`):** {f['build'].get('variants', '?')} body variants for letters that stay "
         "single, learned from the data and accepted only when they improve similarity in their own context.",
         f"- `cmap` = {f['build']['cmap']} code points: the 57 characters that occur in the databases (32 letters, "
         "`آ أ ؤ ئ ء`, tanwin, ZWNJ, space, kashida, `۰–۹`, `، ؛ ؟ ٪ ٫ ٬`) plus 158 aliases that reuse those "
         "glyphs (`ي ى ك`, the Arabic-Indic digits `٠١٢٣٧٨٩`, NBSP, zero-width controls, 137 presentation forms and "
         "6 lam-alef code points).",
         "- `init/medi/fina` forms, `rlig` لا / لآ / لأ (plus لاً and اً), a tanwin `mark` anchor, and a word "
         "space matched to the writer's measured gaps.",
         "- Fallback: `font-family: \"Heli Matn Hand\", Vazirmatn`. Latin letters, ASCII digits and Latin "
         "punctuation are drawn by Vazirmatn (see `showcase/random_mixed_fallback.png`).", "",
         "## Deliverables", "",
         f"- [TTF](fonts/HeliMatnHand-{final}.ttf) · [WOFF2](fonts/HeliMatnHand-{final}.woff2)",
         "- Handwriting vs. font: `showcase/db_comparison_holdout_1..6.png` (all 220 held-out samples, labelled with "
         "similarity and Astra's reading of both) and `showcase/db_comparison_harvest.png`",
         "- Random strings: `showcase/random_pseudo.png`, `random_phrases.png`, `random_sentences.png`, "
         "`random_numeric.png` (labelled with Astra output and CER), plus `random_mixed_fallback.png`",
         "- `showcase/glyph_table.png`, `showcase/index.html` (live tester)",
         "- [ITERATIONS.md](ITERATIONS.md) and `iterations/summary.json`: iteration log with metrics",
         "- [AUDIT.md](AUDIT.md) and `audit/`: the visual audit (defects found, causes, fixes, before/after); "
         "`audit/v19/twins.png` and `audit/v19/cross_spelling.png` are the round-4 consistency sheets",
         "- [CONSISTENCY.md](CONSISTENCY.md): twin check and cross-spelling fidelity of the shared n-gram bodies",
         "",
         "## Method notes", "",
         "- **OCR is zero-shot and unbiased.** Astra gets one image per request with a fixed instruction. It "
         "never sees vocabulary, examples or reference text. Results are cached by image hash. "
         f"{f.get('ocr_requests_used', '?')} requests had been spent when this version was scored (budget 6,000).",
         "- **No test leakage.** Glyphs come only from harvest samples. Candidate choices were optimised on "
         "harvest samples and on validation pseudo-words generated from a separate seed. The held-out samples "
         "and the unseen suites were only ever used to score finished fonts.",
         "- **Round 4.** Same-body letters render the identical body with only their dots or hamza "
         "differing, by construction (GSUB decomposition into body + mark, GPOS mark attachment), checked "
         "both ways by tests: 0 differences across thousands of random dot/hamza twin strings, and ک/گ and ا/آ "
         "always differ. Harvested n-gram ligatures cover most letters inside joined groups.",
         "- **Lessons from the log.** (1) Optimising pixel similarity alone (v2, v3) reliably hurt legibility: it "
         "picked a thicker pen than the collector's 5.5 px and compact, flattened letters. (2) OCR-guided "
         "choices for weak characters (v4, v15) and geometry tuning (v5) improved legibility on unseen text. "
         "(3) Looking at rendered pairs and random text, not only at metrics, exposed systematic defects that "
         "the averages hid. Fixing their root causes (a biased ranking, independent harvesting of letters that "
         "share a body, one glyph per form, a renderer that clipped overhanging ink, an unreliable loop test) "
         "improved looks and legibility together (v10-v14, see AUDIT.md).",
         "", "## Known limitations", "",
         "- Repeated letters in the same context look identical; there is no random variation between "
         "repetitions.",
         "- Random letter strings remain hard for Astra (no language prior); dot clusters drawn as small loops "
         "by this writer are the main source of confusion (ژ→ر, ث→ت).",
         "- Astra is a language model and sometimes hallucinates whole words, so single-run differences of about "
         "1 point CER between versions are within noise.",
         ]
    (OUTPUT / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")

def write_visual(version, entry, summary):
    versions = ["v19"]
    proof = ""
    if int(version[1:]) > 27:
        versions.append("v27")
        proof = f"[v27 and the original handwriting](audit/v27_{version}.png) · "
    versions.append(version)
    build = entry["build"]
    lines = [
        f"# Heli Matn Hand {version}",
        "",
        f"[TTF](fonts/HeliMatnHand-{version}.ttf) · [WOFF2](fonts/HeliMatnHand-{version}.woff2) · "
        f"{proof}[Eight words compared with v19 and the captures](audit/v19_{version}.png) · "
        f"[Related spellings](audit/{version}/joins.png) · [Manual review](AUDIT.md) · "
        "[Consistency](CONSISTENCY.md) · [Iterations](ITERATIONS.md)",
        "",
        "## Capture similarity",
        "",
        "All versions use the same 220 held-out captures, 110 from each collection. "
        "Only the other 1,980 supplied pen strokes for glyph selection and editing. "
        "These numbers measure image similarity. The manual review used no OCR.",
        "",
        "| Measure | " + " | ".join(versions) + " |",
        "|---|" + "---:|" * len(versions),
    ]
    for label, metric in [("Similarity", "similarity"), ("Mean Chamfer distance in px", "chamfer_px"),
                          ("Ink intersection over union", "iou")]:
        scores = [summary[v]["visual"][metric] for v in versions]
        lines.append(f"| {label} | " + " | ".join(f"{n:.5f}" for n in scores) + " |")
    for ds in ("v1", "v2"):
        scores = [summary[v]["visual_by_dataset"][ds]["similarity"] for v in versions]
        lines.append(f"| {ds} similarity | " + " | ".join(f"{n:.5f}" for n in scores) + " |")
    lines.extend([
        "",
        "## Shaping",
        "",
        f"The TTF and WOFF2 cover {build['cmap']} code points. The model contains "
        f"{build['ngrams']} joined bodies, {build['variants']} contextual alternates and "
        f"{build['marks']} separate marks. All outlines derive from Apple Pencil captures.",
        "",
        "The rules use the adjacent body shapes, including the first and last components "
        "of already formed ligatures. Letter variants that differ only by dots or hamza "
        "share outlines. ک and گ retain their distinct strokes, as do ا and آ.",
        "",
        "Use the regular Arabic shaping features, including contextual alternates and mark "
        "attachment. Some handwritten hooks and clustered dots can still be ambiguous at "
        "small sizes. See the manual review for specific cases.",
        "",
    ])
    (OUTPUT / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
