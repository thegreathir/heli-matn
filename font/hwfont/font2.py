"""Round 4: read the handwriting by body shape (rasm); dots, hamza and tanwin are separate marks.

* Letters share a body only when they differ by detached marks (dots, hamza, tanwin).
  ک and گ have their own bodies (slash / hook inside the body), and so do آ and لآ
  (this writer draws madda as a large stroke that merges into the body).
* Whole joined runs of letters are harvested as body n-grams, keyed by their sequence of
  body groups and pooled across spellings (a handwritten تب serves بپ, نب, ثب ...).
* One resolver drives both the fast renderer (used for selection) and the generated
  OpenType features, so the font and the optimisation cannot drift apart.

Font architecture (all standard Arabic OpenType):
  init/medi/fina  letter -> contextual letter glyph
  rlig  DECOMP    contextual letter glyph -> body (+ mark)        [multiple substitution]
        LAMALEF   body.ل + body.ALEF -> lam-alef ligature body    [IgnoreMarks]
        NGRAM     body sequence -> harvested n-gram body          [IgnoreMarks, longest first]
  calt            single bodies -> contextual variants             [IgnoreMarks]
  mark            mark-to-base / mark-to-ligature anchors per letter component
"""

from __future__ import annotations

import copy
import os
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .anatomy import _cloud, chamfer, medoid_order, rank, split_body_marks, teeth, _has_loop
from .context import CLASS_OF, CLASSES, side
from .outline import GlyphGeom, Params, candidate_geometry
from .segment import Candidate
from .units import ABOVE, BELOW, build_units

TANWIN = "\u064b"
OWN_STROKE = set("کگآ")  # strokes that are part of the letter body, never marks
GROUP_DEFS = [
    ("BEH", "بپتثنیئ", ("init", "medi")),
    ("BEHF", "بپتث", ("fina", "isol")),
    ("YEH", "یئ", ("fina", "isol")),
    ("JIM", "جچحخ", ("init", "medi", "fina", "isol")),
    ("DAL", "دذ", ("fina", "isol")),
    ("RA", "رزژ", ("fina", "isol")),
    ("SIN", "سش", ("init", "medi", "fina", "isol")),
    ("SAD", "صض", ("init", "medi", "fina", "isol")),
    ("TA", "طظ", ("init", "medi", "fina", "isol")),
    ("AIN", "عغ", ("init", "medi", "fina", "isol")),
    ("FEH", "فق", ("init", "medi")),
    ("WAW", "وؤ", ("fina", "isol")),
]
MULTI = {"ALEF": ["ا", "أ", "ا" + TANWIN], "LAMALEF": ["لا", "لأ", "لا" + TANWIN]}
MULTI_FORMS = ("fina", "isol")
MAX_N = 5


def ascii_id(s: str) -> str:
    return "".join(ch if ord(ch) < 128 else f"uni{ord(ch):04X}" for ch in s)


def gname(text: str, form: str) -> str:
    base = "_".join(f"uni{ord(c):04X}" for c in text)
    return base if form == "isol" else f"{base}.{form}"


def group_of(key: str) -> str:
    text, form = key.rsplit(".", 1)
    for name, members, forms in GROUP_DEFS:
        if len(text) == 1 and text in members and form in forms:
            return f"{name}.{form}"
    for name, members in MULTI.items():
        if text in members and form in MULTI_FORMS:
            return f"{name}.{form}"
    return f"{text}.{form}"


def is_lamalef(text: str) -> bool:
    return len(text) >= 2 and text[0] == "ل" and text[1] in "اأآ"


def expected_marks(key: str) -> dict:
    text, form = key.rsplit(".", 1)
    ch = text[1] if is_lamalef(text) else text[0]
    above = ABOVE.get(ch, 0) > 0
    below = BELOW.get(ch, 0) > 0 or (ch == "ی" and form in ("init", "medi"))
    if ch in OWN_STROKE:
        above = below = False
    return {"above": above, "below": below}


def split4(c, alef_px=22.7):
    """Body / mark split of the revised rule: ک گ آ strokes are body, only dots / hamza / tanwin are marks."""
    text = c.key.rsplit(".", 1)[0]
    body, marks = split_body_marks(c, alef_px)
    if set(text) & OWN_STROKE:
        return sorted(body + marks["above"] + marks["below"]), {"above": [], "below": []}
    return body, marks


def _all_body(c, alef_px=22.7):
    return list(range(len(c.strokes))), {"above": [], "below": []}


def anchors(strokes):
    pts = np.concatenate(strokes)
    cx = (pts[:, 0].min() + pts[:, 0].max()) / 2
    return {"above": np.array([cx, pts[:, 1].max()]), "below": np.array([cx, min(pts[:, 1].min(), 0.0)])}


@dataclass
class Body:
    id: str
    strokes: list
    advance: int
    comps: list                   # per letter component: {"above": xy, "below": xy}
    groups: tuple
    source: str = ""
    info: dict = field(default_factory=dict)


