"""Deliverable sheets: handwriting vs. font comparisons, random-text sheets, glyph table."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import VAZIR_DIR
from .data import by_key
from .metrics import ink_mask

LABEL_FONT = VAZIR_DIR / "Vazirmatn-Regular.ttf"


def _font(size):
    return ImageFont.truetype(str(LABEL_FONT), size, layout_engine=ImageFont.Layout.RAQM)


def _crop(img: Image.Image, pad=14):
    a = np.asarray(img.convert("L"))
    ys, xs = np.nonzero(a < 200)
    if len(xs) == 0:
        return img
    return img.crop((max(0, xs.min() - pad), max(0, ys.min() - pad),
                     min(img.width, xs.max() + pad), min(img.height, ys.max() + pad)))


def _fit(img, W, H):
    img = _crop(img)
    s = min(W / img.width, H / img.height, 1.0)
    if s < 1:
        img = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.Resampling.LANCZOS)
    out = Image.new("L", (W, H), 255)
    out.paste(img, ((W - img.width) // 2, (H - img.height) // 2))
    return out, s


def comparison_sheet(keys, renderer, ppu, out_path, title, info=None, cols=2, cell=(430, 150)):
    """Rows of [handwriting | font] pairs on the same pixel scale (shared shrink factor)."""
    info = info or {}
    W, H = cell
    lab_h = 46
    pair_w = 2 * W + 12
    rows = (len(keys) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * pair_w + (cols + 1) * 20, 70 + rows * (H + lab_h + 18)), "white")
    d = ImageDraw.Draw(sheet)
    d.text((20, 18), title, fill=(20, 20, 20), font=_font(24))
    f_small = _font(15)
    for i, k in enumerate(keys):
        s = by_key()[k]
        r, c = divmod(i, cols)
        x0 = 20 + c * (pair_w + 20)
        y0 = 70 + r * (H + lab_h + 18)
        hand = _crop(s.image())
        font = _crop(renderer.render(s.text, ppu, pad=20))
        sc = min(W / max(hand.width, font.width), H / max(hand.height, font.height), 1.0)
        for j, im in enumerate((hand, font)):
            if sc < 1:
                im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.Resampling.LANCZOS)
            box = Image.new("L", (W, H), 255)
            box.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
            sheet.paste(box.convert("RGB"), (x0 + j * (W + 12), y0))
            d.rectangle([x0 + j * (W + 12), y0, x0 + j * (W + 12) + W - 1, y0 + H - 1], outline=(215, 215, 215))
        d.text((x0 + 4, y0 + 2), "handwriting", fill=(150, 150, 150), font=_font(12))
        d.text((x0 + W + 16, y0 + 2), "Heli Matn Hand", fill=(150, 150, 150), font=_font(12))
        line = f"{k}  «{s.text}»  " + info.get(k, "")
        d.text((x0 + pair_w - 4, y0 + H + 4), line, fill=(40, 40, 120), font=f_small, anchor="ra",
               direction="rtl" if False else None)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, optimize=True)
    return out_path


def text_sheet(texts, renderer, ppu, out_path, title, info=None, cols=1, cell=(1100, 120)):
    """Font renderings of arbitrary text, with optional OCR labels."""
    info = info or {}
    W, H = cell
    lab_h = 30
    rows = (len(texts) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (W + 20) + 20, 70 + rows * (H + lab_h + 10)), "white")
    d = ImageDraw.Draw(sheet)
    d.text((20, 18), title, fill=(20, 20, 20), font=_font(24))
    f_small = _font(15)
    for i, t in enumerate(texts):
        r, c = divmod(i, cols)
        x0, y0 = 20 + c * (W + 20), 70 + r * (H + lab_h + 10)
        im, _ = _fit(renderer.render(t, ppu, pad=16), W, H)
        sheet.paste(im.convert("RGB"), (x0, y0))
        d.rectangle([x0, y0, x0 + W - 1, y0 + H - 1], outline=(225, 225, 225))
        d.text((x0 + W - 4, y0 + H + 4), f"«{t}»  " + info.get(t, ""), fill=(40, 40, 120), font=f_small,
               anchor="ra")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, optimize=True)
    return out_path


def glyph_table(font_path, out_path, cols=14, cell=110):
    from fontTools.ttLib import TTFont
    from .shaping import shaper
    import freetype
    tt = TTFont(str(font_path))
    names = [n for n in tt.getGlyphOrder() if n not in (".notdef", "space", "uni200C")]
    sh = shaper(str(font_path))
    rows = (len(names) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell + 40, rows * (cell + 22) + 70), "white")
    d = ImageDraw.Draw(sheet)
    d.text((20, 18), f"Heli Matn Hand: all {len(names)} glyphs (every outline is handwritten)",
           fill=(20, 20, 20), font=_font(22))
    face = freetype.Face(str(font_path))
    upem = tt["head"].unitsPerEm
    asc, desc = tt["hhea"].ascent, tt["hhea"].descent
    px = (cell - 16) / (asc - desc)
    face.set_char_size(int(upem * px * 64))
    order = tt.getGlyphOrder()
    for i, n in enumerate(names):
        r, c = divmod(i, cols)
        x0, y0 = 20 + c * cell, 60 + r * (cell + 22)
        d.rectangle([x0, y0, x0 + cell - 4, y0 + cell - 4], outline=(225, 225, 225))
        base = y0 + 8 + asc * px
        d.line([x0, base, x0 + cell - 4, base], fill=(255, 200, 200))
        face.load_glyph(order.index(n), freetype.FT_LOAD_DEFAULT | freetype.FT_LOAD_NO_HINTING)
        face.glyph.render(freetype.FT_RENDER_MODE_NORMAL)
        bm = face.glyph.bitmap
        if bm.width and bm.rows:
            arr = np.array(bm.buffer, dtype=np.uint8).reshape(bm.rows, bm.pitch)[:, :bm.width]
            g = Image.fromarray(255 - arr, "L").convert("RGB")
            gx = x0 + (cell - 4 - bm.width) // 2
            gy = int(base) - face.glyph.bitmap_top
            mask = Image.fromarray(arr, "L")
            sheet.paste(g, (gx, gy), mask)
        label = n.replace("uni", "")
        d.text((x0 + 2, y0 + cell - 2), label[:16], fill=(120, 120, 120), font=_font(10))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, optimize=True)
    return out_path
