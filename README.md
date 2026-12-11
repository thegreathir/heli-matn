# Persian handwriting collector

The repository includes two Persian handwriting prompt databases side by side:

- **`v1`** (`farsi_words_1000.json` + `farsi_words_metadata.json`): the original 1,100 single-word Persian prompts (`sha256-6ded9a4dc47de962b517b765ca792d47c77bd84336112a996be8e9ebf530a624`).
- **`v2`** (`farsi_words_v2.json` + `farsi_words_v2_metadata.json`): 1,100 extended Persian prompts (strictly disjoint from `v1`) covering contextual letter forms, Persian numerals (`۰–۹`), Arabic/Persian punctuation (`، ؛ ؟ ٪ ٫ ٬`), tatweel/kashida (`ـ`), contextual character repetitions, multi-word expressions (e.g., `رفت و آمد`), and compact 3–5 word sentences.

Each dataset's version is a SHA-256 fingerprint of its ordered `(id, text)` pairs, including all Unicode marks and zero-width characters. Collections are stored in separate SQLite databases and separate browser IndexedDB stores per fingerprint, so `v1` and `v2` never overwrite each other. For a plain-English overview of combined `v1` + `v2` letter, punctuation, numeral, and sentence coverage, see [docs/persian-prompt-coverage.md](docs/persian-prompt-coverage.md).

## Start the server

On the computer that will keep the collection, run these commands from the project root with Python 3 installed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r collector/requirements.txt
.venv/bin/python collector/server.py datasets
.venv/bin/python collector/server.py --dataset v2 serve
```

Choose which prompt set the server serves with `--dataset` (`v1` by default, `v2`, or a path to any custom JSON prompt file):

```sh
.venv/bin/python collector/server.py --dataset v1 serve
.venv/bin/python collector/server.py --dataset v2 serve
.venv/bin/python collector/server.py --dataset path/to/custom_words.json serve
```

The server listens on port **8000**. Open `http://localhost:8000` to check it on the host. If running in the local Docker devcontainer, rebuild it once to install Python and publish **TCP 8000 from container to host (8000:8000)**. The iPad connects to the physical computer's Wi-Fi address, so TCP 8000 must be reachable through the host firewall. A remote devcontainer or a localhost-only VS Code tunnel is insufficient for access from the iPad over Wi-Fi.

## Use Chrome on iPad

For visual iPad mockups of the writing screen, Word list modal, and `v2` expression/sentence prompts, see [docs/ipad-collector-mockup.md](docs/ipad-collector-mockup.md).

1. Join the same Wi-Fi network as the host, hold the iPad in portrait, and open Chrome. In a regular Chrome tab, enter `http://<host-Wi-Fi-IP>:8000` such as `http://192.168.1.42:8000`. Use this same address and port each time so Chrome can find the drafts stored for that site.
2. Write the displayed word with Apple Pencil, including its dots and other detached marks. Tap the sketch box with two fingers to undo the last draft stroke. The baseline is a visual guide. Use **Save & Next** to accept the image. Use **Previous** or **Word list** to review or jump to a prompt. **Unfinished only** shows prompts still missing an accepted image.
3. Use **Retry** to start with a fresh writing area. Any previous accepted handwriting stays saved until you accept its replacement with **Save & Next**. Completed strokes are saved in Chrome on the iPad. If Wi-Fi drops while the app is open, you can keep writing and accepting words.
4. Tap **Submit** at any time. Each word uploads its latest nonempty draft or, if there is no such draft, its accepted handwriting. A successful upload replaces the entire host collection with the submitted words. Submitting an empty browser collection requires confirmation and erases the host collection. If Wi-Fi drops, reconnect and tap **Submit** again to resume. Editing handwriting after an interruption starts a fresh upload on the next submission. An alert reports the result.
5. Tap **Clear All** and confirm to remove the current dataset’s handwriting, drafts, position, and upload state from this browser. The app returns to the first word. The host keeps its published collection.

## Find, verify, and export the collection

