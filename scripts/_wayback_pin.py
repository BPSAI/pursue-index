"""HTTPS for sitemap reads that dials the address the host name's check accepted.

``pins`` maps a lower-cased host name to the address its check returned. A connection dials
that address and does no lookup of its own, so a second answer cannot send it elsewhere. The
TLS layer still presents the host name and verifies the certificate against it, with the
default verifying context. A host with no checked address is refused.
"""

from __future__ import annotations

import contextlib
import functools
import http.client
import socket
import urllib.request

from _wayback_origin import (
    OriginGuardRedirectHandler,
    SitemapRefusedError,
    _host_of,
    require_public_host,
)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """An ``HTTPSConnection`` whose ``connect`` dials ``pins[host]``."""

    def __init__(self, host: str, *, pins: dict[str, str], **kwargs) -> None:
        super().__init__(host, **kwargs)
        self._pins = pins

    def connect(self) -> None:
        address = self._pins.get(self.host.lower())
        if address is None:
            raise SitemapRefusedError(f"no checked address for host {self.host!r}")
        sock = socket.create_connection((address, self.port), self.timeout, self.source_address)
        with contextlib.suppress(OSError):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    """Open https requests through ``PinnedHTTPSConnection`` with the shared ``pins``."""

    def __init__(self, pins: dict[str, str]) -> None:
        super().__init__()
        self.pins = pins

    def https_open(self, req):
        conn = functools.partial(PinnedHTTPSConnection, pins=self.pins)
        return self.do_open(conn, req, context=self._context)


def pinned_opener(url: str, guard: OriginGuardRedirectHandler) -> urllib.request.OpenerDirector:
    """An opener for ``url`` whose connections dial checked addresses only.

    ``url``'s host is checked first (a non-public answer is refused before anything is built)
    and its first checked address recorded in ``guard.pins``, which the redirect guard also
    fills for each redirect it allows. Environment proxies are not used: a proxy would resolve
    the name itself."""
    guard.pins[_host_of(url)] = require_public_host(url)[0]
    proxies_off = urllib.request.ProxyHandler({})
    return urllib.request.build_opener(proxies_off, PinnedHTTPSHandler(guard.pins), guard)
