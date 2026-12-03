"""HTTPS for sitemap reads that dials the address the host name's check accepted.

``pins`` maps a lower-cased host name to the addresses its check returned, in answer order. A
connection dials them in turn, moving on when one refuses, and does no lookup of its own, so
a second answer cannot send it elsewhere. It fails only when every address has failed. The
TLS layer still presents the host name and verifies the certificate against it, with the
default verifying context. A host with no checked address is refused.
"""

from __future__ import annotations

import contextlib
import functools
import http.client
import socket
import ssl
import urllib.request

from _address_check import MAX_ADDRESSES_TRIED
from _wayback_origin import (
    OriginGuardRedirectHandler,
    SitemapRefusedError,
    _host_of,
    require_public_host,
)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """An ``HTTPSConnection`` whose ``connect`` dials ``pins[host]``."""

    def __init__(self, host: str, *, pins: dict[str, list[str]], **kwargs) -> None:
        super().__init__(host, **kwargs)
        self._pins = pins

    def connect(self) -> None:
        addresses = self._pins.get(self.host.lower())
        if not addresses:
            raise SitemapRefusedError(f"no checked address for host {self.host!r}")
        self.sock = self._dial(addresses)

    def _dial(self, addresses: list[str]) -> ssl.SSLSocket:
        """Connect and complete the TLS handshake with the first of the first
        ``MAX_ADDRESSES_TRIED`` checked ``addresses`` that accepts both; raise the last error
        when none does. A failure on one address, the handshake included, moves on to the
        next; the certificate is verified against the host name on every one. What happens
        after the handshake is not retried here."""
        last: OSError | None = None
        for address in addresses[:MAX_ADDRESSES_TRIED]:
            try:
                sock = socket.create_connection(
                    (address, self.port), self.timeout, self.source_address
                )
            except OSError as exc:
                last = exc
                continue
            try:
                with contextlib.suppress(OSError):
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                return self._context.wrap_socket(sock, server_hostname=self.host)
            except OSError as exc:
                sock.close()
                last = exc
        if last is None:
            raise SitemapRefusedError(f"no checked address to connect to for host {self.host!r}")
        raise last


class PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    """Open https requests through ``PinnedHTTPSConnection`` with the shared ``pins``."""

    def __init__(self, pins: dict[str, list[str]]) -> None:
        super().__init__()
        self.pins = pins

    def https_open(self, req):
        conn = functools.partial(PinnedHTTPSConnection, pins=self.pins)
        return self.do_open(conn, req, context=self._context)


def pinned_opener(url: str, guard: OriginGuardRedirectHandler) -> urllib.request.OpenerDirector:
    """An opener for ``url`` whose connections dial checked addresses only.

    ``url``'s host is checked first (a non-public answer is refused before anything is built)
    and its checked addresses recorded in ``guard.pins``, which the redirect guard also
    fills for each redirect it allows. Environment proxies are not used: a proxy would resolve
    the name itself."""
    guard.pins[_host_of(url)] = require_public_host(url)
    proxies_off = urllib.request.ProxyHandler({})
    return urllib.request.build_opener(proxies_off, PinnedHTTPSHandler(guard.pins), guard)
