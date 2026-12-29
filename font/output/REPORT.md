# Heli Matn Hand v101

[Install the TTF](fonts/HeliMatnHand-v101.ttf) · [Download WOFF2](fonts/HeliMatnHand-v101.woff2) · [Local tester](showcase/index.html) · [Audit](AUDIT.md)

Version 7.01 restores compact handwritten joins across the shared ن، ب، پ، ت، ث، ی and ئ tooth family. The mean similarity on the 220 benchmark samples is **0.69291**, up from **0.68775** in v100 and **0.69237** in v99. The improvement over v99 is small. Both earlier fonts remain in the archive.

[Native screen sizes](audit/v101/screens.png) · [Pen strokes and anchors](audit/v101/components.png) · [Related joins](audit/v101/related.png) · [Sentences](audit/v101/paragraphs.png)

![Captured handwriting with v99, v100 and v101 at the same scale](audit/v101/spacing.png)

## Findings and repairs

The v100 generator joined several separately cut components that each contained part of the connecting stroke. Extra flat segments accumulated between teeth. A wider entrance to final م and a 210-unit exit from medial م then amplified the difference. The new generator prefers intact pen runs and keeps the lead into the next component only where needed. It selects these forms by joining position and shared skeleton. There are no word-specific substitutions.

| Example | Shared change |
|---|---|
| عجیبی، عجیبه | Preserve the separate ع/غ head and ج/چ/ح/خ middle. The original cut assigned part of the second head to the first. Both words match v100 pixel for pixel at all seven sizes. |
| رفتم | Keep the open ف and distinct ت tooth. Use a complete final م loop with a short incoming lead after a tooth. |
| شفته | Retain the three س/ش rises, ف/ق loop and single medial tooth. The earlier split included a rise from the neighboring component. The v100 rendering is unchanged. |
| نکنم، بکنم، نکنید | Take the initial tooth, upright ک and next tooth together from نکنید. Use the diagonal from بکنیم at an open start and a shorter diagonal inside connected runs. Keep one tooth before م and remove the extra stretch. |
| همین، همیشه | Keep the rounded م head in همـ and reduce the extra exit before a medial tooth from 210 to 85 units across همـ، ـهمـ and کمـ. Replace tooth-swallowing BEH.medi + final shortcuts (ـین، ـیف، ـیو، ـبلو) with intact tooth-bearing captures, add a compact contextual ـین alternate after م.medi, and add a right-shouldered final ب/ت alternate after BEH.medi. |
| این‌که | Keep U+200C with zero advance and a real joining break. Retain the clearance between the ن dot and the diagonal, and preserve the initial alef gap at 16 and 20 px. |
| سکه | Keep the required upright ک before joined ه, including Arabic ك input. Longer runs cannot consume this ک first. The v100 rendering is unchanged. |

## Comparison with the handwriting

Widths below measure the largest connected ink region in original collector pixels. Detached marks and diagonals are excluded. The two exact همین crops come from همین الآن and همین‌طور. The collection has no standalone نکنم. The nearest opening and ending establish local shapes, with no exact overall width target.

| Text | Capture | v99 | v100 | v101 |
|---|---:|---:|---:|---:|
| نکنم | — | 71 | 89 | **64** |
| نکنید, shared opening | 78 | 74 | 88 | **67** |
| بشکنم, shared ending | 95 | 108 | 118 | **107** |
| همین | 94 and 97 | 106 | 115 | **98** |

The whole-word spans still differ on the two partial references. Full ink similarity improves on both, including their dots and diagonal. These are fitting examples. The benchmark is reported separately.

| Capture | v99 | v100 | v101 |
|---|---:|---:|---:|
| نکنید (v1:505) | 0.70771 | 0.40187 | 0.72612 |
| بشکنم (v1:893) | 0.80167 | 0.67924 | 0.82905 |
| بکنیم (v1:339) | 0.89278 | 0.61673 | 0.82234 |
| تکثیر (v1:965) | 0.74690 | 0.50874 | 0.73729 |
| همین الآن (v2:59) | 0.72349 | 0.68201 | 0.74425 |
| همین‌طور (v1:167) | 0.65254 | 0.61765 | 0.64083 |

