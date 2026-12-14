# Combined Persian Prompt Coverage (`v1` + `v2`)

This document explains what is inside the repository's two Persian (Farsi) handwriting prompt files—[`farsi_words_1000.json`](farsi_words_1000.json) (**`v1`**) and [`farsi_words_v2.json`](farsi_words_v2.json) (**`v2`**)—and how they complement each other when combined.

It is written for anyone who reads and writes Persian and wants to understand what these 2,200 prompts cover, without needing any prior background on the repository.

---

## 1. Big Picture: Two Non-Overlapping Sets, 2,200 Unique Prompts

The collection is split into two equal-sized JSON files of **1,100 prompts each**, with **zero overlap** between them (`0` repeated prompts):

- **`v1` (`farsi_words_1000.json`) — Core single-word vocabulary**: 1,100 standalone Persian words chosen to cover all 32 Persian letters, all 114 positional letter shapes, common half-space (*نیم‌فاصله*) compounds, hamza/madda/tanwin spellings, and connected letter pairs.
- **`v2` (`farsi_words_v2.json`) — Extended & natural-context writing**: 1,100 brand-new prompts that never repeat a `v1` word. Alongside fresh vocabulary and scarce letter forms, `v2` adds Persian numerals (`۰–۹`), Persian/Arabic punctuation (`، ؛ ؟`), numeric marks (`٬ ٫ ٪`), kashida/elongation (`ـ`), back-to-back repeated letters in context, multi-word expressions (like `رفت و آمد`), and short 3–5 word sentences.

| Metric | `v1` (`farsi_words_1000.json`) | `v2` (`farsi_words_v2.json`) | **Combined (`v1` + `v2`)** |
| :--- | ---: | ---: | ---: |
| **Unique prompts** | 1,100 | 1,100 | **2,200** (`0` overlap) |
| **Total visible characters** | 5,325 | 9,957 | **15,282** |
| **Prompt length (visible chars)** | 2–13 (median 5) | 1–24 (median 8) | **1–24** (mean 6.95) |
| **Words per prompt** | 1 (single words only) | 1–5 | **1–5** |
| **Multi-word prompts** | 0 | 673 | **673** |
| **Standard 32 letters covered** | 32 / 32 | 32 / 32 | **32 / 32 (100%)** |
| **Positional letter shapes covered** | 114 / 114 | 114 / 114 | **114 / 114 (100%)** |
| **Minimum count of any of the 114 shapes** | 10 | 2 | **12** |
| **Connected standard letter pairs** | 548 | 431 | **558** |
| **Prompts with half-space (*نیم‌فاصله* / ZWNJ)** | 131 (132 marks) | 72 (73 marks) | **203** (205 marks) |
| **Prompts with tanwin (`ً`)** | 20 | 30 | **50** |
| **Persian numerals (`۰–۹`)** | 0 | 654 occurrences | **654** |
| **Punctuation & numeric marks (`، ؛ ؟ ٪ ٫ ٬`)** | 0 | 304 occurrences | **304** |
| **Kashida / tatweel (`ـ`)** | 0 | 135 occurrences | **135** |
| **Letters seen directly before a space** | 0 / 32 | 32 / 32 | **32 / 32 (100%)** |
| **Letters seen directly after a space** | 0 / 32 | 32 / 32 | **32 / 32 (100%)** |
| **Letters with back-to-back contextual repetition** | 18 / 32 | 32 / 32 | **32 / 32 (100%)** |

---

## 2. Why Persian Writing Requires 114 Letter Shapes (Not Just 32 Letters)

In Persian, the same letter changes shape depending on whether it connects to the letter before it, after it, both, or neither:

- **25 dual-joining letters** (`ب پ ت ث ج چ ح خ س ش ص ض ط ظ ع غ ف ق ک گ ل م ن ه ی`) each have **4 shapes**:
  - **Isolated** (standalone, e.g., `ب` in `کتاب`)
  - **Initial** (starts a connected group, e.g., `بـ` in `باران`)
  - **Medial** (connected on both sides, e.g., `ـبـ` in `صبر`)
  - **Final** (ends a connected group, e.g., `ـب` in `شب`)
