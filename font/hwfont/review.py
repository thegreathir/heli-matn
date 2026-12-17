"""Round 5 visual evidence, from actual FreeType glyphs including unselected ligatures."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
import freetype

from .shaping import shaper, StackRenderer

WORDS = "هما نگین کبر کما که یعنی عشقم عیس".split()
REFERENCES = ["v1:584", "v1:295", "v1:414", "v2:951", "v1:61", "v1:844", "v1:123", "v1:95"]


def crop(im):
    return im.crop(ImageOps.invert(im).getbbox())


def atlas(ttf, directory):
    f = shaper(str(ttf))
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    f.ft.set_pixel_sizes(0, 30)
    for prefix in ('body.', 'mark.', 'ng.'):
        names = sorted(n for n in f.order if n.startswith(prefix) or (prefix == 'mark.' and n == 'uni064B'))
        for start in range(0, len(names), 120):
            batch = names[start:start + 120]
            w, h = (145, 119) if prefix != 'mark.' else (145, 72)
            sheet = Image.new('L', (w * 10, h * ((len(batch) + 9) // 10)), 255)
            draw = ImageDraw.Draw(sheet)
            for i, name in enumerate(batch):
                x, y = i % 10 * w, i // 10 * h
                f.ft.load_glyph(f.order.index(name), freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
                b = f.ft.glyph.bitmap
                ink = ImageOps.invert(Image.frombytes("L", (b.width, b.rows), bytes(b.buffer)))
                ink.thumbnail((w - 6, h - 20))
                sheet.paste(ink, (x + (w - ink.width)//2, y + 15 + (h - 15 - ink.height)//2))
                draw.rectangle((x, y, x+w-1, y+15), fill=235)
                draw.text((x+3, y+1), name.removeprefix(prefix), fill=20, font_size=11)
            sheet.save(directory / f'{prefix[:-1]}_{start//120+1}.png')


def probes(model):
    """Force every rasm run, including those always hidden by longer matches.

    Kashida supplies a joining boundary without introducing another letter
    that could consume a prefix or suffix of the run.
    """
    from .font2 import GROUP_DEFS
    reps = {name: chars[0] for name, chars, _ in GROUP_DEFS}
    reps.update(ALEF="ا", YEH="ی", FEH="ف")
    for key, bid in model.ngrams.items():
        letters = [g.split(".")[0] for g in key]
        word = "".join(reps.get(g, g) for g in letters)
        if key[0].endswith(".medi"):
            word = "ـ" + word
        if key[-1].endswith(".medi"):
            word += "ـ"
        yield bid, word


def coverage(model, ttf):
    from .data import by_key
    from .split import split
    f = shaper(str(ttf))
    used = {g.name for k in split()[0] for g in f.shape_line(by_key()[k].text)}
    result = []
    for bid, text in probes(model):
        hit = any(g.name == bid or g.name.startswith(bid + ".ctx") for g in f.shape_line(text))
        result.append(dict(id=bid, probe=text, exercised=hit, harvest=bid in used,
                           source=model.bodies[bid].source))
    return result


def comparison(old, new, dest, version):
    """Compare the eight regressions with intact harvest references."""
    from .data import by_key
    from .render import VAZIR
    from .split import split
    a, b, label = (StackRenderer(p) for p in (old, new, VAZIR))
    assert set(REFERENCES) <= set(split()[0])
    sheet = Image.new("RGB", (1300, 1600), "#ffffff")
    d = ImageDraw.Draw(sheet)
    navy = "#102c41"
    teal = "#006960"
    d.rectangle((0, 0, sheet.width, 94), fill=navy)
    d.text((28, 17), "Heli Matn Hand    /    Persian joins", fill="white", font_size=30)
    d.text((28, 59), "Only row 05 has an exact capture. Other rows show related joins or shared bodies.",
           fill="#cfe2ef", font_size=17)
    for x, title in zip((26, 263, 593, 922), ("Text", "v19", version, "Reference capture")):
        d.text((x, 111), title, fill=teal, font_size=19)
    for i, (word, key) in enumerate(zip(WORDS, REFERENCES)):
        y = 148 + i*180
        d.rectangle((0, y, 1299, y+179), fill="#f7f9fb" if i % 2 else "white")
        d.rectangle((554, y, 887, y+179), fill="#eaf6f3" if i % 2 else "#f1faf7")
        d.text((25, y+75), f"{i+1:02}", font_size=18, fill=teal)
        sample = by_key()[key]
        ims = [crop(label.render(word, 0.032)), crop(a.render(word, 0.043)),
               crop(b.render(word, 0.043)), crop(sample.image())]
        for col, (im, cx) in enumerate(zip(ims, (138, 381, 721, 1092))):
            if col == 3:
                scale = min(1.45, 335/im.width, 124/im.height)
                im = im.resize((round(scale*im.width), round(scale*im.height)), Image.Resampling.LANCZOS)
            xx, yy = cx-im.width//2, y+(76 if col==3 else 90)-im.height//2
            sheet.paste(navy if col != 2 else teal, (xx, yy, xx+im.width, yy+im.height), ImageOps.invert(im))
        d.text((930,y+142),key,fill=navy,font_size=16)
        ref = crop(label.render(sample.text, .016))
        rx, ry = 1232-ref.width, y+152-ref.height//2
        sheet.paste(navy, (rx, ry, rx+ref.width, ry+ref.height), ImageOps.invert(ref))
    sheet.save(dest)


def evidence(old_model, model, old, new, version):
    import json
    from . import OUTPUT
    from .sheets import text_sheet
    root = OUTPUT / "audit"
    for v, m, path in (("v19", old_model, old), (version, model, new)):
        folder = root / v
        atlas(path, folder)
        rows = coverage(m, path)
        (folder/"coverage.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
        print(v, "total", len(rows), "hidden", sum(not r["harvest"] for r in rows),
              "missed", [r["id"] for r in rows if not r["exercised"]])
    comparison(old, new, root/f"v19_{version}.png", version)
    examples = [
        "کبر   کثر   کتر   کنز     کا   گا   کما   گما",
        "نگین   بگین   تگین   انگیز   بگیریم   رنگین",
        "یعنی   بعنی   تغبی   معنی   صنعتی",
        "عیس   عبس   غبس   حبس   رئیس   سیخ",
        "عشقم   عسفم   غسقم   عشق   عشقی",
        "هما   همسن   همراهی   کمان   کمک   که   کهن",
        "یخ   تاریخ   هیچ   میخ   مهیج   بپیچ   گچ",
        "بین   تغییر   پاییز   سیب   شکل   شکست   آتش   قشنگ",
    ]
    for v, path in (("v19", old), (version, new)):
        text_sheet(examples, StackRenderer(path), .038, root/v/"joins.png",
                   f"{v}  /  Shared bodies and related joins", cols=1, cell=(1290,155))


def mark_overlaps(ttf, texts, size=40):
    """Count distinct glyph pairs with at least two shared ink pixels.

    Report potential collisions, including intentional touches, for review.
    """
    from functools import lru_cache
    import numpy as np

    f = shaper(str(ttf))
    f.ft.set_pixel_sizes(0, size)

    @lru_cache(None)
    def pixels(gid):
        f.ft.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
        slot = f.ft.glyph
        b = slot.bitmap
        y, x = np.nonzero(np.array(b.buffer).reshape(b.rows, b.pitch) > 100)
        return x + slot.bitmap_left, y - slot.bitmap_top

    for text in texts:
        history = []
        count = 0
        for g in f.shape_line(text):
            mark = g.name.startswith("mark.") or g.name == "uni064B"
            x, y = pixels(g.gid)
            x = x + round((g.x + g.x_offset) * size / f.upem)
            y = y - round(g.y_offset * size / f.upem)
            ink = set(zip(x, y))
            for other_mark, other in history:
                if (mark or other_mark) and len(ink & other) >= 2:
                    count += 1
            history.append((mark, ink))
        yield count


if __name__ == "__main__":
    from copy import deepcopy
    import json
    from . import OUTPUT, curate, font2
    from .harvest import load_library
    from .releases import release_path

    config = json.loads((OUTPUT / "SHIPPED_CONFIG.json").read_text())
    number = config.pop("review")
    refinement = config.pop("refinement", None)
    library = load_library(config["library"])
    original, _ = font2.model_from_cfg(config, library)
    revised = deepcopy(original)
    curate.revise(revised, library, number, refinement)
    evidence(original, revised, release_path("v19"), release_path(f"v{number}"), f"v{number}")
    if number >= 28:
        from . import quality
        previous = deepcopy(original)
        curate.revise(previous, library, 27)
        root = OUTPUT / "audit"
        version = f"v{number}"
        for v, m in (("v27", previous), (version, revised)):
            print(v, quality.audit(m, release_path(v), root/v))
        quality.comparison(release_path("v27"), release_path(version),
                           root/f"v27_{version}.png", version, revised.P.scale)
        quality.compare_initial_sin(release_path("v27"), release_path(version), version,
                                    revised.P.scale, root/version/"initial_sin.json")
