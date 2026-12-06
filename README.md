# Persian handwriting collector

The collector uses the 1,100 prompts in this repository. It checks the word list against the metadata and uses the metadata IDs in the original order. The dataset version is a SHA-256 fingerprint of the ordered ID and text pairs, including all Unicode marks and zero-width characters.

## Start the server

On the computer that will keep the collection, run these commands from the project root with Python 3 installed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r collector/requirements.txt
.venv/bin/python collector/server.py serve
```

The server listens on port **8000**. Open `http://localhost:8000` to check it on the host. If running in the local Docker devcontainer, rebuild it once to install Python and publish **TCP 8000 from container to host (8000:8000)**. The iPad connects to the physical computer's Wi-Fi address, so TCP 8000 must be reachable through the host firewall. A remote devcontainer or a localhost-only VS Code tunnel is insufficient for access from the iPad over Wi-Fi.

## Use Chrome on iPad

1. Join the same Wi-Fi network as the host, hold the iPad in portrait, and open Chrome. In a regular Chrome tab, enter `http://<host-Wi-Fi-IP>:8000` such as `http://192.168.1.42:8000`. Use this same address and port each time so Chrome can find the drafts stored for that site.
2. Write the displayed word with Apple Pencil, including its dots and other detached marks. The baseline is a visual guide. Use **Save & Next** to accept the image. Use **Previous** or **Word list** to review or jump to a prompt. **Unfinished only** shows prompts still missing an accepted image.
3. Use **Retry** to start with a fresh writing area. **Cancel** restores the previous accepted image if there is one. **Save & Next** replaces it. Completed strokes are stored in Chrome on the iPad. Wait for **Draft saved on this iPad** before closing or refreshing. If Wi-Fi drops while the app is open, you can keep writing and accepting words.
4. After accepting all 1,100 words, tap **Submit collection**. The upload uses the accepted versions and locks editing while submission is pending. If Wi-Fi drops, reconnect and tap **Resume submission**. Wait until the app says the host saved and verified all 1,100 words. Chrome retains the local data after confirmation.

## Find, verify, and export the collection

The server prints its database path at startup. The default is `handwriting-data/sha256-<dataset fingerprint>/collection.sqlite3` within the project. The database stores the word mapping, PNGs, stroke records, and completed submission receipt. Keep the project dataset used for the collection to verify and export it later. The optional `--data-dir PATH` flag goes before `serve`, `verify`, or `export`.

```sh
.venv/bin/python collector/server.py verify
.venv/bin/python collector/server.py export handwriting-export
```

Open `handwriting-export/manifest.json` for the dataset version, accepted samples in prompt order, and relative links to `images/<id>.png` and `strokes/<id>.json`. Export requires a fresh destination. Images are 1,000 × 420 pixels with a white background and no guide line. Stroke coordinates share that image space with the origin at the top left. The manifest and newly collected stroke files include `baselineY`, the guide's vertical coordinate in that space. For older stroke files, use the baseline in the manifest. Each stroke is an ordered array of points. `t` is Unix time in milliseconds. Pressure, tilt in degrees, and pen angles in radians are included when reported by the browser.

## Test on the physical iPad

1. In portrait, draw a line and immediately lift and touch down again to add quick dots and short strokes. Try both with your palm lifted and with it resting on the canvas. Then try dragging a finger inside the canvas and tapping a navigation button. Check that every Pencil mark appears, finger drags leave no ink, and the navigation button works.
2. Refresh after the draft-saved message and look for the body and detached dot. Save the word, go back, tap **Retry**, write a different mark, and tap **Cancel**. Check that the accepted handwriting returns. Retry again and save to test replacement.
3. Turn off Wi-Fi while the page is open. Write and accept a word, reconnect, and refresh. Check that the accepted count and handwriting survived.
4. At 1,099 accepted words, confirm submission is disabled and the unfinished filter shows one prompt. Accept it and submit. Interrupt Wi-Fi while the upload counter is climbing, reconnect, and resume. Wait for the host confirmation.
5. Restart the server using the same data directory, then run `verify` and `export` above. Expect 1,100 records in the manifest, 1,100 PNGs, and 1,100 stroke JSON files. Open an image containing detached marks to check that its marks appear and the guide is absent.

If a Pencil stroke is missed, open the same collector address with `?penDebug=1` at the end, reproduce it, then tap **Pencil log**. The log shows recent contact and pointer-capture events without coordinates or handwriting. It stays in the open tab and resets on reload.
