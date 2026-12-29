# Persian screen text audit for v101

[Report](REPORT.md) · [Counts](audit/v101/audit.json) · [All bodies](audit/v101/inventory.json) · [Tooth geometry](audit/v101/teeth.csv) · [Source spacing](audit/v101/pitches.csv) · [Similarity](audit/v101/scores.csv)

## Scope and results

HarfBuzz and FreeType tested 184,443 inputs per size at 16, 20, 24, 32, 40, 55 and 80 px per em. All **1,291,101** controlled renders passed the overlap check. The counts include repeats across suites. Arbitrary longer strings remain a separate risk.

| Scope | Cases per size |
|---|---:|
| All 37 letters and hamza forms in four boundary contexts | 148 |
| Ordered pairs with open or closed ends, with and without U+200C | 10,952 |
| Ordered triples, then all triples split at either internal boundary | 50,653 + 101,306 |
| One or two substitutions on the same skeleton | 10,440 |
| Longer runs including all neighbors of که | 5,878 |
| Initial and medial teeth before کنم with seven dot patterns and three boundary types | 1,554 |
| Inventory witnesses and reading samples | 824 + 488 |
| Captures, including words, sentences, punctuation and digits | 2,200 |

The new 1,554 cases exposed **841** flagged v100 renders across the seven sizes. The main issues were upper marks against the ک slash and hamza or multiple dots reaching into a preceding or following body. V101 clears all of them. The raster test flags two or more common pixels above 100/255 coverage, excluding intentional body seams. A single outline can still contain an unintended stroke. All 117 simple silhouettes with predictable peaks (now including `ن.fina` and `WAW.fina` joins) passed the separate [peak check](audit/v101/profiles.json).

All 719 modeled bodies have witnesses. On 177,312 distinct inputs, the OpenType result matched the generator for glyph IDs, advances and detached mark origins. The 154,071 comparisons sharing the same skeletal contexts agreed after removing the marks. A separate randomized check passed 3,480 twin pairs. The TTF and decoded WOFF2 were compared across the pair suite. All 114 automated tests passed (with 1 skipped). Rebuilding from the saved configuration reproduced both fonts after normalizing the creation and modification times and the resulting checksum. The family retains 944 glyphs, 215 encoded characters, a 1,000-unit em, ascent 3,025 and descent −1,868.

## Geometry and shaping

The generator applies the v100 corrections first, then the recuts in `hwfont/joins.py`. Required GSUB ligatures reserve the upright ک before joined ه. Contextual alternates select the short م exit when the following group is a tooth, including across ligature boundaries. GDEF identifies marks and ligatures. GPOS `mark` uses the component's own anchor and filters intervening marks for local corrections. GPOS `dist` adjusts closed joins, including across U+200C. A normal space interrupts those pair lookups. Five explicit space contexts add clearance for the projecting diagonal.

- `ng.0100` and `ng.0604` use the same ک and tooth cuts. Their detached diagonals differ with available space. The generator trims only the high tips to keep the previous line metrics.
- `ng.0326`, `ng.0357` and `body.uni0645.fina.TOOTH` use the same final loop. The standalone ending gets a 115-unit lead.
- `ng.0359` (`ـین`), `ng.0353` (`ـیف`), `ng.0351` (`ـیو`) and `ng.0128` (`ـبلو`) use tooth-preserving captures or composed joins (`v2:45`, `v2:506`, `v1:834`, `ـبـ + ـلو`). All three compact م alternates (`ng.0579.ctx51`, `ng.0586.ctx52` and `ng.0600.ctx53`) retain their rounded heads with an 85-unit exit before a medial tooth. Two additional `calt` alternates supply a compact `ـین` (`0.88×` width, preserving all 3 peaks) after any `م.medi` and a right-shouldered `body.BEHF.fina` (`v2:532`) after any `BEH.medi`.
- `ng.0338` uses an intact pair of medial teeth. For `ng.0148`, an overly tight captured pair made حبیبی harder to read. The release keeps the v100 head, trims the flat connectors and raises the first tooth. This context retains more space to accommodate repeated bars.
- The v101 settings file records 16 small pen-path adjustments before stroking, 246 component anchor changes, 198 pair changes, 378 local mark adjustments and five overhang changes relative to the recut model. The stroke width is unchanged. The complete list is in `hwfont/positioning_v101.json`.

The tooth ledger measures 359 initial and medial components on 279 bodies, including the unmodified and irregular ones. Crest positions and cut widths use capture pixels. The spacing ledger estimates horizontal distances between consecutive high points. It excludes ambiguous tooth cuts, heights outside 5–20 px, and distances outside 5–32 px. These figures guide inspection. A pen cut can include part of a valley, and its width need not equal the crest distance.

