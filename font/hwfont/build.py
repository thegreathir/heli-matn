"""Assemble the OpenType font from chosen glyph geometries + Vazirmatn fallback."""

from __future__ import annotations

import unicodedata
from pathlib import Path

import numpy as np
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from . import FAMILY, PS_NAME, VAZIR_DIR
from .outline import GlyphGeom, Params, outline, to_ttglyph

UPM = 1000
FORMS = ("isol", "init", "medi", "fina")
TANWIN = "\u064b"
ALIASES = {"\u064a": "\u06cc", "\u0649": "\u06cc", "\u0643": "\u06a9"}  # ي ى ك
RIGHT_JOINING = set("اآأإدذرزژوؤ")

# Code points that come from Vazirmatn (never handwritten)
FALLBACK_RANGES = [(0x21, 0x7E), (0xA0, 0xFF), (0x06F0, 0x06F9), (0x0660, 0x0669), (0x2010, 0x2027),
                   (0x2030, 0x203A), (0x20AC, 0x20AC), (0x2212, 0x2212)]
FALLBACK_EXTRA = [0x060C, 0x061B, 0x061F, 0x066A, 0x066B, 0x066C, 0x00AB, 0x00BB, 0x06D4]


def gname(text: str, form: str) -> str:
    base = "_".join(f"uni{ord(c):04X}" for c in text)
    return base if (form == "isol" and len(text) == 1) else f"{base}.{form}"


def key_split(key):
    text, form = key.rsplit(".", 1)
    return text, form


def _fill_missing(geoms: dict) -> list[str]:
    """Ensure every needed form exists; derive from siblings when missing."""
    notes = []
    letters = {key_split(k)[0] for k in geoms if len(key_split(k)[0]) == 1}
    for ch in sorted(letters):
        forms = ("isol", "fina") if ch in RIGHT_JOINING or ch == "ء" else FORMS
        if ch == "ء":
            forms = ("isol",)
        for f in forms:
            k = f"{ch}.{f}"
            if k in geoms:
                continue
            for alt in {"isol": ["fina", "init"], "fina": ["isol", "medi"], "init": ["medi", "isol"],
                        "medi": ["init", "fina"]}[f]:
                if f"{ch}.{alt}" in geoms:
                    geoms[k] = geoms[f"{ch}.{alt}"]
                    notes.append(f"{k} <- {ch}.{alt}")
                    break
    return notes


def _vazir_weight(target_stem_units):
    """Pick the Vazirmatn weight whose alef stem (scaled to our UPM) is closest."""
    best = None
    for w in ("Thin", "ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold"):
        p = VAZIR_DIR / f"Vazirmatn-{w}.ttf"
        f = TTFont(p)
        gs = f.getGlyphSet()
        bp = BoundsPen(gs)
        gs["uni0627"].draw(bp)
        x0, y0, x1, y1 = bp.bounds
        upm = f["head"].unitsPerEm
        best = min(best or (1e9, None), (abs((x1 - x0) / upm - target_stem_units), (w, p, y1 / upm)),
                   key=lambda t: t[0])
    return best[1]


