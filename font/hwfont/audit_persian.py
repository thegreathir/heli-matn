"""Structural checks against compiled Persian fonts. No transcription service."""

from itertools import combinations, product

from .charset import HAMZA_LETTERS, LETTERS, ZWNJ
from .comparison import CONTRASTS, stimuli
from .quality import READING
from .textgen import CURATED_WORDS, SENTENCES, suites

ALPHABET = LETTERS + HAMZA_LETTERS
WORDS = ["عجیبی", "رفتم", "شفته", "نکنم", "همین", "این\u200cکه", "همیشه", "سکه"]
CONTROLS = [
    "حبیبی",
    "عجیب",
    "غچیبی",
    "عجله",
    "رفته",
    "هفته",
    "بکنم",
    "بکنیم",
    "نکنیم",
    "فهمیدن",
    "آن\u200cکه",
    "من\u200cکه",
    "این\u200cگونه",
    "این\u200cکجا",
    "آن\u200cگاه",
    "ک\u200cه",
    "شکه",
    "شکم",
    "که",
    "کهن",
    "سکه\u200cها",
    "سکه\u200cای",
    "می\u200cکنم",
]
SIZES = (16, 20, 24, 32, 40, 55, 80)


def pairs():
    return [
        l + a + sep + b + r
        for sep in ("", ZWNJ)
        for l, r in product(("", "ـ"), repeat=2)
        for a, b in product(ALPHABET, repeat=2)
    ]


def triples():
    return ["".join(t) for t in product(ALPHABET, repeat=3)]


def split_triples():
    return [
        a + left + b + right + c
        for left, right in [(ZWNJ, ""), ("", ZWNJ)]
        for a, b, c in product(ALPHABET, repeat=3)
    ]


def variants(m, inventory):
    """Change one or two letters on a witnessed glyph, retaining its skeleton."""
    from .consistency import TWINS
    from .font2 import tokens, unit_group
    from .units import build_units

    out = set()
    for row in inventory:
        text = row["probe"]
        if not text:
            continue
        u, ts = tokens(text, m)
        slots = [
            c
            for tok in ts
            if tok["id"] == row["id"]
            for j in tok["units"]
            for c in u[j].chars
        ]
        base = tuple(map(unit_group, u))
        options = {}
        for i in slots:
            c = text[i]
            for new in next((s for s in TWINS if c in s), ""):
                if new == c:
                    continue
                trial = text[:i] + new + text[i + 1 :]
                if tuple(map(unit_group, build_units(trial))) == base:
                    options.setdefault(i, []).append(new)
                    out.add(trial)
        for i, j in combinations(options, 2):
            for a, b in product(options[i], options[j]):
                out.add(text[:i] + a + text[i + 1 : j] + b + text[j + 1 :])
    return sorted(out)


def stress():
    """Adversarial long strings include implausible spellings and hamza runs."""
    from random import Random

    rng = Random(997)
    return ["".join(rng.choices(ALPHABET, k=6)) for _ in range(25000)]


def extras():
    return list(
        dict.fromkeys(
            WORDS
            + CONTROLS
            + READING
            + CONTRASTS
            + CURATED_WORDS
            + SENTENCES
            + [t for group in stimuli().values() for t in group]
            + [t for ts in suites().values() for t in ts]
        )
    )


def scan(path, texts, size):
    """Count overlapping ink, exempting the joining seam between connected bodies.

    Use the same FreeType rounding and two-pixel criterion as review.mark_overlaps.
    Represent each scan line by an integer so intersections stay cheap at 80 ppem.
    """
    from functools import lru_cache

    import freetype
    import numpy as np

    from .charset import joining
    from .shaping import shaper

    font = shaper(str(path))
    font.ft.set_pixel_sizes(0, size)

    @lru_cache(None)
    def mask(gid):
        font.ft.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
        slot = font.ft.glyph
        b = slot.bitmap
        bits = np.array(b.buffer, dtype=np.uint8).reshape(b.rows, b.pitch) > 100
        rows = tuple(
            int.from_bytes(row, "little")
            for row in np.packbits(bits, axis=1, bitorder="little")
        )
        return slot.bitmap_left, -slot.bitmap_top, b.width, rows

    @lru_cache(100000)
    def intersects(a, b, dx, dy):
        _, _, w, aa = mask(a)
        _, _, v, bb = mask(b)
        if dx >= w or -dx >= v:
            return False
        overlap = 0
        for j in range(max(0, dy), min(len(aa), len(bb) + dy)):
            bits = bb[j - dy] << dx if dx >= 0 else bb[j - dy] >> -dx
            overlap += (bits & aa[j]).bit_count()
            if overlap >= 2:
                return True
        return False

    for text in texts:
        prior = []
        for g in font.shape_line(text):
            if g.name in ("space", "uni200C"):
                continue
            l, t, w, rows = mask(g.gid)
            x = l + round((g.x + g.x_offset) * size / font.upem)
            y = t - round(g.y_offset * size / font.upem)
            mark = g.name.startswith("mark.") or g.name == "uni064B"
            for other, ox, oy, ow, oh, om in prior:
                if ox + ow <= x or x + w <= ox or oy + oh <= y or y + len(rows) <= oy:
                    continue
                if not (mark or om):
                    start, end = sorted((g.cluster, other.cluster))
                    if (
                        all(joining(c) in "DCT" for c in text[start:end])
                        and joining(text[end]) in "DRC"
                    ):
                        continue
                if intersects(g.gid, other.gid, ox - x, oy - y):
                    yield text, "mark" if mark or om else "body", g.name, other.name
            prior.append((g, x, y, w, len(rows), mark))