## Similarity and tradeoffs

| Sample group | Count | v99 | v100 | v101 |
|---|---:|---:|---:|---:|
| Fitting | 1,650 | 0.72414 | 0.71594 | 0.72846 |
| Validation | 330 | 0.72509 | 0.71346 | 0.72040 |
| Benchmark | 220 | 0.69237 | 0.68775 | **0.69291** |
| Benchmark with detached marks removed | 220 | 0.70106 | 0.69820 | **0.70214** |
| Entire collection | 2,200 | 0.72111 | 0.71275 | 0.72370 |

On the benchmark, 90 samples improved over v100, 81 were unchanged and 49 declined. The largest declines include چشم در چشم, واژه‌سازی and اسم نیک. Both databases improved over v100. The v1 benchmark subset and the 330 validation samples remain below v99. The [paired scores](audit/v101/scores.csv) include every capture and the dotless comparisons.

Both independent readers identified all 24 items on the shuffled 16 and 32 px sheets, including all eight target words (همین، همیشه and همیشه‌سبز had no hesitation; both flagged the compact کنم tooth as uncertain). The [audit](AUDIT.md) documents these readings, the remaining synthetic stress failures and the limits of the tests. No external OCR was used.

![v100 and v101 with and without detached marks](audit/v101/comparison.png)

---

# Heli Matn Hand v100

[Install the TTF](fonts/HeliMatnHand-v100.ttf) · [Download WOFF2](fonts/HeliMatnHand-v100.woff2) · [Local tester](showcase/index.html) · [Audit](AUDIT.md)

This release targets Persian screen text at 16–32 px. It preserves the pen width, ascender, descender, 215 encoded characters and original handwriting sources. Both fonts carry version 7.00. The archive retains v99 for comparison.

[Screen sizes](audit/v100/screens.png) · [Related words](audit/v100/related.png) · [Pen paths and mark origins](audit/v100/components.png) · [Sentences](audit/v100/paragraphs.png)

![Before and after for the eight examples, also shown with detached marks hidden](audit/v100/comparison.png)

## Findings and repairs

| Example | Cause | Change to the shared design |
|---|---|---|
| عجیبی | The cut in sample v2:105 included the ج head in ع and part of the next tooth in ج. | Recompose the ع/غ entry and ج/چ/ح/خ middle from separate complete strokes. Preserve the exit and lower marks through longer runs. |
| رفتم | The short ف join and tooth before final م shared too little horizontal space. | Open the ف loop and retain a distinct tooth and a separate م loop. Extend the incoming connection to م after the tooth family. |
| شفته | A medial capture included another rise from its neighbor. | Rebuild the س/ش, ف/ق and tooth sequence. Keep three rises, one loop and one tooth before ه. |
| نکنم | A cut through the ک and following tooth carried an extra rise into the next component. | Use the upright medial ک, a clean single tooth and the separate final م. Reposition the diagonal. |
| همین، همیشه | A short exit from the compact م hid the beginning of the next medial tooth. | Lengthen that exit by 210 font units when a tooth follows, including at ligature boundaries. Preserve the shape of the head and move its anchors with it. |
| این‌که | U+200C stopped joining but left the projecting diagonal and ن dot in the same space. | Adjust clearance between closed bodies and shift affected marks locally. The zero-width control remains in the text and carries no advance. |
| سکه | A longer preceding substitution consumed ک before the ه join could be selected. | Reserve medial ک with either joined ه form in required ligatures. Initial ک already has an upright form in these joins. Retain the round variant in other contexts. |

## Spacing compared with the original handwriting

![Original Apple Pencil samples beside v99 and v100, with connected widths at the capture scale](audit/v100/spacing.png)

The connected body of **همین** measures **94 and 97 px** in two original captures, **106 px** in v99 and **115 px** in v100. The new body is 19–22% wider than the handwriting. Both captures show a compact connection between م and ی. The source images are crops from همین الآن (v2:59) and همین‌طور (v1:167).

