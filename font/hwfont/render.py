"""Render text with the built font at handwriting scale, Vazirmatn as stack fallback."""

from __future__ import annotations

import io
from functools import lru_cache

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
from PIL import Image

from . import VAZIR_DIR
from .data import HEIGHT, WIDTH
from .shaping import StackRenderer

VAZIR = VAZIR_DIR / "Vazirmatn-Regular.ttf"


@lru_cache(maxsize=4)
def _alef_height(path):
    f = TTFont(str(path))
    gs = f.getGlyphSet()
    name = f.getBestCmap()[0x0627]
    bp = BoundsPen(gs)
    gs[name].draw(bp)
    return bp.bounds[3] / f["head"].unitsPerEm


def renderer(font_path, fallback=VAZIR) -> StackRenderer:
    """Font stack "Heli Matn Hand", Vazirmatn - fallback scaled to the same alef height."""
    fs = _alef_height(font_path) / _alef_height(fallback)
    return StackRenderer(font_path, fallback, fallback_scale=fs)


def render_like_sample(r: StackRenderer, text: str, ppu: float) -> Image.Image:
    """Render on a white canvas the size of the collector canvas (wider if needed)."""
    img = r.render(text, ppu, pad=30)
    W, H = max(WIDTH, img.width + 60), max(HEIGHT, img.height + 60)
    canvas = Image.new("L", (W, H), 255)
    canvas.paste(img, ((W - img.width) // 2, (H - img.height) // 2))
    return canvas


def png_bytes(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.save(b, format="PNG")
    return b.getvalue()
