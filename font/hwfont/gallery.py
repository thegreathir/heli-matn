"""Build the v99 capture atlas from compiled fonts and the frozen score table."""

import csv
import json
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from . import OUTPUT
from .comparison import examples, sample
from .data import by_key
from .fidelity import Bodies, captures
from .harvest import load_library
from .iterate import font_path
from .metrics import aligned_ink
from .releases import release_path
from .review import crop
from .shaping import StackRenderer

ROOT = OUTPUT / "audit" / "v99"
VERSIONS = ("v43", "v71", "v99")
NAVY, TEAL, RUST = "#152f43", "#006c66", "#ab422d"


def paths():
    return {
        v: release_path(v) if release_path(v).exists() else font_path(v)
        for v in VERSIONS
    }


def score_rows():
    with (ROOT / "scores.csv").open() as f:
        return {row["key"]: row for row in csv.DictReader(f)}


def arrange(rows):
    hold = [k for k, r in rows.items() if r["split"] == "holdout"]

    def score(k):
        return float(rows[k]["v99_similarity"])

    def gain(k):
        return score(k) - float(rows[k]["v43_similarity"])

    flags = json.loads((ROOT / "overlaps.json").read_text())
    return {
        "gains": sorted(hold, key=gain, reverse=True)[:20],
        "declines": sorted(hold, key=gain)[:20],
        "lowest": sorted(hold, key=score)[:20],
        "random": sample(),
        "flags": sorted(
            {k for r in flags if r["version"] == "v99" for k in r["holdout"]["flags"]}
        ),
        "details": [
            "v2:187",
            "v1:628",
            "v2:708",
            "v2:361",
            "v1:822",
            "v2:498",
            "v2:667",
            "v1:214",
        ],
        "harvest": [
            "v1:67",
            "v1:47",
            "v1:762",
            "v1:19",
            "v1:219",
            "v1:28",
            "v1:306",
            "v2:209",
            "v1:1085",
            "v2:763",
        ],
        "holdout": hold,
    }


