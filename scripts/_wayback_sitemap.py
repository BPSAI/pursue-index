"""Sitemap fetching and expansion for ``wayback_save``.

Origin policy: only our own site is archived. Child sitemaps off the sitemap's
origin are never fetched, and page URLs off that origin (scheme and host,
compared case-insensitively) are dropped before any request: they are never
HEAD-probed and never sent to Wayback. An off-origin ``<loc>`` in our own
sitemap is a misconfiguration, and following it would make the job request and
archive an arbitrary host. Each drop is annotated with a ``::warning::`` and
counted in ``Collected.dropped_pages``; when every page URL was dropped the run
fails. Explicit ``--url`` arguments are exempt: they are an operator choice.
"""

from __future__ import annotations

import http.client
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import NamedTuple

from _wayback_annotations import escape_command as esc
from _wayback_helpers import parse_sitemap_urls
from _wayback_identity import SITE_ORIGIN, USER_AGENT
from _wayback_origin import (
    MAX_SITEMAP_BYTES,
    EmptySitemapError,
    OffOriginRedirectError,
    OriginGuardRedirectHandler,
    SitemapReadTimeoutError,
    SitemapRefusedError,
    SitemapTooLargeError,
    _origin_of,
    _same_origin,
    check_retry_constants,
)
from _wayback_pages import all_pages_off_origin_error, drop_off_origin_pages
from _wayback_pin import pinned_opener
from _wayback_read import decode_body, read_bounded

# The root sitemap is fetched up to ROOT_FETCH_ATTEMPTS times; transient
# network errors and zero-entry bodies are retried, waiting ROOT_RETRY_WAITS[k]
# seconds after failed attempt k. ``_sleep`` is a hook so tests never wait.
#
# Worst case for the root read: each attempt may try 3 checked addresses at a 30 s connect
# timeout (3 x 30 x 3 attempts = 270 s) plus the 120 s of waits, about 390 s on connects and
# waits; with a read taking up to SITEMAP_READ_BUDGET_SECONDS (120 s) on each attempt, about
# 750 s. The scheduled workflow's job timeout is 360 minutes, so that bound fits.
ROOT_FETCH_ATTEMPTS = 3
ROOT_RETRY_WAITS = (30, 90)
EMPTY_REASON = "empty or not a sitemap"

# At most this many child sitemaps are fetched per run; the rest are refused.
MAX_CHILD_SITEMAPS = 50

# A gate checked before each child fetch, not a hard ceiling: once this much
# time has passed the remaining children are refused unread, but a fetch that
# starts just under the gate still runs to its own read budget. Worst case is
# this budget plus one read (600 s + up to SITEMAP_READ_BUDGET_SECONDS = 120 s).
CHILD_EXPANSION_BUDGET_SECONDS = 600
_OVER_BUDGET = f"over the child-expansion time budget ({CHILD_EXPANSION_BUDGET_SECONDS} s)"

# One sitemap read may take at most this long in total; the socket timeout
# only bounds each operation. ``_monotonic`` is a hook so tests never wait.
_monotonic = time.monotonic


check_retry_constants(ROOT_FETCH_ATTEMPTS, ROOT_RETRY_WAITS)
_sleep = time.sleep


def _open(req: urllib.request.Request, timeout: float = 30):
    """Open ``req``, refusing a host that resolves to a non-public address and any redirect off
    the request's own origin.

    Each connection, the redirected ones included, dials the first address its host's check
    returned, and TLS is verified against the host name (``_wayback_pin``)."""
    guard = OriginGuardRedirectHandler(_origin_of(req.full_url) or "")
    return pinned_opener(req.full_url, guard).open(req, timeout=timeout)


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
            return decode_body(read_bounded(resp, _monotonic), "response")
    with Path(sitemap_arg).open("rb") as handle:
        raw = handle.read(MAX_SITEMAP_BYTES + 1)
    if len(raw) > MAX_SITEMAP_BYTES:
        raise SitemapTooLargeError
    return decode_body(raw, "file")


