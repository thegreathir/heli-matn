# iPad Collector Visual Guide & Mockups

This guide shows how the Persian handwriting collector looks and behaves in **Chrome on an iPad in portrait orientation**. Every screen below is captured directly from the live collector web app (`collector/index.html`, `collector/app.css`, `collector/app.js`) rendered with Vazirmatn and real collected Apple Pencil handwriting samples from the repository's `v1` archive.

---

## 1. Main Writing Screen (Real Handwriting Samples)

The writing screen keeps controls compact at the top and centers the **`1,000 × 420` px** Apple Pencil writing area with a dashed horizontal baseline (`y = 285.6` px) and generous palm-resting room below the box.

| Accepted sample (`#1 کتاب`) | Active draft with half-space (`#32 خوش‌لباس`) |
| :---: | :---: |
| ![iPad mockup showing accepted word کتاب with real Apple Pencil strokes](images/ipad-collector-accepted.png) | ![iPad mockup showing draft word خوش‌لباس with real Apple Pencil strokes](images/ipad-collector-draft.png) |

### Key Elements on Screen
- **Header & Progress Bar**: Shows accepted progress (`6 / 1,100 accepted`) and a single **Word list** button to browse or jump to any prompt.
- **Prompt Card**: Displays the current position (`Word 1 of 1100`), status (`Unfinished`, `Draft`, or `Accepted`), the Persian prompt centered in Vazirmatn, and touch-friendly controls (**Previous**, **Retry**, **Clear All**, **Save & Next**, **Submit**).
- **Writing Area**: Accepts only Apple Pencil input (ignoring finger drags for palm rejection), supports two-finger tap inside the box to undo the last draft stroke, and autosaves strokes offline in Chrome's IndexedDB.

---

## 2. Word List Navigation Modal

Tapping **Word list** opens a scrollable modal listing every prompt in order with its `#id`, Persian text, and status (`Accepted`, `Draft`, or `Unfinished`), plus an **Unfinished only** filter to skip straight to remaining prompts.

<p align="center">
  <img src="images/ipad-collector-wordlist.png" alt="iPad mockup showing the Word list modal with Accepted and Unfinished prompts" width="520">
</p>

---

## 3. Multi-Word Expressions & Sentences (`v2` Prompts)

The web client stays server-driven: starting the server with `--dataset v2` serves the extended `v2` prompt list directly to the same frozen iPad layout.

For longer expressions and compact 3–5 word sentences, `#word` smoothly scales its text size inside a **fixed single-line height** matching `v1`. This guarantees that the `1,000 × 420` writing area and its baseline remain at the **exact same screen position and pixel size** across every prompt:

| Multi-word expression (`#11 رفت و آمد`) | Sentence with numerals & punctuation (`#634 آیا ۱۲٬۵۰۰ تومان است؟`) |
| :---: | :---: |
| ![iPad mockup showing v2 multi-word expression رفت و آمد](images/ipad-collector-v2-expression.png) | ![iPad mockup showing v2 sentence آیا ۱۲٬۵۰۰ تومان است؟](images/ipad-collector-v2-sentence.png) |

### Verified Canvas Geometry Consistency (820 × 1,180 iPad Portrait Viewport)

| View | Prompt | Canvas Position (`x, y`) | Canvas Size (`width × height`) |
| :--- | :--- | :---: | :---: |
| `v1` single word | `کتاب` | `(12, 427.45)` | `796 × 334.31` |
| `v1` half-space draft | `خوش‌لباس` | `(12, 427.45)` | `796 × 334.31` |
| `v2` expression | `رفت و آمد` | `(12, 427.45)` | `796 × 334.31` |
| `v2` sentence (`prompt-long`) | `آیا ۱۲٬۵۰۰ تومان است؟` | `(12, 427.45)` | `796 × 334.31` |
