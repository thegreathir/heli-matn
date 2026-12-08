"""Judge-OCR evaluation of font renders vs. the real handwriting (relative judge)."""

from __future__ import annotations

import json
from pathlib import Path

from . import OUTPUT, WORK
from .data import load_samples, split
from .shaping import Shaper
from .textgen import pseudo_words, phrases
from .textnorm import normalize, score

JUDGE = "qwen3vl_fa"
_ENGINE = {}


def engine():
    if "e" not in _ENGINE:
        from .ocr.engines import get
        _ENGINE["e"] = get(JUDGE)
    return _ENGINE["e"]


def handwriting_baseline(ids):
    """Judge transcriptions of the real handwriting (cached)."""
    path = WORK / f"judge_hand_{JUDGE}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    ss = {s.id: s for s in load_samples()}
    todo = [i for i in ids if str(i) not in cache]
    if todo:
        hyps = engine().recognize([ss[i].image() for i in todo])
        cache.update({str(i): h for i, h in zip(todo, hyps)})
        path.write_text(json.dumps(cache, ensure_ascii=False))
    return {i: cache[str(i)] for i in ids}


def ocr_font(font_path: Path, px_per_unit: float, n_pseudo=60, n_phrases=24, cache: Path | None = None):
    import time
    sh = Shaper(font_path)
    ss = {s.id: s for s in load_samples()}
    _, hold = split()
    t = time.time()
    hand = handwriting_baseline(hold)
    print(f"    handwriting baseline ready ({time.time() - t:.0f}s)", flush=True)
    suites = {
        "db_holdout": [ss[i].text for i in hold],
        "pseudo": pseudo_words(n_pseudo, seed=17),
        "phrases": phrases(n_phrases, seed=23, lo=2, hi=3),
    }
    out = json.loads(cache.read_text()) if cache and cache.exists() else {}
    e = engine()
    for name, texts in suites.items():
        if name in out and len(out[name]["rows"]) == len(texts):
            continue
        t = time.time()
        imgs = [sh.render(txt, px_per_unit=px_per_unit, pad=24) for txt in texts]
        hyps = e.recognize(imgs)
        out[name] = {"metrics": score(texts, hyps), "rows": [{"ref": r, "hyp": h} for r, h in zip(texts, hyps)]}
        print(f"    {name}: cer={out[name]['metrics']['cer']:.3f} ({(time.time() - t) / len(texts):.1f}s/img)",
              flush=True)
        if cache:
            cache.write_text(json.dumps(out, ensure_ascii=False))
    refs = [ss[i].text for i in hold]
    out["handwriting_holdout"] = {"metrics": score(refs, [hand[i] for i in hold]),
                                  "rows": [{"id": i, "ref": ss[i].text, "hyp": hand[i]} for i in hold]}
    return out


def char_confusions(rows):
    """Count reference characters that the judge dropped/substituted (rough, by multiset diff)."""
    from collections import Counter
    miss = Counter()
    for r in rows:
        ref, hyp = Counter(normalize(r["ref"], "drop")), Counter(normalize(r["hyp"], "drop"))
        for ch, n in (ref - hyp).items():
            miss[ch] += n
    return miss
