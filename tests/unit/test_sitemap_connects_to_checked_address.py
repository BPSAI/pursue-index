"""The sitemap getter connects to the address it checked, and verifies TLS against the name.

Lookups, sockets and TLS are faked (``tests/unit/_socket_fakes``); no real network or DNS.
"""

from __future__ import annotations

import contextlib
import ssl

import pytest

from pursue_index.sitemap_fetch import CourteousFetcher, SitemapFetchError
from pursue_index.source_index import _default_get
from tests.unit._socket_fakes import http_response, install

_HOST = "documents3.theblackvault.com"
_URL = f"https://{_HOST}/robots.txt"
_PUBLIC = "93.184.216.34"
_OTHER_PUBLIC = "93.184.216.35"


def test_the_getter_dials_the_checked_address_not_a_later_answer(monkeypatch):
    net = install(monkeypatch, [_PUBLIC, "127.0.0.1"], [http_response(200, b"Sitemap: x")])
    response = _default_get(_URL)
    assert response.status_code == 200
    assert net.connects == [(_PUBLIC, 443)]


def test_the_getter_presents_the_host_name_for_tls_and_keeps_verification_on(monkeypatch):
    net = install(monkeypatch, [_PUBLIC, "127.0.0.1"], [http_response(200)])
    _default_get(_URL)
    assert [t["server_hostname"] for t in net.tls] == [_HOST]
    assert net.tls[0]["check_hostname"] is True
    assert net.tls[0]["verify_mode"] == ssl.CERT_REQUIRED


def test_the_getter_sends_the_host_name_in_the_host_header(monkeypatch):
    net = install(monkeypatch, [_PUBLIC], [http_response(200)])
    _default_get(_URL)
    assert f"Host: {_HOST}\r\n".encode() in net.sent()
    assert b"GET /robots.txt " in net.sent()


def test_the_getter_dials_the_first_of_several_public_answers(monkeypatch):
    net = install(monkeypatch, [_PUBLIC], [http_response(200)])
    answers = [(2, 1, 6, "", (_PUBLIC, 443)), (2, 1, 6, "", (_OTHER_PUBLIC, 443))]
    monkeypatch.setattr("socket.getaddrinfo", lambda host, port=None, *a, **k: answers)
    _default_get(_URL)
    assert net.connects == [(_PUBLIC, 443)]


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"])
def test_the_getter_refuses_a_non_public_answer_without_connecting(monkeypatch, ip):
    net = install(monkeypatch, [ip], [http_response(200)])
    with pytest.raises(SitemapFetchError, match="non-public"):
        _default_get(_URL)
    assert net.connects == []


def test_the_getter_refuses_when_any_answer_is_non_public(monkeypatch):
    net = install(monkeypatch, [_PUBLIC], [http_response(200)])
    answers = [(2, 1, 6, "", (_PUBLIC, 443)), (2, 1, 6, "", ("10.0.0.1", 443))]
    monkeypatch.setattr("socket.getaddrinfo", lambda host, port=None, *a, **k: answers)
    with pytest.raises(SitemapFetchError, match="non-public"):
        _default_get(_URL)
    assert net.connects == []


def test_a_followed_redirect_dials_the_address_its_own_request_checked(monkeypatch):
    old = "https://www.theblackvault.com/documentarchive/sitemap_index.xml"
    new = "https://www.theblackvault.com/documentarchive/sitemap.xml"
    # 1st lookup: the first request; 2nd: the redirect check; 3rd: the redirect request.
    net = install(
        monkeypatch,
        [_PUBLIC, _OTHER_PUBLIC, "93.184.216.36", "127.0.0.1"],
        [http_response(301, b"", {"Location": new}), http_response(200, b"<urlset/>")],
    )
    fetcher = CourteousFetcher(
        get=_default_get, sleep=lambda s: None, allowed_hosts=("www.theblackvault.com",)
    )
    got = fetcher.fetch(old)
    assert got.url == new
    assert net.connects == [(_PUBLIC, 443), ("93.184.216.36", 443)]
    assert len(net.lookups) == 3
    assert [t["server_hostname"] for t in net.tls] == ["www.theblackvault.com"] * 2


def test_a_proxy_named_in_the_environment_is_not_used(monkeypatch):
    monkeypatch.setenv("https_proxy", "http://proxy.example:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
    net = install(monkeypatch, [_PUBLIC, "127.0.0.1"], [http_response(200)])
    # A request sent through the proxy fails on the canned reply; only where it dialed matters.
    with contextlib.suppress(Exception):
        _default_get(_URL)
    assert net.connects == [(_PUBLIC, 443)]