## Calibration and comparison

The fixed harvest contains 1,980 samples. Shuffling the sorted keys with seed 101 assigns the first 330 to validation and the remaining 1,650 to calibration. The underlying historical font was built from the full harvest. The 330 are a check on the new fitting stage. The separate 220 benchmark images supplied no glyphs. Aggregate benchmark results were checked during development, so this is a repeated benchmark.

Measurements used the original translation-only scorer, collector scale and split. Trials compared changes to common mark origins, nonjoining advances and pen paths on the fitting samples. Collision checks and the protected joins excluded unsuitable changes. The reviewed deltas are frozen in the generator. Running `python -m hwfont.audit_persian` builds the structural checks and proofs. Running `python -m hwfont.join_audit` reproduces the paired visual scores, dotless scores and geometry tables.

## Independent reading

Two separate subagents read shuffled numbered images with no key or external OCR. Each identified all 24 items, including all eight target words (with zero hesitation on همین، همیشه and همیشه‌سبز). Both flagged the compact کنم tooth as uncertain (and the 16 px reader flagged شفته). A visual reading cannot establish the Unicode boundary. The shaping tests verify the control directly. See the [16 px results](audit/v101/readings-16.json) and [32 px results](audit/v101/readings-32.json).

## Remaining stress cases

A separate seed-997 sample of 25,000 six-letter strings includes rare hamza sequences and unusual combinations of overhangs and marks. Fewer strings triggered a flag at every size, but the sets differ. The flags include real overlap risks and require further visual review.

| px | v100 | v101 | Resolved | New |
|---:|---:|---:|---:|---:|
| 16 | 1,508 | 1,175 | 404 | 71 |
| 20 | 1,552 | 1,213 | 411 | 72 |
| 24 | 1,634 | 1,300 | 420 | 86 |
| 32 | 1,668 | 1,328 | 423 | 83 |
| 40 | 1,699 | 1,366 | 419 | 86 |
| 55 | 1,748 | 1,419 | 426 | 97 |
| 80 | 1,762 | 1,436 | 425 | 99 |

---

# Persian screen text review for v100

[Release report](REPORT.md) · [Detailed results](audit/v100/audit.json) · [All contextual bodies](audit/v100/inventory.json) · [Peak counts](audit/v100/profiles.json) · [Glyph table](showcase/glyph_table.png)

## Scope and measurements

Run `python -m hwfont.audit_persian` from the configured font directory. The audit compares the archived v99 and v100 TTFs at 16, 20, 24, 32, 40, 55 and 80 px per em. The coverage suite has 182,889 entries per size, including repeats across suites. All 1,280,223 v100 renders cleared the overlap test.

| Suite | Entries per size | Coverage |
|---|---:|---|
| Forms | 148 | 32 Persian letters and 5 alef or hamza forms in four boundary contexts. Each letter follows its joining class. |
| Pairs | 10,952 | Every pair with four outer boundary settings and with or without U+200C |
| Triples | 50,653 | Every ordered triple of the 37 letters |
| Split triples | 101,306 | Every ordered triple with U+200C at either interior boundary |
| Mark variants | 10,440 | One or two letters changed on a witnessed body while holding its skeletal sequence fixed |
| Longer runs | 5,878 | Surrounding forms for critical joins, including all alphabet neighbors of که |
| Inventory | 824 | Witness strings for individual components and substitutions |
| Reading samples | 488 | Reported words, controls, phrases, sentences, punctuation and numerals |
| Handwriting corpus | 2,200 | 1,980 source samples and 220 benchmark samples |

FreeType masks count pixels with coverage above 100/255. Two or more common pixels flag a mark touching another glyph or contact across an unjoined boundary. Connected body seams are intentional and excluded. This test cannot see a duplicate stroke inside one outline, measure optical spacing or prove readability. The [component proof](audit/v100/components.png), [dotless comparisons](audit/v100/comparison.png) and [related joins](audit/v100/related.png) complement it. All 100 simple silhouettes with predictable peak counts passed. Bowls and diagonal overhangs require visual review.

HarfBuzz reached all 717 modeled bodies. On 175,753 distinct probes, glyph IDs, advances and mark origins agreed with the source resolver. All 152,620 repeat comparisons of matching skeletal contexts had the same body glyphs and advances after removing detached marks. An independent [random twin check](CONSISTENCY.md) also passed 3,480 pairs. The 92 automated tests passed. They include TTF versus decoded WOFF2 shaping, the Arabic ك alias, joined که with contextual alternates disabled, and explicit checks for U+200C in این‌که. Both files passed OpenType Sanitizer.

## Positioning and substitutions

