"""Compare compiled bodies with pen paths, ignoring detached letter marks."""

from collections import defaultdict
from multiprocessing import get_context

import numpy as np
from PIL import Image, ImageDraw

from . import font2
from .data import by_key
from .harvest import load_library
from .metrics import compare
from .segment import segment
from .shaping import StackRenderer


class Bodies(StackRenderer):
    def shape_line(self, text):
        # Filter after shaping so mark removal cannot change joins or advances.
        return [
            g
            for g in super().shape_line(text)
            if not g.name.startswith("mark.") and g.name != "uni064B"
        ]


def pen_paths(candidates, alef):
    for c in candidates:
        if c.info["kind"] == "letter":
            indices = font2.split4(c, alef)[0]
        else:
            indices = range(len(c.strokes))
        for i in indices:
            yield c.strokes[i]


def mask(paths, pen):
    """Rasterize the deduplicated, segmented handwriting at collector scale."""
    paths = list(paths)
    points = np.concatenate(paths)
    offset = np.floor(points.min(axis=0)) - pen
    size = np.ceil(points.max(axis=0) - offset + pen).astype(int)
    canvas = Image.new("L", tuple(size * 4), 255)
    draw = ImageDraw.Draw(canvas)
    radius = 2 * pen
    for line in paths:
        coords = [tuple(p) for p in 4 * (line - offset)]
        draw.line(coords, width=round(4 * pen), fill=0, joint="curve")
        for x, y in (coords[0], coords[-1]):
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=0)
    return canvas.resize(tuple(size), Image.Resampling.LANCZOS)


def captures(keys):
    lib = load_library("library_r3")
    known = font2.by_sample(lib["all"])
    refs = {}
    for k in keys:
        # The same learned cuts apply to the holdout. Never add these to the library.
        cs = (
            known.get(k) or segment(by_key()[k], arc_table=lib["arc_table"], r2=True)[0]
        )
        refs[k] = mask(pen_paths(cs, lib["alef_px"]), lib["params"].pen_px)
    return refs


def _score(key):
    text = by_key()[key].text
    return key, {
        v: compare(_refs[key], r.render(text, _ppu)) for v, r in _fonts.items()
    }


def evaluate(paths, keys, workers=12):
    global _refs, _fonts, _ppu
    _refs = captures(keys)
    _fonts = {v: Bodies(p) for v, p in paths.items()}
    _ppu = 1 / load_library("library_r3")["params"].scale
    with get_context("fork").Pool(workers) as pool:
        return dict(pool.map(_score, keys, chunksize=8))


def priority(model, scores):
    """Report high-use bodies in poorly matched lines, excluding source captures."""
    uses = defaultdict(list)
    for k, row in scores.items():
        for name in {t["id"] for t in font2.tokens(by_key()[k].text, model)[1]}:
            if name in model.bodies and k not in model.bodies[name].source.split("+"):
                uses[name].append((k, row["similarity"]))
    result = []
    for name, samples in uses.items():
        if len(samples) < 3:
            continue
        vals = [s for _, s in samples]
        result.append(
            {
                "body": name,
                "n": len(vals),
                "mean": float(np.mean(vals)),
                "spread": float(np.std(vals)),
                "worst": min(samples, key=lambda x: x[1])[0],
                "deficit": sum(max(0, 0.7 - v) for v in vals),
            }
        )
    return sorted(result, key=lambda row: (-row["deficit"], row["body"]))


def measure():
    """Recompute the v99 comparison using actual binaries at one collector scale."""
    import csv
    import json

    from .gallery import ROOT, paths
    from .iterate import score_visual
    from .split import split

    harvest, hold = split()
    keys = hold + harvest
    fonts = paths()
    lib = load_library("library_r3")
    ppu = 1 / lib["params"].scale
    bodies = evaluate(fonts, keys)
    (ROOT / "body.json").write_text(
        json.dumps({k: bodies[k] for k in hold}, indent=1) + "\n"
    )
    full = {}
    for version, path in fonts.items():
        metrics = score_visual(path, ppu, keys, workers=12)
        full[version] = {row["key"]: row for row in metrics["rows"]}
    fields = ["similarity", "chamfer_px", "iou", "width_ratio", "height_ratio"]
    columns = fields + ["body_" + f for f in fields[:3]]
    with (ROOT / "scores.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            ["key", "split", "category", "text"]
            + [f"{v}_{field}" for v in fonts for field in columns]
        )
        for key in keys:
            s = by_key()[key]
            values = []
            for v in fonts:
                values.extend(full[v][key][f] for f in fields)
                values.extend(bodies[key][v][f] for f in fields[:3])
            writer.writerow(
                [key, "holdout" if key in hold else "harvest", s.category, s.text]
                + [round(x, 8) for x in values]
            )


if __name__ == "__main__":
    measure()