def place(canvas, im, x, y, zoom):
    size = tuple(max(1, round(i * zoom)) for i in im.size)
    stamp = im.resize(size, Image.Resampling.LANCZOS)
    canvas.paste(stamp, (x - size[0] // 2, y - size[1] // 2))


def overlay(hand, font):
    a, b, *_ = aligned_ink(hand, font)
    rgb = np.full((*a.shape, 3), 255, np.uint8)
    rgb[a] = (214, 93, 40)
    rgb[b] = (12, 149, 152)
    rgb[a & b] = (21, 47, 67)
    return Image.fromarray(rgb)


@lru_cache(maxsize=1)
def label_renderer():
    from .render import VAZIR

    return StackRenderer(VAZIR)


def sheet(title, items, rows, renderers, ppu, mode="full"):
    is_font = mode == "font"
    has_scores = mode in ("full", "body", "overlay")
    labels = list(VERSIONS) if is_font or mode == "overlay" else ["Capture", *VERSIONS]
    if mode == "sizes":
        labels = ["16 ppem", "20 ppem", "32 ppem", "40 ppem", "55 ppem", "80 ppem"]
    width, height = (1940, 218) if mode != "sizes" else (3020, 332)
    left = 212
    step = (width - left) // len(labels)
    canvas = Image.new("RGB", (width, 116 + len(items) * height), "white")
    d = ImageDraw.Draw(canvas)
    d.rectangle((0, 0, width, 115), fill=NAVY)
    d.text((24, 17), title, fill="white", font_size=32)
    d.text((25, 78), "Sample" if has_scores else "Probe", fill="#b6dbe0", font_size=21)
    for j, name in enumerate(labels):
        d.text(
            (left + step * j + step // 2, 90),
            name,
            fill="#a6ece4" if name == "v99" else "white",
            font_size=24,
            anchor="mm",
        )
    references = captures(items) if mode == "body" else {}
    for i, k in enumerate(items):
        top = 116 + i * height
        d.line((0, top, width, top), fill="#ccdadf", width=2)
        d.rectangle((0, top + 2, left - 1, top + height - 1), fill="#f1f6f8")
        label = k if has_scores else f"{i + 1:02d}"
        d.text((20, top + height // 2 - 62), label, fill=NAVY, font_size=24)
        text = rows[k]["text"] if has_scores else k
        caption = crop(label_renderer().render(text, 0.037))
        caption.thumbnail((left - 22, 55))
        canvas.paste(
            "#152f43",
            (
                left // 2 - caption.width // 2,
                top + height // 2 - caption.height // 2,
                left // 2 - caption.width // 2 + caption.width,
                top + height // 2 - caption.height // 2 + caption.height,
            ),
            Image.fromarray(255 - np.asarray(caption)),
        )
        if mode == "sizes":
            inks = [
                crop(renderers["v99"].render(text, s / 1000))
                for s in [16, 20, 32, 40, 55, 80]
            ]
        else:
            inks = [crop(r.render(text, ppu)) for r in renderers.values()]
        if has_scores:
            hand = references[k] if mode == "body" else by_key()[k].image()
            inks = (
                [overlay(hand, x) for x in inks]
                if mode == "overlay"
                else [crop(hand), *inks]
            )
            field = "_body_similarity" if mode == "body" else "_similarity"
            scores = [float(rows[k][v + field]) for v in VERSIONS]
            gain = scores[-1] - scores[0]
            d.text(
                (20, top + height // 2 + 37),
                f"{gain:+.4f}",
                fill=TEAL if gain >= 0 else RUST,
                font_size=21,
            )
            for j, val in enumerate(scores):
                x = left + step * (j + len(labels) - 3) + step // 2
                d.text(
                    (x, top + height - 23),
                    f"{val:.4f}",
                    fill=TEAL if j == 2 else NAVY,
                    anchor="mm",
                    font_size=19,
                )
        zoom = min(
            3.5,
            (step - 28) / max(x.width for x in inks),
            (height - (52 if has_scores else 16)) / max(x.height for x in inks),
        )
        for j, ink in enumerate(inks):
            x = left + step * j
            d.line((x, top + 8, x, top + height - 8), fill="#dce5e8")
            if mode == "sizes":
                assert ink.width < step and ink.height < height, (text, ink.size)
            place(
                canvas,
                ink,
                x + step // 2,
                top + height // 2 - (16 if has_scores else 0),
                1 if mode == "sizes" else zoom,
            )
    return canvas


def main():
    rows = score_rows()
    sets = arrange(rows)
    renderers = {v: StackRenderer(p) for v, p in paths().items()}
    ppu = 1 / load_library("library_r3")["params"].scale
    titles = {
        "gains": "Largest gains",
        "declines": "Largest declines",
        "lowest": "Lowest final similarity",
        "random": "Frozen stratified sample",
        "flags": "Mark overlaps for review",
        "details": "Gains and remaining differences",
        "harvest": "Harvest examples",
        "holdout": "Held-out handwriting",
    }
    for name, items in sets.items():
        for j in range(0, len(items), 10):
            batch = items[j : j + 10]
            suffix = (
                f"   /   {j + 1} to {j + len(batch)} of {len(items)}"
                if len(items) > 10
                else ""
            )
            sheet(titles[name] + suffix, batch, rows, renderers, ppu).save(
                ROOT / f"{name}-{j // 10 + 1:02}.png", optimize=True
            )
    probes = ["هما", "کما", "عشقم", "نگین", "کثر", "شلا", "همایون", "تگرگ", "شاگرد"]
    sheet(
        "Reading probes   /   No capture assumed",
        probes,
        rows,
        renderers,
        0.067,
        "font",
    ).save(ROOT / "probes.png")
    sheet(
        "v99   /   Raster size in pixels per em",
        probes + ["مجهز", "بچرخ"],
        rows,
        renderers,
        ppu,
        "sizes",
    ).save(ROOT / "sizes.png")
    sheet(
        "Detached marks removed   /   Body similarity",
        sets["harvest"],
        rows,
        {v: Bodies(p) for v, p in paths().items()},
        ppu,
        "body",
    ).save(ROOT / "bodies.png")
    sheet(
        "Alignment   /   Orange capture   ·   Teal font   ·   Navy overlap",
        sets["details"],
        rows,
        renderers,
        ppu,
        "overlay",
    ).save(ROOT / "overlays.png")
    sheet(
        "Unseen text   /   Phrases, pseudowords and numbers",
        examples()[1],
        rows,
        renderers,
        ppu,
        "font",
    ).save(ROOT / "unseen.png")


if __name__ == "__main__":
    main()
