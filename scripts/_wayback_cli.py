"""Argument parser for the Wayback save script."""

from __future__ import annotations

import argparse
import urllib.parse
from pathlib import Path

from _address_check import is_public_address, literal_address
from _wayback_identity import SITE_ORIGIN

_ORIGIN_HELP = (
    "Origin that child sitemaps must be on when --sitemap is a local file "
    f"(default: {SITE_ORIGIN}); ignored for URLs. A local build whose child "
    "sitemaps are on a non-production host must pass --sitemap-origin <that "
    "origin>, or every child is refused and the run fails"
)


def _non_public(host: str) -> bool:
    """True for an address literal that is not globally routable, and for ``localhost`` names.

    Other names are not looked up here: every sitemap read resolves its host and refuses a
    non-public answer before the request (``require_public_host``)."""
    name = host.lower().rstrip(".")
    if name == "localhost" or name.endswith(".localhost"):
        return True
    ip = literal_address(name)
    return ip is not None and not is_public_address(ip)


def _https_origin(value: str) -> str:
    """argparse type for ``--sitemap-origin``: an https URL with a public host."""
    try:
        parts = urllib.parse.urlsplit(value)
        ok = parts.scheme.lower() == "https" and bool(parts.hostname)
    except ValueError:
        ok = False
    if not ok:
        raise argparse.ArgumentTypeError(
            f"origins must be https URLs with a host, got {value!r}"
        )
    if _non_public(parts.hostname or ""):
        raise argparse.ArgumentTypeError(
            f"origins must be on a public host, got {value!r}"
        )
    return value


def build_parser(
    doc: str | None,
    *,
    sitemap: str,
    history: Path,
    delay: float,
    window_hours: int,
    max_urls: int,
) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=doc)
    parser.add_argument(
        "--sitemap",
        # H1: NOT Path — argparse + Path collapses https:// to https:/.
        type=str,
        default=sitemap,
        help="Path or URL to sitemap-index.xml (default: web/dist/sitemap-index.xml)",
    )
    parser.add_argument(
        "--sitemap-origin",
        type=_https_origin,
        default=SITE_ORIGIN,
        help=_ORIGIN_HELP,
    )
    parser.add_argument(
        "--url",
        action="append",
        help=(
            "Explicit URL to save (repeatable); overrides --sitemap. "
            "Not origin-filtered: sitemap page URLs off the sitemap origin are dropped"
        ),
    )
    parser.add_argument(
        "--history",
        type=Path,
        default=history,
        help="Path to wayback history JSON (default: data/wayback-history.json)",
    )
    parser.add_argument(
        "--window-hours",
        type=int,
        default=window_hours,
        help="Skip URLs saved within this many hours (default: 24)",
    )
    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=delay,
        help="Sleep between save calls (default: 2.0)",
    )
    _add_run_flags(parser, max_urls)
    return parser


def _add_run_flags(parser: argparse.ArgumentParser, max_urls: int) -> None:
    parser.add_argument(
        "--max-urls",
        type=int,
        default=max_urls,
        help="Cap on plan length post-freshness (default: 1000)",
    )
    parser.add_argument(
        "--skip-origin-check",
        action="store_true",
        help="Skip the origin HEAD probe (save even 404 origins)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the save plan without submitting",
    )