def tooth_boundaries():
    """Probe re-cut teeth after open joins, ZWNJ, spaces and non-joiners."""
    return [
        left + a + sep + b + "کنم"
        for left in ("", "ب")
        for a in ALPHABET
        for sep in ("", ZWNJ, " ")
        for b in "بتنیپئث"
    ]


def extended():
    stems = [
        "که",
        "می",
        "فت",
        "تم",
        "تف",
        "لب",
        "کن",
        "ن\u200cک",
        "ن\u200cگ",
        "نج",
        "یج",
        "ژگ",
        "یچ",
        "جت",
        "ثآ",
        "تک",
        "تگ",
        "هم",
        "عج",
        "سف",
        "من",
    ]
    return sorted(
        {a + b + c for a in "ـنشیفکگلهمبتپچخع" for b in stems for c in "ـنبمیتشفرخچکگه"}
        | {a + "که" + c for a in ALPHABET for c in ALPHABET}
    )


def parity(model, path, texts):
    """Verify shaped glyphs, advances and component origins against the resolver."""
    from .font2 import tokens, unit_group, unit_marks
    from .shaping import shaper

    hb = shaper(str(path))
    errors = []
    twins = {}
    matched = 0
    for text in texts:
        units, ts = tokens(text, model)
        expected = []
        for t in ts:
            name = t["id"]
            b = model.bodies.get(name)
            if b is None:
                obj = model.other[name]
                ch, form = name.rsplit(".", 1)
                name = f"uni{ord(ch):04X}" + (".repeat" if form == "repeat" else "")
            else:
                obj = b
            expected.append((name, round(obj.advance) + t.get("gap", 0), 0, 0))
            if b:
                for j, i in enumerate(t["units"]):
                    for mark, ci in unit_marks(units[i]):
                        comp = b.comps[j + ci]
                        a = comp.get(mark, comp[model.marks[mark].kind])
                        x, y = a + t.get("offsets", {}).get(mark, 0)
                        expected.append((mark, 0, round(x), round(y)))
        got = [
            (g.name, g.advance, g.x_offset, g.y_offset)
            for g in reversed(hb.shape_line(text))
            if g.name not in ("space", "uni200C")
        ]
        if got != expected:
            errors.append((text, "layout", expected, got))

        key = tuple((unit_group(u), u.comp, u.word) for u in units)
        skeleton = tuple(entry for entry in got if entry[0] not in model.marks)
        if key in twins:
            matched += 1
            if twins[key] != skeleton:
                errors.append((text, "skeleton", twins[key], skeleton))
        else:
            twins[key] = skeleton
    return {"strings": len(texts), "twins": matched, "errors": errors}


def _scan_set(job):
    path, name, texts, size = job
    hits = list(scan(path, texts, size))
    return (
        name,
        size,
        {
            "cases": len(texts),
            "mark": len({s for s, k, *_ in hits if k == "mark"}),
            "body": len({s for s, k, *_ in hits if k == "body"}),
            "flagged": len({s for s, *_ in hits}),
            "examples": hits[:5],
        },
    )


def _compare_stress(job):
    old, new, texts, size = job
    before, after = ({t for t, *_ in scan(path, texts, size)} for path in (old, new))
    return size, {
        "cases": len(set(texts)),
        "before": len(before),
        "after": len(after),
        "new_flags": len(after - before),
        "resolved": len(before - after),
        "examples": sorted(after - before)[:5],
    }


