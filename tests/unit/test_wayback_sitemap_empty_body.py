"""A body that parses to zero sitemap entries is a refusal, via the REAL parser.

Nothing here patches the parser: only the network open is faked, so an HTTP 200
HTML page (a bot challenge or maintenance page) goes through the real
``parse_sitemap_urls``. An otherwise well-formed but empty ``<urlset>`` has zero
entries too, so it is refused the same way.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_sitemap  # noqa: E402
import wayback_save  # noqa: E402

_ROOT = "https://pursueindex.com/sitemap-index.xml"
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_HTML = (
    b"<!DOCTYPE html><html><head><title>Just a moment...</title></head>"
    b"<body><h1>Checking your browser before accessing the site.</h1>"
    b"<p>This process is automatic.</p></body></html>"
)
_EMPTY_URLSET = f'<urlset {_NS}></urlset>'.encode()
_LEAF = f'<urlset {_NS}><url><loc>https://pursueindex.com/a</loc></url></urlset>'.encode()
_REASON = "empty or not a sitemap"
_ERR = f"::error::wayback-save: could not read the sitemap {_ROOT}: {_REASON}"


class _Resp:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def geturl(self) -> str:
        return _ROOT

    def read(self, n: int = -1) -> bytes:
        n = len(self._body) if n < 0 else n
        chunk, self._body = self._body[:n], self._body[n:]
        return chunk


def _opener(bodies: dict[str, list[bytes]]):
    """Serve ``bodies[url]`` in order (last one repeats); count calls per URL."""
    calls: dict[str, int] = {}

    def opener(req, timeout=30):
        url = req.full_url
        seen = calls.get(url, 0)
        calls[url] = seen + 1
        steps = bodies[url]
        return _Resp(steps[min(seen, len(steps) - 1)])

    opener.calls = calls  # type: ignore[attr-defined]
    return opener


def _index(*children: str) -> bytes:
    entries = "".join(f"<sitemap><loc>{c}</loc></sitemap>" for c in children)
    return f"<sitemapindex {_NS}>{entries}</sitemapindex>".encode()


@pytest.fixture
def sleeps(monkeypatch) -> list[float]:
    waited: list[float] = []
    monkeypatch.setattr(_wayback_sitemap, "_sleep", waited.append)
    return waited


def _main(opener) -> int:
    args = wayback_save._build_parser().parse_args(["--sitemap", _ROOT, "--dry-run"])
    with patch.object(_wayback_sitemap, "_open", opener):
        return wayback_save._main_with_args(args)


@pytest.mark.parametrize("body", [_HTML, _EMPTY_URLSET], ids=["html-page", "empty-urlset"])
def test_zero_entry_root_fails_after_three_attempts(body, sleeps, capsys) -> None:
    opener = _opener({_ROOT: [body]})
    assert _main(opener) == 1
    out = capsys.readouterr().out
    assert [ln for ln in out.splitlines() if ln.startswith("::error::")] == [_ERR]
    assert "no URLs to consider" not in out
    assert opener.calls[_ROOT] == 3
    assert sleeps == [30, 90]


def test_html_root_that_recovers_on_attempt_two_is_read(sleeps, capsys) -> None:
    opener = _opener({_ROOT: [_HTML, _LEAF]})
    assert _main(opener) == 0
    out = capsys.readouterr().out
    assert "::error::" not in out
    assert opener.calls[_ROOT] == 2
    assert sleeps == [30]


def test_html_child_is_one_counted_refusal(sleeps, capsys) -> None:
    good, bad = "https://pursueindex.com/good.xml", "https://pursueindex.com/bad.xml"
    opener = _opener({_ROOT: [_index(good, bad)], good: [_LEAF], bad: [_HTML]})
    assert _main(opener) == 0
    out = capsys.readouterr().out
    warnings = [ln for ln in out.splitlines() if ln.startswith("::warning::")]
    assert warnings == [
        f"::warning::wayback-save: skipped child sitemap {bad}: {_REASON}"
    ]
    assert opener.calls[bad] == 1  # children are never retried
    assert sleeps == []


def test_all_html_children_fail_the_run(sleeps, capsys) -> None:
    kids = ["https://pursueindex.com/a.xml", "https://pursueindex.com/b.xml"]
    opener = _opener({_ROOT: [_index(*kids)], kids[0]: [_HTML], kids[1]: [_HTML]})
    assert _main(opener) == 1
    out = capsys.readouterr().out
    assert out.count("::warning::") == 2
    assert "every child sitemap was refused" in out


def test_retry_constants_must_agree() -> None:
    check = getattr(_wayback_sitemap, "check_retry_constants", None)
    assert check is not None
    check(3, (30, 90))
    with pytest.raises(ValueError, match="ROOT_RETRY_WAITS"):
        check(3, (30,))
    with pytest.raises(ValueError, match="ROOT_RETRY_WAITS"):
        check(2, (30, 90))
