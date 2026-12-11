"""Text -> glyph units (contextual letter forms, ligatures, symbols, kashida).

Computed from Unicode joining behaviour so v1 and v2 prompts (whose metadata
files use different layouts) are handled identically.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .charset import SYMBOLS, TANWIN, TATWEEL, ZWNJ, joining

ALEFS = set("اآأ")
ABOVE = {"ت": 2, "ث": 3, "خ": 1, "ذ": 1, "ز": 1, "ژ": 3, "ش": 3, "ض": 1, "ظ": 1, "غ": 1,
         "ف": 1, "ق": 2, "ن": 1, "أ": 1, "ؤ": 1, "ئ": 1}
BELOW = {"ب": 1, "پ": 3, "ج": 1, "چ": 3}
LONG_ACC = {"ک": 1, "گ": 2, "ط": 1, "ظ": 1, "آ": 1}
HIGH_ENTRY = set("حجچخ")


@dataclass
class Unit:
    chars: list            # character indices in the text
    text: str              # e.g. 'ب', 'لا', 'اً', '۵', 'ـ'
    form: str              # isol/init/medi/fina
    comp: int              # connected component index (logical order)
    word: int              # space-separated word index
    kind: str = "letter"   # letter | symbol | kashida
    above: int = 0
    below: int = 0
    long_acc: int = 0

    @property
    def key(self):
        return f"{self.text}.{self.form}"

    @property
    def joins_prev(self):
        return self.form in ("medi", "fina")

    @property
    def joins_next(self):
        return self.form in ("init", "medi")


def contextual_forms(text: str) -> list[str | None]:
    """Form of every character (None for spaces/ZWNJ/marks)."""
    n = len(text)
    jt = [joining(c) for c in text]
    forms: list[str | None] = [None] * n

    def neighbour(i, step):
        j = i + step
        while 0 <= j < n and jt[j] == "T":
            j += step
        return j if 0 <= j < n else None

    for i, c in enumerate(text):
        if jt[i] in ("T", "U") and c not in SYMBOLS and c != "ء":
            continue
        if jt[i] == "U":
            forms[i] = "isol"
            continue
        p, q = neighbour(i, -1), neighbour(i, 1)
        prev_ok = p is not None and jt[p] in ("D", "C") and jt[i] in ("D", "R", "C")
        next_ok = q is not None and jt[q] in ("D", "R", "C") and jt[i] in ("D", "C")
        forms[i] = {(False, False): "isol", (False, True): "init",
                    (True, True): "medi", (True, False): "fina"}[(prev_ok, next_ok)]
    return forms


def build_units(text: str) -> list[Unit]:
    forms = contextual_forms(text)
    units: list[Unit] = []
    comp, word = -1, 0
    prev_joined = False
    i = 0
    while i < len(text):
        c = text[i]
        if c == " ":
            word += 1
            prev_joined = False
            i += 1
            continue
        if c == ZWNJ:
            prev_joined = False
            i += 1
            continue
        if c == TANWIN:
            if units:
                units[-1].text += c
                units[-1].chars.append(i)
                units[-1].above += 1
            i += 1
            continue
        f = forms[i]
        if not (prev_joined and f in ("medi", "fina")):
            comp += 1
        if c in SYMBOLS:
            u = Unit([i], c, "isol", comp, word, kind="symbol")
        elif c == TATWEEL:
            u = Unit([i], c, "medi", comp, word, kind="kashida")
        else:
            above = ABOVE.get(c, 0)
            below = BELOW.get(c, 0) + (2 if c == "ی" and f in ("init", "medi") else 0)
            if c == "ئ" and f in ("init", "medi"):
                pass  # tooth + hamza, no dots
            u = Unit([i], c, f, comp, word, above=above, below=below, long_acc=LONG_ACC.get(c, 0))
            # lam-alef ligature
            j = i + 1
            if c == "ل" and f in ("init", "medi") and j < len(text) and text[j] in ALEFS:
                a = text[j]
                u.chars.append(j)
                u.text = "ل" + a
                u.form = "isol" if f == "init" else "fina"
                u.long_acc += LONG_ACC.get(a, 0)
                u.above += ABOVE.get(a, 0)
                forms[j] = "fina"
                f = u.form
                i = j
        units.append(u)
        prev_joined = u.joins_next or (u.kind == "kashida")
        i += 1
    return units


def keys(text: str) -> list[str]:
    return [u.key for u in build_units(text)]