- **7 right-joining letters** (`ا د ذ ر ز ژ و`) never connect to the letter after them, so each has **2 shapes**:
  - **Isolated** (e.g., `ر` in `بار`)
  - **Final** (connected from the right, e.g., `ـر` in `پدر`)

Together, $25 \times 4 + 7 \times 2 = 114$ standard contextual shapes. Across `v1 + v2`, **all 114 shapes appear at least 12 times**, and the vast majority appear dozens or hundreds of times.

### Complete 32-Letter Breakdown (`v1` + `v2` Combined)

| Letter | Total (`v1` + `v2`) | Isolated | Initial | Medial | Final |
| :---: | ---: | ---: | ---: | ---: | ---: |
| **ا** | **1,340** (481 + 859) | 496 | — | — | 844 |
| **ب** | **602** (225 + 377) | 69 | 342 | 142 | 49 |
| **پ** | **192** (99 + 93) | 20 | 126 | 32 | 14 |
| **ت** | **690** (271 + 419) | 46 | 221 | 187 | 236 |
| **ث** | **101** (55 + 46) | 15 | 36 | 28 | 22 |
| **ج** | **194** (98 + 96) | 19 | 85 | 72 | 18 |
| **چ** | **172** (67 + 105) | 14 | 111 | 22 | 25 |
| **ح** | **202** (100 + 102) | 21 | 93 | 57 | 31 |
| **خ** | **260** (109 + 151) | 21 | 146 | 74 | 19 |
| **د** | **670** (168 + 502) | 351 | — | — | 319 |
| **ذ** | **68** (35 + 33) | 22 | — | — | 46 |
| **ر** | **933** (323 + 610) | 419 | — | — | 514 |
| **ز** | **227** (75 + 152) | 142 | — | — | 85 |
| **ژ** | **46** (25 + 21) | 27 | — | — | 19 |
| **س** | **483** (180 + 303) | 34 | 297 | 123 | 29 |
| **ش** | **412** (148 + 264) | 48 | 221 | 93 | 50 |
| **ص** | **152** (80 + 72) | 12 | 77 | 47 | 16 |
| **ض** | **92** (57 + 35) | 16 | 38 | 23 | 15 |
| **ط** | **147** (73 + 74) | 18 | 51 | 56 | 22 |
| **ظ** | **95** (48 + 47) | 14 | 29 | 31 | 21 |
| **ع** | **207** (114 + 93) | 16 | 84 | 73 | 34 |
| **غ** | **123** (63 + 60) | 31 | 45 | 31 | 16 |
| **ف** | **280** (138 + 142) | 39 | 108 | 100 | 33 |
| **ق** | **243** (121 + 122) | 28 | 102 | 76 | 37 |
| **ک** | **345** (135 + 210) | 29 | 200 | 68 | 48 |
| **گ** | **210** (104 + 106) | 23 | 98 | 55 | 34 |
| **ل** | **495** (231 + 264) | 51 | 148 | 225 | 71 |
| **م** | **777** (367 + 410) | 67 | 472 | 137 | 101 |
| **ن** | **668** (297 + 371) | 109 | 248 | 205 | 106 |
| **و** | **678** (224 + 454) | 279 | — | — | 399 |
| **ه** | **533** (214 + 319) | 124 | 121 | 95 | 193 |
| **ی** | **930** (417 + 513) | 109 | 223 | 404 | 194 |

---

## 3. Hamza, Madda, Tanwin, Half-Space, and Lam-Alef Ligatures

Beyond the 32 base letters, everyday written Persian includes several orthographic forms that have distinct strokes and joining rules. Combining `v1` and `v2` fills in rare shapes that barely appeared (or never appeared) in `v1` alone:

