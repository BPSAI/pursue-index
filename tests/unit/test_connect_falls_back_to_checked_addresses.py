"""A refused connection moves on to the next checked address, and only checked addresses.

Both fetch paths (``pursue_index.pinned_get`` and the Wayback pinned connection) resolve the
name once, check every answer, and dial those answers in order. Lookups, sockets and TLS are
faked (``tests/unit/_socket_fakes``); no real network or DNS.
"""

from __future__ import annotations

import http.client
import sys
import urllib.request
from pathlib import Path

import httpx
import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_sitemap  # noqa: E402

from pursue_index.pinned_get import pinned_get  # noqa: E402
from tests.unit._socket_fakes import http_response, install  # noqa: E402

_HOST = "pursueindex.com"
_URL = f"https://{_HOST}/sitemap-index.xml"
_V6 = "2606:4700::1111"
_V4 = "93.184.216.34"
_V4_B = "93.184.216.35"


def _wayback_read() -> bytes:
    with _wayback_sitemap._open(urllib.request.Request(_URL), 30) as resp:
        return resp.read()


def test_pinned_get_tries_the_second_address_when_the_first_refuses(monkeypatch):
    net = install(monkeypatch, [], [http_response(200, b"ok")], multi=[_V6, _V4], refuse=(_V6,))
    assert pinned_get(_URL).content == b"ok"
    assert net.connects == [(_V6, 443), (_V4, 443)]
    assert net.lookups == [_HOST]


def test_pinned_get_fails_when_every_address_refuses(monkeypatch):
    net = install(monkeypatch, [], [], multi=[_V6, _V4], refuse=(_V6, _V4))
    with pytest.raises(httpx.ConnectError):
        pinned_get(_URL)
    assert net.connects == [(_V6, 443), (_V4, 443)]
    assert net.lookups == [_HOST]


def test_pinned_get_dials_nothing_beyond_the_checked_addresses(monkeypatch):
    net = install(monkeypatch, ["127.0.0.1"], [], multi=[_V4, _V4_B], refuse=(_V4, _V4_B))
    with pytest.raises(httpx.ConnectError):
        pinned_get(_URL)
    assert {a for a, _ in net.connects} <= {_V4, _V4_B}


def test_a_wayback_read_tries_the_second_address_when_the_first_refuses(monkeypatch):
    net = install(
        monkeypatch, [], [http_response(200, b"<urlset/>")], multi=[_V6, _V4], refuse=(_V6,)
    )
    assert _wayback_read() == b"<urlset/>"
    assert net.connects == [(_V6, 443), (_V4, 443)]
    assert net.lookups == [_HOST]


def test_a_wayback_read_fails_when_every_address_refuses(monkeypatch):
    net = install(monkeypatch, [], [], multi=[_V6, _V4], refuse=(_V6, _V4))
    with pytest.raises(OSError):
        _wayback_read()
    assert net.connects == [(_V6, 443), (_V4, 443)]
    assert net.lookups == [_HOST]


def test_a_wayback_redirect_target_also_falls_back(monkeypatch):
    other = f"https://{_HOST}/sitemap-0.xml"
    net = install(
        monkeypatch,
        [],
        [http_response(302, b"", {"Location": other}), http_response(200, b"<urlset/>")],
        multi=[_V6, _V4],
        refuse=(_V6,),
    )
    assert _wayback_read() == b"<urlset/>"
    assert net.connects == [(_V6, 443), (_V4, 443), (_V6, 443), (_V4, 443)]


_SIX = [f"93.184.216.{n}" for n in range(40, 46)]


def test_pinned_get_tries_at_most_three_addresses(monkeypatch):
    net = install(monkeypatch, [], [], multi=_SIX, refuse=tuple(_SIX))
    with pytest.raises(httpx.ConnectError):
        pinned_get(_URL)
    assert net.connects == [(a, 443) for a in _SIX[:3]]
    assert net.lookups == [_HOST]


def test_a_wayback_read_tries_at_most_three_addresses(monkeypatch):
    net = install(monkeypatch, [], [], multi=_SIX, refuse=tuple(_SIX))
    with pytest.raises(OSError):
        _wayback_read()
    assert net.connects == [(a, 443) for a in _SIX[:3]]
    assert net.lookups == [_HOST]


def test_pinned_get_falls_back_when_the_first_connect_times_out(monkeypatch):
    net = install(monkeypatch, [], [http_response(200, b"ok")], multi=[_V6, _V4], timeout=(_V6,))
    assert pinned_get(_URL).content == b"ok"
    assert net.connects == [(_V6, 443), (_V4, 443)]


def test_a_wayback_read_falls_back_when_the_first_connect_times_out(monkeypatch):
    net = install(
        monkeypatch, [], [http_response(200, b"<urlset/>")], multi=[_V6, _V4], timeout=(_V6,)
    )
    assert _wayback_read() == b"<urlset/>"
    assert net.connects == [(_V6, 443), (_V4, 443)]


_NOT_HTTP = b"this is not an http response\r\n\r\n"


def test_pinned_get_does_not_fall_back_on_a_protocol_error(monkeypatch):
    net = install(monkeypatch, [], [_NOT_HTTP, http_response(200, b"ok")], multi=[_V6, _V4])
    with pytest.raises(httpx.ProtocolError):
        pinned_get(_URL)
    assert net.connects == [(_V6, 443)]


def test_a_wayback_read_does_not_fall_back_on_a_protocol_error(monkeypatch):
    net = install(
        monkeypatch, [], [_NOT_HTTP, http_response(200, b"<urlset/>")], multi=[_V6, _V4]
    )
    with pytest.raises(http.client.HTTPException):
        _wayback_read()
    assert net.connects == [(_V6, 443)]


def test_a_bare_ipv6_checked_address_keeps_the_name_for_host_and_sni(monkeypatch):
    net = install(monkeypatch, [_V6], [http_response(200, b"ok")])
    assert pinned_get(_URL).content == b"ok"
    assert net.connects == [(_V6, 443)]
    assert f"Host: {_HOST}\r\n".encode() in net.sent()
    assert b"GET /sitemap-index.xml " in net.sent()
    assert [t["server_hostname"] for t in net.tls] == [_HOST]


def test_the_request_url_carries_the_ipv6_address_in_brackets(monkeypatch):
    install(monkeypatch, [_V6], [http_response(200, b"ok")])
    urls: list[httpx.URL] = []
    original = httpx.Client.get

    def spy(self, url, **kwargs):
        urls.append(url)
        return original(self, url, **kwargs)

    monkeypatch.setattr(httpx.Client, "get", spy)
    pinned_get(_URL)
    assert str(urls[0]) == f"https://[{_V6}]/sitemap-index.xml"


def test_the_unresolved_and_non_public_checks_still_run_before_any_connect(monkeypatch):
    net = install(monkeypatch, [], [], multi=[_V4, "127.0.0.1"])
    with pytest.raises(ValueError):
        pinned_get(_URL)
    assert net.connects == []
