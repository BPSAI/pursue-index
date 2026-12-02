"""Which newly appended registry rows changed a published card's asset sha."""

from __future__ import annotations

from typing import Any

from pursue_index.asset_rows import rows_of_asset


def changed_pairs(
    rows: list[dict[str, Any]], start: int, published: set[str]
) -> list[tuple[str, str, str, str]]:
    """``(card_id, previous sha, new sha, fetched_at)`` for each row from index ``start`` on.

    A row counts when its card is published and its sha differs from the previous row of the
    same asset (found per card and asset URL, never the card's newest row). A first row of an
    asset, or a same-sha re-observation, is not a change.
    """
    pairs: list[tuple[str, str, str, str]] = []
    for i in range(max(start, 0), len(rows)):
        new = rows[i]
        card = str(new.get("card_id") or "")
        if card not in published:
            continue
        earlier = [r for r in rows[:i] if r.get("card_id") == card]
        prev = rows_of_asset(earlier, new.get("asset_url"), new.get("asset_filename"),
                             new.get("dvids_video_id"))
        pre, post = (prev[-1].get("byte_sha256") if prev else None), new.get("byte_sha256")
        if pre and post and pre != post:
            pairs.append((card, str(pre), str(post), str(new.get("fetched_at") or "")))
    return pairs
