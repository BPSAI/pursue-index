"""Every reason a child sitemap is not read is counted and annotated once."""

from __future__ import annotations

import contextlib
import sys
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import pytest

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_sitemap  # noqa: E402
import wayback_save  # noqa: E402
from _wayback_annotations import escape_command as esc  # noqa: E402

_ORIGIN = "https://pursueindex.com/"
_ROOT = "https://pursueindex.com/sitemap-index.xml"
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_LEAF = f'<urlset {_NS}><url><loc>https://pursueindex.com/a</loc></url></urlset>'
_BIG = b" " * (_wayback_sitemap.MAX_SITEMAP_BYTES + 10)

REASONS = [
    "off-origin",
    "off-origin-redirect",
    "oversize",
    "non-utf8",
    "xml-parse-error",
    "url-error",
    "timeout",
    "local-decode-error",
    "local-oversize",
]


class _Resp:
    def __init__(self, body: bytes, final: str) -> None:
        self._body, self._final = body, final

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def geturl(self) -> str:
        return self._final

    def read(self, n: int | None = None) -> bytes:
        return self._body if n is None or n < 0 else self._body[:n]


def _index(*locs: str) -> str:
    body = "".join(f"<sitemap><loc>{loc}</loc></sitemap>" for loc in locs)
    return f"<sitemapindex {_NS}>{body}</sitemapindex>"


def _attempt(fn):
    """Run ``fn``; return ``(result, escaped_exception_or_None)``."""
    try:
        return fn(), None
    except Exception as exc:  # noqa: BLE001 - surfaced through an assertion
        return None, exc


def _raise_on_broken(real):
    def parse(xml: str):
        if "<broken/>" in xml:
            raise ET.ParseError("syntax error: line 1, column 0")
        return real(xml)

    return parse


def _world(reason: str, tmp_path: Path, n: int = 1):
    """Return ``(children, patches)`` that make every child fail for ``reason``."""
    local = reason.startswith("local-")
    if local:
        children = [str(tmp_path / f"c{i}.xml") for i in range(n)]
        data = b"\xff\xfe<urlset/>" if reason == "local-decode-error" else _BIG
        for child in children:
            Path(child).write_bytes(data)
    elif reason == "off-origin":
        children = [f"https://evil.example/c{i}.xml" for i in range(n)]
    else:
        children = [f"https://pursueindex.com/c{i}.xml" for i in range(n)]

    def opener(req, timeout=30):
        url = req.full_url
        if url == _ROOT:
            return _Resp(_index(*children).encode(), url)
        if reason == "off-origin-redirect":
            return _Resp(_LEAF.encode(), "https://evil.example/x.xml")
        if reason == "oversize":
            return _Resp(_BIG, url)
        if reason == "non-utf8":
            return _Resp(b"\xff\xfe<urlset/>", url)
        if reason == "xml-parse-error":
            return _Resp(b"<broken/>", url)
        if reason == "url-error":
            raise urllib.error.URLError("no route")
        if reason == "timeout":
            raise TimeoutError("timed out")
        return _Resp(_LEAF.encode(), url)

    stack = contextlib.ExitStack()
    stack.enter_context(patch.object(_wayback_sitemap, "_open", opener))
    stack.enter_context(
        patch.object(
            _wayback_sitemap,
            "parse_sitemap_urls",
            _raise_on_broken(_wayback_sitemap.parse_sitemap_urls),
        )
    )
    if local:
        # A local path is never same-origin; pretend it is so the read runs.
        stack.enter_context(patch.object(_wayback_sitemap, "_same_origin", lambda u, o: True))
    return children, stack


@pytest.mark.parametrize("reason", REASONS)
def test_every_child_refusal_is_counted_and_warned_once(reason, tmp_path, capsys) -> None:
    children, stack = _world(reason, tmp_path)
    with stack:
        got, err = _attempt(
            lambda: _wayback_sitemap._expand_sitemap_index(
                children, sitemap_origin=_ORIGIN
            )
        )
    assert err is None, f"refusal escaped as {err!r}"
    assert got.urls == []
    assert got.dropped == 1
    out = capsys.readouterr().out
    warned = [ln for ln in out.splitlines() if ln.startswith("::warning::")]
    assert len(warned) == 1
    assert f"skipped child sitemap {esc(children[0])}: " in warned[0]
    assert "WARN failed to expand" not in out


def _main(sitemap: str) -> int:
    args = wayback_save._build_parser().parse_args(["--sitemap", sitemap, "--dry-run"])
    return wayback_save._main_with_args(args)


@pytest.mark.parametrize("reason", REASONS)
def test_all_children_refused_exits_one(reason, tmp_path, capsys) -> None:
    _children, stack = _world(reason, tmp_path, n=2)
    with stack:
        rc, err = _attempt(lambda: _main(_ROOT))
    assert err is None, f"refusal escaped as {err!r}"
    assert rc == 1
    out = capsys.readouterr().out
    assert "::error::wayback-save: every child sitemap was refused (2 refused" in out


# --- the root sitemap ---------------------------------------------------


def _serving(body: bytes):
    def fake(req, timeout=30):
        return _Resp(body, _ROOT)

    return fake


def test_root_xml_parse_error_exits_one(capsys) -> None:
    parse = _raise_on_broken(_wayback_sitemap.parse_sitemap_urls)
    with (
        patch.object(_wayback_sitemap, "_open", _serving(b"<broken/>")),
        patch.object(_wayback_sitemap, "parse_sitemap_urls", parse),
    ):
        rc, err = _attempt(lambda: _main(_ROOT))
    assert err is None, f"refusal escaped as {err!r}"
    assert rc == 1
    assert "::error::wayback-save: refused to read the sitemap" in capsys.readouterr().out


def test_local_root_decode_error_exits_one(tmp_path, capsys) -> None:
    path = tmp_path / "s.xml"
    path.write_bytes(b"\xff\xfe<urlset/>")
    rc, err = _attempt(lambda: _main(str(path)))
    assert err is None, f"refusal escaped as {err!r}"
    assert rc == 1
    out = capsys.readouterr().out
    assert out.startswith("::error::wayback-save: refused to read the sitemap")
    assert "not valid UTF-8" in out


def test_local_root_oversize_exits_one(tmp_path, capsys) -> None:
    path = tmp_path / "s.xml"
    path.write_bytes(_BIG)
    rc, err = _attempt(lambda: _main(str(path)))
    assert err is None, f"refusal escaped as {err!r}"
    assert rc == 1
    out = capsys.readouterr().out
    assert out.startswith("::error::wayback-save: refused to read the sitemap")
    assert "response exceeds" in out


@pytest.mark.parametrize(
    "exc", [urllib.error.URLError("no route"), TimeoutError("timed out")]
)
def test_root_network_errors_stay_graceful(exc, capsys) -> None:
    def boom(req, timeout=30):
        raise exc

    with patch.object(_wayback_sitemap, "_open", boom):
        assert _main(_ROOT) == 0
    assert "could not read sitemap" in capsys.readouterr().out
