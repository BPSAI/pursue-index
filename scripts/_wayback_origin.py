"""Origin checks and refusal types for sitemap reads."""

from __future__ import annotations

import socket
import urllib.error
import urllib.parse
import urllib.request

from _address_check import NonPublicAddressError, UnresolvedHostError, public_addresses

MAX_SITEMAP_BYTES = 10 * 1024 * 1024


class SitemapRefusedError(OSError):
    """A sitemap read was refused by one of our own checks (not a network fault)."""


class EmptySitemapError(SitemapRefusedError):
    """A sitemap body parsed to zero entries (an HTML page, or an empty urlset)."""


class OffOriginRedirectError(SitemapRefusedError):
    """A sitemap fetch ended on a different origin than it was asked for."""

    def __init__(self, final: str) -> None:
        super().__init__(f"redirected off-origin to {final}")
        self.final = final


class SitemapTooLargeError(SitemapRefusedError):
    """A sitemap response was larger than ``MAX_SITEMAP_BYTES``."""

    def __init__(self) -> None:
        super().__init__(f"response exceeds {MAX_SITEMAP_BYTES} bytes")


class SitemapReadTimeoutError(SitemapRefusedError):
    """A sitemap read ran past its wall-clock budget (transient on the root)."""

    def __init__(self, budget: float) -> None:
        super().__init__(f"read exceeded {budget:g} s")


class OriginGuardRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse a redirect whose target leaves ``origin``, or whose host resolves to a
    non-public address, before requesting it.

    The target's checked addresses are recorded in ``pins`` (host name to addresses, in answer
    order), which the pinned HTTPS handler dials for the redirected request."""

    def __init__(self, origin: str, pins: dict[str, list[str]] | None = None) -> None:
        self.origin = origin
        self.pins = {} if pins is None else pins

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        if not _same_origin(target, self.origin):
            raise OffOriginRedirectError(target)
        self.pins[_host_of(target)] = require_public_host(target)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _host_of(url: str) -> str:
    """The lower-cased host name of ``url``, the key ``pins`` uses."""
    return (urllib.parse.urlsplit(url).hostname or "").lower()


def _same_origin(url: str, origin: str) -> bool:
    """True when ``url`` is under ``origin`` (``scheme://host/``)."""
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}/".lower() == origin


def require_public_host(url: str) -> list[str]:
    """Refuse ``url`` before any request when its host resolves to an address that is not
    globally routable (the shared check in ``_address_check``). Returns the checked
    addresses, in answer order, for the caller to connect to.

    A name that does not resolve raises ``urllib.error.URLError``, the same network fault the
    request itself would have raised, so a root read is still retried."""
    parts = urllib.parse.urlsplit(url)
    try:
        port = parts.port or 443
    except ValueError as exc:
        raise SitemapRefusedError(f"bad port in {url}") from exc
    try:
        return public_addresses(parts.hostname or "", port, socket.getaddrinfo)
    except UnresolvedHostError as exc:
        raise urllib.error.URLError(str(exc)) from exc
    except NonPublicAddressError as exc:
        raise SitemapRefusedError(str(exc)) from exc


def _origin_of(sitemap_arg: str) -> str | None:
    """Return ``scheme://host/`` for an http(s) sitemap, else ``None``."""
    parts = urllib.parse.urlsplit(sitemap_arg)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}/".lower()


def check_retry_constants(attempts: int, waits: tuple[int, ...]) -> None:
    """Fail loudly when there is not exactly one wait between attempts."""
    if len(waits) != attempts - 1:
        raise ValueError(
            f"ROOT_RETRY_WAITS must have ROOT_FETCH_ATTEMPTS - 1 = {attempts - 1} "
            f"entries, got {len(waits)}"
        )
