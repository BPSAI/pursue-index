#!/usr/bin/env python3
"""Build the static embedding payload for the in-browser chat surface.

Reads ``{data_root}/embeddings/{model_id}/`` (the float32 vectors.bin
plus index.json the embed pipeline writes) and emits a compact pair the
chat island can mmap:

- ``web/public/data/embeddings.bin`` — packed **float16** [N, D]
  little-endian. Halves the payload for a <1% recall delta on cosine
  retrieval; if that delta ever bites in benchmarks we flip back to f32.
- ``web/public/data/embed_index.json`` — ``{model_id, dim, n, pages}``
  where ``pages`` is the compact list-of-lists ``[[card_id, page], ...]``
  (offsets dropped — array index is the row number).

The published index holds exactly one row per ``(card_id, page)``, and only
for pages ``pages.json`` carries non-empty text for: the store is append-only
(a re-OCR'd page adds a row rather than replacing one) and retrieval reads
titles and snippets out of ``pages.json``, so a row without text there could
only ever produce a blank citation.

Run after ``pursue embed run`` and ``scripts/build_search_data.py``::

    python scripts/build_embed_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Code is loaded from where this script lives, never from the data root
# (cwd / PURSUE_REPO_ROOT), so this runs before any pursue_index import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse
import json
import struct

import numpy as np

from pursue_index.paths import repo_root

REPO_ROOT = repo_root()

from pursue_index.config import settings
from pursue_index.embed.publish import (
    load_embed_eligible_keys,
    read_store_index,
    select_publish_rows,
)
from pursue_index.release.alias_exemption import add_exemption_args, exemption_paths
from pursue_index.release.chunked_asset import BUDGET_BYTES, asset_exists, write_asset
from pursue_index.release.shrink_guard import (
    add_shrink_args,
    committed_embed_card_ids,
    enforce,
    find_renamed_and_missing,
    find_uncovered,
    ocr_covered_ids,
    ocr_dir_error,
    shrink_reason,
)

DEFAULT_OUT_DIR = REPO_ROOT / "web" / "public" / "data"
DEFAULT_MANIFEST_PATH = REPO_ROOT / "data" / "manifests" / "latest.json"
DEFAULT_AUDIT_LOG = REPO_ROOT / "data" / "audit-log.jsonl"
DEFAULT_ALIASES_PATH = REPO_ROOT / "data" / "card-aliases.json"
DEFAULT_APPROVAL_LOG = REPO_ROOT / "data" / "tranche-approval-log.jsonl"


def _read_vectors(in_dir: Path) -> tuple[np.ndarray, dict]:
    """Read vectors.bin into a contiguous float32 [total, dim] array.

    ``total`` is derived from the actual file size, not ``index["n"]``.
    The embed store is append-only, so a re-embedded page leaves its
    superseded vector bytes on disk even after ``pipeline._persist`` drops
    the index reference. The kept rows index into this larger array via
    their original ``offset``; ``_filter_vectors`` slices to only the kept
    rows downstream. ``read_store_index`` raises ``EmbedStoreError`` first
    when ``vectors.bin`` is not the file the index recorded.
    """
    index = read_store_index(in_dir)
    dim = int(index["dim"])
    raw = (in_dir / "vectors.bin").read_bytes()
    if len(raw) % (dim * 4) != 0:
        raise RuntimeError(
            f"vectors.bin size {len(raw)} not a multiple of dim*4 ({dim * 4})"
        )
    total = len(raw) // (dim * 4)
    if total < int(index["n"]):
        raise RuntimeError(
            f"vectors.bin holds {total} vectors but index references {index['n']} rows"
        )
    floats = struct.unpack(f"<{total * dim}f", raw)
    arr = np.array(floats, dtype=np.float32).reshape(total, dim)
    return arr, index


def _select_rows(index: dict, eligible: set[tuple[str, int]]) -> list[dict]:
    """Offset-sorted, publish-eligible, one row per ``(card_id, page)``."""
    return select_publish_rows(index["pages"], eligible)


def _compact_pages(rows: list[dict]) -> list[list]:
    """Collapse to the wire shape ``[[card_id, page], ...]``."""
    return [[r["card_id"], int(r["page"])] for r in rows]


def _filter_vectors(arr: np.ndarray, kept_rows: list[dict], dim: int) -> np.ndarray:
    """Slice ``arr`` to the rows we kept, ordered by their original offset."""
    indices = [r["offset"] // (dim * 4) for r in kept_rows]
    return arr[indices]


def _write_index(
    idx_path: Path, index: dict, kept_rows: list[dict], budget_bytes: int
) -> None:
    payload: dict[str, object] = {
        "model_id": index["model_id"],
        "dim": int(index["dim"]),
        "n": len(kept_rows),
        "pages": _compact_pages(kept_rows),
    }
    write_asset(idx_path, json.dumps(payload).encode("utf-8"), budget=budget_bytes)


def _guard(
    kept_rows: list[dict],
    idx_path: Path,
    manifest_path: Path | None,
    ocr_dir: Path | None,
    allow_shrink_reason: str | None,
    audit_log: Path,
    aliases_path: Path | None = None,
    approval_log: Path | None = None,
) -> int:
    """Refuse a rebuild that shrinks the committed ``embed_index.json``.

    The manifest-coverage rule needs both ``manifest_path`` and ``ocr_dir``;
    without them only the shrink comparison runs. A shrunk id ``aliases_path``
    maps to a rebuilt id is an approved rename, not a loss.
    """
    rebuilt_ids = {str(r["card_id"]) for r in kept_rows}
    uncovered: list[str] = []
    if manifest_path is not None and ocr_dir is not None:
        unreadable = ocr_dir_error(ocr_dir)
        if unreadable:
            print(f"cannot read the OCR data root: {unreadable}", file=sys.stderr)
            return 1
        cards = json.loads(manifest_path.read_text(encoding="utf-8"))["cards"]
        uncovered = find_uncovered(cards, ocr_covered_ids(ocr_dir))
    renamed, missing = find_renamed_and_missing(
        "build_embed_data.py", committed_embed_card_ids(idx_path), rebuilt_ids,
        aliases_path, approval_log, audit_log,
    )
    return enforce(
        "build_embed_data.py",
        missing,
        uncovered,
        allow_reason=allow_shrink_reason,
        audit_log=audit_log,
        renamed=renamed,
    )


def build(
    embeddings_root: Path,
    model_id: str,
    out_dir: Path,
    budget_bytes: int = BUDGET_BYTES,
    pages_json: Path | None = None,
    *,
    manifest_path: Path | None = None,
    ocr_dir: Path | None = None,
    allow_shrink_reason: str | None = None,
    audit_log: Path = DEFAULT_AUDIT_LOG,
    aliases_path: Path | None = None,
    approval_log: Path | None = DEFAULT_APPROVAL_LOG,
) -> int:
    in_dir = embeddings_root / model_id
    if not (in_dir / "index.json").exists():
        print(f"index.json missing in {in_dir}", file=sys.stderr)
        return 1
    pages_path = pages_json or (out_dir / "pages.json")
    if not asset_exists(pages_path):
        print(
            f"pages.json missing at {pages_path}; cannot check publish "
            "eligibility. Build it first (scripts/build_search_data.py).",
            file=sys.stderr,
        )
        return 1

    arr, index = _read_vectors(in_dir)
    dim = int(index["dim"])
    kept_rows = _select_rows(index, load_embed_eligible_keys(pages_path))
    idx_path = out_dir / "embed_index.json"
    rc = _guard(
        kept_rows, idx_path, manifest_path, ocr_dir,
        allow_shrink_reason, audit_log, aliases_path, approval_log)
    if rc:
        return rc
    arr = _filter_vectors(arr, kept_rows, dim)
    _publish(out_dir, arr, index, kept_rows, budget_bytes)
    return 0


def _publish(
    out_dir: Path, arr: np.ndarray, index: dict, kept_rows: list[dict], budget_bytes: int
) -> None:
    """Write embeddings.bin + embed_index.json through the chunked writer.

    Over the deploy budget the payload ships as parts (lossless); the
    asset-budget gate, not this builder, is what fails an oversize tree.
    """
    bin_path = out_dir / "embeddings.bin"
    # Little-endian float16 — explicit dtype keeps platform endianness sane.
    written = write_asset(
        bin_path, arr.astype(np.float16).astype("<f2").tobytes(order="C"), budget=budget_bytes
    )
    _write_index(out_dir / "embed_index.json", index, kept_rows, budget_bytes)

    size_mb = sum(p.stat().st_size for p in written) / (1024 * 1024)
    shape = "" if len(written) == 1 else f" in {len(written)} parts"
    dropped = int(index["n"]) - len(kept_rows)
    print(
        f"wrote {bin_path}{shape} ({size_mb:.2f} MB, {arr.shape[0]} vectors × "
        f"{arr.shape[1]} dims float16; dropped {dropped} superseded or "
        "ineligible rows)"
    )
    print(f"wrote {out_dir / 'embed_index.json'}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--embeddings-root",
        type=Path,
        default=settings.embeddings_dir,
        help="Root containing per-model dirs (defaults to PURSUE data_root/embeddings).",
    )
    parser.add_argument(
        "--model", default=settings.embed_model, help="Model id to publish."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Where to write embeddings.bin + embed_index.json.",
    )
    parser.add_argument(
        "--pages-json",
        type=Path,
        default=None,
        help="pages.json used for publish eligibility (default: out-dir).",
    )
    parser.add_argument(
        "--manifest", type=Path, default=DEFAULT_MANIFEST_PATH,
        help="Manifest whose text-bearing cards must have OCR/transcript pages.",
    )
    parser.add_argument(
        "--ocr-dir", type=Path, default=settings.ocr_dir,
        help="Data-root OCR dir checked for manifest-card coverage.",
    )
    add_exemption_args(
        parser, aliases=DEFAULT_ALIASES_PATH,
        approval_log=DEFAULT_APPROVAL_LOG, audit_log=DEFAULT_AUDIT_LOG,
    )
    add_shrink_args(parser, "embed_index.json")
    args = parser.parse_args()
    aliases_path, approval_log, audit_log = exemption_paths(parser, args, "build_embed_data.py")
    return build(
        embeddings_root=args.embeddings_root,
        model_id=args.model,
        out_dir=args.out_dir,
        pages_json=args.pages_json,
        manifest_path=args.manifest,
        ocr_dir=args.ocr_dir,
        allow_shrink_reason=shrink_reason(parser, args),
        aliases_path=aliases_path,
        approval_log=approval_log,
        audit_log=audit_log,
    )


if __name__ == "__main__":
    sys.exit(main())
