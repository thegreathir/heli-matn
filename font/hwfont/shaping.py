"""HarfBuzz shaping + FreeType rasterisation, bidi runs and a font-fallback stack.

``Shaper`` works on one font. ``StackRenderer`` renders a line with a primary
font (Heli Matn Hand) and a fallback font (Vazirmatn) the way a browser with
``font-family: "Heli Matn Hand", Vazirmatn`` would: characters missing from the
primary cmap are shaped with the fallback, sized so both share the alef height.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import freetype
import numpy as np
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from PIL import Image


@dataclass
class ShapedGlyph:
    gid: int
    name: str
    cluster: int        # absolute character index in the line
    x: float            # pen x of glyph origin (font units, visual left-to-right)
    advance: float
    x_offset: float
    y_offset: float
    font: "Shaper | None" = None
    scale: float = 1.0  # multiplier from this glyph's font units to line units


def _is_ltr(ch):
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ch.isdigit() or ("\u00c0" <= ch <= "\u024f")


ET = set("٪%؋$#+°")
SEPARATORS = set("٫٬،,.:/")  # CS / AN: neutral, join a surrounding number


def _is_rtl(ch):
    if ch in SEPARATORS:
        return False
    return ("\u0590" <= ch <= "\u08ff" and not ch.isdigit()) or ("\ufb50" <= ch <= "\ufeff")


def bidi_runs(text):
    """Split an RTL-paragraph line into (start, segment, 'ltr'|'rtl') runs in logical order.

    Digits (Latin or Persian) and Latin letters are LTR. Neutrals between two LTR
    characters (the '٫' in '۳٫۵', the space in 'iPad Pro') join the LTR run.
    """
    n = len(text)
    kind = ["L" if _is_ltr(ch) else "E" if ch in ET else "R" if _is_rtl(ch) else "N" for ch in text]
    # Unicode bidi W5: a terminator (٪ %) next to a digit run joins the number
    for i in range(n):
        if kind[i] == "E":
            j = i
            while j < n and kind[j] == "E":
                j += 1
            near = (i > 0 and text[i - 1].isdigit()) or (j < n and text[j].isdigit())
            for k in range(i, j):
                kind[k] = "L" if near else "N"
    i = 0
    while i < n:
        if kind[i] != "N":
            i += 1
            continue
        j = i
        while j < n and kind[j] == "N":
            j += 1
        left = kind[i - 1] if i > 0 else "R"
        right = kind[j] if j < n else "R"
        fill = "L" if left == right == "L" else "R"
        for k in range(i, j):
            kind[k] = fill
        i = j
    runs = []
    for idx, (ch, k) in enumerate(zip(text, kind)):
        d = "ltr" if k == "L" else "rtl"
        if runs and runs[-1][2] == d:
            runs[-1][1] += ch
        else:
            runs.append([idx, ch, d])
    return [tuple(r) for r in runs]


class Shaper:
    def __init__(self, path):
        self.path = str(path)
        blob = hb.Blob.from_file_path(self.path)
        self.face = hb.Face(blob)
        self.hbfont = hb.Font(self.face)
        tt = TTFont(self.path, lazy=True)
        self.upem = tt["head"].unitsPerEm
        self.order = tt.getGlyphOrder()
        self.ascent = tt["hhea"].ascent
        self.descent = tt["hhea"].descent
        self.cmap = set(tt.getBestCmap())
        tt.close()
        self.ft = freetype.Face(self.path)

    def covers(self, ch):
        return ord(ch) in self.cmap

    def shape(self, text, direction=None, offset=0) -> list[ShapedGlyph]:
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        if direction:
            buf.direction = direction
        hb.shape(self.hbfont, buf, {})
        out, x = [], 0.0
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            out.append(ShapedGlyph(info.codepoint, self.order[info.codepoint], info.cluster + offset, x,
                                   pos.x_advance, pos.x_offset, pos.y_offset, self))
            x += pos.x_advance
        return out

    def shape_line(self, text) -> list[ShapedGlyph]:
        """RTL paragraph with embedded LTR runs; clusters are absolute indices."""
        out, x = [], 0.0
        for start, seg, d in reversed(bidi_runs(text)):
            run = self.shape(seg, direction=d, offset=start)
            for g in run:
                g.x += x
                out.append(g)
            x += sum(g.advance for g in run)
        return out


@lru_cache(maxsize=16)
def shaper(path) -> Shaper:
    return Shaper(path)


def _blit(canvas, g: ShapedGlyph, x0, base, ppu):
    f = g.font
    s = g.scale * ppu
    f.ft.set_char_size(int(round(f.upem * s * 64)))
    f.ft.load_glyph(g.gid, freetype.FT_LOAD_DEFAULT | freetype.FT_LOAD_NO_HINTING)
    f.ft.glyph.render(freetype.FT_RENDER_MODE_NORMAL)
    bm = f.ft.glyph.bitmap
    if bm.width == 0 or bm.rows == 0:
        return
    arr = np.array(bm.buffer, dtype=np.float32).reshape(bm.rows, bm.pitch)[:, :bm.width] / 255.0
    H, W = canvas.shape
    gx = int(round(x0 + (g.x + g.x_offset * g.scale) * ppu)) + f.ft.glyph.bitmap_left
    gy = int(round(base - g.y_offset * s)) - f.ft.glyph.bitmap_top
    ys, xs = slice(max(0, gy), min(H, gy + bm.rows)), slice(max(0, gx), min(W, gx + bm.width))
    if ys.stop <= ys.start or xs.stop <= xs.start:
        return
    sub = arr[ys.start - gy:ys.stop - gy, xs.start - gx:xs.stop - gx]
    canvas[ys, xs] = np.maximum(canvas[ys, xs], sub)


class StackRenderer:
    """Render lines with a primary font and a fallback font (CSS-like font stack)."""

    def __init__(self, primary, fallback=None, fallback_scale=1.0):
        self.p = shaper(str(primary))
        self.f = shaper(str(fallback)) if fallback else None
        self.fscale = fallback_scale  # fallback units -> primary units

    def shape_line(self, text) -> list[ShapedGlyph]:
        out, x = [], 0.0
        for start, seg, d in reversed(bidi_runs(text)):
            # split the bidi run by font coverage
            subs, cur = [], None
            for k, ch in enumerate(seg):
                use_p = self.f is None or self.p.covers(ch) or ch in " \u200c"
                if cur is None or cur[2] != use_p:
                    cur = [start + k, ch, use_p]
                    subs.append(cur)
                else:
                    cur[1] += ch
            if d == "rtl":
                subs = subs[::-1]
            for s0, txt, use_p in subs:
                font = self.p if use_p else self.f
                sc = 1.0 if use_p else self.fscale * self.p.upem / self.f.upem
                run = font.shape(txt, direction=d, offset=s0)
                for g in run:
                    g.scale = sc
                    g.x = x + g.x * sc
                    g.advance *= sc
                    out.append(g)
                x += sum(g.advance for g in run)
        return out

    def render(self, text, ppu, pad=20, line_gap=1.6, align="right", overhang=2500) -> Image.Image:
        """Render (multi-line) text black on white at ``ppu`` pixels per primary font unit.

        Ink may extend beyond the advance box (e.g. the ک slash at the start of a word), so the
        canvas gets ``overhang`` font units of extra room on each side and is then cropped to the
        ink plus ``pad`` pixels horizontally.
        """
        lines = text.split("\n")
        shaped = [self.shape_line(l) for l in lines]
        widths = [sum(g.advance for g in s) * ppu for s in shaped]
        up = self.p.upem
        line_h = up * line_gap * ppu
        asc = self.p.ascent * ppu
        extra = int(overhang * ppu)
        W = int(max(widths + [1]) + 2 * pad + 2 * extra)
        H = int(line_h * (len(lines) - 1) + (self.p.ascent - self.p.descent) * ppu + 2 * pad)
        canvas = np.zeros((H, W), dtype=np.float32)
        for li, s in enumerate(shaped):
            x0 = extra + pad + (W - 2 * pad - 2 * extra - widths[li]) if align == "right" else extra + pad
            base = pad + asc + li * line_h
            for g in s:
                _blit(canvas, g, x0, base, ppu)
        cols = np.nonzero(canvas.max(0) > 0.02)[0]
        if len(cols):
            canvas = canvas[:, max(0, cols[0] - pad):min(W, cols[-1] + pad + 1)]
        return Image.fromarray((255 * (1 - canvas)).astype(np.uint8), "L")
