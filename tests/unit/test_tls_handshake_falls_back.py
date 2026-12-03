"""A failed TLS handshake moves on to the next checked address, on both fetch paths.

Every candidate is checked against the host name before any is dialed, and the certificate is
verified against that name on each, so trying the next one gives up nothing. A protocol error
after a completed handshake still does not move on (see
``test_connect_falls_back_to_checked_addresses``). Lookups, sockets and TLS are faked
(``tests/unit/_socket_fakes``); no real network or DNS.
"""

from __future__ import annotations

import subprocess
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
_SIX = [f"93.184.216.{n}" for n in range(40, 46)]


def _wayback_read() -> bytes:
    with _wayback_sitemap._open(urllib.request.Request(_URL), 30) as resp:
        return resp.read()


def test_pinned_get_tries_the_second_address_when_the_first_handshake_fails(monkeypatch):
    net = install(
        monkeypatch, [], [http_response(200, b"ok")], multi=[_V6, _V4], handshake_fail=(_V6,)
    )
    assert pinned_get(_URL).content == b"ok"
    assert net.connects == [(_V6, 443), (_V4, 443)]
    assert net.lookups == [_HOST]


def test_a_wayback_read_tries_the_second_address_when_the_first_handshake_fails(monkeypatch):
    net = install(
        monkeypatch,
        [],
        [http_response(200, b"<urlset/>")],
        multi=[_V6, _V4],
        handshake_fail=(_V6,),
    )
    assert _wayback_read() == b"<urlset/>"
    assert net.connects == [(_V6, 443), (_V4, 443)]
    assert net.lookups == [_HOST]
    assert [t["server_hostname"] for t in net.tls] == [_HOST, _HOST]


def test_a_wayback_read_closes_the_socket_of_a_failed_handshake(monkeypatch):
    net = install(
        monkeypatch,
        [],
        [http_response(200, b"<urlset/>")],
        multi=[_V6, _V4],
        handshake_fail=(_V6,),
    )
    _wayback_read()
    assert net.sockets[0].closed is True


def test_pinned_get_fails_when_every_handshake_fails(monkeypatch):
    net = install(monkeypatch, [], [], multi=_SIX, handshake_fail=tuple(_SIX))
    with pytest.raises(httpx.ConnectError):
        pinned_get(_URL)
    assert net.connects == [(a, 443) for a in _SIX[:3]]


def test_a_wayback_read_fails_when_every_handshake_fails(monkeypatch):
    net = install(monkeypatch, [], [], multi=_SIX, handshake_fail=tuple(_SIX))
    with pytest.raises(OSError):
        _wayback_read()
    assert net.connects == [(a, 443) for a in _SIX[:3]]
    assert net.lookups == [_HOST]


_DIAL_NOTHING = """
import sys
sys.path.insert(0, sys.argv[1])
from _wayback_pin import PinnedHTTPSConnection
from _wayback_origin import SitemapRefusedError
conn = PinnedHTTPSConnection("example.com", pins={"example.com": ["93.184.216.34"]})
try:
    conn._dial([])
except SitemapRefusedError:
    print("refused")
except BaseException as exc:
    print(type(exc).__name__)
"""


def test_dialing_no_address_raises_the_refusal_error():
    from _wayback_origin import SitemapRefusedError
    from _wayback_pin import PinnedHTTPSConnection

    conn = PinnedHTTPSConnection("example.com", pins={})
    with pytest.raises(SitemapRefusedError):
        conn._dial([])


@pytest.mark.parametrize("flags", [[], ["-O"]])
def test_dialing_no_address_raises_the_refusal_error_on_a_bare_interpreter(flags):
    done = subprocess.run(
        [sys.executable, *flags, "-c", _DIAL_NOTHING, str(_SCRIPTS)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.stdout.strip() == "refused", done.stderr