def _is_transient(exc: OSError | http.client.HTTPException) -> bool:
    """Whether retrying could change the outcome of this failed root read.

    Refusals are never retried, with two exceptions: a zero-entry body, since
    a challenge or maintenance page can be transient, and a read that ran past
    its time budget. An ``http.client`` protocol error (e.g. ``IncompleteRead``)
    is transient, as on the child path.

    The order of the ``isinstance`` checks matters. ``EmptySitemapError`` and
    ``SitemapReadTimeoutError`` both subclass ``SitemapRefusedError``, so they
    must be tested BEFORE the blanket ``SitemapRefusedError`` check below; if
    that check came first, both would be classed as permanent refusals and a
    slow or empty root would never be retried.
    """
    if isinstance(exc, http.client.HTTPException):
        return True
    if isinstance(exc, EmptySitemapError | SitemapReadTimeoutError):
        return True
    if isinstance(exc, SitemapRefusedError):
        return False
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500
    return isinstance(exc, urllib.error.URLError | TimeoutError | ConnectionError)


def _read_root_urls(sitemap_arg: str) -> list[str]:
    """Read and parse the root sitemap, retrying transient failures a bounded number of times.

    Retried: transient network errors and a zero-entry body (the one refusal
    that is retried, and only for a remote root: a local file cannot change
    between attempts). Every other refusal fails on the first attempt.
    """
    remote = sitemap_arg.lower().startswith("https://")
    for attempt in range(ROOT_FETCH_ATTEMPTS):
        try:
            return _parse_or_refuse(_read_sitemap_text(sitemap_arg))
        except (OSError, http.client.HTTPException) as exc:
            if (
                attempt == ROOT_FETCH_ATTEMPTS - 1
                or not _is_transient(exc)
                or (isinstance(exc, EmptySitemapError) and not remote)
            ):
                raise
            wait = ROOT_RETRY_WAITS[attempt]
            print(
                f"[wayback-save] root sitemap fetch failed ({esc(exc)}); "
                f"retry {attempt + 1} of {ROOT_FETCH_ATTEMPTS - 1} in {wait} s"
            )
            _sleep(wait)
    raise AssertionError("unreachable")  # pragma: no cover


def _parse_or_refuse(xml: str) -> list[str]:
    """Parse sitemap XML; a parser failure or zero entries is a refusal.

    The parser is a lenient regex that cannot raise, so an HTML page parses
    to ``[]``; the exception branch is only a backstop.
    """
    try:
        urls = parse_sitemap_urls(xml)
    except Exception as exc:  # noqa: BLE001 - any parser failure is a refusal
        raise SitemapRefusedError(f"not valid sitemap XML: {exc}") from exc
    if not urls:
        raise EmptySitemapError(EMPTY_REASON)
    return urls


class Expansion(NamedTuple):
    """Result of expanding a sitemap-index: URLs plus the refused-child count."""

    urls: list[str]
    dropped: int


def _refuse(url: str, reason: object, refused: list[int]) -> None:
    """The one way a child sitemap goes unread: annotate it and count it."""
    refused[0] += 1
    print(
        f"::warning::wayback-save: skipped child sitemap {esc(url)}: {esc(reason)}"
    )


def _read_child(url: str) -> list[str] | str:
    """URLs in child ``url``, or the reason it could not be read."""
    try:
        return _parse_or_refuse(_read_sitemap_text(url))
    except SitemapRefusedError as exc:
        return str(exc)
    except (OSError, http.client.HTTPException) as exc:
        return f"fetch failed: {exc}"


def _expand_sitemap_index(
    initial_urls: list[str], *, sitemap_origin: str | None
) -> Expansion:
    """Expand the top-level sitemap-index by following each child once.

    Does NOT recurse — nested sub-indexes (rare; we don't emit any)
    are passed through to Wayback as-is. For Astro's 2-level sitemap
    this is correct behavior: the top-level is a sitemapindex whose
    children are urlsets, and we fetch each child once.

    A child ``.xml`` is fetched only when it is on ``sitemap_origin``;
    an unknown origin (``None``) refuses every child. Every child that
    goes unread, for any reason, passes through ``_refuse`` and is
    counted in ``Expansion.dropped``.

    Children are fetched while ``CHILD_EXPANSION_BUDGET_SECONDS`` has not
    elapsed. The budget is checked before each fetch, so the last fetch may run
    past it: the worst case is the budget plus one read, not a hard ceiling.
    """
    expanded: list[str] = []
    refused = [0]
    fetched = 0
    started = _monotonic()
    for url in initial_urls:
        if not url.endswith(".xml"):
            expanded.append(url)
        elif sitemap_origin is None or not _same_origin(url, sitemap_origin):
            _refuse(url, f"off-origin (origin {sitemap_origin})", refused)
        elif fetched >= MAX_CHILD_SITEMAPS:
            _refuse(url, f"over the child-sitemap limit ({MAX_CHILD_SITEMAPS})", refused)
        elif _monotonic() - started > CHILD_EXPANSION_BUDGET_SECONDS:
            _refuse(url, _OVER_BUDGET, refused)
        else:
            fetched += 1
            got = _read_child(url)
            if isinstance(got, str):
                _refuse(url, got, refused)
            else:
                expanded.extend(got)
    return Expansion(expanded, refused[0])


