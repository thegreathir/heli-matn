# Persian handwriting OCR

The CLI sends one image per request to `gpt-6.2-sol` through the OpenAI Responses API. The fixed instruction is “Transcribe the Persian handwriting. Return only the text.” The CLI crops white margins and enlarges small crops before sending them. For benchmarks, the stored words are used locally for scoring. [OpenAI model documentation](https://developers.openai.com/api/docs/models/gpt-6.2-sol)

## Setup

From the repository root, install the dependencies into your virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r ocr/requirements.txt
```

Set `OPENAI_API_KEY` in your environment or in the ignored `ocr/.env` file. The CLI also accepts the existing `OPEN_API_KEY` spelling.

## Transcribe an image

```sh
.venv/bin/python ocr/ocr.py image path/to/handwriting.png
```

Supported formats are PNG, JPEG, WebP, and non-animated GIF. The CLI prints the transcription to standard output.

## Benchmark the committed collection

```sh
.venv/bin/python ocr/ocr.py benchmark handwriting-data/*/collection.sqlite3.gz \
  --ids 1 3 7 9 13 14 100 250 500 750 1000 1100
```

The benchmark accepts either the gzip archive or an unpacked SQLite database. It compares the model text to each stored word exactly after stripping surrounding whitespace. Unicode differences such as zero-width non-joiners count as mismatches.

### Results for 12 samples

On 2026-12-08, SQLite's integrity check passed and the committed archive contained 1,100 samples. On the 12 IDs above, the CLI matched **3 of 12 (25.0%)** using the white-margin crop and high image detail. An initial run with the full PNGs and automatic image detail matched **0 of 12**. These scores describe this sample of the collection.

| ID | Stored word | Model output | Exact match |
| ---: | --- | --- | :---: |
| 1 | `کتاب` | `کتاب` | Yes |
| 3 | `گل` | `گل` | Yes |
| 7 | `آهنگ` | `به\nآهنگ` | No |
| 9 | `توأم` | `- ۲رام` | No |
| 13 | `لذت‌بخش` | `لذت بخش` | No |
| 14 | `جزئی‌نگری` | `د سه خبری ندری` | No |
| 100 | `نظر` | `ترا` | No |
| 250 | `حفاظت` | `ضمانت` | No |
| 500 | `موضع` | `موضع` | Yes |
| 750 | `محفظه` | `۱۰۰عضه` | No |
| 1000 | `بعث` | `شب` | No |
| 1100 | `به‌هم‌ریختگی` | `به عمر گلی` | No |

`\n` denotes a line break. For sample 13 the model used a space where the stored word uses a zero-width non-joiner.
