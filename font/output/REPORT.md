# Heli Matn Hand — Project Report (`v5`, 2026-12-08)

## Executive Summary

This branch (`feat/handwriting-font-v5-2026-12-08`) turns the 1,100 Apple Pencil Persian handwriting samples in `handwriting-data/sha256-6ded9a4d.../collection.sqlite3.gz` into an installable OpenType font (**Heli Matn Hand**, published from iteration **`v5`**) with Vazirmatn fallback strictly limited to uncollected glyphs (Latin letters, digits, and punctuation).

| Metric | Vazirmatn Bold (`v0`) | Real Handwriting (held-out) | **Heli Matn Hand (`v5`, final)** |
| :--- | ---: | ---: | ---: |
| **Visual similarity (110 held-out words)** | `0.339` | `1.000` (reference) | **`0.690`** |
| **Aligned Chamfer distance (px)** | `7.36 px` | `0.00 px` | **`2.14 px`** |
| **Dilated ink IoU** | `0.347` | `1.000` | **`0.569`** |
| **Judge OCR CER — held-out DB words** | `0.9%` (`95.5%` exact) | `64.3%` (`4.5%` exact) | **`61.7%` (`5.5%` exact)** |
| **Judge OCR CER — random DB phrases** | `1.4%` (`87.5%` exact) | — | **`59.4%` (`4.2%` exact)** |
| **Judge OCR CER — random pseudo-words** | `11.8%` (`53.3%` exact) | — | **`90.7%` (`0.0%` exact)** |
| **Font validity (`ots-sanitize` + `pytest`)** | — | — | **PASS (all tests green)** |

**Headline result:** On the 110 held-out words never used to harvest glyphs, `v5` cuts the average ink distance to the real handwriting from `7.36 px` (Vazirmatn) down to **`2.14 px`** (`similarity 0.690`), and the relative OCR judge (`qwen3vl_fa`) reads `v5` slightly **better** than it reads the original handwriting of those exact same words (`61.7%` vs. `64.3%` CER).

---

## 1. What Happened

### 1.1 Input Data & Split (`hwfont/data.py`)

- Verified the committed gzipped SQLite archive (`collection.sqlite3.gz`): all 1,100 prompts match `farsi_words_1000.json` and `farsi_words_metadata.json` (`sha256-6ded9a4dc47de962b517b765ca792d47c77bd84336112a996be8e9ebf530a624`), with valid SHA-256 hashes, 1000×420 PNGs, and full Apple Pencil telemetry.
- Removed **91,632 exact consecutive duplicate pen points** (`44.99%` of the 203,663 raw points, caused by iPadOS WebKit `getCoalescedEvents()` emitting length-2 duplicates) before any geometry or velocity calculations.
- Created a deterministic, coverage-preserving **990 harvest / 110 held-out split** (`seed = 1403`, keeping `>= 3` harvest words for every contextual form where available). Held-out words are never used to harvest glyphs or tune parameters.

### 1.2 Phase 1 — OCR Screening & Judge Selection (`hwfont/ocr/`)

We benchmarked six open-source OCR models on CPU against the real handwritten images to find a reliable automated judge (initial gate: `CER <= 10%`, `exact >= 70%`):

| Engine | Model | Subset | CER | WER | Exact | s/img (CPU) | Gate |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| `qwen3vl_8b` | `Qwen/Qwen3-VL-8B-Instruct` | 60 words | `60.5%` | `107.5%` | `13.3%` | `20.79` | fail |
| `qwen3vl_fa` | `mohajesmaeili/Qwen3-VL-2B-Persian-Arabic-Ocr-v1.0` | 200 words | `63.7%` | `105.0%` | `5.5%` | `2.48` | fail |
| `persian_ocr` | `WeightedAI/Persian_OCR` (CNN+Transformer CTC) | 200 words | `78.7%` | `100.0%` | `0.5%` | `0.06` | fail |
| `tesseract` | Tesseract 5.5 (`fas`, printed) | 200 words | `81.2%` | `102.3%` | `2.0%` | `<0.01` | fail |
| `trocr_fa` | `hezarai/trocr-base-fa-v2` | 40 words | `>100%` | `>100%` | `0.0%` | `0.40` | fail (hallucinates) |
| `surya_fa_hw` | `Reza2kn/surya-ocr-2-persian-handwriting-369k` | 8-word smoke | — | — | — | `~6.7` | aborted (model card itself reports `74.6%` CER on held-out real handwriting) |

