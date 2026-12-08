"""Benchmark OCR engines on the real handwriting and select the judge."""

from __future__ import annotations

import json
import random
import time

from .. import OUTPUT
from ..data import load_samples
from ..textnorm import score
from .engines import get

GATE = {"cer": 0.10, "exact": 0.70}


def subset(n, seed=2024):
    ss = list(load_samples())
    return ss if n >= len(ss) else random.Random(seed).sample(ss, n)


def run_engine(name, samples):
    eng = get(name)
    imgs = [s.image() for s in samples]
    t = time.time()
    hyps = eng.recognize(imgs)
    dt = (time.time() - t) / max(1, len(imgs))
    refs = [s.text for s in samples]
    m = score(refs, hyps)
    m["sec_per_image"] = dt
    m["passes_gate"] = m["cer"] <= GATE["cer"] and m["exact"] >= GATE["exact"]
    rows = [{"id": s.id, "ref": r, "hyp": h} for s, r, h in zip(samples, refs, hyps)]
    return m, rows


def main(engines, n=200, out_name="screening"):
    out_dir = OUTPUT / "ocr"
    out_dir.mkdir(parents=True, exist_ok=True)
    samples = subset(n)
    path = out_dir / f"{out_name}.json"
    results = json.loads(path.read_text()) if path.exists() else {}
    for name in engines:
        if name in results:
            print(f"{name}: cached {results[name]['metrics']}")
            continue
        m, rows = run_engine(name, samples)
        results[name] = {"metrics": m, "rows": rows}
        path.write_text(json.dumps(results, ensure_ascii=False, indent=1))
        print(f"{name}: {m}", flush=True)
    lines = ["| Engine | CER | WER | Exact | s/img | Gate |", "|---|---:|---:|---:|---:|:---:|"]
    for name, r in sorted(results.items(), key=lambda kv: kv[1]["metrics"]["cer"]):
        m = r["metrics"]
        lines.append(f"| `{name}` | {m['cer']:.1%} | {m['wer']:.1%} | {m['exact']:.1%} | "
                     f"{m['sec_per_image']:.2f} | {'PASS' if m['passes_gate'] else 'fail'} |")
    (out_dir / f"{out_name}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return results