The v100 source reuses existing pen paths and recomposes complete components. A required GSUB lookup selects medial ک before ه ahead of the general longest-match lookup. Contextual alternates choose the expanded م exit by the next body group. GDEF and mark-to-ligature positioning retain component indices, including both letters of lam–alef variants.

GPOS `dist` uses the opposing horizontal pen profiles of closed ends and local adjustments for projecting marks or returning strokes. GPOS `mark` uses separate above and below attachment classes, component-specific origins and a filtered contextual adjustment after attachment. The U+200C boundary keeps the letters separate. Required clearance goes on the neighboring glyph. Ordinary spaces interrupt these pairs, with separate positioning for specific overhanging outlines across a space.

The [positioning data](../hwfont/positioning_v100.json) stores reviewed measurements in 1,000 units per em. The 1,041 anchor changes use body, component index and mark. The 510 local shifts use two bodies and a mark. The 1,409 advance overrides and 109 three-glyph adjustments supplement the geometric calculation. These values were fitted using sampled pen distances and screen checks. Retest them when changing the source captures or glyph IDs.

## Blind reading

Two subagents saw only a numbered image. The [16 px sheet](audit/v100/reading-16.png) used seed 904 and the [32 px sheet](audit/v100/reading-32.png) used seed 531. Each reader returned all 24 words correctly, including the contrast عجیبی and حبیبی. Both flagged ف in شفته as uncertain. The smaller-size reader also flagged ح in حبیبی and م in نمک. The larger-size reader flagged گ in این‌گونه. The readers inferred invisible boundaries. These two readings are limited evidence of legibility. No external OCR was used.

## Remaining risk in long strings

The separate stress test uses 25,000 uniformly sampled six-letter strings with seed 997. It includes artificial mark sequences and combinations of several ligatures. The test informed adjustments to spacing, so the comparison describes this set only. Counts below are strings with at least one flagged overlap. New flags identify cases that passed in v99.

| px | v99 | v100 | New flags |
|---:|---:|---:|---:|
| 16 | 6,772 | 1,508 | 170 |
| 20 | 7,089 | 1,552 | 168 |
| 24 | 7,495 | 1,634 | 169 |
| 32 | 7,703 | 1,668 | 180 |
| 40 | 7,995 | 1,699 | 173 |
| 55 | 8,113 | 1,748 | 172 |
| 80 | 8,287 | 1,762 | 174 |

Marks can still collide at the edges of adjacent ligatures and around projecting returns in longer runs. The stress results include examples at each size. Moving every affected mark or widening every occurrence of a shared body also changed ordinary words in trial builds. The release prioritizes the reviewed screen sizes and natural text. Rendering may vary in other shaping engines.

# Manual review of Heli Matn Hand v99

[Release report](REPORT.md) · [Trial ledger](audit/v99/LEDGER.md) · [V43, v71, v99 and the original strokes](audit/v99/harvest-01.png)

The starting release is v43. V71 supplied the first set of local mark corrections, numeral changes, the open م and the angular ending of تاریخ. The latest review retained those fixes, revised medial ج and related bodies, and reduced the clearance needed for the return stroke in چرخ.

| Case | What to inspect |
|---|---|
| هما and کما | The two eyes of ه and the head of م remain distinct. The diagonal in کما is closer to its stem and still detached. |
| مجهز and تصحیح | The medial head occupies its own space. The lower ی bar stays within the bowl. The readings remain difficult. |
| بچرخ and برج | The tail passes above the return. The lower dots stay outside the rim. |
| تگرگ and شاگرد | The ت bar and the ش loop clear the neighboring hook. |
| سلام and شبنم | Three initial teeth and two medial rises survive compilation. |
| تر and تژ | The tall three-dot loop has a separate anchor. Ordinary تر retains its existing position. |

[Body comparison](audit/v99/bodies.png) · [Probes](audit/v99/probes.png) · [Remaining held-out overlaps](audit/v99/flags-01.png) · [Coverage](audit/v99/coverage.json)

The two readers received independently shuffled plates with seeds 38613 and 51803 from `hwfont.comparison.blind`, with v99 first, v43 as the control and `contrasts=True`. Their [readings](audit/v99/readings.json) include all 960 replies. The preference judges separately viewed the same 75 shuffled rows from `strips` with the v43 and v99 paths, the original collector scale and `blinded=True`. The [votes](audit/v99/preferences.json) include the row numbers and middle-column assignment.

---

# Manual review of Heli Matn Hand v43

[Compare v27, v43 and the original pen strokes](audit/v27_v43.png) · [Eight earlier words](audit/v19_v43.png) · [Related spellings](audit/v43/joins.png) · [Release report](REPORT.md)

## What was wrong with سلام