There is no exact **نکنم** among the 2,200 captures. Its connected body increased from **71 to 89 px**. The opening نکنـ occurs in نکنید (v1:505), which measures 78 px in the capture and 88 px in v100. The ending ـکنم occurs in بشکنم (v1:893), which measures 95 px in the capture and 118 px in v100. These are whole-word spans for the two reference words. They do not establish an exact target width for نکنم.

I measured the horizontal extent of the largest connected ink component at the same pixel scale used for similarity scoring, with grayscale values below 160 counted as ink. The bars exclude detached strokes. The image enlarges every sample equally. For both target words, disabling GPOS `dist` left the advance unchanged. The added width comes from the revised connected shapes and their advances. In همین, 210 of the 251 additional advance units come from the extended م exit.

## Other affected forms

The review also separated lower marks in حبیبی, restored the م before final ک in نمک, revised adjacent ف/ق loops, narrowed the projecting final ج return and pulled the گ hook toward its stem. Other changes include the joins in شکم and فهمیدن, component anchors for lam–alef variants, and side clearance for ۰, ۴ and ۵. Limiting deep lower-mark shifts to the following bowl protects ordinary combinations such as لیگ.

The source uses shared skeletal groups, positional forms and neighboring glyphs. The test words are inputs to the review. No lookup searches for a complete reported word.

## Reading and fidelity

Two independent subagents transcribed all eight words and 16 controls on each of the shuffled [16 px](audit/v100/reading-16.png) and [32 px](audit/v100/reading-32.png) sheets. Both hesitated over ف in شفته. The ZWNJ was checked directly in shaping. No external OCR was used.

Mean similarity to the 220 handwriting references changed from **0.69237 to 0.68775**. The wider joins and separated marks sometimes depart from compact original strokes. The score measures image resemblance. The references were reused during review, so this is a comparison on the existing benchmark. [v99 metrics](iterations/v99/metrics.json) · [v100 metrics](iterations/v100/metrics.json)

The [audit](AUDIT.md) found no flagged overlaps in 1,280,223 controlled renders. At 32 px the exploratory test flagged 1,668 of 25,000 random strings, down from 7,703. Of these, 180 were newly flagged. Long combinations can still produce collisions. The previous release report follows for historical reference.

# Heli Matn Hand v99

[Install the TTF](fonts/HeliMatnHand-v99.ttf) · [Web font](fonts/HeliMatnHand-v99.woff2) · [Local tester](showcase/index.html) · [All 2,200 scores](audit/v99/scores.csv) · [Trial ledger](audit/v99/LEDGER.md)

**V99 is a modest improvement in shape fidelity over v43.** The largest consistent gains are in numeral strings and stretched joins. In طرح نو the return of ح now fits under the preceding tail. In مضحک the new medial ح occupies too much space. The random visual review still favored v43 more often, and the blind readings give little evidence of an overall legibility change.

![Two gains, a recovered stretch, numerals, two declines and two difficult samples](audit/v99/details-01.png)

Each row uses one magnification. The first column identifies the prompt and shows the change from v43 to v99. The capture is the original Apple Pencil image. V43 is the previous release, v71 is an intermediate checkpoint, and v99 is the new release. The numbers under the three renders measure full-ink similarity on a 0–1 scale.

[Compare two Persian paragraphs at 4K](audit/v99/paragraphs-4k.png). V43 is on the left and v99 on the right. Both use the same size and line breaks. Look for مجهز and طرح in the second paragraph. Both use Vazirmatn for full stops.

## What changed

