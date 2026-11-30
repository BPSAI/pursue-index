"""Child-sitemap fetches are limited to the ``--sitemap`` URL's own origin."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_sitemap  # noqa: E402

_ROOT = "https://pursueindex.com/sitemap-index.xml"
_SAME = "https://pursueindex.com/sitemap-0.xml"
_LEAF = (
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    "<url><loc>https://pursueindex.com/a</loc></url></urlset>"
)


def _index(*locs: str) -> str:
    body = "".join(f"<sitemap><loc>{loc}</loc></sitemap>" for loc in locs)
    return (
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{body}</sitemapindex>"
    )


def _run(
    monkeypatch: pytest.MonkeyPatch, sitemap: str, pages: dict[str, str]
):
    asked: list[str] = []

    def fake(arg: str) -> str:
        asked.append(arg)
        return pages.get(arg, _LEAF)

    monkeypatch.setattr(_wayback_sitemap, "_read_sitemap_text", fake)
    return _wayback_sitemap._collect(sitemap, None, None).urls, asked


def test_off_origin_child_not_fetched_nor_returned(monkeypatch, capsys) -> None:
    evil = "https://evil.example/x.xml"
    urls, asked = _run(
        monkeypatch, _ROOT, {_ROOT: _index(_SAME, evil), _SAME: _LEAF}
    )
    assert asked == [_ROOT, _SAME]
    assert urls == ["https://pursueindex.com/a"]
    out = capsys.readouterr().out
    assert (
        f"::warning::wayback-save: skipped child sitemap {evil}: "
        "off-origin (origin https://pursueindex.com/)"
    ) in out


def test_lookalike_host_not_fetched(monkeypatch) -> None:
    look = "https://pursueindex.com.evil.example/x.xml"
    urls, asked = _run(monkeypatch, _ROOT, {_ROOT: _index(look)})
    assert asked == [_ROOT]
    assert urls == []


def test_origin_match_is_case_insensitive(monkeypatch) -> None:
    root = "https://PursueIndex.com/sitemap-index.xml"
    urls, asked = _run(
        monkeypatch, root, {root: _index(_SAME), _SAME: _LEAF}
    )
    assert asked == [root, _SAME]
    assert urls == ["https://pursueindex.com/a"]


def test_off_origin_page_urls_are_dropped(monkeypatch) -> None:
    page = "https://other.example/page"
    urls, _ = _run(monkeypatch, _ROOT, {_ROOT: _index(page)})
    assert urls == []


_LOCAL = "/tmp/local-sitemap.xml"
_EVIL = "https://evil.example/x.xml"


def test_local_file_follows_on_origin_child_and_refuses_off_origin(
    monkeypatch, capsys
) -> None:
    urls, asked = _run(
        monkeypatch,
        _LOCAL,
        {_LOCAL: _index(_SAME, _EVIL), _SAME: _LEAF, _EVIL: _LEAF},
    )
    assert asked == [_LOCAL, _SAME]
    assert urls == ["https://pursueindex.com/a"]
    out = capsys.readouterr().out
    assert (
        f"::warning::wayback-save: skipped child sitemap {_EVIL}: "
        "off-origin (origin https://pursueindex.com/)"
    ) in out


def test_sitemap_origin_flag_changes_accepted_child(monkeypatch) -> None:
    www = "https://www.pursueindex.com/sitemap-0.xml"
    pages = {_LOCAL: _index(_SAME, www), _SAME: _LEAF, www: _LEAF}
    asked: list[str] = []

    def fake(arg: str) -> str:
        asked.append(arg)
        return pages.get(arg, _LEAF)

    monkeypatch.setattr(_wayback_sitemap, "_read_sitemap_text", fake)
    args = argparse.Namespace(
        url=None, sitemap=_LOCAL, sitemap_origin="https://www.pursueindex.com/"
    )
    _wayback_sitemap._collect(args.sitemap, args.sitemap_origin, args.url)
    assert asked == [_LOCAL, www]


def test_http_sitemap_ignores_sitemap_origin_flag(monkeypatch) -> None:
    pages = {_ROOT: _index(_SAME, "https://www.pursueindex.com/s.xml")}
    asked: list[str] = []

    def fake(arg: str) -> str:
        asked.append(arg)
        return pages.get(arg, _LEAF)

    monkeypatch.setattr(_wayback_sitemap, "_read_sitemap_text", fake)
    args = argparse.Namespace(
        url=None, sitemap=_ROOT, sitemap_origin="https://www.pursueindex.com/"
    )
    _wayback_sitemap._collect(args.sitemap, args.sitemap_origin, args.url)
    assert asked == [_ROOT, _SAME]


def test_none_origin_refuses_every_child(monkeypatch, capsys) -> None:
    asked: list[str] = []
    monkeypatch.setattr(
        _wayback_sitemap,
        "_read_sitemap_text",
        lambda arg: asked.append(arg) or _LEAF,
    )
    got = _wayback_sitemap._expand_sitemap_index(
        [_SAME, _EVIL, "https://pursueindex.com/page"], sitemap_origin=None
    )
    assert asked == []
    assert "https://pursueindex.com/page" in got.urls
    assert got.urls == ["https://pursueindex.com/page"]
    assert got.dropped == 2
    assert capsys.readouterr().out.count("::warning::") == 2


def test_cli_sitemap_origin_default_and_override() -> None:
    import _wayback_cli

    parser = _wayback_cli.build_parser(
        None, sitemap="x", history=Path("h"), delay=0.0,
        window_hours=1, max_urls=1,
    )
    assert parser.parse_args([]).sitemap_origin == "https://pursueindex.com/"
    got = parser.parse_args(["--sitemap-origin", "https://www.pursueindex.com/"])
    assert got.sitemap_origin == "https://www.pursueindex.com/"


def _main(monkeypatch, tmp_path, pages):
    import wayback_save

    monkeypatch.setattr(
        _wayback_sitemap, "_read_sitemap_text", lambda a: pages.get(a, _LEAF)
    )
    history = tmp_path / "h.json"
    history.write_text("{}", encoding="utf-8")
    args = wayback_save._build_parser().parse_args(
        ["--sitemap", _LOCAL, "--history", str(history), "--dry-run"]
    )
    return wayback_save._main_with_args(args)


def test_all_children_dropped_exits_one(monkeypatch, tmp_path, capsys) -> None:
    rc = _main(monkeypatch, tmp_path, {_LOCAL: _index(_EVIL, "https://evil.example/y.xml")})
    assert rc == 1
    assert (
        "::error::wayback-save: every child sitemap was refused "
        "(2 refused; origin https://pursueindex.com/); nothing to save"
    ) in capsys.readouterr().out


def test_partly_dropped_exits_zero_with_warning_per_drop(
    monkeypatch, tmp_path, capsys
) -> None:
    rc = _main(
        monkeypatch, tmp_path, {_LOCAL: _index(_SAME, _EVIL), _SAME: _LEAF}
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert out.count("::warning::wayback-save: skipped child sitemap") == 1
    assert "::error::" not in out
