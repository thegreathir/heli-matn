# Heli Matn Hand: a font built from both handwriting collections

This directory turns the **2,200 Apple Pencil samples** in both committed databases into an installable
OpenType font, **Heli Matn Hand**. The current release is **v101**.
[Read the review](output/REPORT.md) and compare the changes at
[16–32 px](output/audit/v101/screens.png), [with and without marks](output/audit/v101/comparison.png)
and [in sentences](output/audit/v101/paragraphs.png).
[Compare the connected widths with the handwriting](output/audit/v101/spacing.png).
The v101 review used local shaping, raster measurements and independent subagent readings.

| Database | Fingerprint | Samples | Content |
|---|---|---:|---|
| v1 | `sha256-6ded9a4d…` | 1,100 | single words, ZWNJ compounds, hamza, tanwin |
| v2 | `sha256-964e321d…` | 1,100 | new words, 673 expressions/sentences, Persian digits, `، ؛ ؟ ٪ ٫ ٬`, kashida |

| Deliverable | Path |
|---|---|
| Font | [v101 TTF](output/fonts/HeliMatnHand-v101.ttf) · [v101 WOFF2](output/fonts/HeliMatnHand-v101.woff2) · [All releases](output/fonts/) |
| Handwriting vs. font sheets | `output/showcase/db_comparison_holdout_*.png` (all 220 held-out samples), `db_comparison_harvest.png` |
| Random-text sheets | `output/showcase/random_{pseudo,phrases,sentences,numeric}.png`, `random_mixed_fallback.png` |
| Glyph table, live tester | `output/showcase/glyph_table.png`, `output/showcase/index.html` |
| Iteration log | `output/ITERATIONS.md`, `output/iterations/summary.json`, `output/iterations/<v>/{config,metrics}.json` and historical OCR results |
| Visual audit (current and historical) | [Audit](output/AUDIT.md), [v101 results](output/audit/v101/audit.json), [v99 ledger](output/audit/v99/LEDGER.md) and [paired scores](output/audit/v101/scores.csv) |
| OCR baseline on the handwriting | `output/ocr/baseline_handwriting.json` |
| Report | `output/REPORT.md` |

## Font releases

The [archive](output/fonts/) contains the original binaries from Git history and the current release.
The filename follows the iteration number. The embedded version remains as originally built.

| Release | TTF | WOFF2 | Source | Embedded version |
|---|---|---|---|---|
| v101 | [Download](output/fonts/HeliMatnHand-v101.ttf) | [Download](output/fonts/HeliMatnHand-v101.woff2) | [Build configuration](output/iterations/v101/config.json) | 7.01 |
| v100 | [Download](output/fonts/HeliMatnHand-v100.ttf) | [Download](output/fonts/HeliMatnHand-v100.woff2) | [Build configuration](output/iterations/v100/config.json) | 7.00 |
| v99 | [Download](output/fonts/HeliMatnHand-v99.ttf) | [Download](output/fonts/HeliMatnHand-v99.woff2) | [Build configuration](output/iterations/v99/config.json) | 6.99 |
| v43 | [Download](output/fonts/HeliMatnHand-v43.ttf) | [Download](output/fonts/HeliMatnHand-v43.woff2) | [Build configuration](output/iterations/v43/config.json) | 6.43 |
| v27 | [Download](output/fonts/HeliMatnHand-v27.ttf) | [Download](output/fonts/HeliMatnHand-v27.woff2) | `4846707` | 6.27 |
| v19 | [Download](output/fonts/HeliMatnHand-v19.ttf) | [Download](output/fonts/HeliMatnHand-v19.woff2) | `1cfe44e` | 6.19 |
| v5 | [Download](output/fonts/HeliMatnHand-v5.ttf) | [Download](output/fonts/HeliMatnHand-v5.woff2) | `67a62f6` | 5 |