**Decision:** No off-the-shelf model met the absolute gate on this writer's handwriting. Rather than fine-tuning a writer-specific OCR, we adopted **`qwen3vl_fa` as a relative judge** (requiring the font to match or beat the judge's accuracy on the original handwriting of the same held-out words), combined with **direct visual inspection** of glyph tables and side-by-side comparison sheets.

### 1.3 Phase 2 — Stroke Segmentation & Glyph Harvesting (`hwfont/segment.py`, `hwfont/harvest.py`)

A simple stroke-counting heuristic matched only 58% of words because writers draw multi-dot marks as bars or loops, merge strokes, and write right-to-left with varied proportions. The pipeline instead:

1. **Shapes each word with Vazirmatn via HarfBuzz** to obtain the expected contextual letter units (`isol`, `init`, `medi`, `fina`, plus `لا`/`لآ`/`لأ` ligatures and tanwin `ً`) and horizontal layout.
2. **Labels strokes via dynamic programming** into connected letter components vs. accessories (dots, ک/گ bars, ط/ظ stems, آ madda, hamza).
3. **Cuts each component's main stroke into letters** using a monotone DP that balances expected x-position, writer baseline proximity, leftward motion, and **per-form arc lengths learned via 2-round EM** (bounded to `0.6–1.6×` dot-free Vazirmatn skeleton lengths).
4. **Handles high-entry joins (`ح ج چ خ`)**: medial and final forms of the ح family are entered from the top of the head rather than the baseline, so their join cut relaxes the baseline penalty and `outline.py` adds a short rising connector from the baseline to the head.
5. **Learns per-form side bearings** via ridge regression on the 1,276 measured inter-component gaps in the harvest set (naturally capturing negative bearings on `ر ز و` finals and wider bearings on `ص ش` initials).
6. **Ranks candidates per form** by structural validity (expected dots/bars present, non-flat ح-family heads), chamfer-medoid typicality, and segmentation quality. All 1,100 words segment with **0 failures**, yielding 132 distinct contextual forms/ligatures.

### 1.4 Phase 3 — Font Construction (`hwfont/outline.py`, `hwfont/build.py`)

