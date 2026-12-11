# Visual audit log (rounds 3 and 4)

From v10 on, every version is rendered into audit sheets under `audit/<version>/`, and I inspect them before any OCR money is spent:
- per-letter sheets: real **harvest** words, handwriting next to the font;
- pair grids: every joining letter followed or preceded by one letter of each neighbour class;
- random real words and random letter strings.

Held-out samples are never used in the audit.

![before/after](audit/before_after_v9_v14.png)

| # | Found in | Defect (what looked wrong) | Root cause | Fix | Fixed in | Status |
|---|---|---|---|---|---|---|
| 1 | v9 (user) | `یر` has an extra tooth (`بر` is right) | The ranking cut each pool to the 60 most easily segmented candidates, then took a chamfer medoid, which favoured mis-cuts. 51 of 60 ی.init candidates have one tooth; the shipped one had two. | Structural-signature majority vote, then a medoid over all candidates (`anatomy.py`) | v10 | fixed |
| 2 | v9 (user) | `ک` is round before every letter; the handwriting has a stem plus a separate slash, except before ا/ل | (a) Same ranking bias: 153 of 180 ک.init samples are stems. (b) Only one glyph per form. | (a) Body-only typicality, so the long slash cannot dominate. (b) Learned contextual alternate KAF.init@ALEFLAM (`calt`) | v10 / v13 | fixed |
| 3 | v9 (user) | `بر`, `یر`, `تر`, `نر` bodies differ | Letters with the same body were harvested independently | Shared rasm-group bodies plus letter-specific marks, as TrueType composites (`compose.py`). A test asserts one body component. | v12 | fixed |
| 4 | v10 audit | The ک slash is cut off at the start of a line in all sheets and OCR renders | The renderer clipped ink outside the advance box. This affected every version's scores (the slash reaches 1,500 units past a 260-unit advance). | 2,500-unit render margin + crop to ink; v9 re-scored as `v9r` | v10 | fixed |
| 5 | v10 OCR | Teeth of ت/ب/پ/ی too short; Astra skipped them (ت errors 36→67) | The signature had height flags with arbitrary thresholds; the majority side was the short teeth | Signature = teeth, closed loop, body-stroke count; height left to the medoid | v11 | fixed |
| 6 | v11 audit | Medial `م` drawn as a flat dash (همیشه read as هیسه); ش.medi without dots | The loop test (distance over a 20 px arc) missed this writer's 5–8 px loops, so the majority vote chose the dashes; the one-glyph ranking also took a dotless ش | Geometric self-intersection loop test; composed marks | v12 | fixed |
| 7 | v11 audit | `ت.init` carried a stray mark (dash plus a hook) | A whole-glyph candidate included a neighbour's mark | Marks are now the typical mark of each letter, placed at its median offset from the body | v12 | fixed |
| 8 | v12 audit | Words run together compared with the handwriting | The space was tuned on pixel similarity (13 px), which rewards compact renders | Measured instead: the writer's median ink gap across a space is 19.5 px; space set to 16 px (gap 19.6 px) | v14 | fixed |
| 9 | v13 audit | `گ` hook sits high above a short stem | Matches the writer: his گ hook is drawn detached and high (see `audit/v13/letters_09.png`) | — | — | accepted (faithful) |
| 10 | v13 audit | Medial `ه` is a slanted double loop dipping below the line | Matches the modal handwritten form (49 of 85 samples) | — | — | accepted (faithful) |
| 11 | v13 audit | Random letter strings are read poorly by Astra | No language prior, and this writer's dot clusters are small loops (ژ→ر, ث→ت) | OCR-guided body choice for the weakest letters (v15) | v15 | see ITERATIONS.md |
| 12 | user (round 4) | Same-body letters must be consistent in general, not only ک or تر; a handwritten تب should serve بپ | Bodies were shared per letter, but joined groups were still cut into letters and re-assembled | Body + mark architecture (GSUB decomposition, GPOS marks) and harvested body n-grams pooled across spellings (`font2.py`); twin tests in both directions | v16 / v17 | fixed |
| 13 | user (round 4) | ک and گ are not the same | v15 had put ک/گ in one body group | ک, گ and آ have their own bodies (slash, hook, madda in the body); hamza works like dots (و/ؤ, ی/ئ, ا/أ share a body) | v16 | fixed |
| 14 | v17 cross-spelling sheet | Some n-gram bodies lost a tooth (e.g. سیخ) | The most typical instance is not always the most faithful | Each n-gram picks among its top-3 instances by similarity on the harvest words that use it (229 of 424 switched) | v18 | improved |
| 15 | v18 audit | A final ی tail can crowd the next word (خاکستری قهوه‌ای) | The writer's final ی sweeps far left; the word space is a single measured value | — | — | accepted (faithful to the source; noted) |

![round 4 twins](audit/v19/twins.png)