Use `python -m hwfont version` for experiments in `work/fonts/`. To publish a completed
iteration, run `python -m hwfont showcase --version vN` with the new release number.
Commit both `output/fonts/HeliMatnHand-vN.ttf` and `output/fonts/HeliMatnHand-vN.woff2`
along with the generated showcase. Rebuilding an existing release preserves its archived files
and rejects changed font tables. Use a higher number for any font change so the
[Pages build](#github-pages-showcase) serves a fresh URL.

## GitHub Pages showcase

The [live showcase](https://thegreathir.github.io/heli-matn/) has a single editable text box.
The Pages build picks the highest numbered release in [the font archive](output/fonts/)
and uses Jinja2 to render that WOFF2 filename into the [page preload](../site/index.html)
and the [`@font-face` stylesheet](../site/font.css).
Each new release has its own URL. Browsers with a cached page can still request older
versioned web fonts. The site loads Vazirmatn from Google Fonts for fallback text.

To preview the same build locally, run these commands from the repository root and open
`http://localhost:8080`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r site/requirements.txt
(cd font && ../.venv/bin/python -m hwfont.releases)
python3 -m http.server -d _site 8080
```

Set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**.
Merging a [new font release](#font-releases) into `main` redeploys the site.
Changes to the page template, release builder or [workflow](../.github/workflows/pages.yml)
also trigger a deployment. You can rerun **Deploy showcase to GitHub Pages** from **Actions**.

## What is in the font

The `cmap` has exactly **215 code points**: the **57 characters that occur in the databases** plus
**158 aliases**. An alias is a code point that points to an already handwritten glyph (`ي ى ك`,
the Arabic-Indic digits `٠١٢٣٧٨٩` that look the same as Persian ones, NBSP, zero-width controls, 137 Arabic
presentation forms and 6 lam-alef ligature code points). **Every outline comes from the handwriting; no
Vazirmatn glyph is embedded.** Latin letters, ASCII digits, Latin punctuation and anything else that was
never handwritten falls back to Vazirmatn through the font stack:

```css
font-family: "Heli Matn Hand", Vazirmatn;
```

The Python renderer (`hwfont/shaping.py`, `StackRenderer`) does the same thing for the sheets.

## Setup

```sh
cd font
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p vendor && curl -sL -o vendor/vz.zip \
  https://github.com/rastikerdar/vazirmatn/releases/download/v33.003/vazirmatn-v33.003.zip \
  && unzip -q vendor/vz.zip -d vendor/vazirmatn
```

Vazirmatn is used as the layout prior for segmentation and as the fallback when rendering. It is never
shipped inside the font.

## Rebuild v101 without OCR

Run these commands from `font/` after setup. The labelled sheets require Pillow with RAQM and the
FriBidi runtime (Ubuntu package `libfribidi0`). No API key is required.

```sh
.venv/bin/python -m hwfont verify
.venv/bin/python -c "from hwfont.harvest import harvest; harvest(r2=True, name='library_r3', ranker='anatomy')"
.venv/bin/python -m hwfont version v101 --no-ocr --config output/iterations/v101/config.json
.venv/bin/python -m hwfont showcase --version v101
.venv/bin/python -m hwfont.audit_persian
.venv/bin/python -m hwfont.join_audit
.venv/bin/python -m pytest tests -q
```

The v101 generator applies the shared v100 edits in `hwfont/persian.py` and the
new pen cuts in `hwfont/joins.py`. The files `hwfont/positioning_v100.json` and
`hwfont/positioning_v101.json` preserve the reviewed adjustments in font units.
The two audits write proofs, geometry measurements and paired scores under
`output/audit/v101/`. The archive retains v99 and v100 for comparison.
See [coverage and limitations](output/AUDIT.md).

To regenerate the v99 comparison locally on Linux, also build the v71 checkpoint in the work directory.
The comparison uses the archived v43 and v99 binaries. It reuses the frozen split and the original reading records.

```sh
.venv/bin/python -m hwfont version v71 --config output/iterations/v71/config.json
.venv/bin/python -m hwfont.fidelity
.venv/bin/python -m hwfont.gallery
```

Run `.venv/bin/python -m hwfont.comparison 99` to replay a numbered trial from 44 through 99
on the harvest only. See the [ledger](output/audit/v99/LEDGER.md) for settings and results.
From v44 the `refinement` object applies captured strokes, curves and mark adjustments after the v43 review.

The `review` number in a round-4 config applies the corresponding manual edits in
`hwfont/curate.py` after the v19 selection. Patterns use body groups. A leading or trailing
tatweel in a pattern specifies an open join. An alternate can match both neighbouring
edges, even when one belongs to a ligature. The resolver, GSUB lookups and GPOS component
anchors use the same model. The inventory probes in `hwfont/review.py` exercise joined bodies
that never win the longest match in the harvest texts.

The structural review in `hwfont/quality.py` also finds a spelling for every contextual
alternate, counts peaks on simple compiled outlines and checks ink overlaps. For a
blind review, call `reading_sheet(ttf_path, png_path, seed)` and send just the image
to a reader. Compare their literal transcription with the returned list. See
[the audit](output/AUDIT.md) for seeds, scores and the cases that still cause confusion.

## Historical pipeline through v19

```sh
.venv/bin/python -m hwfont verify          # both DBs: fingerprints + per-sample SHA-256
.venv/bin/python -m hwfont harvest         # segment the harvest split into glyph candidates
.venv/bin/python -m hwfont ocr-baseline    # Astra on the held-out ORIGINAL handwriting
.venv/bin/python -c "from hwfont.harvest import harvest; harvest(r2=True, name='library_r3', ranker='anatomy')"
.venv/bin/python -c "from hwfont.versions import prepare_v15; prepare_v15()"  # needs conf_v14 (prepare_v10..v14 first)
.venv/bin/python -m hwfont version v15 --config work/conf_v15.json            # build + score + log
.venv/bin/python -m hwfont showcase --version v15                             # final font + sheets
.venv/bin/python -m pytest tests -q
```

1. **Data** (`data.py`, `split.py`): decompresses both archives and verifies them exactly like
   `collector/server.py`. It also removes iPadOS duplicate pen points (about 45% of raw points in both
   databases). A seeded split holds out **220 samples (110 per database, spread across v2 categories)**
   that are never used to build glyphs or tune anything.
2. **Units** (`units.py`, `charset.py`): contextual forms come from Unicode joining rules, so v1 and v2
   are handled identically. This was checked against both metadata files with 0 mismatches. Digits and
   punctuation are symbol units and the kashida is a connector unit.
3. **Segmentation** (`segment.py`, ported from the v5 branch and extended): a stroke-labelling DP and
   join-point cuts, guided by a bidi-aware Vazirmatn layout so digit runs go left to right. Each
   sentence gets two passes, with the layout re-fitted piecewise after the first. Gaps between letter
   groups and across word spaces are recorded.
4. **Harvest** (`harvest.py`): candidates for each form are ranked by structural validity, typicality and
   segmentation quality. A ridge model learns side bearings and the word-space width from about 4,900
   measured gaps (about 1,100 of them across spaces).
5. **Outlines and font** (`outline.py`, `build.py`): centre lines are stroked with the collector's real
   5.5 px round pen. The font gets `init/medi/fina`, `rlig` (لا لآ لأ, alef + tanwin), a GDEF and a tanwin
   `mark` anchor.
6. **Iterations** (`iterate.py`, `optimize.py`, `select.py`, `ocr_select.py`, `versions.py`): every
   version is a complete font. It is scored on the held-out handwriting (visual) and by Astra on renders
   of the held-out texts plus 180 unseen strings (`textgen.py`).

### Round 3 (v10-v15): letterforms fixed at the root

After a visual review (`یر` had an extra tooth, `ک` was round everywhere), the glyph pipeline was rebuilt.
`harvest(r2=True, name="library_r3", ranker="anatomy")` keeps every candidate. Then:

- **`anatomy.py`**: splits each candidate into body and marks, and computes a structural signature (teeth,
  closed loop, body strokes). Candidates with the most common signature are kept, and the body-only medoid
  over all of them is chosen. This removes the bias that picked a two-tooth `ی` and a round `ک`.
- **`compose.py`**: letters of a rasm group (e.g. initial/medial `ب پ ت ث ن ی ئ`, `ج چ ح خ`, `س ش`,
  `ک گ`) share one body. Each letter keeps its own typical marks, placed at their median offset. The font
  stores these as TrueType composites (`body.*` + `mark.*`).
- **`context.py`, `context_select.py`**: learned contextual alternates (for example the round `ک` before
  `ا/ل`). A variant is kept only if it improves fast-render similarity on harvest samples of its own
  context. One resolver drives both the fast renderer and the generated `calt` rules (test:
  `test_round3.py`).
- **`spacing.py`**: the word space is matched to the measured ink gaps between the writer's words.
- **`audit.py`**: the audit sheets inspected before each version is OCR-scored (`python -c "from hwfont
  import audit; ..."`, see `versions.py`).

## OCR

`hwfont/ocr/astra.py` is a port of the `feat/ocr` transcriber. It calls `gpt-6.2-astra` zero-shot with
the fixed instruction *"Transcribe the Persian handwriting. Return only the text."* Images are cropped and
re-encoded without metadata, and no vocabulary, examples or reference text is ever sent. Results are
cached by image hash and a persistent request budget (6,000) is enforced. **Authentication, billing or
quota errors halt the run (`OcrHalt`) and are never retried or worked around.** CER uses the `feat/ocr`
Persian normalisation (`hwfont/ocr/score.py`).

### Round 4 (v16-v19): read by body shape, dots as marks (`font2.py`, `select4.py`, `consistency.py`)

- Letters share a body only if they differ by **dots or hamza** (و/ؤ, ی/ئ, ا/أ, initial/medial ئ with the ب
  tooth). ک and گ, and آ (madda drawn into the body), have their own bodies.
- **Font:** `init/medi/fina` → `rlig` decomposes each letter into a body + mark (multiple substitution) →
  lam-alef and **harvested body n-gram** ligatures (mark-ignoring, longest first) → `calt` variants →
  GPOS mark-to-base / mark-to-ligature for dots, hamza and tanwin.
- **Body n-grams:** every run of 2-5 joined letters in the harvest samples, keyed by its body groups and
  pooled across spellings. The body is taken whole from the most typical / most similar instance.
- **One resolver** (`font2.tokens`) drives the fast renderer and the generated features. `test_round4.py`
  checks parity with HarfBuzz on every prompt and suite, and checks consistency in both directions.
- `output/CONSISTENCY.md`: twin check and cross-spelling fidelity of shared n-gram bodies.

```sh
.venv/bin/python -c "from hwfont.versions import prepare_v18; prepare_v18()"   # after prepare_v16/v17
.venv/bin/python -m hwfont version v19 --config work/conf_v19.json
.venv/bin/python -m hwfont showcase --version v19
```
