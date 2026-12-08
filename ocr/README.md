# Persian handwriting OCR

The OCR function sends one image per request through the OpenAI Responses API. Its fixed instruction is “Transcribe the Persian handwriting. Return only the text.” It crops white margins, enlarges small crops, and encodes a fresh PNG from the pixels to remove image metadata. Benchmark reference words and the project vocabulary stay local. [OpenAI model catalog](https://developers.openai.com/api/docs/models)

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

Supported formats are PNG, JPEG, WebP, and non-animated GIF. The CLI prints the transcription to standard output. Pass `--model` to select a different OpenAI model.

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
for ((i = 0; i < 48; i++)); do
  ids+=("$((1 + i * 1099 / 47))")
done
for model in gpt-6-luna gpt-6.1-terra gpt-6.2-sol gpt-6.2-astra; do
  .venv/bin/python ocr/ocr.py benchmark handwriting-data/*/collection.sqlite3.gz \
    --model "$model" --ids "${ids[@]}"
done
```

The benchmark accepts either the gzip archive or an unpacked SQLite database. Every model receives the same image detail, low reasoning effort, and fixed instruction. Output includes the raw transcription and its character error rate (CER) for each image.

Scoring applies Unicode NFKC normalization, folds Arabic yeh and kaf into their Persian forms, and treats Persian, Arabic, and ASCII digits alike. It ignores whitespace, zero-width non-joiners, tatweel, and common Arabic vowel marks. Punctuation and spelling differences count as edits. Corpus CER divides total character insertions, deletions, and substitutions by total normalized reference characters. Lower is better. An empty output counts as deleting the reference, and extra output can push CER above 100%.

### Results

On 2026-12-08 all four models completed the same 48-image sample, spanning 243 normalized reference characters. The committed archive passed SQLite's integrity check and contained 1,100 samples. **`gpt-6.2-astra` is the default** based on the lowest corpus CER in this run.

| OpenAI model | Character edits | Corpus CER |
| --- | ---: | ---: |
| `gpt-6.2-astra` | 51 | **20.99%** |
| `gpt-6.2-sol` | 63 | 25.93% |
| `gpt-6.1-terra` | 67 | 27.57% |
| `gpt-6-luna` | 184 | 75.72% |

| ID | Reference | Astra | Sol | Terra | Luna |
| ---: | --- | --- | --- | --- | --- |
| 24 | `هیچ‌کس` | `هیچکس` | `هیچکس` | `هیچ کس` | `هفت سال` |
| 94 | `لازم` | `لازم` | `بزم` | `نرم` | `سنگ` |
| 188 | `پی` | `پ` | `بی` | `پ` | `چ` |
| 328 | `شخصاً` | `سمعها` | `سهمی` | `۵۰۲\nسهمها` | `۸.۳\nجمعا` |

`\n` denotes a line break. On ID 24, Astra, Sol, and Terra scored zero edits because the spacing variants normalize to the same characters. Astra still missed letters on ID 188 and returned a different word on ID 328.
