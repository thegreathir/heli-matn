# Heli Matn Hand iteration log

**Shipped version `v101`** (see [REPORT.md](REPORT.md) for why; visual audit in [AUDIT.md](AUDIT.md), consistency checks in [CONSISTENCY.md](CONSISTENCY.md)).

Each version is a complete font. **Visual** = mean similarity to the 220 held-out handwriting samples (110 from each database; never used to build glyphs). **OCR** = `gpt-6.2-astra` zero-shot character error rate (lower is better) on the font rendering of the same held-out texts, and on 180 unseen strings (80 pseudo-words, 50 phrases, 20 sentences, 30 numeric strings).

From v20 onward reviews are visual. Dashes in OCR columns mean no OCR was run.

Reference: Astra reads the **original held-out handwriting** at **18.2% CER** (63.2% exact; v1 30.8%, v2 10.7%).

| Version | Change | Visual sim | Chamfer px | IoU | OCR CER held-out | OCR exact held-out | OCR CER unseen | pseudo | phrases | sentences | numeric | Astra requests (cum.) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ref-vazir` | Vazirmatn Regular at matched alef height (legibility ceiling, not shipped) | 0.358 | 8.40 | 0.322 | 0.4% | 97.7% | 0.6% | 0.0% | 0.0% | 0.0% | 5.9% | 4687 |
| `v1` | v5 method ported; glyphs harvested from BOTH databases (top-ranked candidate per form); learned word space; handwritten digits, punctuation, kashida, tanwin mark | 0.636 | 2.98 | 0.518 | 12.3% | 68.6% | 22.1% | 70.7% | 14.4% | 0.2% | 6.4% | 622 |
| `v2` | Candidate selection by visual similarity on harvest samples (coordinate descent, 3 sweeps) + global tuning: pen 6.5px, smoothing 0.6, connector 7px, space 16px | 0.673 | 2.44 | 0.556 | 19.0% | 60.5% | 28.1% | 74.8% | 23.2% | 4.3% | 9.9% | 1022 |
| `v3` | Visual candidate selection + tuning with the pen fixed at the collector's real 5.5 px | 0.663 | 2.54 | 0.545 | 16.5% | 63.2% | 26.2% | 71.9% | 20.1% | 4.9% | 8.4% | 1422 |
| `v4` | v1 + OCR-guided candidate choice for the weakest characters (validation pseudo-words, visual guard) | 0.635 | 2.98 | 0.518 | 12.5% | 67.3% | 21.1% | 69.8% | 12.5% | 0.2% | 6.9% | 2474 |
| `v5` | v4 glyphs + global geometry tuning only (no candidate swaps) | 0.642 | 2.89 | 0.525 | 12.5% | 68.6% | 20.9% | 64.7% | 14.1% | 1.0% | 6.4% | 2873 |
| `v6` | v5 + visual candidate swaps guarded by OCR on validation pseudo-words | 0.650 | 2.77 | 0.532 | 15.1% | 65.0% | 21.6% | 68.8% | 12.6% | 2.9% | 6.9% | 3416 |
| `v7` | v5 + visual swaps with a stricter OCR guard (pseudo-words + harvest words) | 0.645 | 2.84 | 0.526 | 12.9% | 67.3% | 21.9% | 67.6% | 15.0% | 1.2% | 6.4% | 3833 |
| `v8` | Round-2 segmentation (baseline-touching main path, pen-lift joining) + v5 geometry | 0.646 | 2.71 | 0.524 | 18.9% | 58.6% | 26.8% | 70.7% | 22.5% | 2.7% | 12.3% | 4233 |
| `v9` | v5 + round-2 glyphs only for the 9 structurally defective forms (missing dots, stray strokes) | 0.648 | 2.75 | 0.528 | 12.5% | 69.5% | 22.0% | 66.9% | 15.7% | 0.8% | 6.4% | 4287 |
| `v9r` | v9 re-scored with the fixed renderer (ink beyond the advance box, e.g. the ک slash, was clipped at line edges) | 0.658 | 2.58 | 0.535 | 12.6% | 70.5% | 21.9% | 65.9% | 16.0% | 0.8% | 6.4% | 4814 |
| `v10` | Round 3: structural-signature filter + unbiased typicality (one glyph per form) | 0.640 | 2.76 | 0.520 | 20.6% | 56.8% | 27.8% | 74.3% | 22.8% | 3.7% | 10.3% | 5153 |
| `v11` | Signature without height flags (teeth, loop, strokes) + unbiased typicality | 0.639 | 2.76 | 0.520 | 18.4% | 59.1% | 29.8% | 68.1% | 30.6% | 3.3% | 10.8% | 5543 |
| `v12` | Shared rasm-group bodies + letter-specific typical marks (composites); robust loop detection | 0.668 | 2.42 | 0.545 | 16.5% | 61.4% | 21.7% | 70.3% | 13.0% | 1.2% | 7.4% | 5935 |
| `v13` | v12 + learned contextual alternates (calt), accepted per context on harvest samples | 0.678 | 2.30 | 0.553 | 14.3% | 65.5% | 21.8% | 72.2% | 12.5% | 0.4% | 7.9% | 6173 |
| `v14` | v13 + word space set from measured handwriting gaps (16 px) | 0.680 | 2.27 | 0.555 | 14.1% | 65.9% | 20.5% | 72.2% | 10.2% | 0.6% | 4.9% | 6326 |
| `v15` | v14 + OCR-guided shared-body choice for the weakest letters (visual guard) | 0.683 | 2.23 | 0.557 | 14.2% | 65.5% | 20.4% | 69.8% | 11.5% | 0.0% | 4.9% | 6954 |
| `v16` | Round 4 architecture: body + dot/hamza marks (GSUB/GPOS), revised grouping (ک≠گ), variants | 0.680 | 2.27 | 0.555 | — | — | — | — | — | — | — | — |
| `v17` | v16 + harvested body n-gram ligatures (>= 5 instances, pooled across spellings) | 0.679 | 2.26 | 0.554 | 13.8% | 69.5% | 21.3% | 68.8% | 13.9% | 0.2% | 4.4% | 7322 |
| `v18` | v17 + n-grams with >= 3 instances + per-n-gram instance choice by harvest similarity | 0.686 | 2.20 | 0.560 | — | — | — | — | — | — | — | — |
| `v19` | v18 + geometry re-tuned for the round-4 model: all current values confirmed (same font as v18), OCR safety-net check | 0.686 | 2.20 | 0.560 | 15.3% | 67.7% | 21.5% | 69.8% | 12.8% | 0.8% | 8.4% | 7614 |
| `v20` | Remove unrelated strokes | 0.683 | 2.23 | 0.558 | — | — | — | — | — | — | — | — |
| `v21` | Restore missing letter structure | 0.685 | 2.22 | 0.558 | — | — | — | — | — | — | — | — |
| `v22` | Contextual joined alternates | 0.685 | 2.21 | 0.559 | — | — | — | — | — | — | — | — |
| `v23` | Restore marks and reposition clusters | 0.684 | 2.23 | 0.557 | — | — | — | — | — | — | — | — |
| `v24` | Inspect common shapes and bowl joins | 0.688 | 2.17 | 0.562 | — | — | — | — | — | — | — | — |
| `v25` | Repair lifted strokes and repeated kaf | 0.687 | 2.18 | 0.561 | — | — | — | — | — | — | — | — |
| `v26` | Refine neighbouring joins | 0.687 | 2.18 | 0.561 | — | — | — | — | — | — | — | — |
| `v27` | Clarify the gaf hook before final nun | 0.687 | 2.18 | 0.561 | — | — | — | — | — | — | — | — |
| `v28` | Restore the shared initial sin | 0.687 | 2.18 | 0.561 | — | — | — | — | — | — | — | — |
| `v29` | Recover teeth in joined runs | 0.688 | 2.17 | 0.562 | — | — | — | — | — | — | — | — |
| `v30` | Separate adjacent marks | 0.685 | 2.22 | 0.560 | — | — | — | — | — | — | — | — |
| `v31` | Preserve connected pen paths | 0.685 | 2.22 | 0.560 | — | — | — | — | — | — | — | — |
| `v32` | Contextual gaf spacing | 0.686 | 2.20 | 0.560 | — | — | — | — | — | — | — | — |
| `v33` | Resolve neighbouring strokes | 0.685 | 2.21 | 0.559 | — | — | — | — | — | — | — | — |
| `v34` | Limit spacing edits to crowded edges | 0.687 | 2.19 | 0.561 | — | — | — | — | — | — | — | — |
| `v35` | Check teeth in the compiled outlines | 0.685 | 2.22 | 0.558 | — | — | — | — | — | — | — | — |
| `v36` | Match isolated forms and lam-alef spacing | 0.686 | 2.20 | 0.560 | — | — | — | — | — | — | — | — |
| `v37` | Fit mim shoulders and final kaf joins | 0.685 | 2.20 | 0.559 | — | — | — | — | — | — | — | — |
| `v38` | Unify sin and clear crowded diagonals | 0.685 | 2.20 | 0.560 | — | — | — | — | — | — | — | — |
| `v39` | Recover adjacent medial teeth | 0.688 | 2.17 | 0.562 | — | — | — | — | — | — | — | — |
| `v40` | Separate the bowl and its neighbours | 0.686 | 2.19 | 0.560 | — | — | — | — | — | — | — | — |
| `v41` | Distinguish the teeth before mim | 0.686 | 2.19 | 0.561 | — | — | — | — | — | — | — | — |
| `v42` | Keep the dot near its own tooth | 0.687 | 2.18 | 0.561 | — | — | — | — | — | — | — | — |
| `v43` | Separate the nun dot in نژادی | 0.687 | 2.18 | 0.561 | — | — | — | — | — | — | — | — |
| `v69` | Refine shared bowls, loops, mark clearance, spacing and numerals | 0.691 | 2.15 | 0.565 | — | — | — | — | — | — | — | — |
| `v71` | Use local mark adjustments for crowded joins and preserve the ordinary teh bar | 0.690 | 2.15 | 0.565 | — | — | — | — | — | — | — | — |
| `v99` | Separate medial heads and balance Persian curves, marks and repeated kashida | 0.692 | 2.12 | 0.566 | — | — | — | — | — | — | — | — |
| `v100` | Persian screen text. Recut heads and teeth, prioritize connected kaf and heh, clear detached marks and closed boundaries. | 0.688 | 2.16 | 0.561 | — | — | — | — | — | — | — | — |
| `v101` | Compact Persian joins from intact pen runs, calibrated bearings and local anchors for the shared tooth family. | 0.693 | 2.11 | 0.567 | — | — | — | — | — | — | — | — |

### `v1`

The v5-branch method ported to both databases: top-ranked (most typical, structurally valid) candidate per form, learned side bearings and word space (16.8 px from 1,097 gaps across spaces), handwritten Persian digits, punctuation, kashida and a tanwin mark. It already beats the handwriting on held-out OCR (12.3% vs 18.2% CER).

### `v2`

Coordinate-descent candidate selection plus global tuning, maximising pixel similarity on harvest samples. Similarity rose (0.636 to 0.673), but held-out CER rose from 12.3% to 19.0%: thicker strokes and compact glyphs blur dot clusters and close medial loops (for example شرط read as سرطان, پمپ as س).

### `v3`

v2 showed that maximising pixel similarity alone picked a 6.5 px pen, but the collector draws with a constant 5.5 px pen (`collector/app.js`, lineWidth = 5.5). Thicker strokes fill the writer's small three-dot loops and medial م, and Astra CER on held-out text rose from 12.3% to 19.0%. v3 repeats the selection with the pen fixed at the real 5.5 px.

### `v4`

v2/v3 showed that choosing candidates purely by pixel similarity trades legibility for overlap. v4 starts again from v1 (the most typical candidate of every form) and changes a form only when Astra reads validation pseudo-words with the alternative clearly better (at least 2 fewer edits) and harvest visual similarity drops by no more than 0.01. Validation pseudo-words come from a separate seed and never overlap the test suites. Weak characters on the diagnosis set: گ 100%, ث 100%, ژ 100%, ق 92%, ذ 89%, ش 89%, ظ 88%, ح 86%, پ 86%, خ 85%, غ 83%, ف 79%, ت 77%, چ 76%. Forms changed (13): ش.fina گ.medi ف.init ح.init ق.medi غ.medi ذ.isol ف.fina ظ.medi ت.medi غ.fina ظ.isol ح.isol.

### `v5`

Keeps every v4 glyph choice and tunes only global geometry on harvest samples (pen fixed at 5.5 px): smoothing, side-bearing gain/offset, word space, join easing, dot scale and the connector into ح-family heads. Tuned values: pen_px=5.5, smooth_sigma=0.6, side_px=4.0, join_flatten_px=5.0, dot_scale=1.2, bearing_gain=1.0, bearing_offset=0.0, connector_px=7.0, space_px=13.0.

### `v6`

Starts from v5. A form may switch to a visually better candidate (harvest similarity gain of at least 0.01) only if Astra reads validation pseudo-words with it at least as well as with the current glyph. 52 proposals, 29 accepted: ب.fina ب.init ب.medi ت.fina ث.fina ج.fina ج.init ح.isol خ.fina ذ.isol ش.isol ض.init ض.isol ط.init ظ.init ع.fina ع.isol غ.medi ق.fina ل.isol م.medi ه.medi پ.init پ.medi ک.init ک.medi گ.isol گ.medi ی.init.

### `v7`

v6 raised similarity but held-out CER went from 12.5% to 15.1%: a 4-pseudo-word guard is too noisy. v7 repeats from v5 with a stricter guard: visual gain >= 0.015, and each swap must not increase Astra edits on 8 validation pseudo-words plus 4 real harvest words containing the form (held-out data untouched). 29 proposals, 14 accepted: ب.init ب.medi ث.fina ج.fina خ.fina ذ.isol ع.fina ع.isol غ.medi ق.fina ه.medi گ.fina گ.isol گ.medi.

### `v8`

Eye inspection of the v5 glyph table found segmentation defects rather than bad choices: ث.init lost its dots (the writer's three-dot loop is longer than the tooth and was taken as the letter body), and ح/ج/خ/چ finals carried stray strokes (pen lifts inside a connected group: only the longest stroke was cut into letters). Round-2 segmentation (harvest r2): the main path must touch the writing line, and pen-lifted pieces of a group are joined into one path with lifts preferred as cut points. Result: 0 failed samples (was 2) and no structurally invalid candidates in the ranked pools. Glyphs are the top-ranked round-2 candidates with v5's tuned geometry.

### `v9`

v8 (all round-2 glyphs) was cleaner by eye but less legible (held-out CER 18.9%): many medial forms got shorter and some spacing got tighter. v9 keeps v5 and replaces only the forms whose v5 glyph is structurally defective, taking the top round-2 candidate instead: forms missing their expected dots (ش.fina ث.init ش.isol ث.fina ژ.fina ث.isol لاً.isol; this explains Astra's frequent ش→س and ژ→ر errors) and the ح/ج finals with stray pen-lift strokes (ح.fina ج.fina).

### `v9r`

Same font as v9. The renderer used for OCR and visual scoring clipped ink extending beyond the advance box at the start of a line (the ک/گ slash and hook). From v10 on, every score uses the fixed renderer; this row makes v9 comparable.

### `v10`

Round 3, step 1 (user audit: یر had an extra tooth, ک was round in every context). The old ranking cut each pool to the 60 most easily segmented candidates and took a chamfer medoid, which favoured easy contexts and mis-cuts (ی.init: 51 of 60 candidates have one tooth, yet the shipped one had two; ک.init: 153 of 180 samples are stems, yet the shipped one was round). New ranking (anatomy.py): keep only candidates with the most common structural signature (teeth, loop, ascender, descender, body strokes), then take the medoid over all of them, with quality only a weak tiebreak. Round-2 segmentation, v5 geometry.

### `v11`

v10 fixed the shapes the user pointed out but held-out CER rose to 20.6%: its structural signature included height flags (ascender/descender), whose arbitrary thresholds split the tooth letters, and the majority side was the SHORT teeth. ت/ب/پ/ی teeth became too low and Astra skipped them (ت errors 36 -> 67, mostly deletions). v11 uses a signature of teeth, closed loop and body-stroke count only; the medoid then picks a typical height. Still one glyph per form.

### `v12`

Round 3, step 2: letters that share a body (rasm groups, e.g. initial/medial ب پ ت ث ن ی ئ; ج چ ح خ; س ش; ک گ ...) now use ONE shared body, chosen by the anatomy ranking over the pooled samples of the group, plus their own marks. Each letter's marks (dots, ک slash, گ hook, hamza, madda, tanwin) are the typical mark shape of that letter, placed at the median offset from the body measured over the letter's own samples. Glyphs are TrueType composites (body.* + mark.* components), so بر and یر literally share the same body outline. Also: the loop test in the structural signature is now geometric (pen-path self-intersection); the earlier distance test missed this writer's small loops, so the majority vote picked flat medial م without its loop.

### `v13`

Round 3, step 3: learned contextual alternates. For every shared body, candidates were split by the class of the neighbouring letter (next letter for initial/medial forms, previous letter for finals); 116 classes whose typical body differs from the default (distance > the class's own spread) were tested by fast-render similarity on harvest samples of that context, and 52 were accepted (gain > 0.003), e.g. round KAF.init before ا/ل (the user's کا/کلا vs کب/کس example), JIM.medi after a tooth, BEH.init before ص/م. The font gets them as calt rules generated from the same resolver the fast renderer uses.

### `v14`

Audit: words ran together compared with the handwriting. The space width had been tuned on visual similarity (13 px), which rewards compact renders. Measured directly instead: the writer's median ink-to-ink gap across a space is 19.5 px (1,101 gaps, IQR 12.6-26.4); the font gives 16.6 px at space 13 and 20.6 px at space 17, so the space is set to 16 px (gap ~19.6 px).

### `v15`

Round-3 version of the OCR-guided choice: 150 validation pseudo-words (separate seed, never the test suites) find the weakest characters (گ 100%, ث 100%, ژ 100%, ذ 100%, ق 83%, ش 83%, ح 82%, ض 81%); for each of their shared bodies the top-3 bodies are rendered in validation pseudo-words and read by Astra; a group switches only with at least 2 fewer edits and harvest visual similarity within 0.005. Groups changed (8): JIM.isol JIM.medi KAF.fina KAF.init KAF.isol SAD.init SIN.init SIN.isol. (Scored after fixing the calt context classes to include rlig ligatures such as اً, found by the resolver-parity test.)

### `v16`

Round 4, step 1: new font architecture. Letters are decomposed in GSUB into a shared body and their own mark (dots, hamza, tanwin), which GPOS attaches at anchors on the body. Grouping revised with the user: letters share a body only when they differ by dots or hamza (و/ؤ, ی/ئ, ا/أ, and initial/medial ئ with the ب tooth), while ک and گ, and آ (madda drawn into the body by this writer) get their own bodies; v15 had wrongly merged ک and گ. Contextual variants re-learned on the new bodies: 91 of 246 accepted on harvest samples. No n-grams yet.

### `v17`

Round 4, step 2: harvested body n-grams. Every run of 2-5 joined letters in the harvest samples is a body n-gram instance keyed by its sequence of body groups, with dots and hamza stripped, and instances are pooled across spellings (a handwritten تب serves بپ, نب, ثب ...). For each n-gram with >= 5 instances, the body is the medoid of the instances with the most common per-letter structure, taken whole from one handwritten sample, so the writer's own joins are kept and not re-assembled from cut letters. The font applies them as mark-ignoring ligatures (longest first); dots and hamza attach per letter component via mark-to-ligature. Variants for the letters that stay single were re-learned: 19 of 67 accepted.

### `v18`

Round 4, step 3: n-grams with >= 3 instances (coverage of letters inside joined groups: 90% of held-out, 87% of unseen text), and each n-gram picks among its top-3 typical instances the one whose body gives the highest fast-render similarity on the harvest words that use it (the cross-spelling audit showed some typical picks losing a tooth, e.g. سیخ). 229 of 424 n-grams switched.

### `v19`

Round 4, step 4: global geometry re-tuned for the new model on 300 harvest samples (model rebuilt per value; space stays at the measured 16 px). bearing_offset: 0.0 (0.7130) tried -1.0:0.7062, 0.0:0.7130, 1.0:0.7057, 2.0:0.6868 bearing_gain: 1.0 (0.7130) tried 0.8:0.7106, 1.0:0.7130, 1.2:0.7099 smooth_sigma: 0.6 (0.7130) tried 0.6:0.7130, 1.0:0.7110 connector_px: 7.0 (0.7130) tried 4.0:0.7121, 7.0:0.7130

### `v20`

Inspected isolated bodies and detached marks. Removed foreign loops, bars and dots, including strokes from neighbouring letters. Reject malformed runs and use shorter joins. Recut the gaf group from بگیریم.

### `v21`

Restored medial and final mim, the tooth in final sin and the initial kaf stem. Recut both paths in که and shared the کثر outline from حداکثر with کبر.

### `v22`

Match either or both adjacent body edges, including edges inside ligatures. Added alternatives for هما کما یعنی عیس عشقم, with separate component anchors.

### `v23`

Used the complete چ bar and dot from گچ. Separate lower clusters on consecutive teeth and reposition above marks near slashes.

### `v24`

Compared single candidates on harvest renders and selected clearer shared bodies by eye. Moved lower marks away from the final bowl. The first blind review still found contact in تاریخ and misread کمک.

### `v25`

Used independent pen paths from یخ‌خرد, moved the slash closer in کبر, and distinguished both slashes in کمک. Raised the lower bar in هیچ.

### `v26`

Used the shorter slash of کمان before alef, separated marks in آتش and قشنگ, and changed lower mark positions before a separate final jim. A shuffled reading identified the gaf in نگین as ambiguous.

### `v27`

Put the steeper hook of بجنگیم over its stem. Keep the tooth marks separate, including alternate spellings. This combination is absent from harvest renders and has a dedicated probe.

### `v28`

Both سلام harvest references have three teeth. Use v1:67 instead of the four-tooth cut in مؤسس.

### `v29`

Drop 24 overly cursive or incomplete cuts. Restore the tooth before final ب in سیب and select intact forms of سر, سه and سلـ.

### `v30`

Review gaf hooks and the diagonal above شکل. Separate upper bars in مستقیم and lower marks in سیب.

### `v31`

Use the original طح from سطح to stop the bowl crossing the loop. Revisit طر, the teeth of گسترده, and crowded mim joins.

### `v32`

Read through ligatures for شگ and سگ. Move the shin dots below the hook, retain the loop of گ and separate the nun dot in آهنگ.

### `v33`

Blind reading and raster tests. Separate the hooks in خوشگل and آزمایشگاه. Correct lower clusters in بیچاره and check adjacent disconnected forms in تأثیر, اشک and کوچ.

### `v34`

Restore normal hook bearings in مگس and نهنگ. Condition spacing on adjacent bodies in منتظر, دانش‌آموز and قژقژ.

### `v35`

Look for extra and missing peaks spanning cuts, including نیست and نسترن. Compare structurally valid sources on harvest spellings. Keep the dedicated three-tooth سلام capture before lam-alef.

### `v36`

Recover the descending mim of سلام after lam-alef. Select isolated forms from دلالاً، مهـربان، آب‌وهوا and چاپ دوم. Limit extra spacing in بر to a neighbouring yeh.

### `v37`

Keep the original outline of the tall mim close to لا. Restore clearance after alef, the usual medial sin and gaf proportions, and separate marks in خشک and مثلث‌ثابت.

### `v38`

Use the three teeth of v1:67 for all ordinary initial sin and shin forms. Restore the usual bar in بر and clear the adjacent loops of خشک and تأثیرگذار.

### `v39`

Review the two shallow teeth in شبنم after a blind reading. Compare shared با, بو, isolated waw and jim bodies with harvest spellings.

### `v40`

Use the verified double medial tooth before mim. Keep the dot of باغ clear of the bowl and space چرخ after ra. Check the waw head in دو.

### `v41`

Apply the same pair of teeth in می‌بینم. Keep the compact waw of وضع, and separate both marks on the contextual form in استراتژی.

### `v42`

Use full clearance for با only before an isolated ain bowl. Retain the ordinary بر anchors outside the crowded context of استراتژی.

### `v43`

Keep the upper dot outside the zhe loop before an isolated alef. Recheck all shared joins and contextual alternates.

### `v69`

Keep both strokes of the angular ending in تاریخ. Separate the marks inside ساندویچ. See the refinement report for all harvest trials v44–v69.

### `v71`

Recheck the paired blind readings, all six sizes and all shared bodies. See the report for the full v44–v71 harvest experiments.

### `v99`

Compare the release with the v43 archive and the v71 checkpoint in REPORT.md. The refinement ledger covers v44–v99.

### `v100`

Local HarfBuzz and FreeType audit, blind subagent readings and comparison with v99. See audit/v100 for coverage and review.

### `v101`

No external OCR. Capture comparisons, local raster audits and independent readings are documented in audit/v101.

