"""Origin filter for sitemap page URLs (policy: see ``_wayback_sitemap``)."""

from __future__ import annotations

from _wayback_annotations import escape_command as esc
from _wayback_origin import _same_origin


def drop_off_origin_pages(
    urls: list[str], origin: str | None
) -> tuple[list[str], int]:
    """Keep page URLs on ``origin``; annotate and count the rest."""
    keep: list[str] = []
    dropped = 0
    for url in urls:
        if origin is not None and _same_origin(url, origin):
            keep.append(url)
            continue
        dropped += 1
        print(
            f"::warning::wayback-save: skipped off-origin page URL {esc(url)} "
            f"(origin {esc(origin)})"
        )
    return keep, dropped


def all_pages_off_origin_error(
    dropped: int, kept: int, origin: str | None
) -> str | None:
    """``::error::`` line when page drops left nothing to save."""
    if not dropped or kept:
        return None
    return (
        "::error::wayback-save: every page URL was off-origin "
        f"({dropped} dropped; origin {esc(origin)}); nothing to save"
    )
