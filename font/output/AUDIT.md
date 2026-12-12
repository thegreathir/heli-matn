# Manual review of Heli Matn Hand v27

[Comparison with v19 and capture references](audit/v19_v27.png) · [Shared bodies before](audit/v19/joins.png) · [Shared bodies after](audit/v27/joins.png)

The review used actual HarfBuzz shaping and FreeType renders. I compared body outlines with the original pen paths and inspected marks separately from the ink in the body. Only که has an exact whole-word reference. The other rows use matching parts of other words, including equivalent bodies that differ in dots.

| Word | What was wrong in v19 | What changed |
|---|---|---|
| هما | The medial م looked like a small tooth. | Kept the high ه from همین‌طور (v1:167) and joined it to the م of اجتماعی (v1:534) before ا. |
| نگین | A disconnected loop and a dot were baked into the گ body. | Recut the joined strokes of بگیریم (v1:295). Before final ن, place the steeper hook from بجنگیم (v1:829) above the stem. |
| کبر | The join stepped down twice and the ب dot fell under ر. | Used the complete کثر ending of حداکثر (v1:414), with the dot under its own tooth. |
| کما | The two diagonals from کمک survived in a single ک, and م had no head. | Combined the upright from کبد (v1:450), the short slash in کمان (v2:951) and the medial م of اجتماعی. |
| که | The initial ک was a closed loop. | Recut the two original pen strokes in v1:61 into an upright and wave with one slash. |
| یعنی | A short extra rise appeared at the join into ی and the ن dot was off centre. | Used the عت join in صنعتی (v1:844), which has the same undotted body as عن. Kept one full tooth and the low exit into ی. |
| عشقم | Final م looked like an elbow. The marks sat unusually far from ش and ق. | Used the headed final م in چپم (v1:697) and shortened the join before ق. Preserved the authentic loop and bar seen in عـشق (v2:660). |
| عیس | The final س lost one of its teeth. | Moved the cut in حبس (v1:302) to include both short teeth and the edge of the bowl. Shifted the ی bar under its own tooth. |

## What changed in later readings

Independent readers transcribed shuffled, unlabelled sheets. The first review of v24 misread کمک and identified a bar touching the bowl in تاریخ. The next review read both correctly but misread نگین. After the hook adjustment in v27 the reader identified all eight intended words, with reservations about کبر and عیس. The final reader had seen an earlier shuffled sheet. This is qualitative feedback, with no OCR score.

v24 had the highest average image similarity in this round (0.68833). v27 (0.68692) retained the later corrections and still slightly exceeded v19 (0.68599). The practical improvement is easiest to see in the missing teeth, the medial and final م heads and the removed stray marks.

## Coverage and remaining risks

- The [v19 inventory](audit/v19/coverage.json) contains 629 joined bodies. Longer matches hid 121 of them in all harvest renders. The [v27 inventory](audit/v27/coverage.json) contains 606 joined bodies, including 108 hidden by longer matches. Explicit probes reached every one in both versions.
- The [v27 sheets](audit/v27/) show every shared body, contextual alternate, joined glyph and separate mark in isolation. The eight-word comparison and related-spelling sheets exercise the assembled words.
- An overlap scan of the 1,980 harvest texts at 40 pixels per em flagged 234 pairs in 212 samples in v19 and 91 pairs in 85 samples in v27. Each pair involves a mark and at least two shared ink pixels. Touching ink can be intentional. This check cannot detect a stray dot inside a body, which is why the isolated review matters.
- Some upper loops can still be confused with dots. Long diagonals can also approach marks on neighbouring letters. The automated checks cover the eight examples and selected related words at 32, 40, 55 and 80 pixels per em.
- The [consistency report](CONSISTENCY.md) checks dot and hamza twins and contrasts. The cross-spelling table measures default joined bodies. The tests also check the contextual alternates in full words.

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
