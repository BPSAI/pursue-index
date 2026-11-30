"""A root sitemap that is not read, for any reason, fails the run after bounded retries."""

from __future__ import annotations

import http.client
import io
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

_ROOT = "https://pursueindex.com/sitemap-index.xml"
_EVIL = "https://evil.example/sitemap-index.xml"
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_LEAF = f'<urlset {_NS}><url><loc>https://pursueindex.com/a</loc></url></urlset>'
_BIG = b" " * (10 * 1024 * 1024 + 10)
_ERR = f"::error::wayback-save: could not read the sitemap {_ROOT}: "


class _Resp:
    def __init__(self, body: bytes, final: str = _ROOT) -> None:
        self._body, self._final = body, final

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def geturl(self) -> str:
        return self._final

    def read(self, n: int | None = None) -> bytes:
        n = len(self._body) if n is None or n < 0 else n
        chunk, self._body = self._body[:n], self._body[n:]
        return chunk


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(_ROOT, code, "boom", {}, io.BytesIO(b""))  # type: ignore[arg-type]


class _Script:
    """An opener that plays ``steps`` in order (exception -> raised, bytes -> served)."""

    def __init__(self, *steps) -> None:
        self.steps = list(steps)
        self.calls = 0

    def __call__(self, req, timeout=30):
        step = self.steps[min(self.calls, len(self.steps) - 1)]
        self.calls += 1
        if isinstance(step, BaseException):
            raise step
        if isinstance(step, tuple):
            return _Resp(*step)
        return _Resp(step)


@pytest.fixture
def sleeps(monkeypatch) -> list[float]:
    waited: list[float] = []
    monkeypatch.setattr(_wayback_sitemap, "_sleep", waited.append, raising=False)
    return waited


def _main(sitemap: str, opener) -> int:
    args = wayback_save._build_parser().parse_args(["--sitemap", sitemap, "--dry-run"])
    with patch.object(_wayback_sitemap, "_open", opener):
        return wayback_save._main_with_args(args)


def _broken_parse(real):
    def parse(xml: str):
        if "<broken/>" in xml:
            raise ET.ParseError("syntax error: line 1, column 0")
        return real(xml)

    return parse


# id -> (sitemap arg, step, retried?)
_CASES = {
    "url-error": (_ROOT, urllib.error.URLError("no route"), True),
    "timeout": (_ROOT, TimeoutError("timed out"), True),
    "connection-refused": (_ROOT, ConnectionRefusedError("refused"), True),
    "http-503": (_ROOT, _http_error(503), True),
    "http-404": (_ROOT, _http_error(404), False),
    # http.client protocol errors are transient, as on the child path: retried.
    "incomplete-read": (_ROOT, http.client.IncompleteRead(b"x"), True),
    "bad-status-line": (_ROOT, http.client.BadStatusLine("garbage"), True),
    "backstop-parser-raises": (_ROOT, b"<broken/>", False),
    "off-origin-redirect": (_ROOT, (b"<urlset/>", _EVIL), False),
    "oversize": (_ROOT, _BIG, False),
    "non-utf8": (_ROOT, b"\xff\xfe<urlset/>", False),
}


@pytest.mark.parametrize("case", list(_CASES))
def test_unread_root_fails_the_run(case, sleeps, capsys) -> None:
    sitemap, step, retried = _CASES[case]
    opener = _Script(step)
    parse = _broken_parse(_wayback_sitemap.parse_sitemap_urls)
    with patch.object(_wayback_sitemap, "parse_sitemap_urls", parse):
        assert _main(sitemap, opener) == 1
    out = capsys.readouterr().out
    errors = [ln for ln in out.splitlines() if ln.startswith("::error::")]
    assert len(errors) == 1 and errors[0].startswith(_ERR)
    assert "could not read sitemap:" not in out
    assert opener.calls == (3 if retried else 1)
    assert sleeps == ([30, 90] if retried else [])


def test_missing_local_file_fails_the_run_without_retry(tmp_path, sleeps, capsys) -> None:
    missing = str(tmp_path / "absent.xml")
    assert _main(missing, _Script(b"")) == 1
    out = capsys.readouterr().out
    assert out.startswith(f"::error::wayback-save: could not read the sitemap {missing}: ")
    assert sleeps == []


@pytest.mark.parametrize("fails", [1, 2])
def test_transient_error_that_clears_still_reads_the_root(fails, sleeps, capsys) -> None:
    opener = _Script(*[TimeoutError("timed out")] * fails, _LEAF.encode())
    assert _main(_ROOT, opener) == 0
    assert opener.calls == fails + 1
    assert sleeps == [30, 90][:fails]
    out = capsys.readouterr().out
    assert "::error::" not in out
    assert (
        "[wayback-save] root sitemap fetch failed (timed out); retry 1 of 2 in 30 s"
        in out
    )


def test_http_protocol_error_that_clears_still_reads_the_root(sleeps, capsys) -> None:
    """An http.client.HTTPException on the root is retried like a network error."""
    opener = _Script(http.client.IncompleteRead(b"x"), _LEAF.encode())
    assert _main(_ROOT, opener) == 0
    assert opener.calls == 2
    assert sleeps == [30]
    assert "::error::" not in capsys.readouterr().out


def test_urls_are_collected_after_a_retry(sleeps) -> None:
    opener = _Script(urllib.error.URLError("flap"), _LEAF.encode())
    args = wayback_save._build_parser().parse_args(["--sitemap", _ROOT])
    with patch.object(_wayback_sitemap, "_open", opener):
        urls = _wayback_sitemap._collect(args.sitemap, args.sitemap_origin, args.url).urls
    assert urls == ["https://pursueindex.com/a"]
    assert sleeps == [30]


def test_retry_log_lines_name_both_waits(sleeps, capsys) -> None:
    assert _main(_ROOT, _Script(TimeoutError("timed out"))) == 1
    out = capsys.readouterr().out
    assert "root sitemap fetch failed (timed out); retry 1 of 2 in 30 s" in out
    assert "root sitemap fetch failed (timed out); retry 2 of 2 in 90 s" in out


def test_attempts_are_capped_at_three(sleeps) -> None:
    opener = _Script(_http_error(503))
    assert _main(_ROOT, opener) == 1
    assert opener.calls == 3


def test_retry_constants() -> None:
    assert getattr(_wayback_sitemap, "ROOT_FETCH_ATTEMPTS", None) == 3
    assert getattr(_wayback_sitemap, "ROOT_RETRY_WAITS", None) == (30, 90)


def test_error_line_is_escaped_and_single(sleeps, capsys) -> None:
    assert _main(_ROOT, _Script(urllib.error.URLError("a\n::error::x"))) == 1
    out = capsys.readouterr().out
    assert [ln for ln in out.splitlines() if ln.startswith("::error::")] == [
        ln for ln in out.splitlines() if ln.startswith(_ERR)
    ]
    assert "%0A::error::x" in out


def test_children_are_not_retried(sleeps) -> None:
    child = "https://pursueindex.com/c.xml"
    index = f"<sitemapindex {_NS}><sitemap><loc>{child}</loc></sitemap></sitemapindex>"
    calls: list[str] = []

    def opener(req, timeout=30):
        calls.append(req.full_url)
        if req.full_url == _ROOT:
            return _Resp(index.encode())
        raise TimeoutError("timed out")

    assert _main(_ROOT, opener) == 1
    assert calls == [_ROOT, child]
    assert sleeps == []
