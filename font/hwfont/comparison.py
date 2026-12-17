"""Sampling and same-scale comparison plates for the v43 refinement."""

import json
import random
from collections import defaultdict

from . import OUTPUT
from .data import by_key
from .split import split

ROOT = OUTPUT / "audit" / "refinement"


def sample(seed=1403):
    rng = random.Random(seed)
    hold = split()[1]
    selected = rng.sample([k for k in hold if k.startswith("v1:")], 20)
    categories = defaultdict(list)
    for k in hold:
        if k.startswith("v2:"):
            categories[by_key()[k].category].append(k)
    for pool in categories.values():
        rng.shuffle(pool)
    while len(selected) < 40:
        for name in sorted(categories):
            if categories[name] and len(selected) < 40:
                selected.append(categories[name].pop())
    return selected


def freeze():
    ROOT.mkdir(exist_ok=True, parents=True)
    path = ROOT / "random.json"
    data = {"seed": 1403, "keys": sample()}
    if path.exists():
        if json.loads(path.read_text()) != data:
            raise ValueError("Comparison sample changed")
    else:
        path.write_text(json.dumps(data, indent=2) + "\n")


CONTRASTS = [
    "مجهز",
    "تصحیح",
    "تلخیص",
    "قهرمانان",
    "بچرخ",
    "برج",
    "طرح",
    "دو",
    "چرخ",
    "همایون",
    "تگرگ",
    "شاگرد",
]


def stimuli():
    from .quality import READING
    from .textgen import suites

    return {"original": READING, **suites()}


