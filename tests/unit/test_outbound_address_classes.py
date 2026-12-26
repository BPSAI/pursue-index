"""Upstream asset fetches reach only globally routable addresses, and never through a proxy.

Name resolution is faked through the ``dns`` fixture; nothing here touches a real resolver.
"""

from __future__ import annotations

import http.server
import sys
import threading
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _r2_hosts  # noqa: E402
from curl_cffi import requests as cffi_requests  # noqa: E402

from tests.unit.test_r2_fetch_bounds import HOSTS, URL  # noqa: E402

CURLOPT_PROXY = 10004

NON_PUBLIC = [
    "224.0.0.1",  # IPv4 multicast
    "239.255.255.250",  # IPv4 administratively scoped multicast
    "233.252.0.1",  # IPv4 multicast (documentation block)
    "ff0e::1",  # IPv6 global-scope multicast
    "ff05::2",  # IPv6 site-local multicast
    "fec0::1",  # IPv6 site-local (deprecated)
    "::ffff:224.0.0.1",  # IPv4-mapped multicast
    "::127.0.0.1",  # IPv4-compatible loopback
    "fe80::1",  # link-local
    "169.254.1.1",  # link-local
    "::1",  # loopback
    "127.0.0.1",  # loopback
    "::",  # unspecified
    "0.0.0.0",  # unspecified
    "10.0.0.1",  # private
    "240.0.0.1",  # reserved
]


@pytest.mark.parametrize("ip", NON_PUBLIC)
def test_a_host_resolving_to_a_non_public_address_is_refused(dns, ip):
    dns["www.war.gov"] = ip
    with pytest.raises(_r2_hosts.FetchLimitError, match="non-public"):
        _r2_hosts.check_resolved(URL, HOSTS)


@pytest.mark.parametrize("ip", ["93.184.216.34", "8.8.8.8", "2606:4700:4700::1111"])
def test_a_host_resolving_to_a_public_address_is_kept(dns, ip):
    dns["www.war.gov"] = ip
    assert _r2_hosts.check_resolved(URL, HOSTS) == [ip]


def test_a_pinned_request_turns_off_any_proxy():
    kw = _r2_hosts.pinned({"curl_options": {19: 1}}, URL, ["93.184.216.34"])
    assert kw["curl_options"].get(CURLOPT_PROXY) == ""
    assert kw["curl_options"][19] == 1


class _Ok(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


def test_a_pinned_request_ignores_proxy_settings_in_the_environment(monkeypatch):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Ok)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        url = f"http://pinned.test:{port}/x"
        # A proxy that is not listening: a request routed through it fails.
        for name in ("http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
            monkeypatch.setenv(name, "http://127.0.0.1:9")
        monkeypatch.delenv("no_proxy", raising=False)
        monkeypatch.delenv("NO_PROXY", raising=False)
        kw = _r2_hosts.pinned({"timeout": 5}, url, ["127.0.0.1"])
        try:
            resp = cffi_requests.get(url, **kw)
            outcome: object = (resp.status_code, resp.content)
        except cffi_requests.exceptions.RequestException as exc:
            outcome = f"request failed: {exc}"
        assert outcome == (200, b"ok")
    finally:
        server.shutdown()
        server.server_close()