@dataclass
class Mark:
    name: str                     # glyph name (mark.<letter glyph> or uni064B)
    kind: str                     # above | below
    strokes: list                 # relative to the attachment anchor
    info: dict = field(default_factory=dict)


@dataclass
class Model:
    P: Params
    bodies: dict = field(default_factory=dict)     # id -> Body
    single: dict = field(default_factory=dict)     # group -> body id
    variants: dict = field(default_factory=dict)   # (group, class) -> body id
    contexts: list = field(default_factory=list)  # (previous edge, target id, next edge, alternate id)
    ngrams: dict = field(default_factory=dict)     # tuple(groups) -> body id
    marks: dict = field(default_factory=dict)      # mark glyph name -> Mark
    other: dict = field(default_factory=dict)      # symbol / kashida key -> GlyphGeom
    report: dict = field(default_factory=dict)
    priority: set = field(default_factory=set)  # pairs consumed before the ordinary n-grams
    overhang: dict = field(default_factory=dict)  # three successive bodies or a space between two
    offsets: dict = field(default_factory=dict)  # local mark shifts at a closed edge
    gaps: dict = field(default_factory=dict)  # (preceding body, following body) -> advance


# ---------------------------------------------------------------- harvesting helpers
def _body_geom(c, P, alef_px):
    g = candidate_geometry(c, P)
    body, marks = split4(c, alef_px)
    bs = [g.strokes[i] for i in body if i < len(g.strokes)]
    ms = {k: [g.strokes[i] for i in v if i < len(g.strokes)] for k, v in marks.items()}
    return g, bs, ms


def choose_mark(cands, P, kind, alef_px, seed=0):
    """Typical mark shape (centred) and median offset of its centroid from the body anchor."""
    items = []
    for c in cands:
        _, bs, ms = _body_geom(c, P, alef_px)
        m = ms[kind]
        if not m or not bs:
            continue
        pts = np.concatenate(m)
        ctr = pts.mean(0)
        items.append((len(m), [s - ctr for s in m], ctr - anchors(bs)[kind]))
    if not items:
        return None
    modal = Counter(n for n, _, _ in items).most_common(1)[0][0]
    pool = [it for it in items if it[0] == modal]
    off = np.median(np.array([it[2] for it in items]), axis=0)
    if len(pool) > 120:
        pool = random.Random(seed).sample(pool, 120)
    order, _ = medoid_order([_cloud(it[1], step=0.5 * P.scale) for it in pool])
    return [s + off for s in pool[order[0]][1]], off, {"n": len(items), "modal_strokes": modal}


def single_body(c, P, alef_px, bid, groups):
    g, bs, _ = _body_geom(c, P, alef_px)
    a = anchors(bs)
    return Body(bid, bs, g.advance, [a], groups, c.sample, {"key": c.key})


def by_sample(allc):
    out = defaultdict(list)
    for cs in allc.values():
        for c in cs:
            out[c.sample].append(c)
    for v in out.values():
        v.sort(key=lambda c: c.info["unit"])
    return out


def ngram_instances(allc, max_n=MAX_N):
    """{tuple(groups): [list of unit candidates]} for every run of >= 2 joined letters (no lam-alef, kashida)."""
    inst = defaultdict(list)
    for sample, cs in by_sample(allc).items():
        comps = defaultdict(list)
        for c in cs:
            comps[c.info["comp"]].append(c)
        for run_all in comps.values():
            runs, cur = [], []
            for c in run_all:
                text = c.key.rsplit(".", 1)[0]
                if c.info.get("kind") != "letter" or is_lamalef(text):
                    if len(cur) >= 2:
                        runs.append(cur)
                    cur = []
                else:
                    cur.append(c)
            if len(cur) >= 2:
                runs.append(cur)
            for run in runs:
                for a in range(len(run)):
                    for b in range(a + 2, min(len(run), a + max_n) + 1):
                        inst[tuple(group_of(c.key) for c in run[a:b])].append(run[a:b])
    return inst


def ngram_pseudo(cands, alef_px):
    """One pseudo-candidate (body strokes only) for a run of unit candidates, plus per-unit stroke ranges."""
    parts, rest, owner_p, owner_r = [], [], [], []
    for ui, c in enumerate(cands):
        body, _ = split4(c, alef_px)
        n = c.info.get("n_parts", 1)
        for i in body:
            if i < n:
                parts.append(c.strokes[i])
                owner_p.append(ui)
            else:
                rest.append(c.strokes[i])
                owner_r.append(ui)
    first, last = cands[0], cands[-1]
    info = {"n_parts": len(parts), "kind": "letter", "owner": owner_p + owner_r,
            "unit_penalty": float(sum(c.info.get("unit_penalty", 0) for c in cands)),
            "sig": tuple(s for c in cands for s in (teeth(c), _has_loop(c.main), len(split4(c, alef_px)[0])))}
    main = np.concatenate([c.main for c in cands])
    return Candidate(first.key, first.sample, first.text, parts + rest, main, first.entry, last.exit,
                     first.baseline, float(sum(c.quality for c in cands)), info)


