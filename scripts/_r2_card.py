"""The per-card pipeline for ``r2_archive_assets.py``: HEAD, fetch, hash, archive, record.

``_process_card`` returns one outcome string per card (``new``, ``unchanged``,
``archive-hit``, ``head-unchanged``, ``fail``, ``refused``); ``_run_cards`` tallies them.
``_EXT_CONTENT_TYPES`` is the extension allowlist and the only source of a stored
Content-Type and key suffix. Imported by ``r2_archive_assets.py`` after its bootstrap.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from _r2_archive_put import put_archive_and_current
from _r2_crash import PointerUnrecordedError
from _r2_fetch import (
    FetchOverCapError,
    FetchRefusedError,
    byte_cap,
    fetch_asset,
    for_card,
    hard_ceiling,
    head_asset,
    head_identical,
    last_known_size,
    rows_for_asset,
)
from _r2_registry import append_registry
from _r2_run_state import RunState, _log_value, now_iso

from pursue_index.card_id import require_card_id

# Allowlisted asset extensions and the Content-Type stored for each.
# asset_filename comes from the upstream CSV, so both the key suffix and
# the stored Content-Type are taken from this map, never derived from
# the raw filename. A filename whose extension is not listed here is
# refused rather than archived under a guessed key or type.
_EXT_CONTENT_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "mp4": "video/mp4",
    "m4v": "video/x-m4v",
    "mov": "video/quicktime",
    "webm": "video/webm",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "wav": "audio/wav",
}


def _build_keys(card, byte_sha: str) -> tuple[str, str, str]:
    """Return (archive_key, current_key, content_type) for a card's bytes.

    Raises ``ValueError`` when the card_id is not a well-formed corpus id
    or the filename's extension is not in ``_EXT_CONTENT_TYPES``.
    """
    card_id = require_card_id(card.card_id)
    ext = Path(card.asset_filename or "").suffix.lstrip(".").lower()
    content_type = _EXT_CONTENT_TYPES.get(ext)
    if content_type is None:
        raise ValueError(
            f"unsupported asset extension {ext[:16]!r} for card {card_id}"
        )
    archive_key = f"archive/{byte_sha}.{ext}"
    current_key = f"{card_id}.{ext}"
    return archive_key, current_key, content_type


def _process_card(
    card,
    registry: dict[str, list[dict]],
    client,
    bucket: str,
    dry_run: bool,
    registry_path: Path,
    state: RunState | None = None,
) -> str:
    """Return 'new' | 'unchanged' | 'archive-hit' | 'head-unchanged' | 'fail' | 'refused'.

    ``unchanged`` means the bytes were fetched, hashed and equal the latest registry row
    of the same asset URL. ``head-unchanged`` means HEAD matched and nothing was hashed
    (unverified). Bytes equal to an older row are a change, not unchanged.
    """
    state = state or RunState()
    # Validate id and extension before any network or storage call; the
    # sha placeholder is replaced once the real bytes are hashed.
    try:
        _build_keys(card, "0" * 64)
    except ValueError as exc:
        print(f"[r2-archive] refused {_log_value(str(card.card_id)[:40])}: {_log_value(exc)}")
        return "fail"

    # Only this asset's rows: a card's newest row may belong to another asset.
    rows = rows_for_asset(registry.get(card.card_id), card.asset_url, card.asset_filename)
    hosts = state.allowed_hosts
    with for_card(card.card_id):
        head = head_asset(card.asset_url, hosts, before_request=state.pacer.wait)
    cl, etag, last_modified = head
    # A HEAD answer is never proof of unchanged bytes. Only a HEAD that agrees
    # with the last row (size + ETag, or size + Last-Modified when there is no
    # ETag) is trusted to skip the fetch, and
    # then the card is reported as unverified, not unchanged.
    if not state.full_hash and head_identical(
        rows, cl, etag, last_modified, encoded=getattr(head, "encoded", False)
    ):
        return "head-unchanged"

    with tempfile.TemporaryDirectory(prefix="r2-archive-") as tmp:
        body = Path(tmp) / "asset"
        ceiling = state.fetch_ceiling(hard_ceiling(rows))
        try:
            with for_card(card.card_id):
                byte_sha, size = fetch_asset(
                    card.asset_url, body, max_bytes=ceiling, allowed_hosts=hosts,
                    known_size=last_known_size(rows), before_request=state.pacer.wait,
                )
        except FetchOverCapError as exc:
            state.budget_hit = ceiling < hard_ceiling(rows)
            print(f"[r2-archive] over the hard ceiling {_log_value(card.card_id)}: {_log_value(exc)}")
            return "fail"
        except Exception as exc:
            kind = "refused" if (r := isinstance(exc, FetchRefusedError)) else "fetch fail"
            print(f"[r2-archive] {kind} {_log_value(card.card_id)}: {_log_value(exc)}")
            return "refused" if r else "fail"
        state.note_growth(card.card_id, last_known_size(rows), size, byte_cap(rows))
        state.note_hashed(size, encoded=getattr(head, "encoded", False))
        # Only the LATEST row decides: bytes equal to an older row are a revert.
        # Same-hash rows are expected in the registry: it is an append-only record
        # of what each run observed, and earlier runs (before each asset was compared
        # with its own rows) appended rows whose sha repeats that asset's previous
        # one. They record no change, so readers collapse rows by sha before
        # calling anything changed (web/scripts/build_byte_history.mjs does).
        if rows and rows[-1].get("byte_sha256") == byte_sha:
            return "unchanged"
        fetched = (body, byte_sha, size, (etag, last_modified))
        sink = (client, bucket, dry_run, registry_path)
        return _archive_new_bytes(card, rows, fetched, sink, state)


def _archive_new_bytes(
    card,
    rows: list[dict],
    fetched: tuple[Path, str, int, tuple[str | None, str | None]],
    sink: tuple,
    state: RunState,
) -> str:
    """PUT the fetched file, append the registry row, and note drift against the latest row.

    A crash before the PUT is that card's failure. A crash after it leaves a current pointer the
    registry does not record, so it is raised as ``PointerUnrecordedError``: run-wide, the run
    stops uncharged naming the card, and the next run re-fetches and records it (no rollback).
    """
    body, byte_sha, size, (etag, last_modified) = fetched
    client, bucket, dry_run, registry_path = sink
    archive_key, current_key, content_type = _build_keys(card, byte_sha)
    archive_hit = False
    if not dry_run:
        archive_hit = put_archive_and_current(
            client, bucket, archive_key, current_key, body, content_type
        )
    try:
        entry = {
            "card_id": card.card_id, "asset_url": str(card.asset_url),
            "asset_filename": card.asset_filename, "byte_sha256": byte_sha, "byte_size": size,
            "upstream_etag": etag, "upstream_last_modified": last_modified,
            "archive_key": archive_key, "current_key": current_key, "fetched_at": now_iso(),
        }
        if rows:
            state.drift.append((card.card_id, rows[-1].get("byte_sha256", ""), byte_sha))
        return _record_or_dryrun(entry, dry_run, archive_hit, registry_path)
    except Exception as exc:
        if dry_run:
            raise
        raise PointerUnrecordedError(str(card.card_id), exc) from exc


def _record_or_dryrun(
    entry: dict,
    dry_run: bool,
    archive_hit: bool,
    registry_path: Path,
) -> str:
    if dry_run:
        print(
            f"[r2-archive] DRY-RUN would archive "
            f"{entry['card_id']} -> {entry['byte_sha256'][:12]} "
            f"({entry['byte_size']} B)"
        )
        return "new"
    # Use the CLI-supplied registry path, not the module default —
    # tests/dev runs that pass `--registry /tmp/test.jsonl` previously
    # *read* from the test file but *wrote* to the production registry,
    # a high-blast-radius footgun.
    append_registry(registry_path, entry)
    label = "archive-hit" if archive_hit else "new"
    print(
        f"[r2-archive] {label}: {entry['card_id']} -> "
        f"{entry['byte_sha256'][:12]} ({entry['byte_size']} B)"
    )
    return label
