"""Persian-normalized character error rate (ported from feat/ocr) plus WER / exact."""

from __future__ import annotations

import unicodedata

PERSIAN_CHARACTERS = str.maketrans("يك٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "یک01234567890123456789")
IGNORED_CHARACTERS = (
    "\u200c\u0640"  # zero-width non-joiner and tatweel
    "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670"  # Arabic vowel marks
)


def normalize(text: str, keep_spaces=False) -> str:
    text = unicodedata.normalize("NFKC", text).translate(PERSIAN_CHARACTERS)
    out = []
    for ch in text:
        if ch in IGNORED_CHARACTERS:
            continue
        if ch.isspace():
            if keep_spaces and out and out[-1] != " ":
                out.append(" ")
            continue
        out.append(ch)
    return "".join(out).strip()


def edit_distance(a, b) -> int:
    prev = list(range(len(a) + 1))
    for i, cb in enumerate(b, start=1):
        cur = [i]
        for j, ca in enumerate(a, start=1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def character_errors(expected: str, actual: str) -> tuple[int, int]:
    ref, hyp = normalize(expected), normalize(actual)
    if not ref:
        raise ValueError("The reference must contain at least one scored character.")
    return edit_distance(ref, hyp), len(ref)


def character_error_rate(expected: str, actual: str) -> float:
    e, n = character_errors(expected, actual)
    return e / n


def word_errors(expected: str, actual: str) -> tuple[int, int]:
    ref = normalize(expected, keep_spaces=True).split(" ")
    hyp = [w for w in normalize(actual, keep_spaces=True).split(" ") if w]
    return edit_distance(ref, hyp), len(ref)


def space_errors(expected: str, actual: str) -> tuple[int, int]:
    """Edits when spaces count as characters (word spacing legibility)."""
    ref, hyp = normalize(expected, keep_spaces=True), normalize(actual, keep_spaces=True)
    return edit_distance(ref, hyp), max(len(ref), 1)


def summarize(rows) -> dict:
    """rows: iterable of (expected, actual). Corpus-level rates."""
    ce = cn = we = wn = se = sn = exact = n = 0
    for exp, act in rows:
        e, k = character_errors(exp, act)
        ce, cn = ce + e, cn + k
        e, k = word_errors(exp, act)
        we, wn = we + e, wn + k
        e, k = space_errors(exp, act)
        se, sn = se + e, sn + k
        exact += normalize(exp) == normalize(act)
        n += 1
    return {"cer": ce / max(cn, 1), "wer": we / max(wn, 1), "space_cer": se / max(sn, 1),
            "exact": exact / max(n, 1), "n": n, "char_edits": ce, "ref_chars": cn}
