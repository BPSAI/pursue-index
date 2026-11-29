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
