"""One HTTP GET that connects to the address its own check accepted.

The host name is resolved once and every answer checked (``address_class``). The request
is then sent to the checked addresses in order (the next one when a connection fails), so a
second lookup at connect time cannot point it elsewhere. The name still travels with it: it is the ``Host`` header, and the TLS server
name (``sni_hostname``) the certificate is verified against, with verification left on.

Proxies named in the environment are not used: a proxy would resolve the name itself.
"""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from pursue_index.address_class import (
    MAX_ADDRESSES_TRIED,
    NonPublicAddressError,
    Resolver,
    public_addresses,
)
from pursue_index.sitemap_fetch import SitemapFetchError

__all__ = ["LISTING_USER_AGENT", "listing_get", "pinned_get"]

LISTING_USER_AGENT = "pursue-index-source-catalogue/1.0 (provenance Phase A; index only)"


def pinned_get(
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    timeout: float = 30.0,
    resolve: Resolver | None = None,
) -> httpx.Response:
    """GET ``url`` without following redirects, dialing the checked addresses in order.

    Raises ``NonPublicAddressError`` (``UnresolvedHostError`` when the name does not
    resolve) before any connection when an answer is not public. ``resolve`` is passed to
    ``public_addresses``. When a connection to an address fails, the next checked address is
    tried, up to ``MAX_ADDRESSES_TRIED``; the last connection error is raised once those have
    failed, with no fresh lookup."""
    target = httpx.URL(url)
    port = target.port or (443 if target.scheme == "https" else 80)
    addresses = public_addresses(target.host, port, resolve)[:MAX_ADDRESSES_TRIED]
    sent = {**(headers or {}), "Host": target.netloc.decode("ascii")}
    with httpx.Client(trust_env=False, timeout=timeout, follow_redirects=False) as client:
        for address in addresses[:-1]:
            try:
                return _get_at(client, target, address, sent)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                continue
        return _get_at(client, target, addresses[-1], sent)


def _get_at(
    client: httpx.Client, target: httpx.URL, address: str, headers: Mapping[str, str]
) -> httpx.Response:
    """One GET of ``target`` sent to ``address``, the name kept as TLS server name."""
    return client.get(
        target.copy_with(host=address),
        headers=headers,
        extensions={"sni_hostname": target.host},
    )


def listing_get(url: str) -> httpx.Response:
    """Live HTTP GET for a sitemap listing: one request, courteous UA, no retries.

    Redirects are not followed: a 3xx is surfaced so the fetcher can apply the pinned-host
    and listing rules to its target. The connection goes to the checked address
    (``pinned_get``); a name with a non-public answer raises ``SitemapFetchError`` before any
    connection."""
    try:
        return pinned_get(url, timeout=30.0, headers={"User-Agent": LISTING_USER_AGENT})
    except NonPublicAddressError as exc:
        raise SitemapFetchError(f"aborting: refusing {url}: {exc}") from exc