- Converts smoothed stroke centerlines into TrueType quadratic outlines (`UPM = 1000`, `26.83 units/px`, real `5.5 px` collector round pen via `skia-pathops`).
- Aligns entry/exit join points to `y = 0` so neighboring cursive glyphs connect cleanly without gaps.
- Assembles OpenType tables with `fontTools`: `init`/`medi`/`fina` GSUB substitutions, `rlig` for mandatory `لا`/`لآ`/`لأ` and alef+tanwin ligatures, `GDEF`, Arabic `ي ى ك` → Persian `ی ک` cmap aliases, and ZWNJ (`U+200C`) zero-width support.
- Merges **243 fallback glyphs** (Latin, ASCII & Persian/Arabic digits, punctuation, symbols) from **Vazirmatn Bold** (matched to stroke weight, scaled to the handwriting's alef height), prefixed `vz.`, with zero Persian code-point overlap and OFL-1.1 license attribution.

### 1.5 Iteration Progression (`v0` → `v6`)

| Version | Change | Similarity (held-out) | Chamfer (px) | IoU | Judge CER: Font (held-out) | Judge CER: Handwriting | Judge CER: Phrases | Judge CER: Pseudo |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `v0` | Vazirmatn Bold at matched alef height (reference) | `0.339` | `7.36` | `0.347` | `0.9%` | `64.3%` | `1.4%` | `11.8%` |
| `v1` | Arc-length EM harvest + learned bearings; medoid candidate per form | `0.667` | `2.40` | `0.544` | — | — | — | — |
| `v2` | Global parameter tuning (smoothing, bearing gain/offset, join easing, dots) | `0.668` | `2.40` | `0.548` | — | — | — | — |
| `v3` | Per-form coordinate-descent candidate selection on harvest similarity (2 sweeps) | `0.692` | `2.09` | `0.569` | `67.4%` | `64.3%` | `58.3%` | `90.7%` |
| `v4` | Re-tune + wider candidate pool (`K = 10`) | `0.692` | `2.11` | `0.571` | — | — | — | — |
| **`v5`** | **Round-2 harvest (ح-family high joins + connector, dot-free reference arcs, structural dot/bar filter) + tuning + selection** | **`0.690`** | **`2.14`** | **`0.569`** | **`61.7%`** | **`64.3%`** | **`59.4%`** | **`90.7%`** |
| `v6` | Experimental OCR-guided refinement of 16 weakest forms of `v5` (unjudged on holdout) | `0.687` | `2.20` | `0.567` | — | — | — | — |

```mermaid
xychart-beta
  title "Held-out visual similarity across iterations"
  x-axis [v0, v1, v2, v3, v4, v5, v6]
  y-axis "similarity" 0 --> 1
  bar [0.339, 0.667, 0.668, 0.692, 0.692, 0.690, 0.687]
```

**Why `v5` was published as final:** Visual inspection of `v3` revealed flattened medial `ح/خ/ج` heads and occasional missing dots; `v5` fixed both, improved held-out judge OCR CER by **5.7 percentage points** (`67.4%` → `61.7%`, beating the `64.3%` real-handwriting baseline), and preserved `0.690` held-out similarity. `v6` was run as an experimental OCR-guided tweak of 16 forms (`0.687` similarity) before iterations were stopped; because `v6` was not evaluated on the held-out OCR suite, **`v5`** is shipped as the verified final release.

---

## 2. What Was Produced

### Final Font & License (`font/output/`)
- [`HeliMatnHand.ttf`](HeliMatnHand.ttf) (`121 KB`) — TrueType OpenType font built from `v5` (381 glyphs: 138 handwritten/control + 243 `vz.*` fallback).
- [`HeliMatnHand.woff2`](HeliMatnHand.woff2) (`56 KB`) — Web-optimized WOFF2 build.
- [`OFL-Vazirmatn.txt`](OFL-Vazirmatn.txt) — SIL Open Font License 1.1 notice for Vazirmatn fallback glyphs.

### Showcase & Visual Verification (`font/output/showcase/`)
- [`db_comparison_holdout_1.png`](showcase/db_comparison_holdout_1.png), [`db_comparison_holdout_2.png`](showcase/db_comparison_holdout_2.png), [`db_comparison_holdout_3.png`](showcase/db_comparison_holdout_3.png) — Side-by-side **handwriting vs. Heli Matn Hand** for all 110 held-out words, labeled with similarity scores and judge OCR outputs on both handwriting and font.
- [`db_comparison_harvest.png`](showcase/db_comparison_harvest.png) — Side-by-side comparison for 40 sampled harvest words.
- [`random_text_sentences.png`](showcase/random_text_sentences.png) — General Persian sentences plus mixed Persian/Latin/digit/punctuation lines exercising Vazirmatn fallback and bidi layout.
- [`random_text_strings.png`](showcase/random_text_strings.png) — Random letter strings (pseudo-words with no language prior) and random multi-word phrases.
- [`glyph_table.png`](showcase/glyph_table.png) — All handwritten contextual forms and ligatures on a common baseline.
- [`index.html`](showcase/index.html) — Interactive browser tester loading `HeliMatnHand.woff2` with live size slider.

### Metrics, Pipeline Code & Tests
- [`iterations/summary.json`](iterations/summary.json), `iterations/v0..v6/metrics.json`, `iterations/v0,v3,v5/ocr.json` — Complete per-version metrics and OCR predictions.
- [`ocr/screening.md`](ocr/screening.md), [`ocr/screening.json`](ocr/screening.json), [`ocr/screening_8b.md`](ocr/screening_8b.md), [`ocr/screening_8b.json`](ocr/screening_8b.json) — Phase 1 OCR benchmark records.
- `font/hwfont/` — Reproducible Python pipeline (`data.py`, `segment.py`, `harvest.py`, `outline.py`, `build.py`, `shaping.py`, `fastrender.py`, `metrics.py`, `select.py`, `iterate.py`, `judge.py`, `judge_run.py`, `ocr_select.py`, `ocr_iter.py`, `showcase.py`, `ocr/`).
- `font/tests/` — Automated verification suite (`test_textnorm.py`, `test_segment.py`, `test_font.py` including `ots-sanitize`).

---

## 3. Known Limitations & Directions for Future Experiments

1. **Pseudo-word legibility (`90.7%` CER on `qwen3vl_fa`)**: While `v5` matches/beats the original handwriting on real words, off-the-shelf print-trained OCR still struggles heavily with cursive handwritten letterforms without word-level context. Future experiments could evaluate `v6` on the held-out OCR suite or train a lightweight writer-adapted CTC/VLM recognizer on synthetic+real data.
2. **Single glyph per contextual form**: Repeated letters share one outline. Adding 2–3 harvested alternates per common form cycled via OpenType `calt` would add natural handwriting variation.
3. **Pressure-modulated strokes**: Outlines currently use a constant `5.5 px` round pen matching the collector canvas; the database preserves Apple Pencil pressure and tilt per point for variable-width brush outlines in future iterations.
