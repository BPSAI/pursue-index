"""Wayback sitemap reads connect to the address they checked, redirects included, and verify
TLS against the host name.

Lookups, sockets and TLS are faked (``tests/unit/_socket_fakes``); no real network or DNS.
"""

from __future__ import annotations

import contextlib
import ssl
import sys
import urllib.request
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_sitemap  # noqa: E402
from _wayback_origin import SitemapRefusedError  # noqa: E402

from tests.unit._socket_fakes import http_response, install  # noqa: E402

_HOST = "pursueindex.com"
_ROOT = f"https://{_HOST}/sitemap-index.xml"
_OTHER = f"https://{_HOST}/sitemap-0.xml"
_PUBLIC = "93.184.216.34"


def _read(url: str = _ROOT) -> bytes:
    with _wayback_sitemap._open(urllib.request.Request(url), 30) as resp:
        return resp.read()


def test_a_read_dials_the_checked_address_not_a_later_answer(monkeypatch):
    net = install(monkeypatch, [_PUBLIC, "127.0.0.1"], [http_response(200, b"<urlset/>")])
    assert _read() == b"<urlset/>"
    assert net.connects == [(_PUBLIC, 443)]


def test_a_read_presents_the_host_name_for_tls_and_keeps_verification_on(monkeypatch):
    net = install(monkeypatch, [_PUBLIC, "127.0.0.1"], [http_response(200)])
    _read()
    assert [t["server_hostname"] for t in net.tls] == [_HOST]
    assert net.tls[0]["check_hostname"] is True
    assert net.tls[0]["verify_mode"] == ssl.CERT_REQUIRED


def test_a_read_sends_the_host_name_in_the_host_header(monkeypatch):
    net = install(monkeypatch, [_PUBLIC], [http_response(200)])
    _read()
    assert f"Host: {_HOST}\r\n".encode() in net.sent()


def test_a_read_dials_the_first_of_several_public_answers(monkeypatch):
    net = install(monkeypatch, [_PUBLIC], [http_response(200)])
    answers = [(2, 1, 6, "", (_PUBLIC, 443)), (2, 1, 6, "", ("93.184.216.35", 443))]
    monkeypatch.setattr("socket.getaddrinfo", lambda host, port=None, *a, **k: answers)
    _read()
    assert net.connects == [(_PUBLIC, 443)]


def test_a_followed_redirect_dials_the_address_its_check_returned(monkeypatch):
    # 1st lookup: the request; 2nd: the redirect check; anything later would be a re-resolution.
    net = install(
        monkeypatch,
        [_PUBLIC, "93.184.216.35", "127.0.0.1"],
        [http_response(302, b"", {"Location": _OTHER}), http_response(200, b"<urlset/>")],
    )
    assert _read() == b"<urlset/>"
    assert net.connects == [(_PUBLIC, 443), ("93.184.216.35", 443)]
    assert [t["server_hostname"] for t in net.tls] == [_HOST, _HOST]


def test_a_redirect_whose_check_answers_non_public_is_refused_unconnected(monkeypatch):
    net = install(
        monkeypatch,
        [_PUBLIC, "127.0.0.1"],
        [http_response(302, b"", {"Location": _OTHER}), http_response(200)],
    )
    with pytest.raises(SitemapRefusedError, match="non-public"):
        _read()
    assert net.connects == [(_PUBLIC, 443)]


def test_a_non_public_answer_is_still_refused_before_connecting(monkeypatch):
    net = install(monkeypatch, ["10.0.0.5"], [http_response(200)])
    with pytest.raises(SitemapRefusedError, match="non-public"):
        _read()
    assert net.connects == []


def test_a_proxy_named_in_the_environment_is_not_used(monkeypatch):
    monkeypatch.setenv("https_proxy", "http://proxy.example:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
    net = install(monkeypatch, [_PUBLIC, "127.0.0.1"], [http_response(200)])
    # A request sent through the proxy fails on the canned reply; only where it dialed matters.
    with contextlib.suppress(Exception):
        _read()
    assert net.connects == [(_PUBLIC, 443)]
