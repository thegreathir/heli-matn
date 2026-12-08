"""Run the judge OCR on font versions: python -m hwfont.judge_run v0 v1 v3"""

import json
import sys

from . import OUTPUT, VAZIR_DIR
from .judge import char_confusions, ocr_font


def main(versions):
    summ = json.loads((OUTPUT / "iterations" / "summary.json").read_text())
    scale = summ["v1"]["params"]["scale"]
    for v in versions:
        if v == "v0":
            font = VAZIR_DIR / "Vazirmatn-Bold.ttf"
            ppu = summ["v0"]["vazir_scale"] / scale
        else:
            font = OUTPUT / "iterations" / v / "HeliMatnHand.ttf"
            ppu = 1.0 / summ[v]["params"]["scale"]
        print(f"[{v}] judging...", flush=True)
        res = ocr_font(font, ppu, cache=OUTPUT / "iterations" / v / "ocr_cache.json")
        res["missed_chars_holdout"] = dict(char_confusions(res["db_holdout"]["rows"]).most_common(15))
        (OUTPUT / "iterations" / v / "ocr.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
        line = " ".join(f"{k}: cer={r['metrics']['cer']:.3f} exact={r['metrics']['exact']:.3f}"
                        for k, r in res.items() if isinstance(r, dict) and "metrics" in r)
        print(f"[{v}] {line}", flush=True)
        summ = json.loads((OUTPUT / "iterations" / "summary.json").read_text())
        summ[v]["ocr"] = {k: r["metrics"] for k, r in res.items() if isinstance(r, dict) and "metrics" in r}
        (OUTPUT / "iterations" / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
