"""Assemble the OpenType font from chosen glyph geometries.

Only handwritten glyphs go into the font. The cmap is exactly the database
character set plus aliases (charset.py); Vazirmatn is never embedded.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pathops
from fontTools.fontBuilder import FontBuilder

from . import FAMILY, PS_NAME
from .charset import (DIGIT_ALIASES, DUAL_JOINING, EXPECTED_DB_CHARSET, LETTER_ALIASES, RIGHT_JOINING,
                      SPACE_ALIASES, SYMBOLS, TANWIN, TATWEEL, ZERO_WIDTH_ALIASES, ZWNJ,
                      presentation_aliases)
from .outline import GlyphGeom, Params, outline, to_ttglyph

UPM = 1000
FORMS = ("isol", "init", "medi", "fina")


def ascii_id(s: str) -> str:
    return "".join(ch if ord(ch) < 128 else f"uni{ord(ch):04X}" for ch in s)


def gname(text: str, form: str) -> str:
    base = "_".join(f"uni{ord(c):04X}" for c in text)
    return base if form == "isol" else f"{base}.{form}"


def key_split(key):
    text, form = key.rsplit(".", 1)
    return text, form


def required_keys() -> list[str]:
    """Every glyph key the font must contain."""
    keys = []
    for ch in sorted(EXPECTED_DB_CHARSET):
        if ch in DUAL_JOINING:
            keys += [f"{ch}.{f}" for f in FORMS]
        elif ch in RIGHT_JOINING:
            keys += [f"{ch}.isol", f"{ch}.fina"]
        elif ch == "ء" or ch in SYMBOLS:
            keys.append(f"{ch}.isol")
    keys.append(f"{TATWEEL}.medi")
    for lig in ("لا", "لآ", "لأ", "لاً"):
        keys += [f"{lig}.isol", f"{lig}.fina"]
    keys += [f"ا{TANWIN}.isol", f"ا{TANWIN}.fina"]
    return keys


def fill_missing(geoms: dict) -> list[str]:
    """Derive a missing contextual form from a sibling form (logged)."""
    notes = []
    alt = {"isol": ["fina", "init"], "fina": ["isol", "medi"], "init": ["medi", "isol"],
           "medi": ["init", "fina"]}
    for k in required_keys():
        if k in geoms:
            continue
        text, form = key_split(k)
        for a in alt[form]:
            if f"{text}.{a}" in geoms:
                geoms[k] = geoms[f"{text}.{a}"]
                notes.append(f"{k} <- {text}.{a}")
                break
        else:
            notes.append(f"{k} MISSING")
    return notes


def _tanwin_mark(geoms, P):
    """Zero-width tanwin mark: the accessory strokes of the handwritten 'اً'."""
    src = geoms.get(f"ا{TANWIN}.fina") or geoms.get(f"ا{TANWIN}.isol")
    if src is None:
        return None
    body_top = max(np.asarray(src.strokes[0])[:, 1])
    marks = [np.asarray(s) for s in src.strokes[1:] if np.asarray(s)[:, 1].min() > body_top * 0.5]
    if not marks:
        return None
    allp = np.concatenate(marks)
    cx, y0 = (allp[:, 0].min() + allp[:, 0].max()) / 2, allp[:, 1].min()
    return [m - [cx, y0] for m in marks]


def _calt_rules(variant_keys, glyphs):
    """Contextual substitutions generated from the same classes the fast renderer resolves with."""
    from .context import CLASSES, side
    rules = []
    variants_of = {}
    for k in variant_keys:
        base_key, cls = k.split("@")
        text, form = key_split(base_key)
        variants_of.setdefault(gname(text, form), []).append(f"{gname(text, form)}.{cls}")

    def with_variants(names):
        out = []
        for n in names:
            if n in glyphs:
                out.append(n)
                out += [v for v in variants_of.get(n, []) if v in glyphs]
        return out

    for k in variant_keys:
        base_key, cls = k.split("@")
        text, form = key_split(base_key)
        G, V = gname(text, form), f"{gname(text, form)}.{cls}"
        if G not in glyphs or V not in glyphs:
            continue
        if side(form) == "next":
            ctx = [gname(ch, f) for ch in CLASSES[cls] for f in ("medi", "fina")]
            # ligatures formed earlier by rlig (لا, اً, ...) that start with a letter of the class
            prefixes = tuple(f"uni{ord(ch):04X}_" for ch in CLASSES[cls])
            ctx += [n for n in glyphs if n.startswith(prefixes) and not n.startswith(("body.", "mark."))]
            ctx = with_variants(ctx)
            if ctx:
                rules.append(f"  sub {G}' [{' '.join(sorted(set(ctx)))}] by {V};")
        else:
            ctx = with_variants([gname(ch, f) for ch in CLASSES[cls] for f in ("init", "medi")])
            if ctx:
                rules.append(f"  sub [{' '.join(sorted(set(ctx)))}] {G}' by {V};")
    return rules


def build(geoms: dict, P: Params, out_path: Path, version="6.0", woff2=True) -> dict:
    geoms = dict(geoms)
    notes = fill_missing(geoms)
    glyph_order = [".notdef", "space", "uni200C"]
    glyphs, metrics, bounds = {}, {}, {}

    def add(name, path, adv):
        glyphs[name] = to_ttglyph(path)
        if path.area:
            b = path.bounds
            bounds[name] = b
            metrics[name] = (int(round(adv)), int(round(b[0])))
        else:
            metrics[name] = (int(round(adv)), 0)
        if name not in glyph_order:
            glyph_order.append(name)

    nd = pathops.Path()
    nd.moveTo(50, 0); nd.lineTo(450, 0); nd.lineTo(450, 700); nd.lineTo(50, 700); nd.close()
    inner = pathops.Path()
    inner.moveTo(100, 50); inner.lineTo(100, 650); inner.lineTo(400, 650); inner.lineTo(400, 50); inner.close()
    add(".notdef", pathops.op(nd, inner, pathops.PathOp.DIFFERENCE), 500)
    add("space", pathops.Path(), max(P.space_px, 4.0) * P.scale)
    add("uni200C", pathops.Path(), 0)

    from fontTools.pens.ttGlyphPen import TTGlyphPen
    components = {}
    variant_keys = sorted(k for k in geoms if "@" in k)
    for key in required_keys() + variant_keys:
        g: GlyphGeom | None = geoms.get(key)
        if g is None:
            continue
        base_key, cls = (key.split("@") + [None])[:2]
        text, form = key_split(base_key)
        name = "uni0640" if text == TATWEEL else gname(text, form)
        if cls:
            name = f"{name}.{cls}"
        if not getattr(g, "body_id", None):
            add(name, outline(g.strokes, P.pen), g.advance)
            continue
        # composite: shared body component + letter-specific mark component
        bname = "body." + ascii_id(g.body_id)
        if bname not in glyphs:
            add(bname, outline(g.strokes[:g.n_body], P.pen), 0)
        comps = [bname]
        if len(g.strokes) > g.n_body:
            mpath = outline(g.strokes[g.n_body:], P.pen)
            if mpath.area:
                add("mark." + name, mpath, 0)
                comps.append("mark." + name)
        pen = TTGlyphPen(glyphs)
        for cn in comps:
            pen.addComponent(cn, (1, 0, 0, 1, 0, 0))
        glyphs[name] = pen.glyph()
        union = outline(g.strokes, P.pen)
        b = union.bounds
        bounds[name] = b
        metrics[name] = (int(round(g.advance)), int(round(b[0])))
        components[name] = comps
        if name not in glyph_order:
            glyph_order.append(name)

    tan = _tanwin_mark(geoms, P)
    if tan is not None:
        add("uni064B", outline(tan, P.pen), 0)

    # ---- cmap: database characters + aliases
    cmap = {0x20: "space", ord(ZWNJ): "uni200C"}
    for ch in EXPECTED_DB_CHARSET:
        if ch in (" ", ZWNJ):
            continue
        name = f"uni{ord(ch):04X}"
        if name in glyphs:
            cmap[ord(ch)] = name
    for a, t in list(LETTER_ALIASES.items()) + list(DIGIT_ALIASES.items()) + list(SPACE_ALIASES.items()):
        cmap[ord(a)] = cmap[ord(t)]
    for a in ZERO_WIDTH_ALIASES:
        cmap[ord(a)] = "uni200C"
    for a, (text, form) in presentation_aliases().items():
        if text in "لالآلأ" and len(text) == 2:
            name = gname(text, form)
        elif text in RIGHT_JOINING and form in ("init", "medi"):
            continue
        else:
            name = gname(text, form)
        if name in glyphs:
            cmap[ord(a)] = name

    # ---- OpenType features
    fea = ["languagesystem DFLT dflt;", "languagesystem arab dflt;", "languagesystem arab FAR;"]
    for form in ("init", "medi", "fina"):
        subs = []
        for ch in sorted(DUAL_JOINING | RIGHT_JOINING):
            src, dst = f"uni{ord(ch):04X}", gname(ch, form)
            if src in glyphs and dst in glyphs and dst != src:
                subs.append(f"  sub {src} by {dst};")
        fea.append(f"feature {form} {{\n" + "\n".join(subs) + f"\n}} {form};")
    T = "uni064B"
    rl = []
    lam = {"init": "uni0644.init", "medi": "uni0644.medi"}
    for alef in ("ا", "آ", "أ"):
        a = f"uni{ord(alef):04X}.fina"
        lig = gname("ل" + alef, "isol")
        if alef == "ا" and T in glyphs:
            rl.append(f"  sub {lam['init']} {a} {T} by {gname('لا' + TANWIN, 'isol')};")
            rl.append(f"  sub {lam['medi']} {a} {T} by {gname('لا' + TANWIN, 'fina')};")
        rl.append(f"  sub {lam['init']} {a} by {lig};")
        rl.append(f"  sub {lam['medi']} {a} by {gname('ل' + alef, 'fina')};")
    if T in glyphs:
        rl.append(f"  sub uni0627 {T} by {gname('ا' + TANWIN, 'isol')};")
        rl.append(f"  sub uni0627.fina {T} by {gname('ا' + TANWIN, 'fina')};")
    rl = [r for r in rl if all(tok.rstrip(";") in glyphs for tok in r.split()[1:] if tok not in ("by",))]
    fea.append("feature rlig {\n" + "\n".join(rl) + "\n} rlig;")
    calt = _calt_rules(variant_keys, glyphs)
    if calt:
        fea.append("feature calt {\n" + "\n".join(calt) + "\n} calt;")

    parts = lambda n: n.startswith(("body.", "mark."))
    ligs = [n for n in glyph_order if n.count("uni") > 1 and not parts(n)]
    bases = [n for n in glyph_order if n not in ligs and n not in (".notdef", "space", "uni200C", T)
             and n in bounds and not parts(n)]
    if T in glyphs:
        fea.append(f"markClass {T} <anchor 0 0> @TOP;")
        lines = []
        for n in bases + ligs:
            x0, y0, x1, y1 = bounds[n]
            lines.append(f"  pos base {n} <anchor {int((x0 + x1) / 2)} {int(y1 + 60)}> mark @TOP;")
        fea.append("feature mark {\n" + "\n".join(lines) + "\n} mark;")
        fea.append("table GDEF {\n  GlyphClassDef [" + " ".join(bases) + "], [" + " ".join(ligs) +
                   f"], [{T}], ;\n}} GDEF;")

    ys = [b for b in bounds.values()]
    asc = int(max(b[3] for b in ys) + 40)
    desc = int(min(b[1] for b in ys) - 40)

    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=asc, descent=desc)
    fb.setupNameTable({
        "familyName": FAMILY, "styleName": "Regular", "uniqueFontIdentifier": f"{PS_NAME}-{version}",
        "fullName": f"{FAMILY} Regular", "psName": f"{PS_NAME}-Regular", "version": f"Version {version}",
        "description": "Persian handwriting font built from Apple Pencil samples (v1 + v2 collections). "
                       "Contains only handwritten glyphs; use Vazirmatn as fallback in the font stack.",
    })
    fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, sTypoLineGap=0, usWinAscent=asc,
                usWinDescent=-desc, achVendID="HELI", fsType=0,
                ulUnicodeRange1=(1 << 13), ulCodePageRange1=(1 << 6))
    fb.setupPost()
    fb.addOpenTypeFeatures("\n".join(fea))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fb.save(str(out_path))
    if woff2:
        from fontTools.ttLib import TTFont
        f = TTFont(str(out_path))
        f.flavor = "woff2"
        f.save(str(out_path.with_suffix(".woff2")))
    return {"notes": notes, "glyphs": len(glyph_order), "cmap": len(cmap), "ascent": asc, "descent": desc,
            "composites": len(components), "shared_bodies": len({c[0] for c in components.values()})}
