"""Wayback sitemap reads and the ``--sitemap-origin`` argument reach only public addresses.

Name resolution is faked through the ``dns`` fixture; nothing here touches a real resolver.
"""

from __future__ import annotations

import argparse
import socket
import sys
import urllib.request
from pathlib import Path
from unittest.mock import patch

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_cli  # noqa: E402
import _wayback_sitemap  # noqa: E402
from _wayback_origin import SitemapRefusedError  # noqa: E402

_ROOT = "https://pursueindex.com/sitemap-index.xml"
_CHILD = "https://pursueindex.com/sitemap-0.xml"


class _Resp:
    def __init__(self, body: bytes, url: str) -> None:
        self._body, self._url = body, url

    def geturl(self) -> str:
        return self._url

    def read(self, n: int = -1) -> bytes:
        body, self._body = self._body, b""
        return body

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None


def _opener_spy(opened: list[str], body: bytes = b"<urlset/>"):
    real = urllib.request.build_opener

    def spy(*handlers):
        opener = real(*handlers)
        opener.open = lambda req, timeout=None: (opened.append(req.full_url), _Resp(body, req.full_url))[1]
        return opener

    return spy


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "224.0.0.1", "fec0::1", "::1"])
def test_a_sitemap_host_resolving_to_a_non_public_address_is_refused(dns, ip):
    dns["pursueindex.com"] = ip
    opened: list[str] = []
    with (
        patch.object(_wayback_sitemap.urllib.request, "build_opener", _opener_spy(opened)),
        pytest.raises(SitemapRefusedError, match="non-public"),
    ):
        _wayback_sitemap._open(urllib.request.Request(_ROOT), 30)
    assert opened == []


def test_a_sitemap_host_resolving_to_a_public_address_is_read(dns):
    dns["pursueindex.com"] = "93.184.216.34"
    opened: list[str] = []
    with patch.object(_wayback_sitemap.urllib.request, "build_opener", _opener_spy(opened)):
        _wayback_sitemap._open(urllib.request.Request(_ROOT), 30)
    assert opened == [_ROOT]


def test_a_child_on_a_non_public_origin_is_refused_unread(dns, capsys):
    dns["pursueindex.com"] = "127.0.0.1"
    opened: list[str] = []
    with patch.object(_wayback_sitemap.urllib.request, "build_opener", _opener_spy(opened)):
        got = _wayback_sitemap._expand_sitemap_index([_CHILD], sitemap_origin="https://pursueindex.com/")
    assert opened == []
    assert got.dropped == 1
    assert "non-public" in capsys.readouterr().out


@pytest.mark.parametrize(
    "origin",
    [
        "https://127.0.0.1/",
        "https://10.0.0.1/",
        "https://169.254.169.254/",
        "https://224.0.0.1/",
        "https://[::1]/",
        "https://[fe80::1]/",
        "https://[fec0::1]/",
        "https://[::ffff:127.0.0.1]/",
        "https://localhost/",
        "https://build.localhost/",
    ],
)
def test_a_non_public_sitemap_origin_is_an_argument_error(origin):
    with pytest.raises(argparse.ArgumentTypeError, match="public"):
        _wayback_cli._https_origin(origin)


@pytest.mark.parametrize("origin", ["https://pursueindex.com/", "https://93.184.216.34/", "https://[2606:4700::1111]/"])
def test_a_public_sitemap_origin_is_kept(origin):
    assert _wayback_cli._https_origin(origin) == origin


def test_a_sitemap_host_that_does_not_resolve_is_a_retried_network_fault(monkeypatch):
    def gai(host, port=None, *a, **k):
        raise socket.gaierror("no such name")

    monkeypatch.setattr(socket, "getaddrinfo", gai)
    with pytest.raises(_wayback_sitemap.urllib.error.URLError) as exc:
        _wayback_sitemap._open(urllib.request.Request(_ROOT), 30)
    assert not isinstance(exc.value, SitemapRefusedError)
    assert _wayback_sitemap._is_transient(exc.value)
