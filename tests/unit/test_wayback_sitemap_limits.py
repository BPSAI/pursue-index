"""Bounded resources on the sitemap fetch: child count, origin scheme, read time."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_read  # noqa: E402
import _wayback_sitemap  # noqa: E402

_ROOT = "https://pursueindex.com/sitemap-index.xml"
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_LEAF = f'<urlset {_NS}><url><loc>https://pursueindex.com/a</loc></url></urlset>'


def _index(*locs: str) -> str:
    body = "".join(f"<sitemap><loc>{loc}</loc></sitemap>" for loc in locs)
    return f"<sitemapindex {_NS}>{body}</sitemapindex>"


class _Resp:
    """A response that serves its body once, in as many reads as asked for."""

    def __init__(self, body: bytes, url: str, on_read=None) -> None:
        self._body, self._url, self._on_read = body, url, on_read

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def geturl(self) -> str:
        return self._url

    def read(self, n: int = -1) -> bytes:
        if self._on_read:
            self._on_read()
        n = len(self._body) if n is None or n < 0 else n
        chunk, self._body = self._body[:n], self._body[n:]
        return chunk


def _collect(opener):
    args = argparse.Namespace(url=None, sitemap=_ROOT)
    with patch.object(_wayback_sitemap, "_open", opener), patch.object(
        _wayback_sitemap, "_sleep", lambda s: None
    ):
        return _wayback_sitemap._collect(args)


# --- item 1: child-sitemap cap ------------------------------------------


def test_child_sitemaps_are_capped(capsys) -> None:
    kids = [f"https://pursueindex.com/sitemap-{i}.xml" for i in range(52)]
    asked: list[str] = []

    def opener(req, timeout=30):
        asked.append(req.full_url)
        body = _index(*kids) if req.full_url == _ROOT else _LEAF
        return _Resp(body.encode(), req.full_url)

    got = _collect(opener)
    assert len(asked) == 1 + 50
    assert kids[50] not in asked and kids[51] not in asked
    assert got.dropped == 2
    assert _wayback_sitemap.all_dropped_error(got) is None
    out = capsys.readouterr().out
    assert out.count("over the child-sitemap limit (50)") == 2
    assert out.count("::warning::") == 2
    assert _wayback_sitemap.MAX_CHILD_SITEMAPS == 50


# --- item 2: --sitemap-origin must be https ------------------------------



def test_off_origin_child_past_the_cap_is_labelled_off_origin(capsys) -> None:
    """The origin check runs before the cap: an off-origin child is always
    reported as off-origin, and only same-origin children count toward it."""
    kids = [f"https://pursueindex.com/sitemap-{i}.xml" for i in range(50)]
    evil = "https://evil.example/late.xml"

    def opener(req, timeout=30):
        body = _index(*kids, evil) if req.full_url == _ROOT else _LEAF
        return _Resp(body.encode(), req.full_url)

    got = _collect(opener)
    assert got.dropped == 1
    out = capsys.readouterr().out
    assert f"skipped child sitemap {evil}: off-origin" in out
    assert "over the child-sitemap limit" not in out

def _parser():
    from _wayback_cli import build_parser

    return build_parser(
        None, sitemap="s.xml", history=Path("h.json"), delay=0.0,
        window_hours=24, max_urls=10,
    )


def test_http_sitemap_origin_is_an_argument_error(capsys) -> None:
    with pytest.raises(SystemExit) as err:
        _parser().parse_args(["--sitemap-origin", "http://staging.example/"])
    assert err.value.code == 2
    assert "https" in capsys.readouterr().err


@pytest.mark.parametrize("origin", ["https://staging.example/", "HTTPS://Staging.Example/"])
def test_https_sitemap_origin_is_kept(origin: str) -> None:
    assert _parser().parse_args(["--sitemap-origin", origin]).sitemap_origin == origin


# --- item 3: wall-clock budget per sitemap read --------------------------


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _dripping(clock: _Clock, body: str, step: float, url: str):
    """A response whose every read() takes ``step`` seconds of the fake clock."""

    def on_read() -> None:
        clock.now += step

    return _Resp(body.encode(), url, on_read)


def test_slow_child_read_is_refused_and_counted(capsys) -> None:
    clock = _Clock()
    kid = "https://pursueindex.com/sitemap-0.xml"

    def opener(req, timeout=30):
        if req.full_url == _ROOT:
            return _Resp(_index(kid).encode(), _ROOT)
        return _dripping(clock, _LEAF, 200.0, req.full_url)

    with patch.object(_wayback_sitemap, "_monotonic", clock, create=True):
        got = _collect(opener)
    assert got.dropped == 1
    assert "skipped child sitemap " + kid + ": read exceeded 120 s" in (
        capsys.readouterr().out
    )
    assert _wayback_read.SITEMAP_READ_BUDGET_SECONDS == 120


def test_slow_root_read_is_retried_then_fails(capsys) -> None:
    clock = _Clock()
    opened: list[str] = []

    def opener(req, timeout=30):
        opened.append(req.full_url)
        return _dripping(clock, _index(), 200.0, _ROOT)

    args = argparse.Namespace(url=None, sitemap=_ROOT)
    with patch.object(_wayback_sitemap, "_open", opener), patch.object(
        _wayback_sitemap, "_sleep", lambda s: None
    ), patch.object(_wayback_sitemap, "_monotonic", clock, create=True):
        rc = _wayback_sitemap.collect_or_exit(args)
    assert rc == 1
    assert len(opened) == _wayback_sitemap.ROOT_FETCH_ATTEMPTS
    out = capsys.readouterr().out
    assert "::error::wayback-save: could not read the sitemap" in out
    assert "read exceeded 120 s" in out


def test_read_inside_the_budget_succeeds() -> None:
    clock = _Clock()

    def opener(req, timeout=30):
        return _dripping(clock, _LEAF, 1.0, req.full_url)

    with patch.object(_wayback_sitemap, "_monotonic", clock, create=True):
        got = _collect(opener)
    assert got.urls == ["https://pursueindex.com/a"]


# --- aggregate child-expansion budget -------------------------------------


def test_child_expansion_budget_refuses_the_remaining_children(capsys) -> None:
    clock = _Clock()
    kids = [f"https://pursueindex.com/sitemap-{i}.xml" for i in range(3)]
    asked: list[str] = []

    def opener(req, timeout=30):
        asked.append(req.full_url)
        if req.full_url == _ROOT:
            return _Resp(_index(*kids).encode(), _ROOT)
        clock.now += 400.0
        return _Resp(_LEAF.encode(), req.full_url)

    with patch.object(_wayback_sitemap, "_monotonic", clock, create=True):
        got = _collect(opener)
    assert asked == [_ROOT, kids[0], kids[1]]
    assert got.dropped == 1
    assert _wayback_sitemap.all_dropped_error(got) is None
    assert _wayback_sitemap.CHILD_EXPANSION_BUDGET_SECONDS == 600
    assert (
        f"skipped child sitemap {kids[2]}: over the child-expansion time budget (600 s)"
        in capsys.readouterr().out
    )


# --- one source of truth for the per-read budget ---------------------------


def test_read_budget_has_one_documented_constant() -> None:
    assert not hasattr(_wayback_sitemap, "SITEMAP_READ_BUDGET_SECONDS")


def test_patching_the_read_budget_changes_the_behaviour(capsys) -> None:
    clock = _Clock()
    kid = "https://pursueindex.com/sitemap-0.xml"

    def opener(req, timeout=30):
        if req.full_url == _ROOT:
            return _Resp(_index(kid).encode(), _ROOT)
        return _dripping(clock, _LEAF, 200.0, req.full_url)

    with patch.object(_wayback_sitemap, "_monotonic", clock, create=True), patch.object(
        _wayback_read, "SITEMAP_READ_BUDGET_SECONDS", 1000
    ):
        got = _collect(opener)
    assert got.dropped == 0
    assert got.urls == ["https://pursueindex.com/a"]


# --- full --sitemap-origin validation --------------------------------------


@pytest.mark.parametrize(
    "origin", ["https://", "https:///x", "https:pursueindex.com", "https://:443/"]
)
def test_malformed_https_sitemap_origin_is_an_argument_error(origin: str, capsys) -> None:
    try:
        _parser().parse_args(["--sitemap-origin", origin])
        code = None
    except SystemExit as err:
        code = err.code
    assert code == 2
    assert "https" in capsys.readouterr().err


@pytest.mark.parametrize("origin", ["https://pursueindex.com/", "HTTPS://PursueIndex.com"])
def test_well_formed_sitemap_origin_is_kept(origin: str) -> None:
    assert _parser().parse_args(["--sitemap-origin", origin]).sitemap_origin == origin
