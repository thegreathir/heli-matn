"""Build matched-scale proofs from actual shaped fonts."""

from PIL import Image, ImageDraw, ImageOps

from .fidelity import Bodies
from .review import crop
from .shaping import StackRenderer
from .sheets import _font
from .textgen import SENTENCES

INK = "#142b40"
TEAL = "#00675c"


def _page(width, height, title, subtitle):
    im = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, width, 98), fill=INK)
    d.text((28, 14), title, font=_font(30), fill="white")
    d.text((28, 57), subtitle, font=_font(18), fill="#c4e5e2")
    return im, d


def _ink(im, ink, x, y, color):
    l, t = x - ink.width // 2, y - ink.height // 2
    im.paste(color, (l, t, l + ink.width, t + ink.height), ImageOps.invert(ink))


def _label(path):
    return path.stem.split("-")[-1]


def comparison(paths, words, dest, title):
    renderers = [cls(p) for cls in (StackRenderer, Bodies) for p in paths]
    im, d = _page(
        1580,
        154 + len(words) * 242,
        title,
        "Heli Matn Hand    /    54 px per em    /    Detached dots and hamza removed after shaping in the two right columns",
    )
    for x, label in zip(
        [116, 391, 726, 1061, 1396],
        ["Text", *map(_label, paths), *[f"{_label(p)} bodies" for p in paths]],
    ):
        d.text((x, 127), label, anchor="mm", font=_font(22), fill=TEAL)
    for i, w in enumerate(words):
        y = 154 + 242 * i
        if i % 2 == 0:
            d.rectangle((0, y, 1579, y + 241), fill="#f3f6f8")
        for x in [726, 1396]:
            d.rectangle(
                (x - 164, y, x + 164, y + 241),
                fill="#e4f4f0" if i % 2 == 0 else "#f2faf8",
            )
        d.text(
            (116, y + 121),
            w,
            anchor="mm",
            font=_font(34),
            direction="rtl",
            language="fa",
            fill=INK,
        )
        for j, r in enumerate(renderers):
            ink = crop(r.render(w, 0.054))
            _ink(im, ink, 391 + j * 335, y + 121, TEAL if j % 2 else INK)
    im.save(dest)


def screens(paths, words, dest):
    rs = [StackRenderer(p) for p in paths]
    im, d = _page(
        1490,
        152 + len(words) * 272,
        "Reading sizes",
        f"{_label(paths[0])} above, {_label(paths[1])} below    /    Native raster size, no rescaling    /    View at 100%",
    )
    sizes = [16, 20, 24, 32]
    for j, size in enumerate(sizes):
        d.text(
            (365 + 295 * j, 126), f"{size} px", anchor="mm", font=_font(20), fill=TEAL
        )
    for i, w in enumerate(words):
        y = 152 + 272 * i
        d.rectangle((0, y + 136, 1490, y + 271), fill="#ecf7f4")
        d.text((84, y + 136), w, anchor="mm", font=_font(30), direction="rtl", fill=INK)
        for k, r in enumerate(rs):
            c = TEAL if k else INK
            d.text(
                (174, y + 68 + 136 * k),
                _label(paths[k]),
                anchor="mm",
                font=_font(17),
                fill=c,
            )
            for j, size in enumerate(sizes):
                _ink(
                    im,
                    crop(r.render(w, size / 1000)),
                    365 + 295 * j,
                    y + 68 + 136 * k,
                    c,
                )
    im.save(dest)


