"""A sitemap redirect is followed only when its host resolves to public addresses.

Name resolution is faked through the ``dns`` fixture; nothing here touches a real resolver.
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from pursue_index.redirect_hop import RedirectRefusedError, redirect_target
from pursue_index.sitemap_fetch import CourteousFetcher, SitemapFetchError

_OLD = "https://www.theblackvault.com/documentarchive/sitemap_index.xml"
_NEW = "https://www.theblackvault.com/documentarchive/sitemap.xml"
_HOSTS = ("www.theblackvault.com",)


class _Resp(NamedTuple):
    status_code: int
    text: str
    headers: dict[str, str]


def _listing(url: str) -> bool:
    return url.endswith(".xml")


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "224.0.0.1", "fec0::1", "::1"])
def test_a_redirect_to_a_host_resolving_to_a_non_public_address_is_refused(dns, ip):
    dns["www.theblackvault.com"] = ip
    with pytest.raises(RedirectRefusedError, match="non-public"):
        redirect_target(_OLD, {"Location": _NEW}, _HOSTS, _listing)


def test_a_redirect_to_a_host_resolving_to_a_public_address_is_followed(dns):
    dns["www.theblackvault.com"] = "93.184.216.34"
    assert redirect_target(_OLD, {"Location": _NEW}, _HOSTS, _listing) == _NEW


def test_redirect_target_takes_an_injected_resolver():
    seen: list[tuple] = []

    def resolve(host, port, *rest):
        seen.append((host, port))
        return [(2, 1, 6, "", ("10.0.0.1", port))]

    with pytest.raises(RedirectRefusedError, match="non-public"):
        redirect_target(_OLD, {"Location": _NEW}, _HOSTS, _listing, resolve)
    assert seen == [("www.theblackvault.com", 443)]


def test_redirect_target_accepts_a_public_answer_from_an_injected_resolver():
    def resolve(host, port, *rest):
        return [(2, 1, 6, "", ("93.184.216.34", port))]

    assert redirect_target(_OLD, {"Location": _NEW}, _HOSTS, _listing, resolve) == _NEW


def test_the_fetcher_makes_no_request_to_a_non_public_redirect_target(dns):
    dns["www.theblackvault.com"] = "127.0.0.1"
    asked: list[str] = []
    responses = {_OLD: _Resp(301, "", {"Location": _NEW}), _NEW: _Resp(200, "<x/>", {})}
    fetcher = CourteousFetcher(
        get=lambda u: (asked.append(u), responses[u])[1], sleep=lambda s: None, allowed_hosts=_HOSTS
    )
    with pytest.raises(SitemapFetchError, match="non-public"):
        fetcher.fetch(_OLD)
    assert asked == [_OLD]
    assert fetcher.redirects_refused == 1
