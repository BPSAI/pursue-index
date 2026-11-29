"""Bounded chunked read of a sitemap response: size cap plus a wall-clock budget."""

from __future__ import annotations

from collections.abc import Callable

from _wayback_origin import (
    MAX_SITEMAP_BYTES,
    SitemapReadTimeoutError,
    SitemapRefusedError,
    SitemapTooLargeError,
)

SITEMAP_READ_BUDGET_SECONDS = 120
READ_CHUNK = 64 * 1024

__all__ = ["SITEMAP_READ_BUDGET_SECONDS", "SitemapReadTimeoutError", "read_bounded"]


def read_bounded(resp, clock: Callable[[], float]) -> bytes:
    """Read ``resp`` in chunks within the size cap and the time budget."""
    deadline = clock() + SITEMAP_READ_BUDGET_SECONDS
    parts: list[bytes] = []
    size = 0
    while True:
        chunk = resp.read(min(READ_CHUNK, MAX_SITEMAP_BYTES + 1 - size))
        if not chunk:
            return b"".join(parts)
        parts.append(chunk)
        size += len(chunk)
        if size > MAX_SITEMAP_BYTES:
            raise SitemapTooLargeError
        if clock() > deadline:
            raise SitemapReadTimeoutError(SITEMAP_READ_BUDGET_SECONDS)


def _decode(raw: bytes, what: str) -> str:
    """Decode a sitemap body as UTF-8, or refuse it."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SitemapRefusedError(f"{what} is not valid UTF-8: {exc.reason}") from exc
