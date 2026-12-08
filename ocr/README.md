# Persian handwriting OCR

The OCR function sends one image per request to `gpt-6.2-astra` through the OpenAI Responses API. Its fixed instruction is “Transcribe the Persian handwriting. Return only the text.” It crops white margins, enlarges small crops, and encodes a fresh PNG from the pixels to remove image metadata. Benchmark reference words and the project vocabulary stay local. [GPT-6.2 Astra documentation](https://developers.openai.com/api/docs/models/gpt-6.2-astra)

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

From Python, pass the image bytes to `transcribe`. The scoring function runs locally and returns a fraction.

```python
from pathlib import Path

from ocr.ocr import character_error_rate, transcribe

text = transcribe(Path("handwriting.png").read_bytes())
score = character_error_rate("کتاب", text)
```

## Benchmark the committed collection

```bash
ids=()
for ((i = 0; i < 100; i++)); do
  ids+=("$((1 + i * 1099 / 99))")
done
.venv/bin/python ocr/ocr.py benchmark handwriting-data/*/collection.sqlite3.gz --ids "${ids[@]}"
```

The command selects 100 evenly spaced sample IDs from the committed collection. The benchmark accepts either the gzip archive or an unpacked SQLite database. Requests use high image detail and low reasoning effort. Output includes the raw transcription and its character error rate (CER) for each image.

Scoring applies Unicode NFKC normalization, folds Arabic yeh and kaf into their Persian forms, and treats Persian, Arabic, and ASCII digits alike. It ignores whitespace, zero-width non-joiners, tatweel, and common Arabic vowel marks. Punctuation and spelling differences count as edits. Corpus CER divides total character insertions, deletions, and substitutions by total normalized reference characters. Lower is better. An empty output counts as deleting the reference, and extra output can push CER above 100%.

### Results

On 2026-12-08, `gpt-6.2-astra` scored all **100 images** from the committed SQLite archive. It made **110 character edits** across 456 normalized reference characters, for a corpus CER of **24.12%**.

| ID | Reference | Astra output | Character edits |
| ---: | --- | --- | ---: |
| 1 | `کتاب` | `کتاب` | 0 |
| 34 | `مثلث` | `صلب` | 3 |
| 123 | `هستم` | `هتم` | 1 |
| 322 | `آب‌نبات` | `آب نبات` | 0 |

On ID 322, the space and zero-width non-joiner normalize to the same result.