The server prints its database path at startup. The default is `handwriting-data/sha256-<dataset fingerprint>/collection.sqlite3` within the project. The database stores the word mapping, PNGs, stroke records, and completed submission receipt. Keep the project dataset used for the collection to verify and export it later. The optional `--data-dir PATH` and `--dataset v1|v2|PATH` flags go before `serve`, `verify`, or `export` (`--dataset` defaults to `v1`).

```sh
.venv/bin/python collector/server.py --dataset v2 verify
.venv/bin/python collector/server.py --dataset v2 export handwriting-export-v2
```

`verify` and `export` use the last successful submission, even while a replacement is uploading. Open `handwriting-export/manifest.json` for the dataset version, submitted samples in prompt order, and relative links to `images/<id>.png` and `strokes/<id>.json`. Export requires a fresh destination. Images are 1,000 × 420 pixels with a white background and no guide line. Stroke coordinates share that image space with the origin at the top left. The manifest and newly collected stroke files include `baselineY`, the guide's vertical coordinate in that space. For older stroke files, use the baseline in the manifest. Each stroke is an ordered array of points. `t` is Unix time in milliseconds. Pressure, tilt in degrees, and pen angles in radians are included when reported by the browser.

## Test on the physical iPad

1. In portrait, draw a line and immediately lift and touch down again to add quick dots and short strokes. Try both with your palm lifted and with it resting on the canvas. Then try dragging a finger inside the canvas and tapping a navigation button. Check that every Pencil mark appears, finger drags leave no ink, and the navigation button works.
2. Refresh after a short pause and look for the body and detached dot. Save the word, go back, and tap **Retry**. Check that the writing area is blank and the accepted count stays the same. Write a different mark, tap **Save & Next**, and go back to check that the replacement was saved.
3. Turn off Wi-Fi while the page is open. Write and accept a word, reconnect, and refresh. Check that the accepted count and handwriting survived.
4. Submit a few words, including a draft that you have yet to accept. Interrupt Wi-Fi during upload, reconnect, and resume. Wait for the host confirmation and check that the browser still lets you edit the words.
5. Restart the server using the same data directory, then run `verify` and `export` above. Confirm the counts match the words submitted. Open an image containing detached marks to check that its marks appear and the guide is absent.
6. Use **Clear All**, reload, and confirm that the browser opens on the first prompt without handwriting. Verify that the host still has the submitted words. Write and submit a different word and confirm that the new export contains just that word. Clear the browser again, then cancel an empty submission and check the host still has that word. Confirm an empty submission and verify that the host exports zero words.

If a Pencil stroke is missed, open the same collector address with `?penDebug=1` at the end, reproduce it, then tap **Pencil log**. The log shows recent contact and pointer-capture events without coordinates or handwriting. It stays in the open tab and resets on reload.

## Font showcase page (GitHub Pages)

`site/index.html` is a one-page showcase of the **Heli Matn Hand** font: a single large, centered, editable textbox whose font size adapts to the device. It uses the font stack `"Heli Matn Hand", Vazirmatn`. Vazirmatn (regular) is loaded from Google Fonts at runtime and is never bundled in the repository or the deployed site. The workflow `.github/workflows/pages.yml` copies `font/output/HeliMatnHand.woff2` next to the page at build time and fails if any Vazirmatn file ends up in the site.

Preview locally from the project root, then open `http://localhost:8080`:

```sh
cp font/output/HeliMatnHand.woff2 site/
python3 -m http.server -d site 8080
```

Deploy:

1. One-time setup: on GitHub open **Settings → Pages → Build and deployment** and set **Source** to **GitHub Actions**. Pages on a private repository requires a paid GitHub plan.
2. Merge the pull request into `main`. The **Deploy showcase to GitHub Pages** workflow runs automatically on pushes to `main` that change `site/`, `font/output/HeliMatnHand.woff2`, or the workflow itself. It can also be started manually from **Actions → Deploy showcase to GitHub Pages → Run workflow**.
3. When the run is green, the page is live at `https://thegreathir.github.io/heli-matn/`. The deployment URL is also shown on the run's summary.

Committing a new `font/output/HeliMatnHand.woff2` to `main` redeploys the page with the updated font.
