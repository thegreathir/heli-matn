# Heli Matn Hand v27

[TTF](fonts/HeliMatnHand-v27.ttf) · [WOFF2](fonts/HeliMatnHand-v27.woff2) · [Eight words compared with v19 and the captures](audit/v19_v27.png) · [Related spellings](audit/v27/joins.png) · [Manual review](AUDIT.md) · [Consistency](CONSISTENCY.md) · [Iterations](ITERATIONS.md)

## Capture similarity

All versions use the same 220 held-out captures, 110 from each collection. Only the other 1,980 supplied pen strokes for glyph selection and editing. These numbers measure image similarity. The manual review used no OCR.

| Measure | v19 | v27 |
|---|---:|---:|
| Similarity | 0.68599 | 0.68692 |
| Mean Chamfer distance in px | 2.20399 | 2.18483 |
| Ink intersection over union | 0.56023 | 0.56081 |
| v1 similarity | 0.70735 | 0.70907 |
| v2 similarity | 0.66463 | 0.66477 |

## Shaping

The TTF and WOFF2 cover 215 code points. The model contains 606 joined bodies, 30 contextual alternates and 73 separate marks. All outlines derive from Apple Pencil captures.

The rules use the adjacent body shapes, including the first and last components of already formed ligatures. Letter variants that differ only by dots or hamza share outlines. ک and گ retain their distinct strokes, as do ا and آ.

Use the regular Arabic shaping features, including contextual alternates and mark attachment. Some handwritten hooks and clustered dots can still be ambiguous at small sizes. See the manual review for specific cases.