The initial س in v27 came from a cut between two س letters in مؤسس (v1:549).
The cut included a fourth tooth. That same outline appeared 61 times in 60 of the
1,980 harvest samples, including uses of ش. Both captures of سلام show three clear
teeth. The writer used a single sweep in سلاح. We chose the clearer three-tooth
version from v1:67 for both spellings. The change applies to the shared letter body.
The detached م after لا also comes from v1:67, with the neighbouring alef stroke
excluded and the gap fitted to the original.

| Example | What the rendering showed | Change |
|---|---|---|
| سلام، سلامتی، سلاح | An extra rise before the lam-alef | Share the three-tooth initial form and the same lam-alef across these words. |
| نیست، نسترن، سیب | Longer substitutions hid the corrected teeth or swallowed the next letter's rise. | Use shorter, intact joins and count peaks again after compilation. |
| شگفت، خوشگل، شگرف | The ش dots and گ hook formed one knot. In خوشگل the two stems also crossed. | Separate the marks, keep the گ hook and compose the گ and ل stems in order. |
| سطح، شطرنج | The bowl crossed the ط loop or the surrounding pen paths were hard to separate. | Use the joined طح from v1:220 and طر from v1:47. |
| شبنم، می‌بینم | One medial tooth flattened against the next stroke before م. | Reuse the two distinct medial teeth from v1:767 and clear the lower marks. |
| خشک، باغ، چرخ، نژادی | A diagonal, bowl or loop touched an adjacent mark. | Limit the extra clearance to the affected neighbours, including across naturally unjoined letters. |

The [iteration log](ITERATIONS.md) records v28 through v43. Letter groups that differ
only by dots or hamza still share bodies. ک and گ remain distinct, as do ا and آ.
The resolver checks exposed edges after composing ligatures. A space breaks the
context. A half-space breaks cursive joining while allowing HarfBuzz to look past it
for an adjacent spacing adjustment.

## Evidence

| Check | v27 | v43 |
|---|---:|---:|
| Bodies exercised by HarfBuzz, including alternates | 705 / 705 | 698 / 698 |
| Unexpected peak counts in simple bodies | 16 / 56 | 0 / 52 |
| Potential mark overlaps at 40 pixels per em | 91 pairs in 85 samples | 54 pairs in 54 samples |
| Mean similarity across the 60 affected harvest texts | 0.66788 | 0.68056 |
| Similarity to سلام (v1:67) | 0.71964 | 0.95597 |
| Similarity to سلام بر دوستان عزیز (v2:1097) | 0.46864 | 0.55399 |
| Mean similarity across all 220 held-out texts | 0.68692 | 0.68677 |

The examples and the [60-text subset](audit/v43/initial_sin.json) are from the harvest.
Similarity improved on 33 of those 60 texts. The largest declines were عاشق and شگفت.
In شگفت the more widely separated dots and hook also make the letters easier to
distinguish in the blind readings. The independent 220-text
score slipped by 0.00015 overall, with a decrease on v1 and an increase on v2.
v39 scored 0.68776 but left the second tooth of شبنم flat and introduced collisions
in باغ and چرخ. v43 keeps the later structural corrections.

The [v27 inventory](audit/v27/structure.json) and [v43 inventory](audit/v43/structure.json)
give a source, harvest usage and an actual shaping example for every body. The
[ligature probes](audit/v43/coverage.json) reach all 573 joins, including 91 hidden
in the harvest. The peak check measures the upper contour at 160 pixels per em
for simple families with known counts. Loops and complex bowls require visual
review. The overlap check flags two or more shared ink pixels involving a mark,
including intentional touches. The 48 reading items and additional regression
words passed at 16, 20, 32, 40, 55 and 80 pixels per em. Some other texts,
including بچرخ and دلقک, still trigger the wider harvest scan.

## Blind readings

Two independent AI readers per version received numbered images in different
orders without the intended text. Each sheet contained the same 48 items,
including the original eight words, spelling contrasts, uncommon strings and
two phrases. [Literal transcriptions and answer keys](audit/v43/readings.json)
include each shuffle seed. The sheets can be reproduced with
`hwfont.quality.reading_sheet` using the corresponding font and seed.

| Version | First reader | Second reader |
|---|---:|---:|
| v27 | 24 / 48 | 31 / 48 |
| v38 | 33 / 48 | 46 / 48 |
| v43 | 45 / 48 | 45 / 48 |

Readers recognized سلام even with the extra tooth in v27. That is why the tests
also count the peaks directly. Both v43 readers misread هما, whose outline is
unchanged from v27. One mistook the compact و in دو for د. Other individual
misses were گسترده، شکر and نسترن. These are small qualitative reviews with
different readers. They do not establish a general recognition rate.

---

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
