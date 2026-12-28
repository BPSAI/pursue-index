"""The stages ``pursue ingest run --from-diff`` runs: download -> ocr -> embed."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer


def _run_ocr_stage(**ocr_args: Any) -> tuple[int, list[str]]:
    """Run ``ocr_run``; return its exit code and the card_ids that failed, which
    it has already reported. An exit before any card was opened (no API key, no
    cost cap, stale work-list) propagates."""
    from pursue_index.cli.download_ocr_cli import ocr_run
    from pursue_index.ocr.batch import OcrBatchError
    from pursue_index.ocr.budget import BudgetReachedError

    try:
        ocr_run(**ocr_args)
    except typer.Exit as exc:
        if isinstance(exc.__cause__, OcrBatchError):
            return exc.exit_code, sorted(exc.__cause__.failed)
        if isinstance(exc.__cause__, BudgetReachedError):
            return exc.exit_code, []
        raise
    return 0, []


EMBED_DEFAULT_CAP_USD = 1.0  # the embed stage's cap when ``--cost-cap-usd`` is omitted


def run_embed_stage(
    manifest: Path, worklist: Path, cost_cap_usd: float | None, approval: str | None = None
) -> None:
    """Embed the work-list's cards and any other card without current vectors.

    A paid run: ``approval`` is the ``--approval`` comment URL ``embed run`` requires."""
    from pursue_index.cli import embed_cli

    cap = cost_cap_usd if cost_cap_usd is not None else EMBED_DEFAULT_CAP_USD
    embed_cli.embed_run_cmd(
        manifest=manifest,
        provider=None,
        model=None,
        limit=None,
        cost_cap_usd=cap,
        approval=approval,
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
    ocr_budget_usd: float | None = None,
    approval: str | None = None,
) -> None:
    """Drive download -> ocr -> embed scoped to ``worklist``.

    If some cards fail OCR, the others are still embedded before this exits 1,
    or 2 if OCR reached its own cost cap, ``ocr_budget_usd``.

    Calls the executor functions directly (rather than shelling out) so the
    real ``--worklist`` subsetting runs and the deep stage functions remain
    monkeypatch-able in tests. The non-cost-cap embed defaults are sourced from
    ``embed_cli``'s own ``typer.Option`` defaults (single source of truth — they
    can't silently diverge from a manual ``pursue embed run``). ``cost_cap_usd``
    is the operator escape hatch for a large tranche; ``None`` uses the embed
    stage default (``EMBED_DEFAULT_CAP_USD``). ``engine``/``force``/``concurrency`` pass through to the OCR stage so
    the one-command path can run the operated forced all-Sonnet config
    (``--engine llm-dots --force --concurrency 48``); defaults keep the prior
    contract.
    """
    from pursue_index.cli.download_ocr_cli import download_run

    download_run(manifest=manifest, worklist=worklist)
    exit_code, failed = _run_ocr_stage(
        manifest=manifest,
        engine=engine,
        force=force,
        concurrency=concurrency,
        page_concurrency=None,  # PURSUE_PAGE_CONCURRENCY or the default
        worklist=worklist,
        budget_usd=ocr_budget_usd,
        retry_refused=False,
    )
    run_embed_stage(manifest, worklist, cost_cap_usd, approval)
    if failed:
        names = ", ".join(failed)
        typer.echo(f"not embedded, OCR failed; run again to retry: {names}", err=True)
    if exit_code:
        raise typer.Exit(code=exit_code)
