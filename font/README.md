# Heli Matn Hand: a font built from the collected handwriting

This directory turns the 1,100 Apple Pencil samples in
`handwriting-data/<fingerprint>/collection.sqlite3.gz` into an OpenType font,
**Heli Matn Hand**, and measures how closely it matches the handwriting and how legible it is.

| Output | Path |
|---|---|
| Font (TrueType / WOFF2) | `output/HeliMatnHand.ttf`, `output/HeliMatnHand.woff2` |
| Handwriting vs. font sheets | `output/showcase/db_comparison_holdout_*.png`, `db_comparison_harvest.png` |
| Random-text sheets | `output/showcase/random_text_sentences.png`, `random_text_strings.png` |
| Glyph table | `output/showcase/glyph_table.png` |
| Interactive tester | `output/showcase/index.html` (open in a browser) |
| Report and metrics | `output/REPORT.md`, `output/iterations/summary.json`, `output/ocr/` |

Persian letters, contextual forms, the لا ligature and the tanwin mark are all
harvested from the handwriting. Glyphs that were never handwritten (Latin letters,
Latin/Persian/Arabic digits, punctuation, symbols) are taken from
[Vazirmatn](https://github.com/rastikerdar/vazirmatn) (SIL OFL 1.1, see `output/OFL-Vazirmatn.txt`).
The Arabic code points ي ى ك map to the handwritten ی and ک.

## Setup

```sh
cd font
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu   # CPU torch
mkdir -p vendor && curl -sL -o vendor/vz.zip \
  https://github.com/rastikerdar/vazirmatn/releases/download/v33.003/vazirmatn-v33.003.zip \
  && unzip -q vendor/vz.zip -d vendor/vazirmatn
```

OCR model weights are downloaded into `~/.cache/huggingface` the first time they are used.

## Pipeline

```sh
.venv/bin/python -m hwfont ocr-bench            # OCR screening on 200 handwritten words
.venv/bin/python -m hwfont harvest              # segment strokes into glyph candidates
.venv/bin/python -m hwfont iterate --versions v0 v1 v2 v3 v4 v5
.venv/bin/python -m hwfont.judge_run v0 v1 v3 v5 v6   # judge-OCR evaluation per version
.venv/bin/python -m hwfont showcase             # final font + sheets
.venv/bin/python -m pytest tests -q
```

1. **Data** (`hwfont/data.py`): decompresses the archive into `work/` and verifies the
   dataset fingerprint and per-sample SHA-256, exactly like `collector/server.py`.
   It removes exact duplicate consecutive pen points (45% of raw points) and fixes a
   seeded 990/110 harvest/held-out split that keeps every glyph form covered.
   **Held-out words are never used to build glyphs.**
2. **Segmentation** (`hwfont/segment.py`): each word is shaped with Vazirmatn through
   HarfBuzz to get the expected layout of letters. A dynamic program labels each pen
   stroke as part of a connected letter group or as an accessory (dots, bars, madda).
   Each group's main stroke is then cut into letters at join points: low, leftward
   points near the writer's baseline. Cut positions combine x position with a
   per-form arc-length model learned from the data (EM, bounded to 0.6–1.6× the
   reference). Letters in the ح family are joined from the top of their head.
3. **Candidates** (`hwfont/harvest.py`): every form gets a ranked list of
   candidates, sorted by structural validity (expected dots and bars present),
   typicality (chamfer medoid) and segmentation quality. Per-form side bearings are
   fitted by ridge regression to the measured gaps between letter groups.
4. **Outlines and font** (`hwfont/outline.py`, `hwfont/build.py`): centre lines are
   placed on the baseline so joins connect, then expanded with the collector's real
   5.5 px round pen using `skia-pathops`. The font is assembled with `fontTools`:
   `init/medi/fina` GSUB, `rlig` for لا and alef+tanwin, GDEF, and the Vazirmatn
   fallback scaled to the handwriting's alef height.
5. **Iteration** (`hwfont/iterate.py`, `hwfont/select.py`, `hwfont/ocr_select.py`): each
   version is a complete font, scored by visual similarity to the held-out
   handwriting (`hwfont/metrics.py`: aligned chamfer distance, dilated IoU, and
   proportions) and by the judge OCR (`hwfont/judge.py`).

## OCR judge

None of the available OCR models reads this writer's handwriting reliably (see
`output/ocr/screening.md`). The best off-the-shelf model,
`mohajesmaeili/Qwen3-VL-2B-Persian-Arabic-Ocr-v1.0`, is therefore used as a **relative judge**:
the font should be read at least as well as the original handwriting of the same
words. Random letter strings (no language prior) and random phrases are also
scored. Renders were additionally inspected by eye.
