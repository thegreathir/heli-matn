# Handwriting data

These two gzip-compressed SQLite archives contain the Persian handwriting used
to build Heli Matn Hand. Each archive contains 1,100 samples collected on iPad,
including the prompt text, a PNG of the handwriting, and Apple Pencil stroke
records.

| Dataset | Contents | Archive |
| --- | --- | --- |
| `v1` | Single-word prompts | [Download SQLite archive](sha256-6ded9a4dc47de962b517b765ca792d47c77bd84336112a996be8e9ebf530a624/collection.sqlite3.gz) |
| `v2` | Extended prompts, including expressions, short sentences, Persian numerals, and punctuation | [Download SQLite archive](sha256-964e321dcbc0a1e5bdf90c483d855b3cb1697fa5c932ce3e08af3300e966565e/collection.sqlite3.gz) |

Each directory is named for the SHA-256 fingerprint of its ordered prompt IDs
and text. See the [prompt coverage report](../prompt/README.md) for details on
both datasets.

## Samples from the archives

Each row pairs the prompt in Vazirmatn with the matching iPad sample. The
handwriting comes from the PNG stored in the archive, cropped to the ink.
The numbers identify the prompts within each dataset.

### v1 · Single words

![Four v1 samples with Vazirmatn references and iPad handwriting: کتاب، خوش‌لباس، توضیح، چاپ‌پذیر](images/v1-handwriting-samples.png)

### v2 · Expressions, numerals, and sentences

![Four v2 samples with Vazirmatn references and iPad handwriting: رفت و آمد، ۰٫۸ گرم، آیا ۱۲٬۵۰۰ تومان است؟، آسمان پر از ستاره است](images/v2-handwriting-samples.png)

## Verify the archives

After [setting up the font tools](../font/README.md#setup), run
`python -m hwfont verify` from `font/` to check both archives against their prompt
lists and verify the image and stroke checksums. For recording or exporting a
local collection, see the [Collector README](../collector/README.md).