def build(geoms: dict, P: Params, out_path: Path, alef_height_units: float, version="1.0",
          space_px=22.0) -> dict:
    geoms = dict(geoms)
    notes = _fill_missing(geoms)
    glyph_order = [".notdef", "space", "uni200C", "uni0640"]
    glyphs, metrics = {}, {}
    ybounds = []

    def add(name, path, adv, lsb_from_bounds=True):
        g = to_ttglyph(path)
        glyphs[name] = g
        b = path.bounds if path.area else (0, 0, 0, 0)
        metrics[name] = (int(round(adv)), int(round(b[0])) if path.area else 0)
        if path.area:
            ybounds.append((b[1], b[3]))
        if name not in glyph_order:
            glyph_order.append(name)

    import pathops
    empty = pathops.Path()
    # .notdef: simple box
    nd = pathops.Path()
    for (a, b, c, d) in [((50, 0), (450, 0), (450, 700), (50, 700))]:
        nd.moveTo(*a); nd.lineTo(*b); nd.lineTo(*c); nd.lineTo(*d); nd.close()
    inner = pathops.Path()
    inner.moveTo(100, 50); inner.lineTo(100, 650); inner.lineTo(400, 650); inner.lineTo(400, 50); inner.close()
    nd = pathops.op(nd, inner, pathops.PathOp.DIFFERENCE)
    add(".notdef", nd, 500)
    add("space", empty, space_px * P.scale)
    add("uni200C", empty, 0)
    # tatweel: baseline stroke
    tw = outline([np.array([[0.0, 0.0], [10 * P.scale, 0.0]])], P.pen)
    add("uni0640", tw, 10 * P.scale)

    cmap = {0x20: "space", 0x200C: "uni200C", 0x0640: "uni0640", 0xA0: "space"}
    for key, g in sorted(geoms.items()):
        text, form = key_split(key)
        name = gname(text, form)
        add(name, outline(g.strokes, P.pen), g.advance)
        if len(text) == 1 and form == "isol":
            cmap[ord(text)] = name
    # standalone tanwin mark (zero width, drawn above the preceding glyph)
    tan_src = next((g for k, g in geoms.items() if k.startswith("ا" + TANWIN)), None)
    if tan_src is not None:
        small = [s for s in tan_src.strokes if np.ptp(np.asarray(s), axis=0).max() < 25 * P.scale
                 and np.asarray(s)[:, 1].mean() > 0.5 * alef_height_units]
        if small:
            pts = np.concatenate(small)
            sh = [np.asarray(s) - [pts[:, 0].max() + 0.1 * UPM, 0] for s in small]
            add("uni064B", outline(sh, P.pen), 0)
            cmap[0x064B] = "uni064B"
    for a, b in ALIASES.items():
        if ord(b) in cmap:
            cmap[ord(a)] = cmap[ord(b)]

    # ---- Vazirmatn fallback -------------------------------------------------
    w, vpath, vz_alef = _vazir_weight(P.pen / UPM)
    vz = TTFont(vpath)
    vupm = vz["head"].unitsPerEm
    k = alef_height_units / (vz_alef * vupm)          # scale Vazirmatn units -> ours
    vcmap = vz.getBestCmap()
    vgs = vz.getGlyphSet()
    wanted = set(FALLBACK_EXTRA)
    for a, b in FALLBACK_RANGES:
        wanted.update(range(a, b + 1))
    fallback = []
    for cp in sorted(wanted):
        if cp in cmap or cp not in vcmap:
            continue
        src = vcmap[cp]
        name = "vz." + src
        if name not in glyphs:
            rec = DecomposingRecordingPen(vgs)
            vgs[src].draw(rec)
            pen = TTGlyphPen(None)
            rec.replay(TransformPen(pen, (k, 0, 0, k, 0, 0)))
            glyphs[name] = pen.glyph()
            bp = BoundsPen(None)
            rec.replay(TransformPen(bp, (k, 0, 0, k, 0, 0)))
            lsb = int(round(bp.bounds[0])) if bp.bounds else 0
            if bp.bounds:
                ybounds.append((bp.bounds[1], bp.bounds[3]))
            metrics[name] = (int(round(vgs[src].width * k)), lsb)
            glyph_order.append(name)
        cmap[cp] = name
        fallback.append(cp)

    # ---- OpenType features ---------------------------------------------------
    fea = ["languagesystem DFLT dflt;", "languagesystem arab dflt;"]
    for form in ("init", "medi", "fina"):
        subs = []
        for key in sorted(geoms):
            text, f = key_split(key)
            if f == form and len(text) == 1:
                subs.append(f"  sub {gname(text, 'isol')} by {gname(text, form)};")
        fea.append(f"feature {form} {{\n" + "\n".join(subs) + f"\n}} {form};")
    rl = []
    for key in sorted(geoms, key=lambda k: -len(key_split(k)[0])):
        text, f = key_split(key)
        if len(text) < 2:
            continue
        chars = list(text)
        if chars[0] == "ل" and chars[1] in "اآأ":
            lam = [gname("ل", "init"), gname("ل", "medi")] if f == "isol" else [gname("ل", "medi")]
            lam = [gname("ل", "init")] if f == "isol" else [gname("ل", "medi")]
            alef = gname(chars[1], "fina")
            rest = " ".join(f"uni{ord(c):04X}" for c in chars[2:])
            seq = f"{lam[0]} {alef}" + (f" {rest}" if rest else "")
            rl.append(f"  sub {seq} by {gname(text, f)};")
        elif chars[1] == TANWIN and "uni064B" in glyphs:
            first = gname(chars[0], f)
            rl.append(f"  sub {first} uni064B by {gname(text, f)};")
    if rl:
        fea.append("feature rlig {\n" + "\n".join(rl) + "\n} rlig;")
    marks = ["uni064B"] if "uni064B" in glyphs else []
    bases = [g for g in glyph_order if g not in marks]
    fea.append("table GDEF {\n  GlyphClassDef [" + " ".join(bases) + "], , [" + " ".join(marks) + "], ;\n} GDEF;")

    # ---- Assemble -----------------------------------------------------------
    ymax = int(max(b[1] for b in ybounds))
    ymin = int(min(b[0] for b in ybounds))
    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    asc, desc = max(ymax, 900), min(ymin, -400)
    fb.setupHorizontalHeader(ascent=asc, descent=desc)
    fb.setupNameTable({
        "familyName": FAMILY, "styleName": "Regular",
        "uniqueFontIdentifier": f"{PS_NAME}-Regular-{version}",
        "fullName": f"{FAMILY} Regular", "psName": f"{PS_NAME}-Regular",
        "version": f"Version {version}",
        "licenseDescription": ("Handwritten Persian glyphs harvested from the Heli Matn collection. "
                               "Latin, digits and punctuation from Vazirmatn (c) Saber Rastikerdar, "
                               "SIL Open Font License 1.1."),
        "licenseInfoURL": "https://openfontlicense.org",
    })
    fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, sTypoLineGap=0, usWinAscent=asc,
                usWinDescent=-desc, achVendID="HELI", fsType=0,
                ulUnicodeRange1=(1 << 0) | (1 << 13), ulCodePageRange1=(1 << 0) | (1 << 6))
    fb.setupPost()
    fb.addOpenTypeFeatures("\n".join(fea))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fb.save(str(out_path))
    return {"notes": notes, "fallback_weight": w, "fallback_count": len(fallback),
            "glyphs": len(glyph_order), "ascent": asc, "descent": desc}