- **Letter bodies.** I compared the pen paths with detached marks removed, then checked the compiled font with the marks restored. The medial ج family originally advanced by only 3 font units. The replacement from v1:843 advances by 934 units and separates the preceding head in مجهز. The joined ه and ر come from v2:47. The final result is wider than some compact captures.
- **Curves and counters.** The initial ه before م and ا now comes from v1:854. The small opening in هما increased from 3 to 62 enclosed pixels at 80 pixels per em. I opened ق between ش and م, lowered the detached slash in کما and eased the end of the bowl after ر down and inward. Twelve shared forms received small changes in width or height before stroking.
- **Spacing.** A single extension is 609 units. Each additional consecutive extension is 251 units. Across the 16 harvest samples with triple extensions, similarity changed from 0.71372 in v43 to 0.62909 in v71 and 0.70981 in v99. The 59 single-extension samples improved from 0.66223 to 0.71584. Only two harvest samples had a double extension and their average slipped from 0.66999 to 0.66345.
- **Marks.** I restored component anchors and checked clearance at six sizes. A dedicated anchor positions the final ژ loop after a tooth while preserving ordinary تر and تز. The new contextual form before a bowl keeps the lower mark in برج clear of the rim.

[Harvest examples with marks](audit/v99/harvest-01.png) · [The same examples without marks](audit/v99/bodies.png) · [Enlarged probes](audit/v99/probes.png) · [Six raster sizes](audit/v99/sizes.png) · [Unseen text](audit/v99/unseen.png)

## Measured similarity

The original split contains 1,980 harvest samples and 220 held-out samples, 110 from each archive. All new capture selection and curve fitting used the harvest. Earlier experiments had already measured and inspected the held-out set, so it is a repeated benchmark. It is also small within categories.

| Measure | v43 | v71 | v99 |
|---|---:|---:|---:|
| Held-out similarity | 0.68677 | 0.69041 | **0.69237** |
| Held-out body similarity | 0.69489 | 0.69948 | **0.70106** |
| Chamfer distance in pixels ↓ | 2.17957 | 2.15016 | **2.12143** |
| Dilated ink intersection over union | 0.56092 | 0.56502 | **0.56575** |
| Body Chamfer distance in pixels ↓ | 2.12722 | 2.08700 | **2.06724** |
| Body intersection over union | 0.59339 | 0.59809 | **0.59889** |
| Mean absolute width ratio error ↓ | 9.98% | 10.00% | **9.78%** |
| Mean absolute height ratio error ↓ | 10.02% | 9.82% | **9.78%** |
| v1 words | 0.70680 | **0.70855** | 0.70832 |
| v2 all categories | 0.66674 | 0.67228 | **0.67641** |
| Harvest similarity | 0.71520 | 0.72099 | **0.72430** |
| Harvest body similarity | 0.72427 | 0.73007 | **0.73383** |

| Paired change to v99 | Improved | Tied | Declined | Mean change | 95% bootstrap interval |
|---|---:|---:|---:|---:|---:|
| Held-out from v43 | 102 | 39 | 79 | +0.00560 | +0.00087 to +0.01045 |
| Held-out from v71 | 42 | 150 | 28 | +0.00195 | −0.00151 to +0.00558 |
| Harvest from v43 | 1,021 | 328 | 631 | +0.00910 | +0.00742 to +0.01082 |
| Harvest from v71 | 367 | 1,365 | 248 | +0.00331 | +0.00206 to +0.00463 |

Intervals use 10,000 paired resamples of sample IDs with replacement, seed 1403, and the 2.5th and 97.5th percentiles. They describe variation across these samples from one writer. The interval against v71 includes zero. Repeated evaluation and shared glyphs limit the strength of any generalization.

| Held-out category | Count | v43 | v71 | v99 | Change from v43 |
|---|---:|---:|---:|---:|---:|
| Words | 110 | 0.70680 | 0.70855 | 0.70832 | +0.00152 |
| Warmup | 13 | 0.64720 | 0.64162 | 0.64195 | -0.00525 |
| Forms | 14 | 0.64521 | 0.63916 | 0.65082 | +0.00561 |
| Numerals | 14 | 0.70301 | 0.74068 | 0.74176 | +0.03875 |
| Punctuation | 14 | 0.66384 | 0.66466 | 0.66774 | +0.00390 |
| Tatweel | 13 | 0.59540 | 0.62787 | 0.63808 | +0.04268 |
| Repetitions | 14 | 0.72103 | 0.72536 | 0.72376 | +0.00272 |
| Expressions | 14 | 0.72312 | 0.71223 | 0.71252 | -0.01061 |
| Sentences | 14 | 0.62862 | 0.62128 | 0.62948 | +0.00086 |

