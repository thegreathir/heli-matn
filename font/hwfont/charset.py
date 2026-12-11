"""Character inventory of the font: the database characters plus reasonable aliases.

* ``DB_CHARSET`` - every code point that occurs in the two databases (computed,
  and checked against the 57-character list agreed in the plan).
* ``ALIASES`` - extra code points that are the *same letter in the same shape*
  as a database character. They point to already handwritten glyphs; nothing
  new is drawn.
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache

LETTERS = "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی"
HAMZA_LETTERS = "آأؤئء"
TANWIN = "\u064b"
ZWNJ = "\u200c"
TATWEEL = "\u0640"
DIGITS = "۰۱۲۳۴۵۶۷۸۹"
PUNCT = "،؛؟٪٫٬"
EXPECTED_DB_CHARSET = frozenset(LETTERS + HAMZA_LETTERS + TANWIN + ZWNJ + " " + TATWEEL + DIGITS + PUNCT)

RIGHT_JOINING = set("اآأدذرزژوؤ")
DUAL_JOINING = set(LETTERS) - RIGHT_JOINING | {"ئ"}
NON_JOINING = set("ء") | set(DIGITS) | set(PUNCT) | {" ", ZWNJ}
JOIN_CAUSING = {TATWEEL}
TRANSPARENT = {TANWIN}
SYMBOLS = set(DIGITS) | set(PUNCT)

# Letters that differ from a database letter only by code point.
LETTER_ALIASES = {"\u064a": "ی", "\u0649": "ی", "\u0643": "ک"}  # ي ى ك
DIGIT_ALIASES = {"٠": "۰", "١": "۱", "٢": "۲", "٣": "۳", "٧": "۷", "٨": "۸", "٩": "۹"}
SPACE_ALIASES = {"\u00a0": " "}
ZERO_WIDTH_ALIASES = {"\u200d": ZWNJ, "\u200b": ZWNJ, "\u200e": ZWNJ, "\u200f": ZWNJ}
LAM_ALEF = {"\ufefb": ("لا", "isol"), "\ufefc": ("لا", "fina"),
            "\ufef5": ("لآ", "isol"), "\ufef6": ("لآ", "fina"),
            "\ufef7": ("لأ", "isol"), "\ufef8": ("لأ", "fina")}
FORM_TAG = {"<isolated>": "isol", "<initial>": "init", "<medial>": "medi", "<final>": "fina"}


def joining(ch: str) -> str:
    """Joining type: D (dual), R (right), U (none), C (join-causing), T (transparent)."""
    if ch in DUAL_JOINING or ch in ("\u064a", "\u0649", "\u0643"):
        return "D"
    if ch in RIGHT_JOINING:
        return "R"
    if ch in JOIN_CAUSING:
        return "C"
    if ch in TRANSPARENT:
        return "T"
    return "U"


@lru_cache(maxsize=1)
def db_charset() -> frozenset:
    from .data import load_samples
    chars = frozenset("".join(s.text for s in load_samples()))
    if chars != EXPECTED_DB_CHARSET:
        raise ValueError(f"Database charset changed: +{sorted(chars - EXPECTED_DB_CHARSET)} "
                         f"-{sorted(EXPECTED_DB_CHARSET - chars)}")
    return chars


@lru_cache(maxsize=1)
def presentation_aliases() -> dict[str, tuple[str, str]]:
    """{presentation-form char: (base text, form)} for forms of database letters."""
    out = {}
    db = EXPECTED_DB_CHARSET
    for cp in list(range(0xFB50, 0xFE00)) + list(range(0xFE70, 0xFF00)):
        c = chr(cp)
        d = unicodedata.decomposition(c)
        if not d.startswith("<"):
            continue
        tag, *parts = d.split()
        if tag not in FORM_TAG:
            continue
        base = "".join(LETTER_ALIASES.get(chr(int(p, 16)), chr(int(p, 16))) for p in parts)
        if len(base) == 1 and base in db and base in DUAL_JOINING | RIGHT_JOINING | {"ء"}:
            out[c] = (base, FORM_TAG[tag])
    out.update(LAM_ALEF)
    return out


def all_aliases() -> dict[str, object]:
    """Every alias code point -> its target: a database char, or (text, form) for fixed forms."""
    out: dict[str, object] = {}
    out.update(LETTER_ALIASES)
    out.update(DIGIT_ALIASES)
    out.update(SPACE_ALIASES)
    out.update(ZERO_WIDTH_ALIASES)
    out.update(presentation_aliases())
    return out


def font_codepoints() -> set[int]:
    return {ord(c) for c in EXPECTED_DB_CHARSET} | {ord(c) for c in all_aliases()}
