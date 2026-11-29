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
    args = argparse.Namespace(url=None, sitemap=sitemap)
    return _wayback_sitemap._collect_urls(args), asked


def test_off_origin_child_not_fetched_nor_returned(monkeypatch, capsys) -> None:
    evil = "https://evil.example/x.xml"
    urls, asked = _run(
        monkeypatch, _ROOT, {_ROOT: _index(_SAME, evil), _SAME: _LEAF}
    )
    assert asked == [_ROOT, _SAME]
    assert urls == ["https://pursueindex.com/a"]
    out = capsys.readouterr().out
    assert f"[wayback-save] WARN skipped off-origin child sitemap {evil}" in out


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


def test_off_origin_page_urls_still_pass_through(monkeypatch) -> None:
    page = "https://other.example/page"
    urls, _ = _run(monkeypatch, _ROOT, {_ROOT: _index(page)})
    assert urls == [page]


def test_local_file_keeps_following_any_child(monkeypatch) -> None:
    other = "https://evil.example/x.xml"
    urls, asked = _run(
        monkeypatch,
        "/tmp/local-sitemap.xml",
        {"/tmp/local-sitemap.xml": _index(_SAME, other), _SAME: _LEAF,
         other: _LEAF},
    )
    assert asked == ["/tmp/local-sitemap.xml", _SAME, other]
    assert urls == ["https://pursueindex.com/a"] * 2