def blind(font, folder, seed, control=None, contrasts=False):
    """Shuffle independently. Keep keys outside the readers' directory."""
    from PIL import Image, ImageDraw

    from .review import crop
    from .shaping import StackRenderer

    folder.mkdir(exist_ok=True, parents=True)
    renderers = [StackRenderer(font)]
    if control is not None:
        renderers.append(StackRenderer(control))
    rng = random.Random(seed)
    key = []
    page = 0
    groups_by_name = stimuli()
    if contrasts:
        groups_by_name["contrasts"] = CONTRASTS
    for groups, cols, rows, width in [
        (["original", "pseudo", "contrasts"], 4, 11, 370),
        (["numeric", "phrases", "sentences"], 1, 20, 1380),
    ]:
        items = [
            (group, i, s, version)
            for version in range(len(renderers))
            for group, texts in groups_by_name.items()
            if group in groups
            for i, s in enumerate(texts)
        ]
        rng.shuffle(items)
        for start in range(0, len(items), cols * rows):
            page += 1
            sheet = Image.new("L", (width * cols, rows * 108), 255)
            draw = ImageDraw.Draw(sheet)
            for j, item in enumerate(items[start : start + cols * rows]):
                key.append(item if control else item[:3])
                x, y = j % cols * width, j // cols * 108
                draw.rectangle((x, y, x + width - 1, y + 107), outline=214)
                draw.text((x + 4, y + 4), str(len(key)), fill=76, font_size=17)
                ink = crop(renderers[item[3]].render(item[2], 0.040))
                ink.thumbnail((width - 54, 94))
                sheet.paste(
                    ink, (x + 20 + (width - ink.width) // 2, y + 54 - ink.height // 2)
                )
            sheet.save(folder / f"{page}.png")
    return key


def examples():
    """Keep both hand-selected sections disjoint from the frozen sample."""
    freeze()
    selected = sample()
    gains = [
        "v1:47",
        "v1:710",
        "v1:45",
        "v1:85",
        "v1:429",
        "v2:209",
        "v2:753",
        "v1:939",
        "v1:101",
        "v1:300",
        "v1:121",
        "v1:671",
        "v1:268",
        "v1:326",
        "v2:573",
        "v2:507",
        "v2:361",
        "v2:425",
        "v2:659",
        "v2:710",
    ]
    losses = [
        "v2:708",
        "v2:717",
        "v2:498",
        "v2:13",
        "v2:417",
        "v2:493",
        "v1:631",
        "v2:963",
        "v2:17",
        "v2:883",
        "v2:732",
        "v1:306",
        "v2:701",
        "v1:28",
        "v2:914",
    ]
    assert len(set(selected + gains + losses)) == 75
    sets = stimuli()
    unseen = sets["sentences"][:5] + sets["pseudo"][:5] + sets["numeric"][:5]
    return selected + gains + losses, unseen


def strips(old, new, scale, directory, *, blinded=False):
    """Use a single zoom for all crops in one row. Never scale axes separately."""
    from PIL import Image, ImageDraw

    from .review import crop
    from .shaping import StackRenderer

    directory.mkdir(parents=True, exist_ok=True)
    renderers = [StackRenderer(font) for font in [old, new]]
    keys, unseen = examples()
    items = [(k, by_key()[k].text) for k in keys]
    if blinded:
        rng = random.Random(8640)
        rng.shuffle(items)
    else:
        items += [(None, text) for text in unseen]
    mapping = []
    width, height = 620, 170
    for index, (key, text) in enumerate(items):
        inks = [crop(r.render(text, 1 / scale)) for r in renderers]
        swap = blinded and rng.choice([False, True])
        if swap:
            inks.reverse()
        if key:
            inks.insert(0, crop(by_key()[key].image()))
        zoom = min(
            3,
            (width - 48) / max(i.width for i in inks),
            (height - 30) / max(i.height for i in inks),
        )
        if blinded:
            if index % 10 == 0:
                page = Image.new(
                    "L", (3 * width, height * min(10, len(items) - index)), 255
                )
            y = index % 10 * height
        else:
            page = Image.new("L", (len(inks) * width, height), 255)
            y = 0
        draw = ImageDraw.Draw(page)
        if blinded:
            draw.text((4, y + 3), str(index + 1), fill=60, font_size=20)
            draw.line((0, y, page.width, y), fill=210)
        for j, ink in enumerate(inks):
            if j:
                draw.line(
                    (j * width, y + 6, j * width, y + height - 6), fill=196, width=2
                )
            size = (round(ink.width * zoom), round(ink.height * zoom))
            stamp = ink.resize(size, Image.Resampling.LANCZOS)
            page.paste(
                stamp,
                (
                    j * width + (width - stamp.width) // 2,
                    y + (height - stamp.height) // 2,
                ),
            )
        mapping.append((key, swap))
        if blinded:
            if index % 10 == 9 or index == len(items) - 1:
                page.save(directory / f"{index // 10 + 1}.png")
        else:
            page.save(directory / f"{index + 1:02}.png", optimize=True)
    return mapping


def overlaps(old, new, size):
    from .review import mark_overlaps

    keys = split()[0]
    texts = [by_key()[k].text for k in keys]
    before = list(mark_overlaps(old, texts, size))
    after = list(mark_overlaps(new, texts, size))
    return {
        "size": size,
        "v43": sum(before),
        "candidate": sum(after),
        "cases": [
            {"key": k, "text": t, "v43": a, "candidate": b}
            for k, t, a, b in zip(keys, texts, before, after)
            if a or b
        ],
    }


def replay(number):
    """Rebuild any harvest trial without touching the release archive or holdout."""
    from .font2 import build, model_from_cfg
    from .iterate import ITER, font_path, score_visual

    if not 44 <= number <= 99:
        raise ValueError("Expected an experiment number from 44 to 99")
    config = json.loads((ITER / "v43" / "config.json").read_text())["cfg"]
    trials = json.loads((ROOT / "trials.json").read_text())
    if number > 71:
        changes = json.loads((ROOT.parent / "v99" / "trials.json").read_text())[
            str(number)
        ]["changes"]
        trial = {"settings": {**trials["71"]["settings"], **changes}}
    else:
        trial = trials[str(number)]
    config.update(review=number, refinement=trial["settings"])
    model, params = model_from_cfg(config)
    path = font_path(f"trial-{number}")
    build(model, path, version=f"6.{number}", woff2=False)
    scores = score_visual(path, 1 / params.scale, split()[0], workers=6)
    return scores["summary"]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Replay a harvest-only refinement trial"
    )
    parser.add_argument("number", type=int)
    print(json.dumps(replay(parser.parse_args().number), indent=2))
