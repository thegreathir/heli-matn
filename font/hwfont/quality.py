"""Review the finished font, including joins masked by longer substitutions."""

import json
import random
from collections import Counter

from PIL import Image, ImageDraw, ImageOps

from .data import by_key
from .review import WORDS, crop, mark_overlaps, probes
from .shaping import StackRenderer, shaper
from .split import split
from .textgen import LETTERS

# Keep stimuli and scale fixed across builds. The reader receives the numbered
# image alone, without the answers, version, or expected sources of errors.
READING = WORDS + (
    "سلام سلامتی شطرنج سلاح سگ سطح سیخ شیخ شگفت خوشگل سر سی سلب شما "
    "سید سیب مستقیم مسئله مستند گسترده شکر تاریخ شکل کمک نگینک قشنگ "
    "شگرف شبنم شلا شگین ستم نسترن بگین عسفم غبس کثر سبت سیگنال"
).split() + ["سلام بر دوستان عزیز", "یک دو سه"]


def reading_sheet(ttf, dest, seed):
    rng = random.Random(seed)
    order = list(range(len(READING)))
    rng.shuffle(order)
    renderer = StackRenderer(ttf)
    sheet = Image.new("L", (1200, 138 * ((len(order) + 3) // 4)), 255)
    draw = ImageDraw.Draw(sheet)
    for n, i in enumerate(order):
        x, y = n % 4 * 300, n // 4 * 138
        draw.rectangle((x, y, x+299, y+137), outline=218)
        draw.text((x+5, y+3), str(n+1), fill=94, font_size=15)
        ink = crop(renderer.render(READING[i], .032 if " " in READING[i] else .040))
        ink.thumbnail((276, 120))
        sheet.paste(ink, (x+150-ink.width//2, y+72-ink.height//2))
    sheet.save(dest)
    return [READING[i] for i in order]


def inventory(model, path):
    """Find a real HarfBuzz witness for each body, including shadowed joins."""
    hb = shaper(str(path))
    seen = {}
    counts = Counter()

    def inspect(text, harvest=False):
        for g in hb.shape_line(text):
            if g.name in model.bodies:
                if harvest:
                    counts[g.name] += 1
                if g.name not in seen or len(seen[g.name]) > len(text):
                    seen[g.name] = text

    for key in split()[0]:
        inspect(by_key()[key].text, True)
    for _, word in probes(model):
        inspect(word)
    for word in READING + "کما عشقم کمک نگین اشک شگشت آهنگ شگ تذکره تأثیر کوچ آثار وج کمان بپیچ مهیج میخ همی ـآ".split():
        inspect(word)
    for word in ("شکم", "سکه", "سکهها", "همین", "فهمیدن", "کمیاب", "ـسییع", "عیب"):
        inspect(word)
    for a in LETTERS:
        for b in LETTERS:
            inspect(a+b)
        for word in (a, a+"ـ", "ـ"+a, "ـ"+a+"ـ"):
            inspect(word)
    # These families have a known number of distinct peaks. A bowl,
    # loop or diagonal would make this simple test ambiguous.
    peaks = {"SIN.init": 3, "SIN.medi": 3, "BEH.init": 1, "BEH.medi": 1,
             "ل.medi": 1, "ل.init": 1, "ALEF.fina": 1, "RA.fina": 0}
    rows = []
    for name, body in sorted(model.bodies.items()):
        row = dict(id=name, source=body.source, groups=body.groups, harvest=counts[name], probe=seen.get(name))
        if all(group in peaks for group in body.groups):
            row["expected"] = sum(peaks[group] for group in body.groups)
            row["observed"] = len(tooth_profile(hb, name))
        rows.append(row)
    return rows


def tooth_profile(hb, name):
    """Top contour of a compiled body, excluding separately positioned dots.

    At 160 ppem the pen is ~24 pixels wide. Ignore sub-pen ripples and
    low entry/exit strokes. Only compare counts for reviewed body families.
    """
    import freetype
    import numpy as np
    from scipy.signal import find_peaks

    hb.ft.set_pixel_sizes(0, 160)
    hb.ft.load_glyph(hb.order.index(name), freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
    slot = hb.ft.glyph
    bm = slot.bitmap
    ink = np.array(bm.buffer).reshape(bm.rows, bm.pitch)[:, :bm.width] >= 128
    height = slot.bitmap_top - np.where(ink.any(0), ink.argmax(0), bm.rows)
    peaks, _ = find_peaks(np.r_[-1000, height, -1000], prominence=10, distance=18)
    return [int(height[x-1]) for x in peaks if height[x-1] >= 21]


def comparison(old, new, dest, version, scale):
    """Each row uses one magnification for both fonts and the exact capture."""
    from .render import VAZIR

    keys = ("v1:67 v2:1097 v2:140 v1:47 v1:138 v1:428 v1:174 v1:220 "
            "v1:538 v1:386 v1:957 v1:179 v1:4").split()
    assert set(keys) <= set(split()[0])
    a, b, label = (StackRenderer(p) for p in (old, new, VAZIR))
    navy, teal = "#122f43", "#00675f"
    sheet = Image.new("RGB", (1500, 108+len(keys)*165), "white")
    d = ImageDraw.Draw(sheet)
    d.rectangle((0, 0, 1499, 107), fill=navy)
    d.text((28, 15), "Heli Matn Hand    /    Persian joins and handwriting", fill="white", font_size=30)
    for x, title in zip((28, 435, 855, 1275), ("Sample", "v27", version, "Apple Pencil")):
        d.text((x, 76), title, anchor="lm" if x == 28 else "mm", fill="#d3ebea", font_size=21)
    for i, key in enumerate(keys):
        y = 108 + i*165
        sample = by_key()[key]
        d.rectangle((0, y, 1499, y+164), fill="#f4f7f9" if i % 2 else "white")
        d.rectangle((645, y, 1064, y+164), fill="#e7f5f2" if i % 2 else "#f1fbf9")
        word = crop(label.render(sample.text, .032))
        word.thumbnail((194, 82))
        sheet.paste(navy, (30, y+65-word.height//2, 30+word.width, y+65-word.height//2+word.height), ImageOps.invert(word))
        d.text((30, y+115), key, fill=teal, font_size=17)
        inks = [crop(r.render(sample.text, 1/scale)) for r in (a, b)] + [crop(sample.image())]
        zoom = min(2, 392/max(im.width for im in inks), 136/max(im.height for im in inks))
        for im, x in zip(inks, (435, 855, 1275)):
            im = im.resize((round(zoom*im.width), round(zoom*im.height)), Image.Resampling.LANCZOS)
            left, top = x-im.width//2, y+82-im.height//2
            sheet.paste(teal if x == 855 else navy, (left, top, left+im.width, top+im.height), ImageOps.invert(im))
    sheet.save(dest)


def audit(model, path, folder):
    rows = inventory(model, path)
    texts = [by_key()[key].text for key in split()[0]]
    overlaps = list(mark_overlaps(path, texts, 40))
    stats = dict(bodies=len(rows), exercised=sum(bool(r["probe"]) for r in rows),
                 checked=sum("expected" in r for r in rows),
                 mismatches=[r["id"] for r in rows if r.get("expected") != r.get("observed")],
                 harvest=len(texts), ppem=40, pairs=sum(overlaps), flagged=sum(bool(n) for n in overlaps))
    folder.mkdir(parents=True, exist_ok=True)
    (folder/"structure.json").write_text(json.dumps(dict(stats=stats, bodies=rows), ensure_ascii=False, indent=1))
    return stats


def compare_initial_sin(old, new, version, scale, dest):
    """Freeze the sample set using v27, even when a substitution changes."""
    from statistics import mean
    from .metrics import compare

    before = shaper(str(old))
    fonts = {"v27": StackRenderer(old), version: StackRenderer(new)}
    rows = []
    for key in split()[0]:
        sample = by_key()[key]
        uses = sum(g.name == "body.SIN.init" for g in before.shape_line(sample.text))
        if uses:
            hand = sample.image()
            scores = {v: compare(hand, font.render(sample.text, 1/scale, pad=20))["similarity"]
                      for v, font in fonts.items()}
            rows.append(dict(key=key, text=sample.text, uses=uses, **scores))
    stats = {v: mean(row[v] for row in rows) for v in fonts}
    dest.write_text(json.dumps(dict(mean=stats, samples=rows), ensure_ascii=False, indent=1))