def ngram_body(pseudo, cands, P, bid, groups):
    g = candidate_geometry(pseudo, P, key_l=cands[-1].key, key_r=cands[0].key)
    owner = pseudo.info["owner"]
    comps = []
    for ui in range(len(cands)):
        ss = [g.strokes[i] for i, o in enumerate(owner) if o == ui and i < len(g.strokes)]
        comps.append(anchors(ss) if ss else anchors(g.strokes))
    return Body(bid, list(g.strokes), g.advance, comps, groups, pseudo.sample,
                {"spelling": "".join(c.key.rsplit(".", 1)[0] for c in cands)})


# ---------------------------------------------------------------- model
def make_model(lib, P, cfg) -> Model:
    alef_px = lib["alef_px"]
    allc = lib["all"]
    M = Model(P)
    rep = M.report
    groups = defaultdict(list)
    for key in allc:
        groups[group_of(key)].append(key)
    symbol_like = lambda g: allc[groups[g][0]][0].info.get("kind") in ("symbol", "kashida")
    body_choice = cfg.get("body_choice") or {}
    ranked_groups = {}
    for g, keys in groups.items():
        if symbol_like(g):
            for k in keys:
                M.other[k] = candidate_geometry(lib["ranked"][k][0], P)
            continue
        pool = [c for k in keys for c in allc[k]]
        ranked, r = rank(pool, lambda c: candidate_geometry(c, P).strokes, alef_px=alef_px, splitter=split4)
        ranked_groups[g] = ranked
        c = ranked[min(body_choice.get(g, 0), len(ranked) - 1)]
        bid = "body." + ascii_id(g)
        M.bodies[bid] = single_body(c, P, alef_px, bid, (g,))
        M.single[g] = bid
        rep.setdefault("groups", {})[g] = {"members": keys, "pool": len(pool), "kept": len(ranked),
                                           "chosen": c.key, "sample": c.sample, "modal": r["modal"]}
    # lam-alef ligature bodies: 2 components (lam, alef)
    for g in list(M.single):
        if g.startswith(("LAMALEF.", "لآ.")):
            b = M.bodies[M.single[g]]
            b.comps = [b.comps[0], dict(b.comps[0])]
    # marks
    for key, cands in allc.items():
        text, form = key.rsplit(".", 1)
        if is_lamalef(text) or TANWIN in text or group_of(key) not in M.single:
            continue
        exp = expected_marks(key)
        for kind in ("above", "below"):
            if exp[kind]:
                mk = choose_mark(cands, P, kind, alef_px)
                if mk:
                    name = "mark." + gname(text, form)
                    M.marks[name] = Mark(name, kind, mk[0], {**mk[2], "offset": mk[1].tolist()})
    tan = [c for k in ("ا" + TANWIN + ".fina", "ا" + TANWIN + ".isol") for c in allc.get(k, [])]
    mk = choose_mark(tan, P, "above", alef_px)
    if mk:
        M.marks["uni064B"] = Mark("uni064B", "above", mk[0], {**mk[2], "offset": mk[1].tolist()})
    # hamza / tanwin position on the alef part of lam-alef: measured on لأ samples
    for form in ("fina", "isol"):
        g = f"LAMALEF.{form}"
        if g not in M.single or f"mark.{gname('أ', 'fina')}" not in M.marks:
            continue
        la = allc.get(f"لأ.{form}", []) or allc.get("لأ.fina", [])
        mk = choose_mark(la, P, "above", alef_px)
        if mk:
            off_alef = np.array(M.marks[f"mark.{gname('أ', 'fina')}"].info["offset"])
            b = M.bodies[M.single[g]]
            b.comps[1] = {"above": b.comps[0]["above"] + mk[1] - off_alef, "below": b.comps[0]["below"]}
    # body n-grams
    k_min = cfg.get("ngram_min", 0)
    if k_min:
        from multiprocessing import Pool
        inst = ngram_instances(allc, cfg.get("ngram_max_n", MAX_N))
        ng_choice = cfg.get("ngram_choice") or {}
        jobs = [(key, runs, P, alef_px, ng_choice.get("|".join(key), 0), cfg.get("ngram_pool", 80))
                for key, runs in sorted(inst.items(), key=lambda t: (-len(t[0]), t[0]))
                if len(runs) >= k_min and all(g in M.single for g in key)]
        with Pool(min(28, os.cpu_count() or 1)) as pool:
            res = pool.map(_ngram_job, jobs, chunksize=2)
        for n, (key, body, info) in enumerate(res, start=1):
            bid = f"ng.{n:04d}"
            body.id = bid
            M.bodies[bid] = body
            M.ngrams[key] = bid
            rep.setdefault("ngrams", {})["|".join(key)] = {"id": bid, **info}
    # contextual variants of single bodies
    for (g, cls) in [tuple(v) for v in (cfg.get("variants") or [])]:
        if g not in ranked_groups:
            continue
        cands = [c for k in groups[g] for c in allc[k]]
        s = side(g.rsplit(".", 1)[1])
        cc = [c for c in cands if s and CLASS_OF.get((c.info.get(s) or " ")[0]) == cls]
        if len(cc) < 3:
            continue
        ranked, _ = rank(cc, lambda c: candidate_geometry(c, P).strokes, alef_px=alef_px, splitter=split4)
        bid = f"body.{ascii_id(g)}.{cls}"
        M.bodies[bid] = single_body(ranked[0], P, alef_px, bid, (g,))
        M.variants[(g, cls)] = bid
    if cfg.get("review"):
        from .curate import revise
        revise(M, lib, cfg["review"], cfg.get("refinement"))
    return M


