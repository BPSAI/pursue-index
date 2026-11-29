"""Sitemap fetching and expansion for ``wayback_save``."""

from __future__ import annotations

import argparse
import urllib.parse
import urllib.request
from pathlib import Path
from typing import NamedTuple

from _wayback_annotations import escape_command as esc
from _wayback_helpers import parse_sitemap_urls

# Cloudflare's Bot Management blocks the default ``Python-urllib/3.x``
# User-Agent as a suspected scraper — even on our OWN site. The first
# real-world run of this workflow (2026-05-17 commit 21886ca) failed
# with ``HTTP Error 403: Forbidden`` on the sitemap fetch for exactly
# this reason. Mozilla-style UA with our project identifier bypasses
# the default block while still being honest about who's calling.
SITE_ORIGIN = "https://pursueindex.com/"

USER_AGENT = (
    "Mozilla/5.0 (compatible; pursueindex-wayback/1.0; "
    "+https://pursueindex.com)"
)


MAX_SITEMAP_BYTES = 10 * 1024 * 1024


class SitemapRefusedError(OSError):
    """A sitemap read was refused by one of our own checks (not a network fault)."""


class OffOriginRedirectError(SitemapRefusedError):
    """A sitemap fetch ended on a different origin than it was asked for."""

    def __init__(self, final: str) -> None:
        super().__init__(f"redirected off-origin to {final}")
        self.final = final


class SitemapTooLargeError(SitemapRefusedError):
    """A sitemap response was larger than ``MAX_SITEMAP_BYTES``."""

    def __init__(self) -> None:
        super().__init__(f"response exceeds {MAX_SITEMAP_BYTES} bytes")


class OriginGuardRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse a redirect whose target leaves ``origin`` before requesting it."""

    def __init__(self, origin: str) -> None:
        self.origin = origin

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        if not _same_origin(target, self.origin):
            raise OffOriginRedirectError(target)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(req: urllib.request.Request, timeout: float = 30):
    """Open ``req``, refusing redirects off the request's own origin."""
    origin = _origin_of(req.full_url) or ""
    opener = urllib.request.build_opener(OriginGuardRedirectHandler(origin))
    return opener.open(req, timeout=timeout)


def _read_sitemap_text(sitemap_arg: str) -> str:
    """Read a sitemap from either a local path or an https URL.

    Sets ``USER_AGENT`` on the HTTPS branch because Cloudflare Bot
    Management blocks the default ``Python-urllib/3.x`` UA — even
    on our own pursueindex.com. Discovered 2026-05-17 when the first
    real wayback workflow run got 403'd on its own sitemap fetch.
    """
    if sitemap_arg.lower().startswith("http://"):
        raise SitemapRefusedError("plain http sitemaps are refused; use https")
    if sitemap_arg.lower().startswith("https://"):
        req = urllib.request.Request(
            sitemap_arg, headers={"User-Agent": USER_AGENT}
        )
        with _open(req, 30) as resp:
            final = resp.geturl()
            if not _same_origin(final, _origin_of(sitemap_arg) or ""):
                raise OffOriginRedirectError(final)
            raw = resp.read(MAX_SITEMAP_BYTES + 1)
            if len(raw) > MAX_SITEMAP_BYTES:
                raise SitemapTooLargeError
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise SitemapRefusedError(
                    f"response is not valid UTF-8: {exc.reason}"
                ) from exc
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


class Expansion(NamedTuple):
    """Result of expanding a sitemap-index: URLs plus the dropped-child count."""

    urls: list[str]
    dropped: int


