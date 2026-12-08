"""Final deliverables: font files, comparison sheets, random-text sheets, glyph table, HTML."""

from __future__ import annotations

import json
import random
import shutil

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageOps

from . import OUTPUT, VENDOR, VAZIR_DIR
from .data import load_samples, split
from .evaluate import render_word
from .metrics import compare, ink_mask
from .shaping import Shaper
from .textgen import MIXED, SENTENCES, phrases, pseudo_words
from .viz import label_font

SC = OUTPUT / "showcase"


def crop(img: Image.Image, pad=12):
    a = np.asarray(img.convert("L"))
    ys, xs = np.nonzero(a < 160)
    if len(xs) == 0:
        return img.convert("L")
    return ImageOps.expand(img.convert("L").crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)), pad, 255)


def best_version():
    summ = json.loads((OUTPUT / "iterations" / "summary.json").read_text())
    vs = {v: d for v, d in summ.items() if v != "v0" and (OUTPUT / "iterations" / v / "HeliMatnHand.ttf").exists()}
    return max(vs, key=lambda v: vs[v]["holdout_similarity"]["similarity"]), summ


def comparison_sheet(sh, P, samples, title, ocr=None, cols=2, cell_h=150, cell_w=330):
    f, fs = label_font(18), label_font(13)
    rows = (len(samples) + cols - 1) // cols
    W, H = cols * (2 * cell_w + 30), 60 + rows * (cell_h + 46)
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    d.text((16, 14), title, fill=(0, 0, 0), font=label_font(24))
    for n, s in enumerate(samples):
        r, c = divmod(n, cols)
        x0, y0 = c * (2 * cell_w + 30) + 10, 60 + r * (cell_h + 46)
        hand = crop(s.image())
        font = crop(render_word(sh, s.text, P))
        m = compare(s.image(), render_word(sh, s.text, P))
        scale = min(1.0, (cell_h - 10) / max(hand.height, font.height), (cell_w - 10) / max(hand.width, font.width))
        for k, im in enumerate((hand, font)):
            im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))))
            # right-align inside each cell (RTL)
            cx = x0 + (k * cell_w) + (cell_w - im.width) - 8 if k == 0 else x0 + cell_w + (cell_w - im.width) - 8
            sheet.paste(im.convert("RGB"), (cx, y0 + (cell_h - im.height) // 2))
        d.rectangle([x0, y0, x0 + 2 * cell_w, y0 + cell_h], outline=(220, 220, 220))
        d.line([(x0 + cell_w, y0), (x0 + cell_w, y0 + cell_h)], fill=(220, 220, 220))
        lab = f"#{s.id}  {s.text}   sim {m['similarity']:.2f}"
        if ocr and s.id in ocr:
            o = ocr[s.id]
            lab += f"   OCR hand: {o.get('hand', '')}  |  font: {o.get('font', '')}"
        d.text((x0 + 4, y0 + cell_h + 4), lab, fill=(30, 30, 120), font=fs)
        if n < cols:
            d.text((x0 + 6, y0 + 4), "handwriting", fill=(150, 150, 150), font=fs)
            d.text((x0 + cell_w + 6, y0 + 4), "Heli Matn Hand", fill=(150, 150, 150), font=fs)
    return sheet


def text_sheet(sh, P, blocks, title, ocr=None, width_px=1500):
    """blocks: list of (heading, [lines]); renders each line, optional OCR line under it."""
    f, fs = label_font(20), label_font(14)
    tiles = []
    for heading, lines in blocks:
        tiles.append(("h", heading))
        for ln in lines:
            im = crop(sh.render(ln, px_per_unit=1.0 / P.scale, pad=10), pad=6)
            if im.width > width_px:
                im = im.resize((width_px, int(im.height * width_px / im.width)))
            tiles.append(("l", (ln, im)))
    H = 70 + sum(40 if t == "h" else v[1].height + (48 if ocr else 26) for t, v in tiles)
    sheet = Image.new("RGB", (width_px + 60, H), "white")
    d = ImageDraw.Draw(sheet)
    d.text((20, 16), title, fill=(0, 0, 0), font=label_font(26))
    y = 70
    for t, v in tiles:
        if t == "h":
            d.text((20, y + 6), v, fill=(120, 0, 0), font=f)
            y += 40
            continue
        ln, im = v
        sheet.paste(im.convert("RGB"), (width_px + 40 - im.width, y))
        y += im.height + 2
        d.text((20, y), f"text: {ln}", fill=(110, 110, 110), font=fs)
        y += 22
        if ocr is not None and ln in ocr:
            d.text((20, y), f"OCR:  {ocr[ln]}", fill=(0, 110, 0), font=fs)
            y += 22
        y += 4
    return sheet


def glyph_table(font_path, P):
    f = TTFont(font_path)
    names = [n for n in f.getGlyphOrder() if n.startswith("uni") and n not in ("uni200C",)]
    sh = Shaper(font_path)
    import freetype
    face = sh.ft
    px = 1.0 / P.scale * 0.8
    face.set_char_size(int(1000 * px * 64))
    cell_w, cell_h, cols = 110, 150, 14
    rows = (len(names) + cols - 1) // cols
    im = Image.new("RGB", (cols * cell_w, rows * cell_h), "white")
    d = ImageDraw.Draw(im)
    order = f.getGlyphOrder()
    for n, name in enumerate(names):
        x0, y0 = (n % cols) * cell_w, (n // cols) * cell_h
        d.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=(230, 230, 230))
        base = y0 + 95
        d.line([(x0, base), (x0 + cell_w, base)], fill=(205, 225, 255))
        face.load_glyph(order.index(name), freetype.FT_LOAD_DEFAULT | freetype.FT_LOAD_NO_HINTING)
        face.glyph.render(freetype.FT_RENDER_MODE_NORMAL)
        bm = face.glyph.bitmap
        if bm.width and bm.rows:
            a = np.array(bm.buffer, dtype=np.uint8).reshape(bm.rows, bm.pitch)[:, :bm.width]
            g = Image.fromarray(255 - a, "L").convert("RGB")
            adv = face.glyph.advance.x / 64
            gx = x0 + cell_w - 20 - int(adv) + face.glyph.bitmap_left
            gy = base - face.glyph.bitmap_top
            im.paste(g, (gx, gy), Image.fromarray(a, "L"))
        label = name.replace("uni", "").replace("_", "+")
        chars = "".join(chr(int(p, 16)) for p in name.split(".")[0].replace("uni", "").split("_") if p)
        form = name.split(".")[1] if "." in name else "isol"
        d.text((x0 + 4, y0 + cell_h - 24), f"{chars} {form}", fill=(0, 0, 150), font=label_font(13))
    return im


HTML = """<!doctype html><html lang="fa"><head><meta charset="utf-8"><title>Heli Matn Hand</title>
<style>@font-face{font-family:'Heli Matn Hand';src:url('../HeliMatnHand.woff2') format('woff2'),url('../HeliMatnHand.ttf') format('truetype');}
body{font-family:sans-serif;margin:2rem;background:#fafafa}
textarea{width:100%;height:5rem;font-size:1.1rem;direction:rtl}
#out{font-family:'Heli Matn Hand';direction:rtl;background:#fff;border:1px solid #ddd;padding:1.5rem;line-height:2.4;white-space:pre-wrap}
input{width:20rem}</style></head><body>
<h1>Heli Matn Hand</h1><p>Type Persian text (Latin, digits and punctuation fall back to Vazirmatn).</p>
<textarea id="t">بنی‌آدم اعضای یک پیکرند که در آفرینش ز یک گوهرند
سال ۱۴۰۳ — نسخه‌ی 2.5 روی iPad Pro</textarea>
<p>Size <input type="range" id="s" min="16" max="120" value="48"></p><div id="out"></div>
<script>const t=document.getElementById('t'),o=document.getElementById('out'),s=document.getElementById('s');
function u(){o.textContent=t.value;o.style.fontSize=s.value+'px'}t.oninput=u;s.oninput=u;u();</script></body></html>
"""


def main(version: str | None = None, with_ocr=True):
    from .harvest import load_library
    from .outline import Params
    best, summ = best_version()
    version = version or best
    src = OUTPUT / "iterations" / version / "HeliMatnHand.ttf"
    params = summ[version]["params"]
    P = Params(scale=params["scale"], pen_px=params["pen_px"])
    shutil.copy(src, OUTPUT / "HeliMatnHand.ttf")
    f = TTFont(src)
    f.flavor = "woff2"
    f.save(OUTPUT / "HeliMatnHand.woff2")
    shutil.copy(VENDOR / "vazirmatn" / "OFL.txt", OUTPUT / "OFL-Vazirmatn.txt")
    SC.mkdir(parents=True, exist_ok=True)
    sh = Shaper(OUTPUT / "HeliMatnHand.ttf")
    ss = {s.id: s for s in load_samples()}
    harvest_ids, hold = split()
    word_ocr, line_ocr = {}, None
    ocr_path = OUTPUT / "iterations" / version / "ocr.json"
    if ocr_path.exists():
        o = json.loads(ocr_path.read_text())
        font_rows = {r["ref"]: r["hyp"] for r in o["db_holdout"]["rows"]}
        for r in o["handwriting_holdout"]["rows"]:
            word_ocr[r["id"]] = {"hand": r["hyp"], "font": font_rows.get(r["ref"], "")}
    if with_ocr:
        from .judge import engine
        lines = SENTENCES + MIXED
        ps = pseudo_words(60)
        lines += [" ".join(ps[i:i + 6]) for i in range(0, 60, 6)] + phrases(10, seed=99)
        cache = OUTPUT / "iterations" / version / "ocr_lines.json"
        line_ocr = json.loads(cache.read_text()) if cache.exists() else {}
        todo = [l for l in lines if l not in line_ocr]
        if todo:
            hyps = engine().recognize([sh.render(l, px_per_unit=1.0 / P.scale, pad=24) for l in todo])
            line_ocr.update(dict(zip(todo, hyps)))
            cache.write_text(json.dumps(line_ocr, ensure_ascii=False, indent=1))

    hold_s = [ss[i] for i in hold]
    for k in range(0, len(hold_s), 40):
        comparison_sheet(sh, P, hold_s[k:k + 40],
                         f"Held-out words ({k + 1}-{min(k + 40, len(hold_s))} of {len(hold_s)}): never used to build glyphs",
                         word_ocr).save(SC / f"db_comparison_holdout_{k // 40 + 1}.png")
    rnd = random.Random(5)
    more = [ss[i] for i in sorted(rnd.sample(harvest_ids, 40))]
    comparison_sheet(sh, P, more, "Harvest words (sample of 40): glyph sources", word_ocr).save(
        SC / "db_comparison_harvest.png")
    text_sheet(sh, P, [("Natural Persian sentences", SENTENCES), ("Mixed with digits / Latin (Vazirmatn fallback)", MIXED)],
               "Heli Matn Hand - general text", line_ocr).save(SC / "random_text_sentences.png")
    ps = pseudo_words(60)
    text_sheet(sh, P, [("Random letter strings (no meaning, no language prior)",
                        [" ".join(ps[i:i + 6]) for i in range(0, 60, 6)]),
                       ("Random phrases of database words", phrases(10, seed=99))],
               "Heli Matn Hand - random strings", line_ocr).save(SC / "random_text_strings.png")
    glyph_table(OUTPUT / "HeliMatnHand.ttf", P).save(SC / "glyph_table.png")
    (SC / "index.html").write_text(HTML, encoding="utf-8")
    write_report(version, summ, line_ocr)
    print(f"showcase built from {version}")
    return version


def write_report(version, summ, line_ocr):
    from .textnorm import score
    from .textgen import MIXED, SENTENCES
    lines = [f"# Heli Matn Hand: iteration report\n", f"Final font: **{version}** "
             f"(`output/HeliMatnHand.ttf`, `.woff2`).\n",
             "## OCR screening (real handwriting, 200 words)\n"]
    scr = OUTPUT / "ocr" / "screening.md"
    if scr.exists():
        lines.append(scr.read_text())
    s8 = OUTPUT / "ocr" / "screening_8b.md"
    if s8.exists():
        lines.append("Qwen3-VL-8B-Instruct (60-word subset):\n\n" + s8.read_text())
    lines.append("\nThe gate (CER <= 10%, exact >= 70%) was not met by any engine. Following the user's decision, "
                 "`qwen3vl_fa` is used as a **relative judge**: the font must be read at least as well as "
                 "the real handwriting of the same held-out words.\n")
    lines.append("## Iterations\n")
    lines.append("| Version | Change | Similarity (held-out) | Chamfer px | Judge CER font (held-out) | "
                 "Judge CER handwriting (same words) | Random strings CER | Phrases CER |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for v in sorted(summ, key=lambda x: int(x[1:])):
        d = summ[v]
        hs = d.get("holdout_similarity", {})
        o = d.get("ocr", {})
        f = lambda k: f"{o[k]['cer']:.1%}" if k in o else "-"
        lines.append(f"| {v} | {d.get('description', '')} | {hs.get('similarity', 0):.3f} | "
                     f"{hs.get('chamfer_px', 0):.2f} | {f('db_holdout')} | {f('handwriting_holdout')} | "
                     f"{f('pseudo')} | {f('phrases')} |")
    sims = [summ[v]["holdout_similarity"]["similarity"] for v in sorted(summ, key=lambda x: int(x[1:]))]
    names = sorted(summ, key=lambda x: int(x[1:]))
    lines.append("\n```mermaid\nxychart-beta\n  title \"Held-out visual similarity per version\"\n"
                 f"  x-axis [{', '.join(names)}]\n  y-axis \"similarity\" 0 --> 1\n"
                 f"  bar [{', '.join(f'{s:.3f}' for s in sims)}]\n```\n")
    if line_ocr:
        nat = SENTENCES + MIXED
        m = score(nat, [line_ocr.get(l, "") for l in nat])
        lines.append(f"## Judge on general text (final font)\n\nSentences + mixed lines: CER {m['cer']:.1%}, "
                     f"exact {m['exact']:.1%} ({m['n']} lines). Per-line transcriptions are printed under each "
                     "line in `showcase/random_text_*.png`.\n")
    (OUTPUT / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
