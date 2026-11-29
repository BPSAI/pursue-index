"""A refused read of the top-level sitemap fails the run; an unreachable one does not."""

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
_EVIL = "https://evil.example/sitemap-index.xml"
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_REFUSED = f"::error::wayback-save: refused to read the sitemap {_ROOT}: "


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


def _serving(body: bytes, final: str = _ROOT):
    def fake(req, timeout=30):
        return _Resp(body, final)

    return fake


def _raising(exc: BaseException):
    def fake(req, timeout=30):
        raise exc

    return fake


def _main(sitemap: str, opener) -> int:
    args = wayback_save._build_parser().parse_args(["--sitemap", sitemap, "--dry-run"])
    with patch.object(_wayback_sitemap, "_open", opener):
        return wayback_save._main_with_args(args)


def test_top_level_redirected_off_origin_fails(capsys) -> None:
    assert _main(_ROOT, _serving(b"<urlset/>", _EVIL)) == 1
    out = capsys.readouterr().out
    assert out.startswith(_REFUSED) and "redirected off-origin" in out


def test_top_level_redirect_refused_by_the_handler_fails(capsys) -> None:
    refuse = _raising(_wayback_sitemap.OffOriginRedirectError(_EVIL))
    assert _main(_ROOT, refuse) == 1
    assert capsys.readouterr().out.startswith(_REFUSED)


def test_oversized_top_level_fails(capsys) -> None:
    big = f"<urlset {_NS}>".encode() + b" " * (10 * 1024 * 1024 + 10)
    assert _main(_ROOT, _serving(big)) == 1
    out = capsys.readouterr().out
    assert out.startswith(_REFUSED) and "response exceeds" in out


def test_non_utf8_top_level_fails(capsys) -> None:
    assert _main(_ROOT, _serving(b"\xff\xfe<urlset/>")) == 1
    out = capsys.readouterr().out
    assert out.startswith(_REFUSED) and "not valid UTF-8" in out


def test_refusal_reason_is_escaped(capsys) -> None:
    evil = "https://evil.example/a%0Ab"
    assert _main(_ROOT, _serving(b"<urlset/>", evil)) == 1
    out = capsys.readouterr().out
    assert out.startswith(_REFUSED) and out.count("\n") == 1


@pytest.mark.parametrize(
    "exc",
    [TimeoutError("timed out"), OSError("network is unreachable")],
)
def test_unreachable_top_level_stays_graceful(exc, capsys) -> None:
    assert _main(_ROOT, _raising(exc)) == 0
    assert "could not read sitemap" in capsys.readouterr().out


def test_url_error_stays_graceful(capsys) -> None:
    import urllib.error

    assert _main(_ROOT, _raising(urllib.error.URLError("no route"))) == 0
    assert "could not read sitemap" in capsys.readouterr().out


def test_missing_local_file_stays_graceful(tmp_path, capsys) -> None:
    assert _main(str(tmp_path / "absent.xml"), _serving(b"")) == 0
    assert "could not read sitemap" in capsys.readouterr().out


def test_every_refusal_shares_one_base_type() -> None:
    base = getattr(_wayback_sitemap, "SitemapRefusedError", None)
    assert base is not None and issubclass(base, OSError)
    assert issubclass(_wayback_sitemap.OffOriginRedirectError, base)
    assert issubclass(_wayback_sitemap.SitemapTooLargeError, base)
    with pytest.raises(OSError) as plain:
        _wayback_sitemap._read_sitemap_text("http://pursueindex.com/s.xml")
    assert isinstance(plain.value, base)
