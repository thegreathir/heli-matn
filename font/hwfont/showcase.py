"""Final deliverables for a chosen version: font files, comparison sheets, random-text sheets,
glyph table and a live HTML tester."""

from __future__ import annotations

import json
import random
import shutil

from fontTools.ttLib import TTFont

from . import OUTPUT, VENDOR
from .build import build
from .data import by_key
from .harvest import load_library
from .iterate import ITER, font_path, make_geoms
from .releases import internal_version, release_path
from .render import renderer
from .sheets import comparison_sheet, glyph_table, text_sheet
from .split import split
from .textgen import MIXED, suites

SHOW = OUTPUT / "showcase"


def _ocr_maps(version):
    p = ITER / version / "ocr.json"
    if not p.exists():
        return {}, {}
    # Historical captions may use archived results only. Never submit images.
    baseline = OUTPUT / "ocr" / "baseline_handwriting.json"
    base = {r["id"]: r for r in json.loads(baseline.read_text())["rows"]} if baseline.exists() else {}
    font = {r["id"]: r for r in json.loads(p.read_text())["rows"]}
    return base, font


def _publish(built, target):
    """Keep both archived files byte-identical when rebuilding a release."""
    web = target.with_suffix(".woff2")
    if target.exists() or web.exists():
        if not target.is_file() or not web.is_file():
            raise ValueError(f"Incomplete release {target.stem}")
        with TTFont(target, recalcTimestamp=False) as old, TTFont(built, recalcTimestamp=False) as new:
            # Build timestamps and the resulting file checksum can change on each run.
            for field in ("created", "modified", "checkSumAdjustment"):
                setattr(new["head"], field, getattr(old["head"], field))
            if old.keys() != new.keys() or any(old.getTableData(k) != new.getTableData(k) for k in old.reader.keys()):
                raise ValueError(f"{target.stem} already exists with different contents. Use a new version.")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(built, target)
    shutil.copyfile(built.with_suffix(".woff2"), web)


def main(version):
    ttf = release_path(version)
    cfg = json.loads((ITER / version / "config.json").read_text())["cfg"]
    built = font_path(version)
    if cfg.get("round") == 4:
        from . import font2
        M, P = font2.model_from_cfg(cfg)
        info = font2.build(M, built, version=internal_version(version), woff2=True)
    else:
        lib = load_library(cfg.get("library", "library"))
        geoms, P = make_geoms(lib, cfg)
        info = build(geoms, P, built, version=internal_version(version), woff2=True)
    _publish(built, ttf)
    if cfg.get("review"):
        from .consistency import write_report
        write_report(version, ttf, M, load_library(cfg["library"]), cfg)
        (OUTPUT / "SHIPPED_CONFIG.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1))
    make_sheets(version, ttf, P)
    return info


def make_sheets(version, ttf, P):
    shutil.copy(VENDOR / "vazirmatn" / "OFL.txt", OUTPUT / "OFL-Vazirmatn.txt")
    r = renderer(str(ttf))
    ppu = 1.0 / P.scale
    base, font = _ocr_maps(version)
    vis = {row["key"]: row for row in json.loads((ITER / version / "metrics.json").read_text())["rows"]}

    def label(k):
        parts = []
        if k in vis:
            parts.append(f"sim {vis[k]['similarity']:.2f}")
        if k in base:
            parts.append(f"OCR hand: «{base[k]['ocr']}»")
        if k in font:
            parts.append(f"OCR font: «{font[k]['ocr']}»")
        return " | ".join(parts)

    SHOW.mkdir(parents=True, exist_ok=True)
    for old in SHOW.glob("*.png"):
        old.unlink()
    _, hold = split()
    hold = list(hold)
    per = 40
    for i in range(0, len(hold), per):
        chunk = hold[i:i + per]
        n = i // per + 1
        comparison_sheet(chunk, r, ppu, SHOW / f"db_comparison_holdout_{n}.png",
                         f"Held-out samples {i + 1}-{i + len(chunk)} of {len(hold)} (never used to build glyphs): "
                         f"handwriting vs. Heli Matn Hand {version}", {k: label(k) for k in chunk})
    harvest, _ = split()
    rnd = random.Random(5)
    hv = rnd.sample([k for k in harvest if k.startswith("v1")], 20) + \
        rnd.sample([k for k in harvest if k.startswith("v2")], 20)
    comparison_sheet(hv, r, ppu, SHOW / "db_comparison_harvest.png",
                     "Harvest samples (glyph sources): handwriting vs. Heli Matn Hand", {})

    s = suites()
    ocr_by_text = {}
    for row in font.values():
        if not row["id"].startswith(("v1:", "v2:")):
            ocr_by_text[row["text"]] = f"OCR: «{row['ocr']}»  CER {row['cer']:.0%}"
    titles = {"pseudo": "Random letter strings",
              "phrases": "Random phrases of words that are not database prompts",
              "sentences": "Natural sentences not in the databases",
              "numeric": "Random digit / punctuation strings (handwritten ۰-۹ ، ؛ ؟ ٪ ٫ ٬)"}
    for name, texts in s.items():
        cols = 2 if name in ("pseudo", "numeric") else 1
        cell = (540, 110) if cols == 2 else (1100, 120)
        text_sheet(texts, r, ppu, SHOW / f"random_{name}.png", titles[name],
                   {t: ocr_by_text.get(t, "") for t in texts}, cols=cols, cell=cell)
    text_sheet(MIXED, r, ppu, SHOW / "random_mixed_fallback.png",
               "Font stack \"Heli Matn Hand\", Vazirmatn: Latin, ASCII digits, Latin punctuation -> Vazirmatn",
               {}, cols=1)
    glyph_table(ttf, SHOW / "glyph_table.png")
    _html(ttf)


def _html(ttf):
    sample = "\n".join(suites()["sentences"][:6])
    html = f"""<!doctype html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8"><title>Heli Matn Hand tester</title>
<style>
@font-face {{ font-family: "Heli Matn Hand"; src: url(../fonts/{ttf.stem}.woff2) format("woff2"),
  url(../fonts/{ttf.name}) format("truetype"); }}
@font-face {{ font-family: "Vazirmatn"; src: local("Vazirmatn"),
  url(https://cdn.jsdelivr.net/gh/rastikerdar/vazirmatn@v33.003/fonts/webfonts/Vazirmatn-Regular.woff2) format("woff2"); }}
body {{ font-family: Vazirmatn, sans-serif; margin: 2rem; background: #fafafa; }}
textarea {{ width: 100%; height: 65vh; font-family: "Heli Matn Hand", Vazirmatn; font-size: var(--s, 48px);
  line-height: normal; border: 1px solid #ccc; padding: 1rem; background: white; }}
</style></head><body>
<h1>Heli Matn Hand</h1>
<p>Font stack: <code>font-family: "Heli Matn Hand", Vazirmatn</code>. The font contains only handwritten
glyphs (the database characters plus aliases). Anything else, like Latin letters, ASCII digits or Latin
punctuation, is drawn by Vazirmatn.</p>
<label>Size <input type="range" min="16" max="120" value="48"
  oninput="document.documentElement.style.setProperty('--s', this.value + 'px')"></label>
<textarea>{sample}
۱۲۳۴۵۶۷۸۹۰ ، ؛ ؟ ٪ ٫ ٬ خیلـــی خوب
Latin fallback: iPad 2.5!</textarea>
</body></html>
"""
    (SHOW / "index.html").write_text(html, encoding="utf-8")