### Supplementary Letters (`آ`, `ء`, `أ`, `ؤ`, `ئ`)
| Form | `v1` | `v2` | **Combined** | Examples |
| :--- | ---: | ---: | ---: | :--- |
| **`آ` isolated** | 43 | 88 | **131** | `آب`, `آفتاب`, `آسمان` |
| **`آ` final** (connected from right) | 5 | 13 | **18** | `مآب`, `مآل کار`, `جام ملآن`, `تآلف` |
| **`ء` isolated** (standalone hamza) | 13 | 8 | **21** | `شیء`, `جزء اول`, `سوء نیت`, `اشیاء قیمتی` |
| **`أ` isolated** | 10 | 8 | **18** | `رأی مردم`, `مبدأ سفر`, `رأس ساعت` |
| **`أ` final** | 28 | 14 | **42** | `تأثیر`, `تأیید نهایی`, `مأمور شهر`, `ملجأ امن` |
| **`ؤ` isolated** | 7 | 7 | **14** | `رؤیای شیرین`, `رؤیت هلال`, `رؤسای جمع` |
| **`ؤ` final** | 21 | 11 | **32** | `سؤال تازه`, `مؤثر است`, `مؤلف کتاب`, `لؤلؤ ناب` |
| **`ئ` isolated** | 0 | 8 | **8** | `قارئ`, `مبادئ`, `طوارئ`, `مبتدئ`, `مستهزئ` |
| **`ئ` initial** | 20 | 11 | **31** | `رئیس جلسه`, `قرائت متن`, `زائر حرم`, `مرئی شد` |
| **`ئ` medial** | 15 | 9 | **24** | `مسئله تازه`, `هیئت علمی`, `مطمئن باش`, `تئاتر شهر` |
| **`ئ` final** | 1 | 9 | **10** | `متلألئ`, `ممتلئ`, `منشئ`, `ناشئ`, `متکئ` |

### Lam-Alef Ligatures (`لا`, `لآ`, `لأ`, `لاً`)
Whenever `ل` connects into `ا`, `آ`, or `أ`, Persian writers draw a fused ligature rather than two separate vertical strokes:

| Ligature | `v1` | `v2` | **Combined** | Examples |
| :--- | ---: | ---: | ---: | :--- |
| **`لا` isolated / final** | 9 / 25 | 16 / 34 | **25 / 59** (84 total) | `لاله`, `لازم است`, `سلامت`, `طلا`, `کلاس` |
| **`لآ` isolated / final** | 1 / 0 | 9 / 2 | **10 / 2** (12 total) | `تا الآن`, `بالآخره`, `لآلی زیبا`, `جام ملآن` |
| **`لأ` isolated / final** | 0 / 4 | 1 / 6 | **1 / 10** (11 total) | `لأجل`, `در خلأ`, `ملأ عام`, `تلألؤ نور` |
| **`لاً` isolated / final** | 1 / 2 | 10 / 10 | **11 / 12** (23 total) | `اولاً`, `اصولاً`, `معمولاً صبح`, `اصلاً نرفت`, `کاملاً درست` |

### Half-Space (*نیم‌فاصله* / ZWNJ) & Tanwin (`ً`)
- **Half-space (`U+200C`)**: **203 prompts** (`131` in `v1` + `72` in `v2`, **205 marks** total) covering verb prefixes (`می‌رود`, `نمی‌بینیم`), plurals (`کتاب‌ها`, `گل‌های`), comparatives (`شیرین‌ترین`, `کوچک‌تر`), and compound words (`خانه‌دار`, `گفت‌وگو`, `رفت‌وآمد`). In `v2`, paired contrasts like `رفت‌وآمد` vs `رفت و آمد` and `می‌رود` vs `می رود` are included side by side.
- **Tanwin (`ً`, `U+064B`)**: **50 prompts** (`20` in `v1` + `30` in `v2`) covering everyday adverbs ending in both isolated `اً` (`فوراً`, `ابداً`, `بعداً`, `اصراراً`) and connected `اً`/`لاً` (`حتماً`, `لطفاً`, `واقعاً`, `مثلاً`, `کاملاً`).

---

## 4. Extended Characters Added in `v2`

