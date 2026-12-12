"""Versioned Heli Matn Hand releases. Pages only needs the standard library."""

import re
import shutil

from . import OUTPUT, PS_NAME, REPO

FONTS = OUTPUT / "fonts"


def release_path(version, directory=FONTS):
    if not re.fullmatch(r"v[1-9][0-9]*", version):
        raise ValueError(f"Expected a release number like v27, got {version!r}")
    return directory / f"{PS_NAME}-{version}.ttf"


def releases(directory=FONTS):
    """Return complete TTF/WOFF2 pairs in numeric order, oldest first."""
    pairs = {}
    for file in directory.glob(f"{PS_NAME}-v*.*"):
        if file.suffix not in (".ttf", ".woff2"):
            continue
        version = file.stem.removeprefix(f"{PS_NAME}-")
        ttf = release_path(version, directory)
        pairs[int(version[1:])] = ttf
    if not pairs:
        raise ValueError(f"No font releases in {directory}")
    for ttf in pairs.values():
        if not ttf.is_file() or not ttf.with_suffix(".woff2").is_file():
            raise ValueError(f"Incomplete release {ttf.stem}, expected TTF and WOFF2")
    return [pairs[n] for n in sorted(pairs)]


def build_site(destination, directory=FONTS):
    # Keep previous URLs available to browsers with a cached copy of index.html.
    fonts = releases(directory)
    web = destination / "fonts"
    web.mkdir(parents=True, exist_ok=True)
    for ttf in fonts:
        shutil.copy(ttf.with_suffix(".woff2"), web)
    latest = fonts[-1].with_suffix(".woff2").name
    template = (REPO / "site/index.html").read_text(encoding="utf-8")
    (destination / "index.html").write_text(template.replace("{{FONT_FILE}}", latest), encoding="utf-8")
    (destination / ".nojekyll").touch()


if __name__ == "__main__":
    build_site(REPO / "_site")
