"""HarfBuzz shaping + FreeType rasterization for any font file."""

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
    cluster: int
    x: float      # pen x of glyph origin (font units, visual left-to-right)
    advance: float
    x_offset: float
    y_offset: float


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
        tt.close()
        self.ft = freetype.Face(self.path)

    def shape(self, text, features=None, direction=None) -> list[ShapedGlyph]:
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        if direction:
            buf.direction = direction
        hb.shape(self.hbfont, buf, features or {})
        out, x = [], 0.0
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            out.append(ShapedGlyph(info.codepoint, self.order[info.codepoint], info.cluster, x,
                                   pos.x_advance, pos.x_offset, pos.y_offset))
            x += pos.x_advance
        return out

    def shape_line(self, text) -> list[ShapedGlyph]:
        """Shape an RTL paragraph line with embedded LTR runs (Latin letters, digits)."""
        out, x = [], 0.0
        for seg, d in reversed(bidi_runs(text)):  # RTL paragraph: first logical run is rightmost
            run = self.shape(seg, direction=d)
            for g in run:
                g.x += x
                out.append(g)
            x += sum(g.advance for g in run)
        return out

    def width(self, text):
        g = self.shape(text)
        return sum(s.advance for s in g)

    def render(self, text, px_per_unit, pad=20, line_gap=1.6, max_width_units=None) -> Image.Image:
        """Render (possibly multi-line) text black on white. Returns grayscale image."""
        lines = text.split("\n")
        size_px = self.upem * px_per_unit
        self.ft.set_char_size(int(round(size_px * 64)))
        shaped = [self.shape_line(l) for l in lines]
        widths = [sum(g.advance for g in s) * px_per_unit for s in shaped]
        line_h = self.upem * line_gap * px_per_unit
        asc = self.ascent * px_per_unit
        W = int(max(widths + [1]) + 2 * pad)
        H = int(line_h * (len(lines) - 1) + (self.ascent - self.descent) * px_per_unit + 2 * pad)
        canvas = np.zeros((H, W), dtype=np.float32)
        for li, s in enumerate(shaped):
            # Right-align RTL lines
            x0 = pad + (W - 2 * pad - widths[li])
            base = pad + asc + li * line_h
            for g in s:
                self.ft.load_glyph(g.gid, freetype.FT_LOAD_DEFAULT | freetype.FT_LOAD_NO_HINTING)
                self.ft.glyph.render(freetype.FT_RENDER_MODE_NORMAL)
                bm = self.ft.glyph.bitmap
                if bm.width == 0 or bm.rows == 0:
                    continue
                arr = np.array(bm.buffer, dtype=np.float32).reshape(bm.rows, bm.pitch)[:, :bm.width] / 255.0
                gx = int(round(x0 + (g.x + g.x_offset) * px_per_unit)) + self.ft.glyph.bitmap_left
                gy = int(round(base - g.y_offset * px_per_unit)) - self.ft.glyph.bitmap_top
                ys, xs = slice(max(0, gy), min(H, gy + bm.rows)), slice(max(0, gx), min(W, gx + bm.width))
                sub = arr[ys.start - gy:ys.stop - gy, xs.start - gx:xs.stop - gx]
                canvas[ys, xs] = np.maximum(canvas[ys, xs], sub)
        return Image.fromarray((255 * (1 - canvas)).astype(np.uint8), "L")


@lru_cache(maxsize=8)
def shaper(path) -> Shaper:
    return Shaper(path)


def _is_ltr(ch):
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ch.isdigit() or ("\u00c0" <= ch <= "\u024f")


def _is_rtl(ch):
    return ("\u0590" <= ch <= "\u08ff" and not ch.isdigit()) or ("\ufb50" <= ch <= "\ufeff")


def bidi_runs(text):
    """Split an RTL-paragraph line into (segment, 'ltr'|'rtl') runs in logical order.

    Digits (Latin or Persian) and Latin letters are LTR. Neutrals between two LTR
    characters (the '.' in '3.5', the space in 'iPad Pro') join the LTR run.
    """
    n = len(text)
    kind = ["L" if _is_ltr(ch) else "R" if _is_rtl(ch) else "N" for ch in text]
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
    for ch, k in zip(text, kind):
        d = "ltr" if k == "L" else "rtl"
        if runs and runs[-1][1] == d:
            runs[-1][0] += ch
        else:
            runs.append([ch, d])
    return [(s, d) for s, d in runs]
