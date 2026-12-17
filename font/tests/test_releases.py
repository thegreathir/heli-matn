"""The archive, live tester and Pages build share one release naming scheme."""

import pytest
from fontTools.ttLib import TTFont

from hwfont import OUTPUT
from hwfont.releases import build_site, release_path, releases
from hwfont.showcase import _publish


def test_archived_releases_and_tester():
    for version, internal in (("v5", "5"), ("v19", "6.19"), ("v27", "6.27"), ("v43", "6.43"), ("v99", "6.99")):
        ttf = release_path(version)
        for path in (ttf, ttf.with_suffix(".woff2")):
            with TTFont(path) as font:
                assert font["name"].getDebugName(5) == f"Version {internal}"
    latest = releases()[-1]
    tester = (OUTPUT / "showcase/index.html").read_text()
    for path in (latest, latest.with_suffix(".woff2")):
        assert f"url(../fonts/{path.name})" in tester


def test_site_selects_latest_numeric_release_and_keeps_old_urls(tmp_path):
    site = tmp_path / "site"
    for version in ("v9", "v10", "v100"):
        ttf = release_path(version, tmp_path)
        ttf.write_bytes(b"ttf")
        web = ttf.with_suffix(".woff2")
        web.write_text(version)
        build_site(site, tmp_path)
        html = (site / "index.html").read_text()
        css = (site / "font.css").read_text()
        assert 'href="font.css"' in html
        assert f'href="fonts/{web.name}"' in html
        assert f'url("fonts/{web.name}")' in css
        assert "{{ font_file }}" not in html
        assert "{{ font_file }}" not in css
    assert (site / "fonts/HeliMatnHand-v9.woff2").read_text() == "v9"
    assert not list(site.rglob("*.ttf"))


@pytest.mark.parametrize("suffix", [".ttf", ".woff2"])
def test_site_rejects_incomplete_releases(tmp_path, suffix):
    release_path("v28", tmp_path).with_suffix(suffix).touch()
    with pytest.raises(ValueError, match="Incomplete release"):
        build_site(tmp_path / "site", tmp_path)


def test_rebuild_preserves_published_files(tmp_path):
    source = release_path("v27")
    target = release_path("v27", tmp_path)
    _publish(source, target)
    rebuilt = tmp_path / "rebuilt.ttf"
    with TTFont(source, recalcTimestamp=False) as font:
        font["head"].created += 1
        font.save(rebuilt)
    _publish(rebuilt, target)
    with pytest.raises(ValueError, match="Use a new version"):
        _publish(release_path("v19"), target)
    for suffix in (".ttf", ".woff2"):
        assert target.with_suffix(suffix).read_bytes() == source.with_suffix(suffix).read_bytes()
