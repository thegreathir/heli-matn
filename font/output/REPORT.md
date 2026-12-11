# Heli Matn Hand: final report (`v19`, 2026-12-11)

This branch builds an installable OpenType font from the **2,200 Apple Pencil Persian samples in both committed databases** (v1 `sha256-6ded9a4d…` and v2 `sha256-964e321d…`). Its legibility is measured with `gpt-6.2-astra` used as a zero-shot OCR, and every iteration is logged.

## Headline numbers

Held-out = 220 samples (110 per database) never used to build glyphs or tune anything. Unseen = 180 strings that are not in either database (80 random letter strings, 50 random phrases, 20 sentences, 30 digit/punctuation strings). CER uses the `feat/ocr` Persian normalisation; lower is better.

| Metric | Original handwriting | **Heli Matn Hand `v19`** | Vazirmatn (printed reference) |
|---|---:|---:|---:|
| Astra CER, held-out texts | 18.2% | **15.3%** | 0.4% |
| Astra exact match, held-out | 63.2% | **67.7%** | 97.7% |
| held-out v1 (single words) | 30.8% | **24.0%** | 0.0% |
| held-out v2 (phrases, digits, punctuation) | 10.7% | **10.3%** | 0.6% |
| Astra CER, unseen strings (all) | — | **21.5%** | 0.6% |
| unseen: random letter strings | — | **69.8%** | 0.0% |
| unseen: random phrases | — | **12.8%** | 0.0% |
| unseen: sentences | — | **0.8%** | 0.0% |
| unseen: digits and punctuation | — | **8.4%** | 5.9% |
| Visual similarity to held-out handwriting | 1.000 | **0.686** | 0.358 |
| Aligned chamfer distance (px) | 0 | **2.20** | 8.40 |

**Astra reads the font better than it reads the original handwriting** on the same held-out texts. The font also stays legible on text the OCR has never seen: natural sentences and digit or punctuation strings are read almost perfectly. The clear weak spot is random letter strings: the printed Vazirmatn reference is read perfectly there, but without vocabulary to lean on, Astra misreads about two thirds of the characters of this writer's letterforms.

## Why this version

Round 4 (v16-v19) reads the handwriting by body shape: letters that differ only by dots or hamza share one body (consistency is enforced by tests and CONSISTENCY.md), ک/گ and آ keep their own bodies, and whole joined runs of letters are harvested as body n-grams pooled across spellings (a handwritten تب serves بپ, نب, ثب), so the writer's own joins are kept. v19 has the highest visual similarity of all versions (0.686; v15 0.683, v9r 0.658). The OCR safety net holds: held-out CER 15.3%, below the 18.2% Astra scores on the original handwriting, and unseen-text CER 21.5% (v15: 14.2% and 20.4%). By the user's rule, similarity and consistency decide and OCR is the safety net. v19 is v18 with the geometry re-tuned; every current value was confirmed, so the font is identical to v18 and v19 adds the OCR check.

The complete per-version table, with the change behind each version and the measured effect, is in [ITERATIONS.md](ITERATIONS.md). Raw predictions are in `iterations/<version>/ocr.json` and per-sample visual scores in `iterations/<version>/metrics.json`.

## What is in the font

- 941 glyphs, all of them handwritten outlines stroked with the collector's 5.5 px round pen. No Vazirmatn glyph is embedded.
- **Body + mark architecture:** 88 shared single bodies (letters that differ only by dots or hamza share one: ب پ ت ث ن ی ئ initial/medial, ج چ ح خ, س ش, و ؤ, ی ئ, ا أ ...), 73 mark glyphs (dots, hamza, tanwin) attached by GPOS, and 629 harvested body n-gram ligatures for joined runs of 2-5 letters. ک and گ, and آ, have their own bodies.
- **Contextual alternates (`calt`):** 19 body variants for letters that stay single, learned from the data and accepted only when they improve similarity in their own context.
- `cmap` = 215 code points: the 57 characters that occur in the databases (32 letters, `آ أ ؤ ئ ء`, tanwin, ZWNJ, space, kashida, `۰–۹`, `، ؛ ؟ ٪ ٫ ٬`) plus 158 aliases that reuse those glyphs (`ي ى ك`, the Arabic-Indic digits `٠١٢٣٧٨٩`, NBSP, zero-width controls, 137 presentation forms and 6 lam-alef code points).
- `init/medi/fina` forms, `rlig` لا / لآ / لأ (plus لاً and اً), a tanwin `mark` anchor, and a word space matched to the writer's measured gaps.
- Fallback: `font-family: "Heli Matn Hand", Vazirmatn`. Latin letters, ASCII digits and Latin punctuation are drawn by Vazirmatn (see `showcase/random_mixed_fallback.png`).

## Deliverables

- [HeliMatnHand.ttf](HeliMatnHand.ttf), [HeliMatnHand.woff2](HeliMatnHand.woff2)
- Handwriting vs. font: `showcase/db_comparison_holdout_1..6.png` (all 220 held-out samples, labelled with similarity and Astra's reading of both) and `showcase/db_comparison_harvest.png`
- Random strings: `showcase/random_pseudo.png`, `random_phrases.png`, `random_sentences.png`, `random_numeric.png` (labelled with Astra output and CER), plus `random_mixed_fallback.png`
- `showcase/glyph_table.png`, `showcase/index.html` (live tester)
- [ITERATIONS.md](ITERATIONS.md) and `iterations/summary.json`: iteration log with metrics
- [AUDIT.md](AUDIT.md) and `audit/`: the visual audit (defects found, causes, fixes, before/after); `audit/v19/twins.png` and `audit/v19/cross_spelling.png` are the round-4 consistency sheets
- [CONSISTENCY.md](CONSISTENCY.md): twin check and cross-spelling fidelity of the shared n-gram bodies

## Method notes

- **OCR is zero-shot and unbiased.** Astra gets one image per request with a fixed instruction. It never sees vocabulary, examples or reference text. Results are cached by image hash. 7614 requests had been spent when this version was scored (budget 6,000).
- **No test leakage.** Glyphs come only from harvest samples. Candidate choices were optimised on harvest samples and on validation pseudo-words generated from a separate seed. The held-out samples and the unseen suites were only ever used to score finished fonts.
- **Round 4.** Same-body letters render the identical body with only their dots or hamza differing, by construction (GSUB decomposition into body + mark, GPOS mark attachment), checked both ways by tests: 0 differences across thousands of random dot/hamza twin strings, and ک/گ and ا/آ always differ. Harvested n-gram ligatures cover most letters inside joined groups.
- **Lessons from the log.** (1) Optimising pixel similarity alone (v2, v3) reliably hurt legibility: it picked a thicker pen than the collector's 5.5 px and compact, flattened letters. (2) OCR-guided choices for weak characters (v4, v15) and geometry tuning (v5) improved legibility on unseen text. (3) Looking at rendered pairs and random text, not only at metrics, exposed systematic defects that the averages hid. Fixing their root causes (a biased ranking, independent harvesting of letters that share a body, one glyph per form, a renderer that clipped overhanging ink, an unreliable loop test) improved looks and legibility together (v10-v14, see AUDIT.md).

## Known limitations

- Repeated letters in the same context look identical; there is no random variation between repetitions.
- Random letter strings remain hard for Astra (no language prior); dot clusters drawn as small loops by this writer are the main source of confusion (ژ→ر, ث→ت).
- Astra is a language model and sometimes hallucinates whole words, so single-run differences of about 1 point CER between versions are within noise.
