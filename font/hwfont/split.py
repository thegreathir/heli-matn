"""Deterministic harvest / held-out split across BOTH databases.

110 held-out samples per database (220 total). v2 samples are drawn
round-robin across its categories (words, expressions, sentences, numerals,
punctuation, ...). Every unit key keeps at least ``min_harvest`` harvest
samples. Held-out samples are never used to build glyphs or tune parameters.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from functools import lru_cache

from .data import load_samples
from .units import keys


@lru_cache(maxsize=1)
def split(per_dataset=110, seed=1403, min_harvest=3):
    samples = load_samples()
    counts = Counter()
    for s in samples:
        counts.update(set(keys(s.text)))
    rnd = random.Random(seed)
    holdout = []
    for ds in ("v1", "v2"):
        by_cat = defaultdict(list)
        for s in samples:
            if s.dataset == ds:
                by_cat[s.category].append(s)
        for v in by_cat.values():
            rnd.shuffle(v)
        cats = sorted(by_cat)
        order = []
        while any(by_cat.values()):
            for c in cats:
                if by_cat[c]:
                    order.append(by_cat[c].pop())
        taken = 0
        for s in order:
            if taken >= per_dataset:
                break
            ks = set(keys(s.text))
            if all(counts[k] - 1 >= min_harvest for k in ks):
                holdout.append(s.key)
                taken += 1
                for k in ks:
                    counts[k] -= 1
    hold = set(holdout)
    harvest = [s.key for s in samples if s.key not in hold]
    return tuple(harvest), tuple(sorted(hold, key=lambda k: (k[:2], int(k[3:]))))
