"""Which earlier registry rows an asset is compared with.

A card can be backed by several assets (a PDF and videos hosted elsewhere), so the
card's newest row is not necessarily this asset's. Shared by the archive scripts and
the tranche path.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlparse

__all__ = ["file_type", "rows_of_asset", "type_change"]


def file_type(asset_filename: Any, asset_url: Any) -> str:
    """Lowercase extension of the filename, or of the URL path when there is no filename."""
    name = str(asset_filename or "")
    if not name:
        name = urlparse(str(asset_url or "")).path
    return PurePosixPath(name).suffix.lower()


def _id(row: dict[str, Any]) -> str | None:
    return str(row["dvids_video_id"]) if row.get("dvids_video_id") else None


def rows_of_asset(
    rows: list[dict[str, Any]] | None, asset_url: Any, asset_filename: Any = None,
    asset_id: Any = None,
):
    """The earlier rows an asset is compared with, oldest first.

    An asset is identified per asset, in this order:

    1. the rows at the same ``asset_url``;
    2. else the rows with the same stable id (``dvids_video_id``; ``asset_id`` is the new
       asset's), else with the same non-empty ``asset_filename`` when those rows are a single
       prior asset (one URL); a filename shared by assets at several URLs is ambiguous, so
       the asset is net-new;
    3. else, for a moved URL, the card's rows of the same file type, but only when that is
       unambiguous: rows whose id or filename differs from the new asset's (where both
       sides have one) are other assets and are dropped, and what is left must be a single
       prior asset (one URL). Otherwise the asset is net-new (empty)."""
    rows = rows or []
    url = str(asset_url)
    same = [r for r in rows if str(r.get("asset_url")) == url]
    if same:
        return same
    new_id = str(asset_id) if asset_id else None
    name = str(asset_filename or "")
    if new_id:
        same = [r for r in rows if _id(r) == new_id]
        if same:
            return same
    if name:
        same = [r for r in rows if str(r.get("asset_filename") or "") == name
                and not (new_id and _id(r) and _id(r) != new_id)]
        if same:
            # A shared filename alone is not identity: only one prior asset (one URL) may match.
            return same if len({str(r.get("asset_url")) for r in same}) == 1 else []
    kind = file_type(asset_filename, asset_url)
    if not kind:
        return []
    cands = [r for r in rows if file_type(r.get("asset_filename"), r.get("asset_url")) == kind]
    cands = [r for r in cands
             if not (new_id and _id(r) and _id(r) != new_id)
             and not (name and r.get("asset_filename") and str(r["asset_filename"]) != name)]
    return cands if len({str(r.get("asset_url")) for r in cands}) == 1 else []


def type_change(card_rows: list[dict[str, Any]] | None, asset_url: Any, asset_filename: Any = None):
    """``(previous_row, old_ext, new_ext)`` when an asset is net-new because its URL AND its file
    type both differ from the card's newest earlier row; otherwise ``None``.

    Extensions come without the dot. An asset with an earlier row at its URL, or of its own
    file type, or with no determinable type, is not a type change."""
    if not card_rows or rows_of_asset(card_rows, asset_url, asset_filename):
        return None
    prev = card_rows[-1]
    old = file_type(prev.get("asset_filename"), prev.get("asset_url")).lstrip(".")
    new = file_type(asset_filename, asset_url).lstrip(".")
    return (prev, old, new) if old and new and old != new else None
