"""Command line entry point: python -m hwfont <command>."""

import argparse
import json


def main():
    ap = argparse.ArgumentParser(prog="hwfont")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify", help="verify both databases (fingerprints + SHA-256)")
    sub.add_parser("harvest", help="segment harvest samples into glyph candidates")
    sub.add_parser("ocr-baseline", help="Astra on the held-out original handwriting")
    sub.add_parser("vazir-ref", help="Vazirmatn reference rendering (legibility ceiling)")
    v = sub.add_parser("version", help="build + score one font version from a config JSON")
    v.add_argument("name")
    v.add_argument("--config", help="JSON file with {description, cfg}")
    v.add_argument("--no-ocr", action="store_true", help="accepted for compatibility, visual scoring is the default")
    sc = sub.add_parser("showcase", help="final font + deliverable sheets")
    sc.add_argument("--version", required=True)
    args = ap.parse_args()

    if args.cmd == "verify":
        from .data import verify_report
        print(json.dumps(verify_report(), indent=1))
    elif args.cmd == "harvest":
        from .harvest import harvest
        L = harvest()
        print(f"{len(L['ranked'])} forms, scale={L['params'].scale:.2f} units/px, "
              f"space={L['params'].space_px:.1f}px, failed={len(L['failed'])}")
    elif args.cmd == "ocr-baseline":
        from .evaluate import handwriting_baseline
        print(json.dumps(handwriting_baseline()["summary"], indent=1))
    elif args.cmd == "vazir-ref":
        from .iterate import run_vazir_reference
        print(json.dumps(run_vazir_reference()["ocr"], indent=1))
    elif args.cmd == "version":
        from .iterate import run_version
        conf = json.load(open(args.config)) if args.config else {"description": args.name, "cfg": {}}
        e = run_version(args.name, conf["cfg"], conf["description"], conf.get("notes", ""), ocr=False)
        print(json.dumps({k: e.get(k) for k in ("visual", "ocr")}, indent=1))
    elif args.cmd == "showcase":
        from .showcase import main as show
        show(args.version)


if __name__ == "__main__":
    main()
