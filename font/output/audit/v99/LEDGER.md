# Refinement trials, v44 through v99

[Release report](../../REPORT.md) · [V43–v71 settings](../refinement/trials.json) · [V72–v99 changes relative to v71](trials.json) · [Final build configuration](../../iterations/v99/config.json)

The 1,980 harvest rows are for development. The final comparison uses 220 separate captures. Each configuration starts from the same v43 model. From v72, merge the recorded changes over v71 before applying the settings once. The replay command handles this automatically.

## Earlier checkpoint

| Trials | Experiment and decision |
|---|---|
| 44–48 | Compared replacements for isolated forms. Kept س, م and ع together for subsequent curve tests. |
| 49–51 | Increased the sweep of the bowl, opened م and و and shortened a diagonal. The combined edits lost similarity. Kept the open heads for further trials. |
| 52–56 | Combined the compact م, angular ج family ending, extra space before ی, mark shifts and longer extensions. Harvest similarity reached 0.71890. |
| 57–61 | Tested the shoulder and diagonal positions, numeral captures, punctuation and word space. V61 scored 0.72277 before clearance corrections. |
| 62–65 | Tested mark anchors and clearance at multiple sizes. Returned the shoulder to its original shape. |
| 66–69 | Separated neighboring heads, kept the angular flick short, restored the 15-pixel space and refined local anchors. V69 scored 0.72117. |
| 70–71 | Limited the ت shift to crowded joins. V71 scored 0.72099 with no harvest collisions and became the comparison checkpoint. |

The preserved [curve sheet](../refinement/gallery.png), [collision sheet](../refinement/collisions.png) and [overlay](../refinement/overlays.png) belong to that checkpoint. On this machine the rebuilt v43 had differences in the outline and dependent tables. Its maximum per-sample harvest score deviation was 0.000089 after rounding up. All comparisons here use the archived v43. The v71 rebuild matched the saved tables after ignoring timestamps and checksum.

## Body fitting and mark review

[Priorities](priority.json) rank frequently used forms by the summed shortfall of body similarity below 0.70 on the lines using them, excluding their source captures. This is a way to locate troublesome lines. It cannot assign the error to one letter. The [screening data](screen.csv) include the 283 alternative captures and geometric changes tested with the fast renderer. Changes were evaluated in isolation against v71, omitting the old and proposed sources. Positive sums favor the change. The compiled comparisons below are the final check.

The overlap column counts glyph pairs at 40 pixels per em across the harvest and 240 reading items. The six-size check is stricter. The v98 issue in پژواک is visible only at small sizes.

| Trial | Full ink | Body | Overlaps | Decision or diagnostic |
|---|---:|---:|---:|---|
| v72 | 0.72163 | 0.73060 | 28 | Use 0.68 of the old width for each repeat. Kept. |
| v73 | 0.72162 | 0.73061 | 28 | Try 0.83 for each repeat. Slightly worse on the harvest. |
| v74 | 0.72099 | 0.73007 | 28 | Try the initial ه of v1:1049. No direct harvest use in this context. |
| v75 | 0.72099 | 0.73007 | 28 | Choose the open double eye of v1:854 for هما by visual comparison. |
| v76 | 0.72149 | 0.73051 | 30 | Use the complete medial head of v1:843. Fix the lower bar separately. |
| v77 | 0.72115 | 0.73023 | 31 | The short head from v1:350 still stacks over adjacent loops. |
| v78 | 0.72108 | 0.73017 | 31 | The slanted head from v1:395 improves little. |
| v79 | 0.72218 | 0.73122 | 30 | Move the bowl 13 pixels inward and lower the tip by 9. A mark still touches in برج. |
| v80 | 0.72285 | 0.73189 | 31 | Move 20 inward and 12 down. Crowds بچرخ. |
| v81 | 0.72310 | 0.73219 | 35 | Move 24 inward and 15 down. Too close to the lower marks of چرخ. |
| v82 | 0.72353 | 0.73233 | 29 | Combine the chosen heads and repeats with a shorter tip and a relocated ی bar. |
| v83 | 0.72377 | 0.73259 | 30 | Tighten the advance by 19 pixels. Good spacing, still needs mark clearance. |
| v84 | 0.72388 | 0.73271 | 33 | Try 21 pixels. The return is too upright and touches a lower bar. |
| v85 | 0.72216 | 0.73116 | 30 | Test twelve shared body fits. Keep them with local anchor corrections. |
| v86 | 0.72097 | 0.73005 | 28 | Lift the ق eye by 4 and lower the ک slash by 9. |
| v87 | 0.72094 | 0.73002 | 28 | Lift by 7 and lower by 14. The slash joins the stem. |
| v88 | 0.72471 | 0.73343 | 31 | Combine the twelve fits with the more conservative return. |
| v89 | 0.72495 | 0.73369 | 32 | Choose the 19-pixel reduction for the tighter return. |
| v90 | 0.72499 | 0.73374 | 34 | Open ق by 5, lower the ک slash by 6 and shorten the tip by 4. Check the marks. |
| v91 | 0.72313 | 0.73374 | 0 | Clear the stress suite but move ordinary ت in تر. Reject the global shift. |
| v92 | 0.72420 | 0.73374 | 2 | Preserve the ordinary upper marks. Two crowded تژ pairs remain. |
| v93 | 0.72429 | 0.73383 | 8 | Start the bowl adjustment earlier. Try a global ژ shift of (−2, −10). |
| v94 | 0.72433 | 0.73383 | 9 | Global shift (−6, −7) interferes with neighboring marks. |
| v95 | 0.72419 | 0.73383 | 9 | Global shift (−4, −12) also affects قژقژ. |
| v96 | 0.72432 | 0.73383 | 8 | Global shift (−8, −5) interferes with پیژامه. |
| v97 | 0.72450 | 0.73383 | 2 | Restore global ژ and localize the lower adjustment before a bowl. Two upper hits remain. |
| v98 | 0.72427 | 0.73383 | 0 | Use a dedicated ژ anchor (−5, +14) after a tooth. Hits in پژواک at 16 and 20. |
| v99 | 0.72430 | 0.73383 | 0 | Use (−4, +13). Clears the six sizes while preserving تر and تز. Release. |
