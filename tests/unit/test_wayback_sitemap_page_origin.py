"""Page URLs from the sitemap must be on the sitemap's origin before any request.

Only the sitemap read is faked; the HEAD probe and the save are faked so the
tests can assert they are never called for an off-origin page.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_sitemap  # noqa: E402
import wayback_save  # noqa: E402

_ROOT = "https://pursueindex.com/sitemap-index.xml"
_CHILD = "https://pursueindex.com/sitemap-0.xml"
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_GOOD = "https://pursueindex.com/a"
_EVIL = "https://evil.example/x"
_LOOK = "https://pursueindex.com.evil.example/x"


def _urlset(*locs: str) -> str:
    body = "".join(f"<url><loc>{u}</loc></url>" for u in locs)
    return f"<urlset {_NS}>{body}</urlset>"


def _index(*locs: str) -> str:
    body = "".join(f"<sitemap><loc>{u}</loc></sitemap>" for u in locs)
    return f"<sitemapindex {_NS}>{body}</sitemapindex>"


class _Calls:
    def __init__(self) -> None:
        self.heads: list[str] = []
        self.saves: list[str] = []


def _run(monkeypatch, tmp_path, pages: dict[str, str], *, url=None):
    calls = _Calls()
    monkeypatch.setattr(
        _wayback_sitemap, "_read_sitemap_text", lambda arg: pages[arg]
    )

    def head(u, **_kw):
        calls.heads.append(u)
        return 200

    def save(u, **_kw):
        calls.saves.append(u)
        return 200

    monkeypatch.setattr(wayback_save, "_head_origin_status", head)
    monkeypatch.setattr(wayback_save, "_submit_save", save)
    monkeypatch.setattr(wayback_save.time, "sleep", lambda _s: None)
    args = wayback_save._build_parser().parse_args(
        ["--sitemap", _ROOT, "--history", str(tmp_path / "h.json")]
        + [a for u in (url or []) for a in ("--url", u)]
    )
    assert isinstance(args, argparse.Namespace)
    return wayback_save._main_with_args(args), calls


def test_mixed_child_urlset(monkeypatch, tmp_path, capsys) -> None:
    pages = {_ROOT: _index(_CHILD), _CHILD: _urlset(_GOOD, _EVIL)}
    rc, calls = _run(monkeypatch, tmp_path, pages)
    out = capsys.readouterr().out
    assert rc == 0
    assert calls.heads == [_GOOD]
    assert [s for s in calls.saves if "evil" in s] == []
    assert len(calls.saves) == 1
    warn = (
        f"::warning::wayback-save: skipped off-origin page URL {_EVIL} "
        "(origin https://pursueindex.com/)"
    )
    assert out.count(warn) == 1
    assert "1 off-origin page URL(s) dropped" in out


def test_direct_page_in_root_index(monkeypatch, tmp_path, capsys) -> None:
    pages = {_ROOT: _index(_CHILD, _EVIL), _CHILD: _urlset(_GOOD)}
    rc, calls = _run(monkeypatch, tmp_path, pages)
    out = capsys.readouterr().out
    assert rc == 0
    assert calls.heads == [_GOOD]
    assert len(calls.saves) == 1
    assert out.count(f"skipped off-origin page URL {_EVIL} ") == 1


def test_lookalike_host_dropped(monkeypatch, tmp_path) -> None:
    pages = {_ROOT: _index(_CHILD), _CHILD: _urlset(_GOOD, _LOOK)}
    rc, calls = _run(monkeypatch, tmp_path, pages)
    assert rc == 0
    assert calls.heads == [_GOOD]


def test_scheme_and_host_case_kept(monkeypatch, tmp_path) -> None:
    upper = "HTTPS://PURSUEINDEX.COM/a"
    pages = {_ROOT: _index(_CHILD), _CHILD: _urlset(upper)}
    rc, calls = _run(monkeypatch, tmp_path, pages)
    assert rc == 0
    assert calls.heads == [upper]


def test_all_off_origin_fails(monkeypatch, tmp_path, capsys) -> None:
    pages = {_ROOT: _index(_CHILD), _CHILD: _urlset(_EVIL, _LOOK)}
    rc, calls = _run(monkeypatch, tmp_path, pages)
    out = capsys.readouterr().out
    assert rc == 1
    assert (
        "::error::wayback-save: every page URL was off-origin "
        "(2 dropped; origin https://pursueindex.com/); nothing to save"
    ) in out
    assert calls.heads == []
    assert calls.saves == []


def test_explicit_url_is_not_filtered(monkeypatch, tmp_path, capsys) -> None:
    rc, calls = _run(monkeypatch, tmp_path, {}, url=[_EVIL])
    out = capsys.readouterr().out
    assert rc == 0
    assert calls.heads == [_EVIL]
    assert len(calls.saves) == 1
    assert "off-origin page URL" not in out


def test_no_drop_note_when_none_dropped(monkeypatch, tmp_path, capsys) -> None:
    pages = {_ROOT: _index(_CHILD), _CHILD: _urlset(_GOOD)}
    _run(monkeypatch, tmp_path, pages)
    assert "off-origin" not in capsys.readouterr().out
