"""``ingest run --from-diff``'s embed preflight: the paid embed run's gate,
checked before promotion and before any paid OCR (see ``config.paid_run``)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pursue_index.cli.embed_cli import pending_cards, preflight_paid_embed
from pursue_index.cli.ingest_from_diff import require_ocr_ready
from pursue_index.cli.ingest_stages import EMBED_DEFAULT_CAP_USD
from pursue_index.ingest_scope import scope_worklist


def require_embed_ready(
    diff: dict[str, Any],
    tranche: str,
    scope_paths: dict[str, Any],
    *,
    manifest: Path,
    ocr_dir: Path,
    approval: str | None,
    cost_cap_usd: float | None,
) -> None:
    """If this run will embed (cards scoped for download/OCR, or cards already
    without current vectors), exit 2 unless its paid embed run could go ahead:
    ``--approval``, the cap and the key's source. Runs before the manifest is
    promoted and before any paid OCR, so a refused command changes nothing.
    ``scope_paths`` carries the ``aliases_path`` and ``registry_path`` the scope reads
    (the OCR options mapping, whose other keys are ignored)."""
    scoped = scope_worklist(
        diff, diff.get("tranche_sha256") or tranche, aliases_path=scope_paths["aliases_path"],
        registry_path=scope_paths["registry_path"], ocr_dir=ocr_dir,
    )
    if scoped or pending_cards(manifest):
        cap = cost_cap_usd if cost_cap_usd is not None else EMBED_DEFAULT_CAP_USD
        preflight_paid_embed(approval, cap)


def require_paid_stages_ready(
    diff: dict[str, Any], tranche: str, ocr_kwargs: dict[str, Any], *, ocr_dir: Path,
    manifest: Path, approval: str | None, cost_cap_usd: float | None,
) -> None:
    """Both pre-promotion checks of ``ingest run --from-diff``: the OCR stage
    (``require_ocr_ready``), then the embed stage's paid run (``require_embed_ready``)."""
    require_ocr_ready(diff, tranche, ocr_dir=ocr_dir, **ocr_kwargs)
    require_embed_ready(diff, tranche, ocr_kwargs, ocr_dir=ocr_dir, manifest=manifest,
                        approval=approval, cost_cap_usd=cost_cap_usd)
