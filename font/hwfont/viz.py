"""Debug visualizations for segmentation and glyph candidates."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from . import VAZIR_DIR

COLS = [(220, 30, 30), (30, 140, 30), (30, 60, 220), (200, 120, 0), (160, 0, 160), (0, 150, 150),
        (120, 120, 0), (255, 0, 128), (90, 60, 30), (0, 200, 90), (100, 100, 255), (0, 0, 0)]


def label_font(size=18):
    return ImageFont.truetype(str(VAZIR_DIR / "Vazirmatn-Regular.ttf"), size)


def draw_segmentation(sample, cands, scale=2.0):
    import numpy as np
    allp = np.concatenate([s for c in cands for s in c.strokes])
    x0, y0 = allp.min(0) - 20
    x1, y1 = allp.max(0) + 20
    W, H = int((x1 - x0) * scale), int((y1 - y0) * scale) + 30
    im = Image.new("RGB", (max(W, 260), H), "white")
    d = ImageDraw.Draw(im)
    by = (cands[0].baseline - y0) * scale
    d.line([(0, by), (im.width, by)], fill=(210, 210, 210))
    for ci, c in enumerate(cands):
        col = COLS[ci % len(COLS)]
        for s in c.strokes:
            pts = [((p[0] - x0) * scale, (p[1] - y0) * scale) for p in s]
            if len(pts) > 1:
                d.line(pts, fill=col, width=4)
            else:
                d.ellipse([pts[0][0] - 3, pts[0][1] - 3, pts[0][0] + 3, pts[0][1] + 3], fill=col)
        for jp, mk in ((c.entry, "E"), (c.exit, "X")):
            if jp is not None:
                px, py = (jp[0] - x0) * scale, (jp[1] - y0) * scale
                d.ellipse([px - 5, py - 5, px + 5, py + 5], outline=(0, 0, 0), width=2)
    f = label_font(16)
    d.text((4, H - 26), f"#{sample.id} " + " ".join(c.key for c in cands) + f"  q={cands[0].quality:.2f}",
           fill=(0, 0, 0), font=f)
    return im


def stack(tiles, cols=2, bg="white"):
    tiles = list(tiles)
    W = max(t.width for t in tiles)
    heights = [0] * cols
    pos = []
    for t in tiles:
        c = heights.index(min(heights))
        pos.append((c * W, heights[c]))
        heights[c] += t.height + 6
    sheet = Image.new("RGB", (W * cols, max(heights)), bg)
    for t, p in zip(tiles, pos):
        sheet.paste(t, p)
    return sheet


def draw_geom(g, scale_units, cell=(140, 170), label=""):
    """Draw one GlyphGeom (font units) into a cell with baseline and advance marks."""
    W, H = cell
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    s = scale_units
    ox, oy = W - 25, int(H * 0.62)
    left = ox - g.advance * s
    d.line([(0, oy), (W, oy)], fill=(200, 220, 255))
    d.line([(left, 10), (left, H - 25)], fill=(255, 200, 200))
    d.line([(ox, 10), (ox, H - 25)], fill=(255, 200, 200))
    for st in g.strokes:
        pts = [(left + p[0] * s, oy - p[1] * s) for p in st]
        if len(pts) > 1:
            d.line(pts, fill=(0, 0, 0), width=3)
        else:
            d.ellipse([pts[0][0] - 2, pts[0][1] - 2, pts[0][0] + 2, pts[0][1] + 2], fill=(0, 0, 0))
    d.text((3, H - 20), label, fill=(0, 0, 160), font=label_font(12))
    return im


def candidate_grid(ranked, keys, P, n=8, scale_units=None):
    from .outline import candidate_geometry
    s = scale_units or 0.9 / P.scale
    rows = []
    for k in keys:
        cells = [draw_geom(candidate_geometry(c, P), s, label=f"{k} #{c.sample_id} q={c.quality:.1f}")
                 for c in ranked[k][:n]]
        row = Image.new("RGB", (sum(c.width for c in cells), cells[0].height), "white")
        x = 0
        for c in cells:
            row.paste(c, (x, 0))
            x += c.width
        rows.append(row)
    return stack(rows, cols=1)