def _ngram_job(args):
    key, runs, P, alef_px, choice, max_pool = args
    pseudos = [ngram_pseudo(r, alef_px) for r in runs]
    ranked, _ = rank(pseudos, lambda c: candidate_geometry(c, P).strokes, alef_px=alef_px,
                     splitter=_all_body, sig_fn=lambda c: c.info["sig"], max_pool=max_pool)
    pick = ranked[min(choice, len(ranked) - 1)]
    run = runs[next(i for i, q in enumerate(pseudos) if q is pick)]
    body = ngram_body(pick, run, P, "", key)
    info = {"instances": len(runs), "kept": len(ranked), "spelling": body.info["spelling"], "sample": pick.sample,
            "spellings": dict(Counter("".join(c.key.rsplit(".", 1)[0] for c in r) for r in runs))}
    return key, body, info


# ---------------------------------------------------------------- resolver
def unit_marks(u):
    """[(mark glyph name, component index)] for a unit, in the font's decomposition order."""
    text, form = u.text, u.form
    out = []
    if is_lamalef(text):
        alef = text[1]
        if expected_marks(f"{alef}.fina")["above"]:
            out.append(("mark." + gname(alef, "fina"), 1))
        if TANWIN in text:
            out.append(("uni064B", 1))
        return out
    base = text.replace(TANWIN, "")
    exp = expected_marks(f"{base}.{form}")
    for kind in ("above", "below"):
        if exp[kind]:
            out.append(("mark." + gname(base, form), 0))
    if TANWIN in text:
        out.append(("uni064B", 0))
    return out


def unit_group(u):
    return group_of(f"{u.text.replace(TANWIN, '') if not is_lamalef(u.text) else u.text}.{u.form}")


def tokens(text, M: Model):
    """Resolve text into glyph tokens: dict(id, units, kind). Mirrors the OpenType features exactly."""
    units = build_units(text)
    comps = defaultdict(list)
    for i, u in enumerate(units):
        comps[u.comp].append(i)
    out = []
    for comp in sorted(comps):
        idx = comps[comp]
        # Reserve required pairs before even a longer prefix can absorb them.
        reserved = {}
        if M.priority:
            for j in range(len(idx) - 1):
                pair = tuple(unit_group(units[k]) for k in idx[j:j + 2])
                if pair in M.priority:
                    reserved[j] = M.ngrams[pair]
        toks = []
        i = 0
        while i < len(idx):
            u = units[idx[i]]
            if u.kind != "letter":
                toks.append({"id": u.key, "units": [idx[i]], "kind": "other"})
                i += 1
                continue
            if i in reserved:
                toks.append({"id": reserved[i], "units": idx[i:i + 2], "kind": "body"})
                i += 2
                continue
            done = False
            if not is_lamalef(u.text):
                for L in range(min(MAX_N, len(idx) - i), 1, -1):
                    run = [units[j] for j in idx[i:i + L]]
                    if any(r.kind != "letter" or is_lamalef(r.text) for r in run):
                        continue
                    key = tuple(unit_group(r) for r in run)
                    if key in M.ngrams and not any(j in reserved for j in range(i + 1, i + L)):
                        toks.append({"id": M.ngrams[key], "units": idx[i:i + L], "kind": "body"})
                        i += L
                        done = True
                        break
            if not done:
                g = unit_group(u)
                toks.append({"id": M.single.get(g), "units": [idx[i]], "kind": "single", "group": g})
                i += 1
        # contextual variants for remaining singles
        for t, tok in enumerate(toks):
            if tok["kind"] != "single":
                continue
            s = side(tok["group"].rsplit(".", 1)[1])
            nb = None
            if s == "next" and t + 1 < len(toks) and toks[t + 1]["kind"] != "other":
                nb = units[toks[t + 1]["units"][0]].text
            elif s == "prev" and t > 0 and toks[t - 1]["kind"] != "other":
                nb = units[toks[t - 1]["units"][-1]].text
            cls = CLASS_OF.get(nb[0]) if nb else None
            if cls and (tok["group"], cls) in M.variants:
                tok["id"] = M.variants[(tok["group"], cls)]
        out += toks
    if "ـ.repeat" in M.other:
        for prev, tok in zip(out, out[1:]):
            if (tok["id"] == "ـ.medi" and prev["id"] in ("ـ.medi", "ـ.repeat")
                    and units[prev["units"][0]].word == units[tok["units"][0]].word):
                tok["id"] = "ـ.repeat"
    # Like the JOINED lookup, read directly adjacent glyphs even across
    # non-joining letters (e.g. أث in تأثیر). HarfBuzz skips ZWNJ in
    # contextual backtrack/lookahead, but still breaks the joining forms.
    if M.contexts:
        def adjacent(a, b):
            return units[a["units"][-1]].word == units[b["units"][0]].word

        for j, tok in enumerate(out):
            prev = M.bodies.get(out[j-1]["id"]) if j and adjacent(out[j-1], tok) else None
            nxt = M.bodies.get(out[j+1]["id"]) if j+1 < len(out) and adjacent(tok, out[j+1]) else None
            for left, target, right, alt in M.contexts:
                if (target == tok["id"] and (not left or prev and prev.groups[-1] == left)
                        and (not right or nxt and nxt.groups[0] == right)):
                    tok["id"] = alt
                    break
    if M.gaps:
        bars = {"ـ.medi": "uni0640", "ـ.repeat": "uni0640.repeat"}
        for i, (a, b) in enumerate(zip(out, out[1:])):
            word = units[b["units"][0]].word
            before = units[a["units"][-1]].word
            if before == word:
                pair = tuple(bars.get(t["id"], t["id"]) for t in (a, b))
                b["gap"] = M.gaps.get(pair, 0)
                if pair in M.offsets:
                    a["offsets"] = M.offsets[pair]
                if i + 2 < len(out) and units[out[i+2]["units"][0]].word == word:
                    b["gap"] += M.overhang.get((*pair, out[i+2]["id"]), 0)
            elif before + 1 == word:
                b["gap"] = M.overhang.get((a["id"], "space", b["id"]), 0)
    return units, out