class Collected(NamedTuple):
    """Collected URLs, plus how many child sitemaps were refused."""

    urls: list[str]
    dropped: int
    children: int
    origin: str | None
    dropped_pages: int = 0
    deferred_error: str | None = None


def _effective_origin(sitemap: str, sitemap_origin: str | None) -> str | None:
    """Origin for child sitemaps: the URL's own, else ``sitemap_origin``.

    ``None`` means the default site origin.
    """
    return _origin_of(sitemap) or _origin_of(
        SITE_ORIGIN if sitemap_origin is None else sitemap_origin
    )


def _collect(
    sitemap: str, sitemap_origin: str | None, urls: list[str] | None
) -> Collected:
    """Resolve the source URL list and report refused children."""
    if urls:
        return Collected(list(urls), 0, 0, None)
    initial = _read_root_urls(sitemap)
    origin = _effective_origin(sitemap, sitemap_origin)
    got = _expand_sitemap_index(initial, sitemap_origin=origin)
    children = sum(1 for u in initial if u.endswith(".xml"))
    pages, dropped_pages = drop_off_origin_pages(got.urls, origin)
    return Collected(pages, got.dropped, children, origin, dropped_pages)


def _refused_head(collected: Collected) -> str | None:
    """``::error::`` head when every child sitemap was refused, else ``None``."""
    if not collected.dropped or not (
        collected.dropped == collected.children or not collected.urls
    ):
        return None
    return (
        "::error::wayback-save: every child sitemap was refused "
        f"({collected.dropped} refused; origin {esc(collected.origin)})"
    )


def all_dropped_error(collected: Collected) -> str | None:
    """``::error::`` line when refused children left nothing to save.

    ``None`` when direct page URLs survived the refusals: that mixed case is
    deferred (see ``defer_all_dropped``) so they are saved first.
    """
    head = _refused_head(collected)
    return f"{head}; nothing to save" if head and not collected.urls else None


def defer_all_dropped(collected: Collected) -> Collected:
    """Carry the mixed-case failure on ``collected`` so the page URLs get saved."""
    head = _refused_head(collected)
    return collected._replace(deferred_error=head) if head and collected.urls else collected


def insecure_sitemap_error(sitemap: str, urls: list[str] | None) -> str | None:
    """``::error::`` line when a remote ``--sitemap`` is plain http."""
    if urls or not str(sitemap).lower().startswith("http://"):
        return None
    return (
        f"::error::wayback-save: refusing plain-http sitemap {esc(sitemap)}; "
        "--sitemap must be an https URL or a local file"
    )


def collect_or_exit(
    sitemap: str, sitemap_origin: str | None, urls: list[str] | None
) -> Collected | int:
    """Collect URLs, or return 1 when the root sitemap or every child went unread.

    When every child was refused but page URLs remain, ``deferred_error`` is
    set instead so the caller saves them first and fails afterwards.

    ``sitemap`` is a ``str`` (never a ``Path``): ``pathlib`` collapses
    ``https://`` to ``https:/``, which would stop the https branch of
    ``_read_sitemap_text`` from activating.
    """
    insecure = insecure_sitemap_error(sitemap, urls)
    if insecure:
        print(insecure)
        return 1
    try:
        collected = _collect(sitemap, sitemap_origin, urls)
    except (OSError, http.client.HTTPException) as exc:
        print(
            "::error::wayback-save: could not read the sitemap "
            f"{esc(sitemap)}: {esc(exc)}"
        )
        return 1
    collected = defer_all_dropped(collected)
    failure = all_dropped_error(collected) or all_pages_off_origin_error(
        collected.dropped_pages, len(collected.urls), collected.origin
    )
    if failure:
        print(failure)
        return 1
    return collected