def components(path, model, words, dest):
    """Plot component paths and the GPOS origins of detached marks."""
    import numpy as np

    from .font2 import tokens, unit_marks

    im, d = _page(
        1560,
        1120,
        "Pen paths and attachments",
        f"{_label(path)}    /    Alternating blue and green indicate letter components. Orange indicates marks. Crosses locate attachment origins.",
    )
    hb = StackRenderer(path)
    for i, w in enumerate(words):
        x, y = 780 * (i % 2), 104 + 254 * (i // 2)
        d.rectangle((x, y, x + 779, y + 253), outline="#dfe7e7")
        d.text(
            (x + 112, y + 122),
            w,
            font=_font(30),
            anchor="mm",
            direction="rtl",
            fill=INK,
        )
        u, ts = tokens(w, model)
        glyphs = [g for g in reversed(hb.shape_line(w)) if g.name in model.bodies]
        strokes = []
        anchors = []
        for g, tok in zip(glyphs, ts, strict=True):
            b = model.bodies[tok["id"]]
            assert b.id == g.name
            owners = list(range(len(b.groups)))
            if len(b.strokes) > len(owners):
                kaf = next(j for j, grp in enumerate(b.groups) if grp.startswith("ک."))
                # combine() preserves each piece's stroke order. A capture
                # places its detached diagonal after the entire main run.
                diagonal = max(
                    range(len(b.strokes)), key=lambda i: b.strokes[i][:, 1].min()
                )
                owners.insert(diagonal, kaf)
            for owner, line in zip(owners, b.strokes, strict=True):
                strokes.append((line + [g.x, 0], (INK, TEAL)[tok["units"][owner] % 2]))
            for k, ui in enumerate(tok["units"]):
                for name, ci in unit_marks(u[ui]):
                    m = model.marks[name]
                    c = b.comps[k + ci]
                    origin = (
                        c.get(name, c[m.kind])
                        + tok.get("offsets", {}).get(name, 0)
                        + [g.x, 0]
                    )
                    anchors.append(origin)
                    strokes.extend((line + origin, "#c46020") for line in m.strokes)
        pts = np.vstack([st for st, _ in strokes])
        center = (pts.min(0) + pts.max(0)) / 2
        scale = min(
            0.135, 506 / max(1, np.ptp(pts[:, 0])), 210 / max(1, np.ptp(pts[:, 1]))
        )

        def point(p, center=center, scale=scale, x=x, y=y):
            return tuple(
                np.rint((p - center) * [scale, -scale] + [x + 491, y + 127]).astype(int)
            )

        for st, color in strokes:
            line = [point(p) for p in st]
            d.line(line, fill=color, width=4, joint="curve")
            for xx, yy in line:
                d.ellipse((xx - 1, yy - 1, xx + 1, yy + 1), fill=color)
        for p in anchors:
            x0, y0 = point(p)
            d.line((x0 - 6, y0, x0 + 6, y0), fill="#c46020", width=2)
            d.line((x0, y0 - 6, x0, y0 + 6), fill="#c46020", width=2)
    im.save(dest)


def reading_sheet(path, words, seed, size, dest):
    """Reproduce the shuffled, unlabelled proof shown to an independent reader."""
    from random import Random

    items = words + [
        "حبیبی",
        "عجیب",
        "رفته",
        "هفته",
        "بکنم",
        "فهمیدن",
        "آن\u200cکه",
        "این\u200cگونه",
        "همیشه\u200cسبز",
        "کهن",
        "سکه\u200cها",
        "می\u200cکنم",
        "شکم",
        "بهترین",
        "پشت",
        "نمک",
    ]
    Random(seed).shuffle(items)
    renderer = StackRenderer(path)
    sheet = Image.new("L", (1200, 1200), 255)
    d = ImageDraw.Draw(sheet)
    for i, word in enumerate(items):
        x, y = i % 4 * 300, i // 4 * 200
        d.text((x + 8, y + 8), str(i + 1), fill=65, font_size=16)
        ink = crop(renderer.render(word, size / 1000))
        sheet.paste(ink, (x + 150 - ink.width // 2, y + 100 - ink.height // 2))
    sheet.save(dest)
    return items


def spacing_references(before, after, scale, dest):
    """Show original capture pixels and measured spans at the scoring scale."""
    import numpy as np
    from scipy.ndimage import find_objects, label

    from .data import by_key

    samples = by_key()
    from .releases import release_path

    paths = [before, after]
    if _label(after) == "v101" and _label(before) == "v100":
        paths.insert(0, release_path("v99"))
    fonts = [StackRenderer(path) for path in paths]
    width = 1630 + (len(paths) - 2) * 600
    im, d = _page(
        width,
        2760,
        "Heli Matn Hand    /    Join spacing",
        "Original handwriting and compiled fonts at the same scale    /    All samples enlarged 3×    /    Bars measure the connected body",
    )
    centers = [414, 896, 1378, 1860]
    colors = ["#262629", "#344f73", "#835137", TEAL]

    def caption(x, y, text, size=22, ink=INK, **kw):
        d.text((x, y), text, fill=ink, font=_font(size), anchor="mm", **kw)

    def sample(ink, column, mid, rule):
        # The largest connected area is the main stroke for these four
        # words. Keep all detached marks in view but outside the measure.
        arr = np.asarray(ink)
        labels, _ = label(arr < 160, np.ones((3, 3)))
        body = np.argmax(np.bincount(labels.ravel())[1:])
        rows, cols = find_objects(labels)[body]
        y, x = np.where(arr < 250)
        box = (x.min(), y.min(), x.max() + 1, y.max() + 1)
        patch = ink.crop(tuple(map(int, box)))
        patch = patch.resize(
            (patch.width * 3, patch.height * 3), Image.Resampling.LANCZOS
        )
        end = centers[column] + 144
        start = end - 3 * (cols.stop - cols.start)
        left = end - 3 * (cols.stop - box[0])
        top = mid - 3 * ((rows.stop + rows.start) // 2 - box[1])
        color = colors[column]
        _ink(
            im, patch, int(left) + patch.width // 2, int(top) + patch.height // 2, color
        )
        d.line((start, rule, end, rule), fill=color, width=2)
        for x0 in (start, end):
            d.line((x0, rule - 6, x0, rule + 6), fill=color, width=2)
        caption(
            (start + end) // 2, rule + 24, f"{cols.stop - cols.start} px", 21, color
        )

    def heading(y, word, explanation):
        d.rectangle((0, y, width - 1, y + 75), fill="#e6f3f1")
        caption(83, y + 38, word, 38, TEAL, direction="rtl")
        d.text((185, y + 37), explanation, anchor="lm", font=_font(23), fill=INK)

    def font_pair(text, mid, rule):
        for j, font in enumerate(fonts, 1):
            sample(font.render(text, 1 / scale), j, mid, rule)

    for i, title in enumerate(["Apple Pencil capture", *map(_label, paths)]):
        caption(centers[i], 142, title, 30, colors[i])
    heading(
        180,
        "نکنم",
        "The two reference words below share the opening or ending of the requested word.",
    )
    caption(83, 498, "نکنم", 34, direction="rtl")
    caption(414, 467, "No exact sample", 26)
    caption(414, 515, "See the two matching joins below", 20)
    font_pair("نکنم", 614, 741)
    for y, text, key, part in [
        (800, "نکنید", "v1:505", "Opening"),
        (1360, "بشکنم", "v1:893", "Ending"),
    ]:
        d.line((35, y, width - 35, y), fill="#cbd6df", width=2)
        caption(83, y + 232, text, 34, direction="rtl")
        caption(83, y + 278, part, 21, TEAL)
        caption(83, y + 316, key, 19)
        assert samples[key].text == text
        mid = y + (343 if part == "Opening" else 356)
        sample(samples[key].image(), 0, mid, y + 498)
        font_pair(text, mid, y + 498)
    heading(
        1920,
        "همین",
        "Two exact captures from longer phrases. Only the word itself is shown.",
    )
    for key, box, mid in [
        ("v2:59", (493, 244, 607, 329), 2103),
        ("v1:167", (503, 230, 610, 340), 2450),
    ]:
        assert samples[key].text.startswith("همین")
        caption(83, mid - 15, samples[key].text, 26, direction="rtl")
        caption(83, mid + 27, key, 19)
        sample(samples[key].image().crop(box), 0, mid, mid + 174)
    font_pair("همین", 2277, 2444)
    caption(
        width // 2,
        2720,
        "Width in original capture pixels, excluding detached dots and diagonals. Each body is aligned to its right edge.",
        23,
    )
    im.save(dest)


def sheets(before, after, folder, model):
    from .audit_persian import WORDS

    paths = before, after
    spacing_references(before, after, model.P.scale, folder / "spacing.png")
    comparison(paths, WORDS, folder / "comparison.png", "Eight reported joins")
    comparison(
        paths,
        [
            "عجیب",
            "حبیبی",
            "شکم",
            "هفته",
            "آن\u200cکه",
            "این\u200cگونه",
            "فهمیدن",
            "نمک",
        ],
        folder / "related.png",
        "Related joins and contrast words",
    )
    screens(paths, WORDS, folder / "screens.png")
    components(after, model, WORDS, folder / "components.png")
    seeds = (796, 905) if _label(after) == "v101" else (904, 531)
    for seed, size in zip(seeds, (16, 32)):
        reading_sheet(after, WORDS, seed, size, folder / f"reading-{size}.png")
    lines = [
        "همین هفته برای خرید یک سکه رفتم",
        "همیشه سعی می‌کنم آن روز را فراموش نکنم",
        "دیدن آن منظره حس عجیبی داشت",
    ] + SENTENCES[:14]
    im, d = _page(
        2320,
        220 + len(lines) * 117,
        "Persian reading proof",
        "24 px per em    /    Same line breaks and scale in both columns",
    )
    for j, path in enumerate(paths):
        center = 580 + j * 1160
        d.text((center, 146), _label(path), font=_font(26), anchor="mm", fill=TEAL)
        r = StackRenderer(path)
        for i, line in enumerate(lines):
            ink = crop(r.render(line, 0.024))
            _ink(im, ink, center + 515 - ink.width // 2, 229 + 117 * i, INK)
    im.save(folder / "paragraphs.png")
