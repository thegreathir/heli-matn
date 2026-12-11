"""OCR scoring helpers: run Astra on a suite of (id, text, png) items and summarise."""

from __future__ import annotations

import json
from collections import defaultdict

from . import OUTPUT
from .ocr.astra import Astra
from .ocr.score import character_errors, summarize


def ocr_suite(items, astra: Astra | None = None) -> dict:
    """items: list of dicts with id, text, png (+ optional group). Returns rows + summary."""
    astra = astra or Astra()
    preds = astra.transcribe_many([it["png"] for it in items])
    rows = []
    for it, p in zip(items, preds):
        e, n = character_errors(it["text"], p)
        rows.append({"id": it["id"], "text": it["text"], "ocr": p, "edits": e, "chars": n,
                     "cer": e / n, "group": it.get("group", "all")})
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append((r["text"], r["ocr"]))
    summary = {"all": summarize((r["text"], r["ocr"]) for r in rows)}
    for g, v in sorted(groups.items()):
        summary[g] = summarize(v)
    return {"summary": summary, "rows": rows}


def handwriting_baseline(force=False) -> dict:
    """Astra on the held-out ORIGINAL handwriting (run once, cached on disk)."""
    from .data import by_key
    from .split import split
    path = OUTPUT / "ocr" / "baseline_handwriting.json"
    if path.exists() and not force:
        return json.loads(path.read_text())
    _, hold = split()
    ss = by_key()
    items = [{"id": k, "text": ss[k].text, "png": ss[k].png, "group": ss[k].dataset} for k in hold]
    res = ocr_suite(items)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return res