# ---------------------------------------------------------------- fast renderer
def token_strokes(tok, units, M: Model):
    if tok["kind"] == "other":
        g = M.other.get(tok["id"])
        return (list(g.strokes), g.advance + tok.get("gap", 0)) if g else ([], 0)
    b = M.bodies.get(tok["id"])
    if b is None:
        return [], 0
    strokes = list(b.strokes)
    for k, ui in enumerate(tok["units"]):
        for name, ci in unit_marks(units[ui]):
            m = M.marks.get(name)
            if m is None:
                continue
            comp = b.comps[min(k + ci, len(b.comps) - 1)]
            anchor = comp.get(name, comp[m.kind]) + tok.get("offsets", {}).get(name, 0)
            strokes += [s + anchor for s in m.strokes]
    return strokes, b.advance + tok.get("gap", 0)


def layout(text, M: Model):
    from .shaping import bidi_runs
    units, toks = tokens(text, M)
    first = {}
    for tok in toks:
        first[units[tok["units"][0]].chars[0]] = tok
    space = M.P.space_px * M.P.scale
    placed, x = [], 0.0
    for start, seg, d in bidi_runs(text):
        items = []
        for k, ch in enumerate(seg):
            i = start + k
            if ch == " ":
                items.append((None, space))
            elif i in first:
                st, adv = token_strokes(first[i], units, M)
                items.append((st, adv))
        if d == "rtl":
            for st, adv in items:
                x -= adv
                if st:
                    placed.append((st, x))
        else:
            w = sum(a for _, a in items)
            cx = x - w
            for st, adv in items:
                if st:
                    placed.append((st, cx))
                cx += adv
            x -= w
    return placed, -x


def render(text, M: Model, pad=20):
    from PIL import Image, ImageDraw
    P = M.P
    placed, _ = layout(text, M)
    s = 1.0 / P.scale
    pen = P.pen_px
    pts_all = [np.asarray(st) + [ox, 0] for strokes, ox in placed for st in strokes if len(st)]
    if not pts_all:
        return Image.new("L", (10, 10), 255)
    allp = np.concatenate(pts_all)
    x0, x1 = allp[:, 0].min(), allp[:, 0].max()
    y0, y1 = allp[:, 1].min(), allp[:, 1].max()
    W, H = int((x1 - x0) * s + 2 * pad + pen), int((y1 - y0) * s + 2 * pad + pen)
    im = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(im)
    r = pen / 2
    for st in pts_all:
        q = [((p[0] - x0) * s + pad, (y1 - p[1]) * s + pad) for p in st]
        if len(q) > 1:
            d.line(q, fill=0, width=int(round(pen)), joint="curve")
        for (px, py) in (q[0], q[-1]):
            d.ellipse([px - r, py - r, px + r, py + r], fill=0)
    return im


# ---------------------------------------------------------------- font build
def _letter_keys():
    from .build import required_keys
    return [k for k in required_keys() if TANWIN not in k and not k.startswith("\u0640")]


