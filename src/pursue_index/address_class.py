"""Which addresses an outbound fetch may reach: stdlib only, no package imports.

The asset fetcher (``scripts/_r2_hosts.py``), the sitemap redirect hop
(``redirect_hop``) and the Wayback sitemap reads (``scripts/_wayback_*``) all
apply this one check, so it lives here once.

All three connect to an address this check accepted, so a second lookup cannot
point the connection elsewhere, and TLS is still verified against the host name.
The asset fetcher pins curl to the checked addresses (``CURLOPT_RESOLVE``). The
sitemap getter (``pinned_get``, used for the first request and the redirect hop)
sends each request to the checked addresses in order, with the name as ``Host`` and
TLS server name. The Wayback reads, redirects included, dial the checked
addresses in order through a pinned HTTPS connection (``scripts/_wayback_pin.py``).

This module imports nothing outside the standard library, so a script can load
it by file path (``importlib.util.spec_from_file_location``) without running
the ``pursue_index`` package ``__init__`` and its third-party deps. Keep it
that way: ``tests/unit/test_address_class.py`` pins it.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from typing import Any

__all__ = [
    "MAX_ADDRESSES_TRIED",
    "NonPublicAddressError",
    "Resolver",
    "UnresolvedHostError",
    "is_public_address",
    "literal_address",
    "public_addresses",
]

Address = ipaddress.IPv4Address | ipaddress.IPv6Address

#: Most checked addresses one connect tries, in answer order. One IPv6 + one IPv4 + one spare
#: covers dual-stack fallback, and bounds a worst case to about 90 s per call.
MAX_ADDRESSES_TRIED = 3

# Ranges ``is_global`` still lets through but a fetch must not reach: NAT64 and 6to4 embed an
# IPv4 address that the gateway then connects to, which could be an internal one; ``::/96``
# is the deprecated IPv4-compatible form, which embeds one directly.
_EMBEDDING_NETS = (
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("2002::/16"),
    ipaddress.ip_network("::/96"),
)


class NonPublicAddressError(ValueError):
    """A host resolves to an address that is not globally routable, or to none at all."""


class UnresolvedHostError(NonPublicAddressError):
    """The name did not resolve: a caller that retries network faults may retry this one."""


def is_public_address(ip: Address) -> bool:
    """Globally routable unicast only.

    An IPv4-mapped IPv6 address is judged by the IPv4 address inside it. Refused: multicast,
    private, loopback, link-local, site-local, unspecified and reserved addresses, everything
    ``is_global`` excludes (CGNAT, benchmarking, documentation and the other special ranges),
    and the IPv6 prefixes that embed an IPv4 address."""
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return is_public_address(ip.ipv4_mapped)
        if ip.is_site_local or any(ip in net for net in _EMBEDDING_NETS):
            return False
    if (
        ip.is_multicast
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_unspecified
        or ip.is_reserved
    ):
        return False
    return ip.is_global


def literal_address(host: str) -> Address | None:
    """``host`` as an IP address when it is a literal (brackets allowed), else ``None``."""
    try:
        return ipaddress.ip_address(host.strip("[]").split("%", 1)[0])
    except ValueError:
        return None


Resolver = Callable[..., Any]


def public_addresses(host: str, port: int, resolve: Resolver | None = None) -> list[str]:
    """Every address ``host`` resolves to, de-duplicated in answer order, all of them public.

    Raises ``NonPublicAddressError`` when any answer is not public or cannot be read, and its
    subclass ``UnresolvedHostError`` when the name does not resolve. ``resolve`` defaults to
    ``socket.getaddrinfo``, looked up at call time."""
    lookup = resolve or socket.getaddrinfo
    try:
        infos = lookup(host, port)
    except (OSError, UnicodeError) as exc:
        raise UnresolvedHostError(f"host {host!r} could not be resolved: {exc}") from exc
    checked: list[str] = []
    for info in infos:
        addr = str(info[4][0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError as exc:
            raise NonPublicAddressError(f"host {host!r} resolved to an unreadable address") from exc
        if not is_public_address(ip):
            raise NonPublicAddressError(f"host {host!r} resolves to a non-public address ({ip})")
        if addr not in checked:
            checked.append(addr)
    if not checked:
        raise UnresolvedHostError(f"host {host!r} could not be resolved")
    return checked
