"""Visual audit sheets for a font version (harvest data and synthetic text only; held-out untouched).

output/audit/<version>/
  letters_<n>.png   handwriting vs font for real harvest samples, per letter, covering forms and neighbours
  pairs_init.png    every dual-joining letter followed by one letter of each neighbour class
  pairs_medi.png    ب + letter + neighbour (medial contexts)
  pairs_fina.png    neighbour + letter (final contexts)
  random_words.png  unseen real words
  random_pseudo.png pseudo-words
"""

from __future__ import annotations

import random
from collections import defaultdict

from . import OUTPUT
from .charset import DUAL_JOINING, LETTERS, RIGHT_JOINING
from .data import by_key
from .sheets import comparison_sheet, text_sheet
from .split import split
from .textgen import pseudo_words, unseen_words
from .units import build_units

CLASS_REPS = ["ا", "ل", "ب", "س", "ص", "ط", "ع", "ف", "ک", "م", "ه", "ج", "د", "ر", "و", "ی"]
DUAL = [c for c in LETTERS if c in DUAL_JOINING]
RIGHT = [c for c in LETTERS if c in RIGHT_JOINING]


def pair_lines():
    """One line per letter with 8 contexts each (two lines per letter for 16 neighbour classes)."""
    def two(items):
        return ["   ".join(items[:8]), "   ".join(items[8:])]
    init = [x for L in DUAL for x in two([L + n for n in CLASS_REPS])]
    medi = [x for L in DUAL for x in two(["ب" + L + n for n in CLASS_REPS])]
    prevs = [n for n in CLASS_REPS if n not in RIGHT_JOINING]
    fina = ["   ".join(n + L for n in prevs) for L in DUAL + RIGHT]
    return init, medi, fina


def letter_samples(letter, n=8, seed=0):
    """Harvest samples containing `letter`, diversified over (form, neighbour)."""
    harvest, _ = split()
    buckets = defaultdict(list)
    for k in harvest:
        s = by_key()[k]
        if letter not in s.text or len(s.text) > 14:
            continue
        for u in build_units(s.text):
            if u.text[0] == letter:
                nxt = [x for x in build_units(s.text) if x.comp == u.comp and x.chars[0] > u.chars[0]]
                buckets[(u.form, nxt[0].text[0] if nxt else "-")].append(k)
                break
    rnd = random.Random(seed)
    for v in buckets.values():
        rnd.shuffle(v)
    out, keys = [], sorted(buckets, key=lambda b: -len(buckets[b]))
    while len(out) < n and any(buckets[b] for b in keys):
        for b in keys:
            if buckets[b] and len(out) < n:
                k = buckets[b].pop()
                if k not in out:
                    out.append(k)
    return out


def run(version, renderer, ppu, letters_per_sheet=3, n_per_letter=8):
    d = OUTPUT / "audit" / version
    d.mkdir(parents=True, exist_ok=True)
    letters = LETTERS + "آئ"
    files = []
    for i in range(0, len(letters), letters_per_sheet):
        group = letters[i:i + letters_per_sheet]
        keys = []
        for L in group:
            keys += letter_samples(L, n_per_letter)
        p = d / f"letters_{i // letters_per_sheet + 1:02d}.png"
        comparison_sheet(keys, renderer, ppu, p, f"{version}: letters {' '.join(group)} (harvest samples)",
                         cols=4, cell=(260, 110))
        files.append(p)
    init, medi, fina = pair_lines()
    for name, lines in (("init", init), ("medi", medi), ("fina", fina)):
        per = 16
        for j in range(0, len(lines), per):
            p = d / f"pairs_{name}_{j // per + 1}.png"
            text_sheet(lines[j:j + per], renderer, ppu, p, f"{version}: {name} contexts", cols=2, cell=(640, 100))
            files.append(p)
    words = unseen_words()
    lines = ["  ".join(words[j:j + 5]) for j in range(0, min(len(words), 100), 5)]
    text_sheet(lines, renderer, ppu, d / "random_words.png", f"{version}: unseen words", cols=1, cell=(1300, 95))
    ps = pseudo_words(80, seed=4242)
    lines = ["  ".join(ps[j:j + 8]) for j in range(0, 80, 8)]
    text_sheet(lines, renderer, ppu, d / "random_pseudo.png", f"{version}: pseudo-words", cols=1, cell=(1300, 95))
    files += [d / "random_words.png", d / "random_pseudo.png"]
    return files


TWIN_LINES = [
    "تب   بپ   نب   ثب   یب   ئب",
    "بر   تز   نژ   یر   ئر   پر",
    "حج   خچ   جح   چخ",
    "سر   شز   سژ   شر",
    "صد   ضذ   طع   ظغ",
    "فر   قز   فق   قف",
    "بو   تؤ   بی   تئ",
    "تا   بأ   نا   یأ",
    "contrast:   کا  گا    کس  گس    ا  آ    با  بآ",
]


def twins(version, renderer, ppu):
    d = OUTPUT / "audit" / version
    d.mkdir(parents=True, exist_ok=True)
    lines = [l.replace("contrast:", "").strip() for l in TWIN_LINES]
    p = d / "twins.png"
    text_sheet(lines, renderer, ppu, p, f"{version}: dot/hamza twins (same body expected); last row: contrast "
               "pairs that must differ", cols=1, cell=(1200, 105))
    return p


def cross_spelling(version, M, renderer, ppu, top=12):
    """Harvest words with DIFFERENT spellings of the same body n-gram, handwriting vs font."""
    from . import font2
    harvest, _ = split()
    by_ng = defaultdict(lambda: defaultdict(list))
    for k in harvest:
        units, toks = font2.tokens(by_key()[k].text, M)
        for t in toks:
            if t["kind"] == "body" and t["id"].startswith("ng."):
                sp = "".join(units[i].text for i in t["units"])
                by_ng[t["id"]][sp].append(k)
    ranked = sorted(by_ng.items(), key=lambda kv: -len(kv[1]))[:top]
    keys = []
    for ng, sps in ranked:
        for sp, ks in sorted(sps.items(), key=lambda kv: -len(kv[1]))[:3]:
            keys.append(sorted(ks, key=lambda k: len(by_key()[k].text))[0])
    d = OUTPUT / "audit" / version
    p = d / "cross_spelling.png"
    comparison_sheet(keys, renderer, ppu, p, f"{version}: same body n-gram, different spellings (handwriting vs font)",
                     cols=3, cell=(250, 105))
    return p
