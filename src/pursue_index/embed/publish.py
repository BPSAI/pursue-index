"""Row selection shared by the embed index rewrite and the published payloads.

The embed store is append-only: ``pipeline._select_new_rows`` keys "already
embedded?" on ``(card_id, page, text_sha)``, so re-OCR'ing a page mints a new
row and the prior row for that page stays behind. Every consumer wants one row
per ``(card_id, page)``, and the row it wants is the newest one — which, in an
append-only store, is the last one in store (offset-ascending) order.

``dedupe_latest_wins`` is that rule. ``load_embed_eligible_keys`` /
``select_publish_rows`` add the publish-side gate: a page is publishable only
if ``pages.json`` carries non-empty text for it, since that file is what
``/api/retrieve`` reads titles and snippets from. A row without a text-bearing
``pages.json`` entry can only ever produce a blank citation.

``read_store_index`` is how both publish paths open the native store: it
refuses a ``vectors.bin`` that is not the one the index was written for.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from pursue_index.embed.vectors_file import check_vectors
from pursue_index.release.chunked_asset import read_asset_json

PageKey = tuple[str, int]


def dedupe_latest_wins[RowT](
    rows: Sequence[RowT], key: Callable[[RowT], PageKey]
) -> list[RowT]:
    """Keep the last row per ``key``, in the order the kept rows appear.

    Input order is store order (append order == ascending offset), so "last"
    is "most recently embedded". The output preserves the relative order of
    the rows that survive, which keeps offset-sorted input offset-sorted.
    """
    seen: set[PageKey] = set()
    kept: list[RowT] = []
    for row in reversed(rows):
        k = key(row)
        if k in seen:
            continue
        seen.add(k)
        kept.append(row)
    kept.reverse()
    return kept


def index_row_key(row: dict[str, Any]) -> PageKey:
    """``(card_id, page)`` for a JSON index row."""
    return (str(row["card_id"]), int(row["page"]))


def load_embed_eligible_keys(pages_json_path: Path) -> set[PageKey]:
    """``(card_id, page)`` for every ``pages.json`` entry with non-empty text.

    Pages with no readable text are embed-ineligible: they carry no retrievable
    content and a citation built from one would have an empty snippet.
    """
    entries = read_asset_json(pages_json_path)
    return {
        (str(e["card_id"]), int(e["page"]))
        for e in entries
        if (e.get("text") or "").strip()
    }


def read_store_index(in_dir: Path) -> dict[str, Any]:
    """The native store's ``index.json``, once its ``vectors.bin`` is known to match.

    Offsets only mean something in the file they were written for, so a
    missing, short or different ``vectors.bin`` raises ``EmbedStoreError``
    (see ``check_vectors``) before any vector is read. An index written before
    the record existed carries no ``vectors`` key and is read as before.
    """
    index_path = in_dir / "index.json"
    index: dict[str, Any] = json.loads(index_path.read_text(encoding="utf-8"))
    check_vectors(index_path, index.get("vectors"))
    return index


def select_publish_rows(
    rows: Iterable[dict[str, Any]], eligible: set[PageKey]
) -> list[dict[str, Any]]:
    """Offset-sorted, eligibility-filtered, one row per ``(card_id, page)``.

    Shared by ``scripts/build_embed_data.py`` and
    ``scripts/build_atlas_layout.py`` so the published embedding payload and
    the atlas layout always reference the same row set.
    """
    ordered = sorted(rows, key=lambda r: int(r["offset"]))
    publishable = [r for r in ordered if index_row_key(r) in eligible]
    return dedupe_latest_wins(publishable, index_row_key)