The historical metric uses one fixed collector scale and translation-only alignment. It combines exponential Chamfer similarity (50%), overlap after 7 × 7 dilation (30%) and width and height agreement (20%). The body diagnostic uses the same metric on re-rasterized segmented pen paths and shaped glyphs with detached letter marks removed. It keeps the distinguishing strokes of ک, گ and آ, plus punctuation, numerals and extensions. The segmentation sometimes misclassifies strokes. In بچرخ it assigns the lower bar of چ to the body of ر, so that bar survives in the body reference. Compare versions within each measure.

![Aligned captures and font ink](audit/v99/overlays.png)

Orange marks capture-only ink, teal marks font-only ink and navy marks their intersection. Each version aligns independently to the same capture.

## Best and worst examples

| Held-out ranking | First ten | Next ten |
|---|---|---|
| Biggest improvements over v43 | [1–10](audit/v99/gains-01.png) | [11–20](audit/v99/gains-02.png) |
| Biggest declines from v43 | [1–10](audit/v99/declines-01.png) | [11–20](audit/v99/declines-02.png) |
| Lowest absolute v99 scores | [1–10](audit/v99/lowest-01.png) | [11–20](audit/v99/lowest-02.png) |

**Where the change helped.** In ۸۰۲ the larger ۸ matches the captured height, though both reviewers found the zero too high. In عالیجناب the separate medial head and lower marks restore a visible gap. In طرح نو the revised spacing recovered the v71 loss and exceeded v43 by 0.1081. In تـــا فردا the gap to v43 narrowed from −0.1276 to −0.0192.

**Where it hurt.** مضحک lost 0.1533 and محض lost 0.0749. The new medial head separates the letters but adds too much horizontal space in these compact forms. In علم، هنر و ادب the spacing changes shift whole words relative to the reference. The ۱ in ۱۲۳ is short and the group leans more than the original. The high score for سلام on the harvest slipped from 0.9560 to 0.9339 as the initial س widened. Its three teeth remain distinct.

**Lowest absolute scores.** In مـهر the writer stretches the join far beyond the usual single extension. In چرا؟ the captured question mark and lower marks occupy a much taller area. In گیج the گ hook is shorter and the lower marks crowd the final bowl. In منحصراً the heads are too compact. In پیچ، مهره و آچار both judges preferred the v43 placement of the lower marks even though v99 scored higher.

## Independent blind review

Two fresh sub-agents each read 480 shuffled, numbered images, 240 per font. Two other sub-agents compared shuffled renders against 75 captures with left and right assignment randomized. They saw no version labels, keys or expected text. All readings were visual. No external OCR was used.

| Exact strings per reader | G v43 | G v99 | H v43 | H v99 |
|---|---:|---:|---:|---:|
| Original 48 | 36 | 36 | 41 | 42 |
| Additional 12 | 7 | 8 | 9 | 8 |
| Pseudowords, 80 | 4 | 4 | 16 | 16 |
| Phrases, 50 | 41 | 41 | 45 | 45 |
| Sentences, 20 | 20 | 20 | 19 | 19 |
| Numeric, 30 | 26 | 26 | 30 | 30 |
| All 180 outside the archives | 91 | 91 | 110 | 110 |

On the original 48, normalized character error changed from 10.82% to 10.82% for G and from 5.15% to 4.64% for H. Across the 180 other items it changed from 12.76% to 12.81% and stayed at 9.28%, respectively. The normalized metric ignores spaces, half-spaces, elongation and vowel marks. The table counts literal matches. The 180 texts were absent from the handwriting archives but were used for collision checks during development.

Both readers got هما in v99. One had read حما in v43. Both still read عشقم as عشتعم, شلا as شله and شکل as شکص. Both missed کثر, مجهز and بچرخ. One newly read تصحیح as تصبیح. These disagreements and the low pseudoword scores show how much familiar context helps. The same readers saw both versions and could recognize repeats.