def build(M: Model, out_path, version="6.16", woff2=True) -> dict:
    import pathops
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTFont

    from . import FAMILY, PS_NAME
    from .charset import (DIGIT_ALIASES, DUAL_JOINING, EXPECTED_DB_CHARSET, LETTER_ALIASES, RIGHT_JOINING,
                          SPACE_ALIASES, ZERO_WIDTH_ALIASES, ZWNJ, presentation_aliases)
    from .outline import outline, to_ttglyph

    P = M.P
    order = [".notdef", "space", "uni200C"]
    glyphs, metrics, bounds = {}, {}, {}

    def add(name, path, adv):
        glyphs[name] = to_ttglyph(path)
        if path.area:
            bounds[name] = path.bounds
            metrics[name] = (int(round(adv)), int(round(path.bounds[0])))
        else:
            metrics[name] = (int(round(adv)), 0)
        if name not in order:
            order.append(name)

    nd = pathops.Path()
    nd.moveTo(50, 0); nd.lineTo(450, 0); nd.lineTo(450, 700); nd.lineTo(50, 700); nd.close()
    inner = pathops.Path()
    inner.moveTo(100, 50); inner.lineTo(100, 650); inner.lineTo(400, 650); inner.lineTo(400, 50); inner.close()
    add(".notdef", pathops.op(nd, inner, pathops.PathOp.DIFFERENCE), 500)
    add("space", pathops.Path(), max(P.space_px, 4.0) * P.scale)
    add("uni200C", pathops.Path(), 0)

    # symbols, digits, punctuation, kashida
    for key, g in M.other.items():
        text, form = key.rsplit(".", 1)
        name = ("uni0640.repeat" if form == "repeat" else "uni0640") if text == "ـ" else gname(text, form)
        add(name, outline(g.strokes, P.pen), g.advance)
    # bodies and marks
    for bid, b in M.bodies.items():
        add(bid, outline(b.strokes, P.pen), b.advance)
    for name, m in M.marks.items():
        add(name, outline(m.strokes, P.pen), 0)

    # letter glyphs (encoded isolated + contextual intermediates) as composites body + marks
    letter_glyph = {}
    for key in _letter_keys():
        text, form = key.rsplit(".", 1)
        g = group_of(key)
        if g not in M.single:
            continue
        b = M.bodies[M.single[g]]
        name = gname(text, form)
        u = build_units(text if not is_lamalef(text) else text)[0]
        u.form = form
        comps = [(b.id, 0, 0)]
        for mname, ci in unit_marks(u):
            if mname in M.marks and mname != "uni064B":
                comp = b.comps[min(ci, len(b.comps) - 1)]
                a = comp.get(mname, comp[M.marks[mname].kind])
                comps.append((mname, int(round(a[0])), int(round(a[1]))))
        pen = TTGlyphPen(glyphs)
        for cn, dx, dy in comps:
            pen.addComponent(cn, (1, 0, 0, 1, dx, dy))
        glyphs[name] = pen.glyph()
        allst = list(b.strokes) + [s + np.array([dx, dy]) for cn, dx, dy in comps[1:] for s in M.marks[cn].strokes]
        un = outline(allst, P.pen)
        bounds[name] = un.bounds
        metrics[name] = (int(round(b.advance)), int(round(un.bounds[0])))
        order.append(name)
        letter_glyph[key] = (name, b.id, [c[0] for c in comps[1:]])

    # cmap
    cmap = {0x20: "space", ord(ZWNJ): "uni200C"}
    for ch in EXPECTED_DB_CHARSET:
        if ch in (" ", ZWNJ):
            continue
        n = "uni064B" if ch == TANWIN else f"uni{ord(ch):04X}"
        if n in glyphs:
            cmap[ord(ch)] = n
    for a, t in list(LETTER_ALIASES.items()) + list(DIGIT_ALIASES.items()) + list(SPACE_ALIASES.items()):
        cmap[ord(a)] = cmap[ord(t)]
    for a in ZERO_WIDTH_ALIASES:
        cmap[ord(a)] = "uni200C"
    for a, (text, form) in presentation_aliases().items():
        n = gname(text, form)
        if n in glyphs:
            cmap[ord(a)] = n

    # ---------------- GSUB
    fea = ["languagesystem DFLT dflt;", "languagesystem arab dflt;", "languagesystem arab FAR;"]
    for form in ("init", "medi", "fina"):
        subs = [f"  sub uni{ord(ch):04X} by {gname(ch, form)};" for ch in sorted(DUAL_JOINING | RIGHT_JOINING)
                if f"uni{ord(ch):04X}" in glyphs and gname(ch, form) in glyphs]
        fea.append(f"feature {form} {{\n" + "\n".join(subs) + f"\n}} {form};")
    single_rules, multi_rules = [], []
    for key, (name, bid, marks) in letter_glyph.items():
        text, _ = key.rsplit(".", 1)
        if is_lamalef(text):
            (multi_rules if marks else single_rules).append(f"    sub {name} by {' '.join([bid] + marks)};")
            continue
        (multi_rules if marks else single_rules).append(f"    sub {name} by {' '.join([bid] + marks)};")
    rl = ["feature rlig {",
          "  lookup DECOMP1 {\n" + "\n".join(single_rules) + "\n  } DECOMP1;",
          "  lookup DECOMPM {\n" + "\n".join(multi_rules) + "\n  } DECOMPM;"]
    if "ـ.repeat" in M.other:
        rl.append("  sub [uni0640 uni0640.repeat] uni0640' by uni0640.repeat;")
    la = []
    for lam_form, out_form in (("init", "isol"), ("medi", "fina")):
        lam = M.single.get(f"ل.{lam_form}")
        for alef_g, lig_g in ((f"ALEF.fina", f"LAMALEF.{out_form}"), ("آ.fina", f"لآ.{out_form}")):
            if lam and alef_g in M.single and lig_g in M.single:
                la.append(f"    sub {M.bodies[lam].id} {M.single[alef_g]} by {M.single[lig_g]};")
    rl.append("  lookup LAMALEF {\n    lookupflag IgnoreMarks;\n" + "\n".join(la) + "\n  } LAMALEF;")
    for lookup, keys in (("PRIORITY", M.priority), ("NGRAM", M.ngrams.keys() - M.priority)):
        if not keys:
            continue
        ng = [f"    sub {' '.join(M.single[g] for g in key)} by {bid};"
              for key, bid in sorted(M.ngrams.items(), key=lambda t: (-len(t[0]), t[1])) if key in keys]
        rl.append("  lookup " + lookup + " {\n    lookupflag IgnoreMarks;\n" + "\n".join(ng) + "\n  } " + lookup + ";")
    rl.append("} rlig;")
    fea.append("\n".join(rl))

    # calt: contexts by the neighbour's letter class (first / last component of the neighbouring glyph)
    if M.variants:
        def glyph_classes():
            first, last = defaultdict(set), defaultdict(set)
            for g, bid in M.single.items():
                txt = g.rsplit(".", 1)[0]
                lead = {"BEH": "ب", "BEHF": "ب", "YEH": "ی", "JIM": "ج", "DAL": "د", "RA": "ر", "SIN": "س",
                        "SAD": "ص", "TA": "ط", "AIN": "ع", "FEH": "ف", "WAW": "و", "ALEF": "ا",
                        "LAMALEF": "ل"}.get(txt, txt[0])
                cls = CLASS_OF.get(lead)
                if cls:
                    ids = [bid] + [v for (vg, c), v in M.variants.items() if vg == g]
                    first[cls].update(ids)
                    last[cls].update(ids)
            for key, bid in M.ngrams.items():
                f = [x for x in first if M.single[key[0]] in first[x]]
                l = [x for x in last if M.single[key[-1]] in last[x]]
                for x in f:
                    first[x].add(bid)
                for x in l:
                    last[x].add(bid)
            return first, last
        first, last = glyph_classes()
        rules = []
        for (g, cls), vid in sorted(M.variants.items()):
            base = M.single[g]
            s = side(g.rsplit(".", 1)[1])
            if s == "next" and first.get(cls):
                rules.append(f"    sub {base}' [{' '.join(sorted(first[cls]))}] by {vid};")
            elif s == "prev" and last.get(cls):
                rules.append(f"    sub [{' '.join(sorted(last[cls]))}] {base}' by {vid};")
        fea.append("feature calt {\n  lookup CALT {\n    lookupflag IgnoreMarks;\n" + "\n".join(rules) +
                   "\n  } CALT;\n} calt;")

    if M.contexts:
        def edge(group, i):
            if not group:
                return ""
            names = sorted(b.id for b in M.bodies.values() if b.groups[i] == group)
            return "[" + " ".join(names) + "]"

        rules = [f"    sub {edge(left, -1)} {target}' {edge(right, 0)} by {alt};"
                 for left, target, right, alt in M.contexts]
        fea.append("feature calt {\n  lookup JOINED {\n    lookupflag IgnoreMarks;\n" +
                   "\n".join(rules) + "\n  } JOINED;\n} calt;")

    # Advance the visually left glyph before attaching marks. A contextual
    # backtrack sees through ZWNJ, while an intervening space stops it.
    if M.gaps:
        pairs = defaultdict(list)
        for (prev, target), gap in sorted(M.gaps.items()):
            pairs[target, gap].append(prev)
        rules = [f"    pos [{' '.join(prev)}] {target}' <0 0 {gap} 0>;"
                 for (target, gap), prev in sorted(pairs.items())]
        # Keep contextual subtables within the OpenType 16-bit offset limit.
        for i in range(0, len(rules), 320):
            fea.append(f"feature dist {{ lookup CLEARANCE{i} useExtension {{ lookupflag IgnoreMarks;\n" +
                       "\n".join(rules[i:i + 320]) + f"\n}} CLEARANCE{i}; }} dist;")

    if M.overhang:
        rules = [(f"pos {a} space {c}' <0 0 {gap} 0>;" if b == "space"
                  else f"pos {a} {b}' <0 0 {gap} 0> {c};")
                 for (a, b, c), gap in sorted(M.overhang.items())]
        fea.append("feature dist { lookup RETURN { lookupflag IgnoreMarks;\n" +
                   "\n".join(rules) + "\n} RETURN; } dist;")

    # ---------------- GPOS mark attachment
    # Split out marks with individual component anchors on either side.
    special = sorted({key for b in M.bodies.values() for c in b.comps for key in c if key in M.marks})
    above = [n for n, m in M.marks.items() if m.kind == "above" and n not in special]
    fea.append("markClass [" + " ".join(above) + "] <anchor 0 0> @ABOVE;")
    for i, name in enumerate(special):
        fea.append(f"markClass {name} <anchor 0 0> @SPECIAL{i};")
    below = [n for n, m in M.marks.items() if m.kind == "below" and n not in special]
    if below:
        fea.append("markClass [" + " ".join(below) + "] <anchor 0 0> @BELOW;")
    def A(xy):
        return f"<anchor {int(round(xy[0]))} {int(round(xy[1]))}>"

    def attachment(c):
        anchors = f"{A(c['above'])} mark @ABOVE"
        if below:
            anchors += f" {A(c['below'])} mark @BELOW"
        for i, name in enumerate(special):
            anchors += f" {A(c.get(name, c[M.marks[name].kind]))} mark @SPECIAL{i}"
        return anchors

    lines = []
    ligs = set(M.ngrams.values()) | {M.single[g] for g in M.single if g.startswith(("LAMALEF.", "لآ."))}
    ligs.update(alt for _, target, _, alt in M.contexts if target in ligs)
    ligs.update(b.id for b in M.bodies.values() if len(b.comps) > 1)
    for bid, b in M.bodies.items():
        if bid in ligs:
            parts = [attachment(c) for c in b.comps]
            lines.append(f"  pos ligature {bid} " + " ligComponent ".join(parts) + ";")
        else:
            c = b.comps[0]
            lines.append(f"  pos base {bid} {attachment(c)};")
    if len(special) > 8:
        # Many per-component classes exceed one LigatureArray. Group by
        # glyph type first so each lookup has one attachment format.
        for kind in ("base", "ligature"):
            subset = [line for line in lines if line.startswith("  pos " + kind)]
            for i in range(0, len(subset), 80):
                name = f"ATTACH_{kind}_{i}"
                fea.append(f"feature mark {{ lookup {name} useExtension {{\n" +
                           "\n".join(subset[i:i+80]) + f"\n}} {name}; }} mark;")
    else:
        fea.append("feature mark {\n" + "\n".join(lines) + "\n} mark;")
    # A detached mark may need to move away from a following diagonal.
    # Filter intervening marks without skipping the target mark itself.
    grouped = defaultdict(list)
    for (prev, nxt), changes in sorted(M.offsets.items()):
        for name, (dx, dy) in changes.items():
            grouped[name].append(f"pos {prev} {name}' <{dx} {dy} 0 0> {nxt};")
    for i, (name, rules) in enumerate(sorted(grouped.items())):
        fea.append(f"feature mark {{ lookup EDGE{i} {{ lookupflag UseMarkFilteringSet [{name}];\n" +
                   "\n".join(rules) + f"\n}} EDGE{i}; }} mark;")
    marks_all = list(M.marks)
    bases = [n for n in order if n not in marks_all and n not in ligs and n not in (".notdef", "space", "uni200C")]
    fea.append("table GDEF {\n  GlyphClassDef [" + " ".join(bases) + "], [" + " ".join(sorted(ligs)) + "], [" +
               " ".join(marks_all) + "], ;\n} GDEF;")

    asc = int(max(b[3] for b in bounds.values()) + 40)
    desc = int(min(b[1] for b in bounds.values()) - 40)
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(order)
    if float(version) >= 7:
        fb.font["head"].fontRevision = float(version)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=asc, descent=desc)
    fb.setupNameTable({
        "familyName": FAMILY, "styleName": "Regular", "uniqueFontIdentifier": f"{PS_NAME}-{version}",
        "fullName": f"{FAMILY} Regular", "psName": f"{PS_NAME}-Regular", "version": f"Version {version}",
        "description": "Persian handwriting font built from Apple Pencil samples (v1 + v2 collections). Bodies are "
                       "shared by letters that differ only by dots/hamza; joined runs are harvested whole. "
                       "Contains only handwritten glyphs; use Vazirmatn as fallback in the font stack.",
    })
    fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, sTypoLineGap=0, usWinAscent=asc, usWinDescent=-desc,
                achVendID="HELI", fsType=0, ulUnicodeRange1=(1 << 13), ulCodePageRange1=(1 << 6))
    fb.setupPost()
    fb.addOpenTypeFeatures("\n".join(fea))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fb.save(str(out_path))
    if woff2:
        f = TTFont(str(out_path))
        f.flavor = "woff2"
        f.save(str(out_path.with_suffix(".woff2")))
    return {"glyphs": len(order), "cmap": len(cmap), "ascent": asc, "descent": desc,
            "bodies": len([b for b in M.bodies if b.startswith("body.")]), "ngrams": len(M.ngrams),
            "variants": len(M.variants) + len(M.contexts), "marks": len(M.marks)}


def model_from_cfg(cfg, lib=None):
    from .harvest import load_library
    lib = lib or load_library(cfg.get("library", "library_r3"))
    P = copy.deepcopy(lib["params"])
    for k, v in cfg.get("params", {}).items():
        setattr(P, k, v)
    return make_model(lib, P, cfg), P
