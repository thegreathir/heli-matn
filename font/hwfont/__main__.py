"""Command line entry point: python -m hwfont <command>."""

import argparse


def main():
    ap = argparse.ArgumentParser(prog="hwfont")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("ocr-bench")
    b.add_argument("--engines", nargs="+", default=["tesseract", "persian_ocr", "qwen3vl_fa", "surya_fa_hw"])
    b.add_argument("-n", type=int, default=200)
    b.add_argument("--name", default="screening")
    sub.add_parser("harvest")
    it = sub.add_parser("iterate")
    it.add_argument("--versions", nargs="+", default=["v0", "v1", "v2", "v3", "v4"])
    it.add_argument("--workers", type=int, default=24)
    sc_ = sub.add_parser("showcase")
    sc_.add_argument("--version", default=None)
    sc_.add_argument("--no-ocr", action="store_true")
    args = ap.parse_args()

    if args.cmd == "ocr-bench":
        from .ocr import benchmark
        benchmark.main(args.engines, n=args.n, out_name=args.name)
    elif args.cmd == "harvest":
        from .harvest import harvest
        ranked, P, failed = harvest()
        print(f"{len(ranked)} forms, scale={P.scale:.2f} units/px, failed={len(failed)}")
    elif args.cmd == "iterate":
        from .iterate import run
        run(tuple(args.versions), workers=args.workers)
    elif args.cmd == "showcase":
        from .showcase import main as sc
        sc(args.version, with_ocr=not args.no_ocr)


if __name__ == "__main__":
    main()