| Capture preference | v43 | Tie | v99 |
|---|---:|---:|---:|
| Frozen 40, two judges | **28** | 32 | 20 |
| Selected 35, two judges | 26 | 3 | **41** |
| All 75, two judges | 54 | 35 | 61 |

The 40 stratified captures give the fairer comparison. The judges agreed on 30 of them, favoring v43 on 11, v99 on 7 and tying 12. On these same 40 the mean scores were 0.69203, 0.68564 and 0.69274 for v43, v71 and v99. The other 35 were deliberately chosen in the earlier experiment and mix both splits. The combined vote cannot establish a broad visual preference.

[Literal readings and normalized results](audit/v99/readings.json) · [Per-row preferences](audit/v99/preferences.json) · [Earlier v43 and v71 readings](audit/refinement/paired.json)

## Correctness and remaining collisions

The release contains 936 glyphs, 215 mapped code points, 573 joined bodies, 69 contextual variants and 73 separate marks. HarfBuzz exercised all 711 bodies and all 573 joined forms. All 55 simple peak checks passed. The 3,480 dot and hamza twin pairs shared their bodies. The four ک versus گ and ا versus آ contrasts stayed distinct. The resolver agreed with HarfBuzz across both archives and the regression suites.

| Mark pairs sharing two or more ink pixels | 16 | 20 | 32 | 40 | 55 | 80 ppem |
|---|---:|---:|---:|---:|---:|---:|
| v43 harvest | 43 | 48 | 53 | 54 | 61 | 61 |
| v71 and v99 harvest, each | 0 | 0 | 0 | 0 | 0 | 0 |
| v43 held-out | 11 | 11 | 13 | 14 | 16 | 16 |
| v71 and v99 held-out, each | 9 | 11 | 11 | 11 | 11 | 12 |
| v43 outside the archives | 27 | 26 | 33 | 32 | 34 | 32 |
| v71 outside the archives | 23 | 22 | 26 | 26 | 28 | 26 |
| v99 outside the archives | 0 | 0 | 0 | 0 | 0 | 0 |

All 60 reading probes cleared the six sizes in v99. The [10 flagged held-out samples](audit/v99/flags-01.png) are identical to the v71 flag set. The bar in آقا meets the madda, the slash in متکئ crosses a mark, and the lower marks in پچ‌پچ crowd the bowl. تشییع is newly flagged relative to v43. تحقق is flagged only at 80 ppem. These are pixel intersections, including possible intentional touches. I kept the held-out examples out of the repair loop. The release improves structural coverage and average fidelity while leaving these issues open.

[Structural inventory](audit/v99/structure.json) · [Joined forms](audit/v99/coverage.json) · [Overlap cases](audit/v99/overlaps.json) · [Consistency report](CONSISTENCY.md) · [Manual review](AUDIT.md)

## Image index

**Frozen random sample**

[1–10](audit/v99/random-01.png) · [11–20](audit/v99/random-02.png) · [21–30](audit/v99/random-03.png) · [31–40](audit/v99/random-04.png)

**All held-out v1 captures**

[1–10](audit/v99/holdout-01.png) · [11–20](audit/v99/holdout-02.png) · [21–30](audit/v99/holdout-03.png) · [31–40](audit/v99/holdout-04.png) · [41–50](audit/v99/holdout-05.png) · [51–60](audit/v99/holdout-06.png) · [61–70](audit/v99/holdout-07.png) · [71–80](audit/v99/holdout-08.png) · [81–90](audit/v99/holdout-09.png) · [91–100](audit/v99/holdout-10.png) · [101–110](audit/v99/holdout-11.png)

**All held-out v2 captures**

[111–120](audit/v99/holdout-12.png) · [121–130](audit/v99/holdout-13.png) · [131–140](audit/v99/holdout-14.png) · [141–150](audit/v99/holdout-15.png) · [151–160](audit/v99/holdout-16.png) · [161–170](audit/v99/holdout-17.png) · [171–180](audit/v99/holdout-18.png) · [181–190](audit/v99/holdout-19.png) · [191–200](audit/v99/holdout-20.png) · [201–210](audit/v99/holdout-21.png) · [211–220](audit/v99/holdout-22.png)
