"""Text normalization and error metrics for OCR scoring."""

import unicodedata

ZWNJ = "\u200c"
_MAP = str.maketrans({
    "\u064a": "\u06cc",  # ARABIC YEH -> FARSI YEH
    "\u0649": "\u06cc",  # ALEF MAKSURA -> FARSI YEH
    "\u0643": "\u06a9",  # ARABIC KAF -> KEHEH
    "\u0640": None,      # TATWEEL
    "\u200f": None, "\u200e": None, "\u200d": None, "\ufeff": None,
    "\u0623": "\u0627", "\u0625": "\u0627",  # hamza-on-alef variants are scored as alef
})
# Harakat / tanwin / superscript alef are optional in Persian writing; never scored.
_MAP.update({c: None for c in range(0x064B, 0x0660)})
_MAP[0x0670] = None
_MAP[0x0654] = None


def normalize(text: str, zwnj: str = "keep") -> str:
    """zwnj: 'keep' | 'space' (ZWNJ -> space) | 'drop' (remove all ZWNJ and spaces)."""
    t = unicodedata.normalize("NFC", text or "").translate(_MAP)
    t = "".join(ch for ch in t if ch.isalpha() or ch in (" ", ZWNJ) or ch.isdigit())
    if zwnj == "space":
        t = t.replace(ZWNJ, " ")
    elif zwnj == "drop":
        t = t.replace(ZWNJ, "").replace(" ", "")
    return " ".join(t.split())


def levenshtein(a, b) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def score(refs, hyps, zwnj="drop"):
    """Aggregate CER, WER and exact match over pairs."""
    ce = cn = we = wn = exact = 0
    for r, h in zip(refs, hyps):
        rn, hn = normalize(r, zwnj), normalize(h, zwnj)
        ce += levenshtein(rn, hn)
        cn += max(1, len(rn))
        rw, hw = normalize(r, "space").split(), normalize(h, "space").split()
        we += levenshtein(rw, hw)
        wn += max(1, len(rw))
        exact += rn == hn
    n = max(1, len(refs))
    return {"cer": ce / cn, "wer": we / wn, "exact": exact / n, "n": len(refs)}