`v1` contained only letters. `v2` adds **17 extended Persian characters**—every one of them appearing **36 to 135 times** across standalone items, numbers, phrases, and sentences:

### Persian Numerals (`۰`–`۹`) — 654 Total Occurrences
| Digit | `۰` | `۱` | `۲` | `۳` | `۴` | `۵` | `۶` | `۷` | `۸` | `۹` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Count** | 116 | 63 | 69 | 53 | 52 | 84 | 43 | 47 | 53 | 54 |

Numerals appear as isolated single digits (`۰` through `۹`), two-digit confusable pairs (`۲۳`, `۴۶`, `۷۸`, `۰۵`, `۹۶`), repeated digits (`۱۱۱`, `۵۵۵`, `۹۹۹`), years and counts (`۱۴۰۵`, `۳۶۵`), and naturally inside Persian phrases (`سال ۱۴۰۵`, `ساعت ۸ و ۳۰`, `دمای ۲۱ درجه`, `صفحه ۲۴۷`).

### Punctuation, Numeric Separators & Kashida
| Character | Name | Unicode | Count in `v2` | Natural Examples |
| :---: | :--- | :---: | ---: | :--- |
| **،** | Persian/Arabic comma (*ویرگول*) | `U+060C` | **73** | `نان، پنیر و سبزی` · `بله، حق با توست` · `ببخشید، راه کجاست؟` |
| **؛** | Persian/Arabic semicolon (*نقطه‌ویرگول*) | `U+061B` | **46** | `باران آمد؛ هوا خنک شد` · `وقت تنگ است؛ زودتر برو` |
| **؟** | Persian/Arabic question mark (*علامت سؤال*) | `U+061F` | **60** | `چرا؟` · `ساعت چند است؟` · `آیا ۱۲٬۵۰۰ تومان است؟` |
| **٪** | Percent sign (*درصد*) | `U+066A` | **36** | `۴۵٪ تخفیف` · `٪۷۳` · `۱۲٫۵٪` · `رطوبت ۶۵٪ است` |
| **٫** | Decimal separator (*ممیز*) | `U+066B` | **44** | `۳٫۱۴` · `۰٫۵` · `۳۷٫۵ درجه` · `۱۲٫۷۵ متر` |
| **٬** | Thousands separator (*جداکننده هزارگان*) | `U+066C` | **45** | `۱٬۰۰۰` · `۱۲٬۵۰۰ تومان` · `۲۵۰٬۰۰۰ تومان` · `۱٬۰۰۰٬۰۰۰` |
| **ـ** | Kashida / tatweel (*کشیده*) | `U+0640` | **135** | `سـلام` · `خیلـــی خوب` · `بسیـــار عالی` · `ـها` · `ـترین` |

---

## 5. Multi-Word Expressions, Sentences & Repeated Letters (`v2`)

To capture how Persian actually flows across words—not just inside isolated dictionary entries—`v2` is organized into **8 themed categories** (1,100 prompts total):

| `v2` Category | Prompts | What It Covers | Examples |
| :--- | ---: | :--- | :--- |
| `warmup` | 20 | Easy familiar starter words, a short phrase, number, punctuation, and kashida | `رود`, `ابر`, `رفت و آمد`, `۱۲۳`, `چرا؟`, `سـلام` |
| `forms` | 280 | Scarce contextual shapes, hamza/madda/tanwin, ligatures, and clean short anchors | `قارئ`, `نور متلألئ`, `تا الآن`, `تلألؤ نور`, `ثلث اول` |
| `numerals` | 180 | Single digits, multi-digit numbers, decimals (`٫`), thousands (`٬`), percents (`٪`), and numeric phrases | `۰`–`۹`, `۱۲٬۵۰۰ تومان`, `۳۷٫۵ درجه`, `رطوبت ۶۵٪ است` |
| `punctuation` | 165 | Lists, clauses, and questions using `،`, `؛`, and `؟` | `سیب، هلو و انار`, `شب رسید؛ چراغ روشن شد`, `حالت چطور است؟` |
| `tatweel` | 90 | Single kashida across letter families, multi-kashida emphasis, and affix markers | `بـاران`, `عـشق`, `آهســـته برو`, `ـترین`, `می‌ـ` |
| `repetitions` | 185 | Back-to-back repeated letters across all 32 letters, reduplicatives, onomatopoeia, multi-tooth chains, and repeated digits | `ممنون`, `تتبع`, `حجج`, `مصحح`, `قژقژ`, `پچ‌پچ`, `نمی‌بینیم`, `گام‌به‌گام`, `۵۵٫۵۵٪` |
| `expressions` | 100 | Idiomatic paired expressions and 2-word phrases giving every letter pre- and post-space contexts | `گفت و گو`, `داد و ستد`, `آب و هوا`, `کاج بلند`, `شاخ درخت` |
| `sentences` | 80 | Compact, natural 3–5 word Persian sentences | `امروز هوا آفتابی است`, `پرنده روی شاخه نشست`, `چای تازه دم کشیده است` |