def check_profiles(model, path):
    from .quality import tooth_profile
    from .shaping import shaper

    # Only measure unambiguous silhouettes. A diagonal or an overhanging
    # bowl can hide several peaks even when the joins are well separated.
    counts = {
        "SIN.init": 3,
        "SIN.medi": 3,
        "BEH.init": 1,
        "BEH.medi": 1,
        "م.init": 1,
        "م.medi": 1,
        "م.fina": 1,
        "FEH.init": 1,
        "FEH.medi": 1,
        "RA.fina": 0,
        "ALEF.fina": 1,
        "ل.init": 1,
        "ل.medi": 1,
        "ه.fina": 1,
        "ن.fina": 2,
        "WAW.fina": 1,
    }
    hb = shaper(str(path))
    rows = []
    for bid, b in sorted(model.bodies.items()):
        if all(g in counts for g in b.groups) and any(
            g.startswith(("BEH.", "SIN.")) for g in b.groups
        ):
            rows.append(
                {
                    "glyph": bid,
                    "expected": sum(counts[g] for g in b.groups),
                    "heights": tooth_profile(hb, bid),
                }
            )
    return rows


def audit(baseline, candidate, folder, model):
    import json
    from concurrent.futures import ProcessPoolExecutor

    from .data import by_key
    from .proofs import sheets
    from .quality import inventory
    from .review import probes
    from .split import split

    folder.mkdir(parents=True, exist_ok=True)
    inv = inventory(model, candidate)
    witnesses = [row["probe"] for row in inv if row["probe"]]
    samples = by_key()
    train, hold = split()
    forms = [l + c + r for c in ALPHABET for l, r in product(("", "ـ"), repeat=2)]
    sets = {
        "forms": forms,
        "pairs": pairs(),
        "triples": triples(),
        "split_triples": split_triples(),
        "variants": variants(model, inv),
        "extended": extended(),
        "tooth_boundaries": tooth_boundaries(),
        "inventory": sorted(set(witnesses + [p for _, p in probes(model)])),
        "readings": extras(),
        "harvest": [samples[k].text for k in train],
        "holdout": [samples[k].text for k in hold],
    }
    paths = {"before": baseline, "after": candidate}
    # Keep this exploratory distribution separate from the coverage suite.
    # Count regressions as well as improvements on the same seeded sample.
    long_strings = stress()
    random_cases = {}
    counts = {version: {} for version in paths}
    with ProcessPoolExecutor(max_workers=12) as pool:
        for version, path in paths.items():
            jobs = [(path, n, ts, size) for n, ts in sets.items() for size in SIZES]
            for name, size, stats in pool.map(_scan_set, jobs):
                counts[version].setdefault(name, {})[size] = stats
        for size, stats in pool.map(
            _compare_stress, [(baseline, candidate, long_strings, s) for s in SIZES]
        ):
            random_cases[size] = stats
    texts = list(
        dict.fromkeys(
            t
            for name in (
                "forms",
                "pairs",
                "triples",
                "split_triples",
                "variants",
                "extended",
                "tooth_boundaries",
                "inventory",
            )
            for t in sets[name]
        )
    )
    layout = parity(model, candidate, texts)
    rows = check_profiles(model, candidate)
    result = {
        "baseline": baseline.name,
        "candidate": candidate.name,
        "raster": counts,
        "stress": random_cases,
        "bodies": len(inv),
        "unreached": [row["id"] for row in inv if not row["probe"]],
        "peaks": len(rows),
        "peak_errors": [r for r in rows if r["expected"] != len(r["heights"])],
        "layout": layout,
    }
    for name, data in [("audit", result), ("profiles", rows), ("inventory", inv)]:
        (folder / f"{name}.json").write_text(
            json.dumps(data, indent=1, ensure_ascii=False, default=int) + "\n"
        )
    sheets(baseline, candidate, folder, model)
    flagged = sum(
        row["flagged"] for sizes in counts["after"].values() for row in sizes.values()
    )
    print(
        f"{len(texts)} layout probes, {len(layout['errors'])} mismatches, {flagged} flagged renders"
    )
    if result["unreached"] or result["peak_errors"] or layout["errors"] or flagged:
        raise SystemExit("Review audit.json for failures")


def main():
    import argparse
    import json
    from pathlib import Path

    from . import OUTPUT, font2
    from .releases import release_path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=release_path("v100"))
    parser.add_argument("--candidate", type=Path, default=release_path("v101"))
    parser.add_argument(
        "--config", type=Path, default=OUTPUT / "iterations/v101/config.json"
    )
    parser.add_argument("--out", type=Path, default=OUTPUT / "audit/v101")
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text())
    model, _ = font2.model_from_cfg(cfg.get("cfg", cfg))
    audit(args.baseline, args.candidate, args.out, model)


if __name__ == "__main__":
    main()
