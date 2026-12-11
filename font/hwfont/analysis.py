"""Per-character OCR error analysis (alignment of normalized reference vs. prediction)."""

from __future__ import annotations

from collections import Counter

from .ocr.score import normalize


def align(ref, hyp):
    n, m = len(ref), len(hyp)
    D = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        D[i][0] = i
    for j in range(m + 1):
        D[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = min(D[i - 1][j] + 1, D[i][j - 1] + 1, D[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]))
    i, j, ops = n, m, []
    while i > 0 or j > 0:
        if i > 0 and j > 0 and D[i][j] == D[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append((i - 1, ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and D[i][j] == D[i - 1][j] + 1:
            ops.append((i - 1, ref[i - 1], ""))
            i -= 1
        else:
            ops.append((None, "", hyp[j - 1]))
            j -= 1
    return ops[::-1]


def char_errors(rows):
    """rows: [(ref, hyp)] -> (errors per ref char, totals per ref char, confusions)."""
    err, tot, conf = Counter(), Counter(), Counter()
    for ref, hyp in rows:
        r, h = normalize(ref), normalize(hyp)
        for i, a, b in align(r, h):
            if a:
                tot[a] += 1
                if a != b:
                    err[a] += 1
                    conf[(a, b)] += 1
    return err, tot, conf