def _expand_sitemap_index(
    initial_urls: list[str], *, sitemap_origin: str | None
) -> Expansion:
    """Expand the top-level sitemap-index by following each child once.

    Does NOT recurse — nested sub-indexes (rare; we don't emit any)
    are passed through to Wayback as-is. For Astro's 2-level sitemap
    this is correct behavior: the top-level is a sitemapindex whose
    children are urlsets, and we fetch each child once.

    A child ``.xml`` is fetched only when it is on ``sitemap_origin``;
    an unknown origin (``None``) refuses every child. Each refusal is
    a ``::warning::`` annotation and is counted in ``Expansion.dropped``.
    """
    expanded: list[str] = []
    dropped = 0
    for url in initial_urls:
        if not url.endswith(".xml"):
            expanded.append(url)
        elif sitemap_origin is None or not _same_origin(url, sitemap_origin):
            dropped += 1
            print(
                "::warning::wayback-save: skipped off-origin child sitemap "
                f"{esc(url)} (origin {esc(sitemap_origin)})"
            )
        else:
            try:
                xml = _read_sitemap_text(url)
                expanded.extend(parse_sitemap_urls(xml))
            except OffOriginRedirectError as exc:
                dropped += 1
                print(
                    "::warning::wayback-save: skipped off-origin child sitemap "
                    f"{esc(url)} ({esc(exc)})"
                )
            except OSError as exc:
                print(f"[wayback-save] WARN failed to expand {esc(url)}: {esc(exc)}")
    return Expansion(expanded, dropped)


class Collected(NamedTuple):
    """Collected URLs, plus how the origin check treated child sitemaps."""

    urls: list[str]
    dropped: int
    children: int
    origin: str | None


def _effective_origin(args: argparse.Namespace) -> str | None:
    """Origin for child sitemaps: the URL's own, else ``--sitemap-origin``."""
    return _origin_of(args.sitemap) or _origin_of(
        getattr(args, "sitemap_origin", SITE_ORIGIN)
    )


def _collect(args: argparse.Namespace) -> Collected:
    """Resolve the source URL list and report origin-check drops."""
    if args.url:
        return Collected(list(args.url), 0, 0, None)
    initial = parse_sitemap_urls(_read_sitemap_text(args.sitemap))
    origin = _effective_origin(args)
    got = _expand_sitemap_index(initial, sitemap_origin=origin)
    children = sum(1 for u in initial if u.endswith(".xml"))
    return Collected(got.urls, got.dropped, children, origin)


def all_dropped_error(collected: Collected) -> str | None:
    """``::error::`` line when the origin check left nothing to save."""
    if not collected.dropped or not (
        collected.dropped == collected.children or not collected.urls
    ):
        return None
    head = (
        "::error::wayback-save: every child sitemap was dropped by the "
        f"origin check ({collected.dropped} dropped; origin "
        f"{esc(collected.origin)})"
    )
    if not collected.urls:
        return f"{head}; nothing to save"
    return (
        f"{head}; {len(collected.urls)} page URL(s) passed through but the "
        "run fails because no child sitemap was read"
    )


def insecure_sitemap_error(args: argparse.Namespace) -> str | None:
    """``::error::`` line when a remote ``--sitemap`` is plain http."""
    sitemap = getattr(args, "sitemap", "")
    if getattr(args, "url", None) or not str(sitemap).lower().startswith("http://"):
        return None
    return (
        f"::error::wayback-save: refusing plain-http sitemap {esc(sitemap)}; "
        "--sitemap must be an https URL or a local file"
    )


def _collect_urls(args: argparse.Namespace) -> list[str]:
    """Resolve the source URL list from CLI args.

    ``args.sitemap`` is typed as ``str`` at the argparse layer —
    typing it as Path silently collapses ``https://``
    to ``https:/`` because ``pathlib.Path`` normalizes consecutive
    slashes. The str type keeps the URL form intact so the http branch
    of ``_read_sitemap_text`` activates.
    """
    return _collect(args).urls


def collect_or_exit(args: argparse.Namespace) -> Collected | int:
    """Collect URLs, or return the exit code for a refused or failed read."""
    insecure = insecure_sitemap_error(args)
    if insecure:
        print(insecure)
        return 1
    try:
        collected = _collect(args)
    except SitemapRefusedError as exc:
        print(
            "::error::wayback-save: refused to read the sitemap "
            f"{esc(args.sitemap)}: {esc(exc)}"
        )
        return 1
    except OSError as exc:
        print(f"[wayback-save] could not read sitemap: {esc(exc)}")
        return 0
    failure = all_dropped_error(collected)
    if failure:
        print(failure)
        return 1
    return collected
