"""Compare tooth geometry and paired capture scores for the v101 review."""

import csv
import json
import random
from collections import defaultdict

import numpy as np

from . import OUTPUT, font2
from .anatomy import teeth
from .fidelity import evaluate
from .harvest import load_library
from .iterate import score_visual
from .releases import release_path
from .split import split

TOOTH = {"BEH.init", "BEH.medi"}
FOLDER = OUTPUT / "audit/v101"


def partitions():
    source, test = split()
    keys = sorted(source)
    random.Random(101).shuffle(keys)
    return {"fit": keys[330:], "validation": keys[:330], "benchmark": list(test)}


def reference_pitches(library):
    """Distance between adjacent pen crests in unambiguous source cuts."""
    keys = set(partitions()["fit"])
    pitches = defaultdict(list)
    for pair, runs in font2.ngram_instances(library["all"], max_n=2).items():
        if not TOOTH.intersection(pair):
            continue
        for run in runs:
            if run[0].sample not in keys:
                continue
            xs = []
            for c, group in zip(run, pair, strict=True):
                a = c.main
                if len(a) < 4 or (
                    group in TOOTH and (teeth(c) != 1 or not 5 <= np.ptp(a[:, 1]) <= 20)
                ):
                    break
                xs.append(a[a[:, 1].argmin(), 0])
            if len(xs) == 2 and 5 < xs[0] - xs[1] < 32:
                pitches[pair].append(xs[0] - xs[1])
    return pitches


def main_paths(body):
    # Accessory strokes normally follow the run. When the pieces were
    # assembled separately, the kaf diagonal can be between main strokes.
    lines = list(body.strokes)
    if len(lines) > len(body.groups):
        if any(g.startswith(("ک.", "گ.")) for g in body.groups):
            lines.pop(max(range(len(lines)), key=lambda i: lines[i][:, 1].min()))
        else:
            lines.pop()
    return lines


def dimensions(model, name):
    body = model.bodies.get(name) or model.bodies[name.rsplit(".ctx", 1)[0]]
    if not TOOTH.intersection(body.groups):
        return
    paths = main_paths(body)
    for i, (group, path) in enumerate(zip(body.groups, paths, strict=True)):
        if group in TOOTH:
            x, y = path[path[:, 1].argmax()] / model.P.scale
            width, height = np.ptp(path, axis=0) / model.P.scale
            yield i, group, x, y, width, height


def geometry(old, new, library):
    witnesses = {
        row["id"]: row["probe"]
        for row in json.loads((FOLDER / "inventory.json").read_text())
    }
    with (FOLDER / "teeth.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            ["body", "witness", "component", "group", "source"]
            + [
                f"{v}_{k}"
                for v in ("v100", "v101")
                for k in ("crest_x", "crest_y", "width", "height")
            ]
        )
        for name in sorted(new.bodies):
            for a, b in zip(dimensions(old, name), dimensions(new, name), strict=True):
                assert a[:2] == b[:2]
                writer.writerow(
                    [
                        name,
                        witnesses[name],
                        *b[:2],
                        new.bodies[name].source,
                        *np.round((*a[2:], *b[2:]), 2),
                    ]
                )
    with (FOLDER / "pitches.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["first", "second", "observations", "q25", "median", "q75"])
        for pair, values in sorted(reference_pitches(library).items()):
            writer.writerow(
                [*pair, len(values), *np.round(np.percentile(values, [25, 50, 75]), 2)]
            )


def scores(visual, bodies):
    groups = {k: group for group, keys in partitions().items() for k in keys}
    with (
        (OUTPUT / "audit/v99/scores.csv").open() as prior,
        (FOLDER / "scores.csv").open("w", newline="") as stream,
    ):
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            [
                "key",
                "split",
                "category",
                "text",
                "v99",
                "v100",
                "v101",
                "delta_from_v100",
                "body_v99",
                "body_v100",
                "body_v101",
            ]
        )
        for r in csv.DictReader(prior):
            k = r["key"]
            a, b = (visual[v][k]["similarity"] for v in ("v100", "v101"))
            c, d = (bodies[k][v]["similarity"] for v in ("v100", "v101"))
            writer.writerow(
                [
                    k,
                    groups[k],
                    r["category"],
                    r["text"],
                    r["v99_similarity"],
                    round(a, 8),
                    round(b, 8),
                    round(b - a, 8),
                    r["v99_body_similarity"],
                    round(c, 8),
                    round(d, 8),
                ]
            )


def main():
    FOLDER.mkdir(exist_ok=True, parents=True)
    paths = {v: release_path(v) for v in ("v100", "v101")}
    keys = [key for subset in partitions().values() for key in subset]
    models = []
    for v in paths:
        cfg = json.loads((OUTPUT / f"iterations/{v}/config.json").read_text())["cfg"]
        models.append(font2.model_from_cfg(cfg)[0])
    geometry(*models, load_library("library_r3"))
    visual = {
        v: {
            r["key"]: r
            for r in score_visual(p, 1 / models[1].P.scale, keys, workers=12)["rows"]
        }
        for v, p in paths.items()
    }
    scores(visual, evaluate(paths, keys))


if __name__ == "__main__":
    main()
