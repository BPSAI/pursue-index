"""The stages ``pursue ingest run --from-diff`` runs: download -> ocr -> embed."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer


def _run_ocr_stage(**ocr_args: Any) -> list[str]:
    """Run ``ocr_run``; return the card_ids that failed, which it has already
    reported. Any other exit (no API key, stale work-list) propagates."""
    from pursue_index.cli.download_ocr_cli import ocr_run
    from pursue_index.ocr.batch import OcrBatchError

    try:
        ocr_run(**ocr_args)
    except typer.Exit as exc:
        if not isinstance(exc.__cause__, OcrBatchError):
            raise
        return sorted(exc.__cause__.failed)
    return []


def run_embed_stage(manifest: Path, worklist: Path, cost_cap_usd: float | None) -> None:
    """Embed the work-list's cards and any other card without current vectors."""
    from pursue_index.cli import embed_cli

    cap = cost_cap_usd if cost_cap_usd is not None else embed_cli._OPT_COST_CAP.default
    embed_cli.embed_run_cmd(
        manifest=manifest,
        provider=None,
        model=None,
        limit=None,
        cost_cap_usd=cap,
        usd_per_million_tokens=None,
        batch_size=embed_cli._OPT_BATCH.default,
        image_observations_index=embed_cli._OPT_IMAGE_OBS_INDEX.default,
        worklist=worklist,
    )


def run_scoped_stages(
    manifest: Path,
    worklist: Path,
    *,
    engine: str | None = None,
    force: bool = False,
    concurrency: int | None = None,
    cost_cap_usd: float | None = None,
) -> None:
    """Drive download -> ocr -> embed scoped to ``worklist``.

    If some cards fail OCR, the others are still embedded before this exits 1.

    Calls the executor functions directly (rather than shelling out) so the
    real ``--worklist`` subsetting runs and the deep stage functions remain
    monkeypatch-able in tests. The non-cost-cap embed defaults are sourced from
    ``embed_cli``'s own ``typer.Option`` defaults (single source of truth — they
    can't silently diverge from a manual ``pursue embed run``). ``cost_cap_usd``
    is the operator escape hatch for a large tranche; ``None`` uses the embed
    default. ``engine``/``force``/``concurrency`` pass through to the OCR stage so
    the one-command path can run the operated forced all-Sonnet config
    (``--engine llm-dots --force --concurrency 8``); defaults keep the prior
    contract.
    """
    from pursue_index.cli.download_ocr_cli import download_run

    download_run(manifest=manifest, worklist=worklist)
    failed = _run_ocr_stage(
        manifest=manifest,
        engine=engine,
        force=force,
        concurrency=concurrency,
        page_concurrency=None,  # PURSUE_PAGE_CONCURRENCY or the default
        worklist=worklist,
    )
    run_embed_stage(manifest, worklist, cost_cap_usd)
    if failed:
        names = ", ".join(failed)
        typer.echo(f"not embedded, OCR failed; run again to retry: {names}", err=True)
        raise typer.Exit(code=1)
