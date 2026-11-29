"""Sitemap fetching and expansion for ``wayback_save``."""

from __future__ import annotations

import argparse
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from _wayback_helpers import parse_sitemap_urls

# Cloudflare's Bot Management blocks the default ``Python-urllib/3.x``
# User-Agent as a suspected scraper — even on our OWN site. The first
# real-world run of this workflow (2026-05-17 commit 21886ca) failed
# with ``HTTP Error 403: Forbidden`` on the sitemap fetch for exactly
# this reason. Mozilla-style UA with our project identifier bypasses
# the default block while still being honest about who's calling.
USER_AGENT = (
    "Mozilla/5.0 (compatible; pursueindex-wayback/1.0; "
    "+https://pursueindex.com)"
)


def _read_sitemap_text(sitemap_arg: str) -> str:
    """Read a sitemap from either a local path or an https URL.

    Sets ``USER_AGENT`` on the HTTPS branch because Cloudflare Bot
    Management blocks the default ``Python-urllib/3.x`` UA — even
    on our own pursueindex.com. Discovered 2026-05-17 when the first
    real wayback workflow run got 403'd on its own sitemap fetch.
    """
    if sitemap_arg.startswith(("http://", "https://")):
        req = urllib.request.Request(
            sitemap_arg, headers={"User-Agent": USER_AGENT}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read().decode("utf-8")
    return Path(sitemap_arg).read_text()


def _same_origin(url: str, origin: str) -> bool:
    """True when ``url`` is under ``origin`` (``scheme://host/``)."""
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}/".lower() == origin


def _origin_of(sitemap_arg: str) -> str | None:
    """Return ``scheme://host/`` for an http(s) sitemap, else ``None``."""
    parts = urllib.parse.urlsplit(sitemap_arg)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}/".lower()


def _expand_sitemap_index(
    initial_urls: list[str], *, sitemap_origin: str | None
) -> list[str]:
    """Expand the top-level sitemap-index by following each child once.

    Does NOT recurse — nested sub-indexes (rare; we don't emit any)
    are passed through to Wayback as-is. For Astro's 2-level sitemap
    this is correct behavior: the top-level is a sitemapindex whose
    children are urlsets, and we fetch each child once.
    """
    expanded: list[str] = []
    for url in initial_urls:
        if url.endswith(".xml") and not (
            sitemap_origin is None or _same_origin(url, sitemap_origin)
        ):
            print(
                "[wayback-save] WARN skipped off-origin child sitemap "
                f"{url}"
            )
        elif url.endswith(".xml"):
            try:
                xml = _read_sitemap_text(url)
                expanded.extend(parse_sitemap_urls(xml))
            except (urllib.error.URLError, OSError) as exc:
                print(f"[wayback-save] WARN failed to expand {url}: {exc}")
        else:
            expanded.append(url)
    return expanded


def _collect_urls(args: argparse.Namespace) -> list[str]:
    """Resolve the source URL list from CLI args.

    ``args.sitemap`` is typed as ``str`` at the argparse layer —
    typing it as Path silently collapses ``https://``
    to ``https:/`` because ``pathlib.Path`` normalizes consecutive
    slashes. The str type keeps the URL form intact so the http branch
    of ``_read_sitemap_text`` activates.
    """
    if args.url:
        return list(args.url)
    sitemap_text = _read_sitemap_text(args.sitemap)
    initial = parse_sitemap_urls(sitemap_text)
    return _expand_sitemap_index(initial, sitemap_origin=_origin_of(args.sitemap))
