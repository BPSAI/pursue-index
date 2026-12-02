"""Sitemap fetch hardening: redirects, size cap, annotation escaping."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_origin  # noqa: E402
import _wayback_sitemap  # noqa: E402
import wayback_save  # noqa: E402

_ROOT = "https://pursueindex.com/sitemap-index.xml"
_CHILD = "https://pursueindex.com/sitemap-0.xml"
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_LEAF = f'<urlset {_NS}><url><loc>https://pursueindex.com/a</loc></url></urlset>'


def _index(*locs: str) -> str:
    body = "".join(f"<sitemap><loc>{loc}</loc></sitemap>" for loc in locs)
    return f"<sitemapindex {_NS}>{body}</sitemapindex>"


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
        n = len(self._body) if n is None or n < 0 else n
        chunk, self._body = self._body[:n], self._body[n:]
        return chunk


def _opener(table: dict[str, tuple[str, str]], asked: list[str] | None = None):
    """``table[url] = (body, final_url)``; unknown urls serve the leaf."""

    def fake(req, timeout=30):
        url = req if isinstance(req, str) else req.full_url
        if asked is not None:
            asked.append(url)
        body, final = table.get(url, (_LEAF, url))
        return _Resp(body.encode(), final)

    return fake


def _collect(sitemap: str, opener):
    with patch.object(_wayback_sitemap, "_open", opener):
        return _wayback_sitemap._collect(sitemap, None, None)


# --- row 1: redirect off-origin ---------------------------------------


def test_child_redirected_off_origin_is_dropped(capsys) -> None:
    evil = "https://evil.example/x.xml"
    table = {_ROOT: (_index(_CHILD), _ROOT), _CHILD: (_LEAF, evil)}
    got = _collect(_ROOT, _opener(table))
    assert got.urls == []
    assert got.dropped == 1
    out = capsys.readouterr().out
    assert f"skipped child sitemap {_CHILD}: redirected off-origin to {evil}" in out


def test_top_level_redirected_off_origin_is_refused() -> None:
    evil = "https://evil.example/x.xml"
    table = {_ROOT: (_index(_CHILD), evil)}
    with (
        patch.object(_wayback_sitemap, "_open", _opener(table)),
        pytest.raises(OSError, match="redirected"),
    ):
        _wayback_sitemap._collect(_ROOT, None, None)


# --- row 2: size cap ---------------------------------------------------


def test_oversized_child_is_a_failed_fetch(capsys) -> None:
    big = f"<urlset {_NS}>" + " " * (10 * 1024 * 1024 + 10) + "</urlset>"
    table = {_ROOT: (_index(_CHILD), _ROOT), _CHILD: (big, _CHILD)}
    got = _collect(_ROOT, _opener(table))
    assert got.urls == []
    out = capsys.readouterr().out
    assert got.dropped == 1
    assert f"skipped child sitemap {_CHILD}: response exceeds 10485760 bytes" in out


# --- row 3: all-dropped wording ---------------------------------------


def test_all_dropped_with_page_urls_defers_the_failure() -> None:
    collected = _wayback_sitemap.Collected(
        ["https://pursueindex.com/a", "https://pursueindex.com/b"],
        2, 2, "https://pursueindex.com/",
    )
    assert _wayback_sitemap.all_dropped_error(collected) is None
    deferred = _wayback_sitemap.defer_all_dropped(collected)
    assert deferred.deferred_error == (
        "::error::wayback-save: every child sitemap was refused "
        "(2 refused; origin https://pursueindex.com/)"
    )


def test_all_dropped_with_no_urls_keeps_old_text() -> None:
    collected = _wayback_sitemap.Collected([], 2, 2, "https://pursueindex.com/")
    msg = _wayback_sitemap.all_dropped_error(collected)
    assert msg is not None and msg.endswith("; nothing to save")


# --- row 4: escaping ---------------------------------------------------


def test_url_with_newline_cannot_inject_a_command(capsys) -> None:
    nasty = "https://evil.example/a\n::error::injected.xml"
    table = {_ROOT: (_index(nasty), _ROOT)}
    _collect(_ROOT, _opener(table))
    out = capsys.readouterr().out
    assert not [ln for ln in out.splitlines() if ln.startswith("::error::")]
    assert "%0A::error::injected" in out
    assert len([ln for ln in out.splitlines() if ln.startswith("::warning::")]) == 1


def test_save_failure_warning_escapes_url(capsys, tmp_path) -> None:
    nasty = "https://pursueindex.com/a\r\n::error::x"
    with patch.object(wayback_save, "_submit_save", return_value=429):
        wayback_save._run_plan(
            [nasty], delay_seconds=0, history=None, history_path=None
        )
    out = capsys.readouterr().out
    assert not [ln for ln in out.splitlines() if ln.startswith("::error::")]
    assert "%0D%0A::error::x" in out


def test_percent_is_escaped(capsys) -> None:
    table = {_ROOT: (_index("https://evil.example/100%.xml"), _ROOT)}
    _collect(_ROOT, _opener(table))
    assert "100%25.xml" in capsys.readouterr().out


# --- rows 5, 6: main-level errors -------------------------------------


def _main(sitemap: str, opener) -> int:
    args = wayback_save._build_parser().parse_args(["--sitemap", sitemap, "--dry-run"])
    with patch.object(_wayback_sitemap, "_open", opener):
        return wayback_save._main_with_args(args)


def test_timeout_reading_sitemap_is_reported_not_raised(capsys, monkeypatch) -> None:
    monkeypatch.setattr(_wayback_sitemap, "_sleep", lambda s: None)

    def boom(req, timeout=30):
        raise TimeoutError("timed out")

    assert _main(_ROOT, boom) == 1
    assert (
        f"::error::wayback-save: could not read the sitemap {_ROOT}: timed out"
        in capsys.readouterr().out
    )


def test_oversized_top_level_is_reported_not_raised(capsys) -> None:
    big = f"<urlset {_NS}>" + " " * (10 * 1024 * 1024 + 10) + "</urlset>"
    assert _main(_ROOT, _opener({_ROOT: (big, _ROOT)})) == 1
    assert "could not read the sitemap" in capsys.readouterr().out


def test_plain_http_remote_sitemap_is_refused(capsys) -> None:
    asked: list[str] = []
    rc = _main("http://pursueindex.com/sitemap-index.xml", _opener({}, asked))
    assert rc == 1
    assert asked == []
    out = capsys.readouterr().out
    assert out.startswith("::error::wayback-save:") and "https" in out


# --- row 7: help text --------------------------------------------------


def test_sitemap_origin_help_explains_local_builds() -> None:
    # Read the flag's own help string: format_help() wraps to the terminal
    # width and can break "non-production" at its hyphen on narrow CI runners.
    parser = wayback_save._build_parser()
    action = next(a for a in parser._actions if a.dest == "sitemap_origin")
    flat = " ".join(action.help.split())
    assert "non-production host" in flat
    assert "every child is refused" in flat


# --- plain log lines carry no raw line breaks --------------------------

_INJECT = "https://pursueindex.com/a\n::error::injected"


def _assert_one_safe_line(out: str, needle: str) -> None:
    lines = [ln for ln in out.splitlines() if needle in ln]
    assert len(lines) == 1
    assert not [ln for ln in out.splitlines() if ln.startswith("::error::injected")]


def test_ok_line_escapes_url(capsys) -> None:
    with patch.object(wayback_save, "_submit_save", return_value=200):
        wayback_save._run_plan(
            [_INJECT], delay_seconds=0, history=None, history_path=None
        )
    _assert_one_safe_line(capsys.readouterr().out, "OK ")


def test_plan_line_escapes_url(capsys) -> None:
    args = wayback_save._build_parser().parse_args(["--url", _INJECT, "--dry-run"])
    wayback_save._main_with_args(args)
    _assert_one_safe_line(capsys.readouterr().out, "PLAN ")


def test_refused_child_warning_escapes_url(capsys) -> None:
    child = "https://pursueindex.com/a\n::error::injected.xml"

    def fake(req, timeout=30):
        if req.full_url == _ROOT:
            return _Resp(_index(child).encode(), _ROOT)
        raise OSError("boom\n::error::injected")

    _collect(_ROOT, fake)
    _assert_one_safe_line(capsys.readouterr().out, "skipped child sitemap")


def test_unreadable_history_warning_escapes_path(capsys, tmp_path) -> None:
    from _wayback_history import load_history

    bad = tmp_path / "h\n::error::injected.json"
    bad.write_text("{not json")
    load_history(bad)
    _assert_one_safe_line(capsys.readouterr().out, "unreadable")


# --- redirects are refused before they are followed --------------------


def _redirect(handler, target: str):
    req = _wayback_sitemap.urllib.request.Request(_ROOT)
    return handler.redirect_request(req, None, 302, "Found", {}, target)


@pytest.mark.parametrize(
    "target",
    ["https://evil.example/x.xml", "http://pursueindex.com/x.xml"],
)
def test_redirect_handler_refuses_off_origin_target_before_a_request(target) -> None:
    handler = _wayback_sitemap.OriginGuardRedirectHandler("https://pursueindex.com/")
    with pytest.raises(_wayback_origin.OffOriginRedirectError) as err:
        _redirect(handler, target)
    assert err.value.final == target


def test_redirect_handler_follows_same_origin_target(dns) -> None:
    handler = _wayback_sitemap.OriginGuardRedirectHandler("https://pursueindex.com/")
    new = _redirect(handler, "https://pursueindex.com/other.xml")
    assert new is not None
    assert new.full_url == "https://pursueindex.com/other.xml"


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "::1"])
def test_redirect_handler_refuses_a_same_origin_target_resolving_to_a_non_public_address(dns, ip) -> None:
    dns["pursueindex.com"] = ip
    handler = _wayback_sitemap.OriginGuardRedirectHandler("https://pursueindex.com/")
    with pytest.raises(_wayback_origin.SitemapRefusedError, match="non-public"):
        _redirect(handler, "https://pursueindex.com/other.xml")


def test_open_uses_the_guard_for_the_request_origin(dns) -> None:
    built: list = []
    real = _wayback_sitemap.urllib.request.build_opener

    def spy(*handlers):
        built.extend(handlers)
        opener = real(*handlers)
        opener.open = lambda *a, **k: _Resp(_LEAF.encode(), _ROOT)
        return opener

    with patch.object(_wayback_sitemap.urllib.request, "build_opener", spy):
        _wayback_sitemap._open(_wayback_sitemap.urllib.request.Request(_ROOT), 30)
    guards = [h for h in built if isinstance(h, _wayback_sitemap.OriginGuardRedirectHandler)]
    assert guards and guards[0].origin == "https://pursueindex.com/"


# --- non-UTF-8 responses are a failed fetch -----------------------------


def _bad_bytes_opener(bad_url: str):
    def fake(req, timeout=30):
        url = req.full_url
        if url == bad_url:
            return _Resp(b"\xff\xfe<urlset/>", url)
        if url == _ROOT:
            return _Resp(_index(_CHILD).encode(), url)
        return _Resp(_LEAF.encode(), url)

    return fake


def test_non_utf8_child_is_a_failed_expansion(capsys) -> None:
    got = _collect(_ROOT, _bad_bytes_opener(_CHILD))
    assert got.urls == []
    assert f"skipped child sitemap {_CHILD}" in capsys.readouterr().out


def test_non_utf8_top_level_is_reported_not_raised(capsys) -> None:
    assert _main(_ROOT, _bad_bytes_opener(_ROOT)) == 1
    assert "could not read the sitemap" in capsys.readouterr().out


# --- scheme case ---------------------------------------------------------


def test_upper_case_http_scheme_is_refused(capsys) -> None:
    asked: list[str] = []
    rc = _main("HTTP://pursueindex.com/sitemap-index.xml", _opener({}, asked))
    assert rc == 1
    assert asked == []
    assert capsys.readouterr().out.startswith("::error::wayback-save:")


def test_upper_case_https_scheme_is_fetched() -> None:
    asked: list[str] = []
    url = "HTTPS://pursueindex.com/sitemap-index.xml"
    got = _collect(url, _opener({url: (_LEAF, url)}, asked))
    assert asked == [url]
    assert got.urls == ["https://pursueindex.com/a"]
    assert _wayback_sitemap._origin_of(url) == "https://pursueindex.com/"
    assert _wayback_sitemap._same_origin("HTTPS://pursueindex.com/a", got.origin)