### Key Highlights of Natural Context in `v2`
- **All 32 letters before and after spaces**: Because `v1` had only single words, no letter ever appeared before a word space. In `v2`, **all 32 Persian letters** appear immediately before a space and immediately after a space.
- **All 32 letters in back-to-back contextual repetition**: Real Persian handwriting subtly varies consecutive identical letters (such as `سس`, `شش`, `بب`, `تت`, `نن`, `لل`, `مم`, `هه`, `دد`, `رر`, `کک`, `گگ`, `قق`, `فف`, `یی`). `v1` only had adjacent repetitions for 18 of 32 letters; combined `v1 + v2` covers **all 32/32 letters** in natural Persian words and phrases (including tricky multi-tooth chains like `نمی‌بینیم`, `ببینیمت`, `تثبیت`, and reduplicatives like `خش‌خش`, `قژقژ`, `هلهله`, `زلزله`, `تند تند`).
- **Comfortable single-line writing length**: Every prompt in `v2` is strictly capped at **1–5 words** and **at most 24 visible characters** (mean `9.05`), so every expression and sentence fits comfortably on a single horizontal baseline without forcing the writer to squeeze or shrink their handwriting.

---

## 6. Strict Modern Persian Orthography (What Is Excluded)

To keep the prompts natural and consistent for modern Persian writers, both `v1` and `v2` enforce strict Unicode NFC normalization and intentionally exclude:

- **Zero duplicates** within `v1`, within `v2`, and between `v1` and `v2` (`0` shared prompts across all 2,200 entries).
- **No Arabic keyboard variants**: Arabic kaf (`ك`), Arabic yeh (`ي`), alef maksura (`ى`), and teh marbuta (`ة`) are excluded in favor of standard Persian `ک`, `ی`, and `ه`.
- **No non-Persian Arabic forms**: `إ`, `لإ`, `ۀ` / `هٔ`, and standalone combining hamza/madda marks are excluded.
- **No unrequested symbols or Latin**: No English/Latin letters, no ASCII digits (`0–9`), and no extra punctuation outside the Persian set listed above (no `.`, `!`, `:`, or quotation marks).

## Generate the datasets

Run these commands from the repository root. The v1 generator uses Python 3.12.12
and requires `regex`. The v2 generator uses only the standard library on Python 3.10
or later.

```sh
python3 -m pip install regex==2025.11.3
python3 -m prompt.generate_dataset --test
python3 -m prompt.generate_dataset_v2 --test
python3 -m prompt.generate_dataset
python3 -m prompt.generate_dataset_v2
```

Both generators write their prompt list, metadata, and coverage report to `prompt/`
by default. Pass `--output-dir PATH` to write elsewhere. The v1 generator downloads
pinned inputs by default and accepts `--input-dir PATH` for offline generation.
The v2 generator uses the bundled v1 prompt list to avoid repeating its prompts.

The generated coverage reports are available for [v1](coverage_report.json) and
[v2](coverage_report_v2.json).
