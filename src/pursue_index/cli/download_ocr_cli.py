"""``pursue download`` + ``pursue ocr`` executors.

Split out of ``commands.py`` (same rationale as ``embed_cli`` / ``ops_cli``) to
keep that module under its import/size budget — and the natural home for the
``--worklist`` scoping wired into both heavy stages here. The CLI surface is
unchanged: ``commands.py`` re-attaches ``download_app`` / ``ocr_app``.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer

from pursue_index.cli.ocr_spend import ocr_budget_or_exit, run_ocr
from pursue_index.cli.worklist import WorklistTrancheError, apply_worklist, exit_on_tranche_error
from pursue_index.config import settings
from pursue_index.release.rates import OCR_MIN_CAP_USD
from pursue_index.scrape import load_manifest

_OPT_MANIFEST = typer.Option(..., "--manifest", exists=True, dir_okay=False)
_OPT_WORKLIST = typer.Option(
    None,
    "--worklist",
    exists=True,
    dir_okay=False,
    help="Scope the run to the card_ids in this file (one per line). Omit to "
    "process the full manifest (the escape hatch). Written by `ingest run --from-diff`.",
)

def _scoped_manifest(manifest: Path, worklist: Path | None):
    """``apply_worklist``, exiting 1 (naming both shas) on a stale/unlabeled worklist."""
    try:
        return apply_worklist(load_manifest(manifest), worklist)
    except WorklistTrancheError as exc:
        exit_on_tranche_error(exc)


def _bytes_changed_shas(worklist: Path | None) -> dict[str, str]:
    """Registry-latest sha of every ``bytes-changed`` card in ``worklist``: these
    are re-fetched and verified rather than skipped as already downloaded."""
    if worklist is None:
        return {}
    from pursue_index.cli.worklist import read_worklist_reasons
    from pursue_index.ingest_scope import REASON_BYTES_CHANGED, load_registry_sha_map
    from pursue_index.paths import repo_root

    ids = [c for c, why in read_worklist_reasons(worklist).items() if why == REASON_BYTES_CHANGED]
    if not ids:
        return {}
    latest = load_registry_sha_map(repo_root() / "data" / "asset-bytes-registry.jsonl")
    missing = [c for c in ids if c not in latest]
    if missing:
        raise typer.BadParameter(f"bytes-changed cards with no registry sha: {missing}")
    return {c: latest[c] for c in ids}


def _registry_shas() -> dict[str, str]:
    """Registry-latest PDF sha per card, so first downloads are verified too."""
    from pursue_index.ingest_scope import load_registry_sha_map
    from pursue_index.paths import repo_root

    return load_registry_sha_map(repo_root() / "data" / "asset-bytes-registry.jsonl")


def _dispositions():
    from pursue_index.byte_dispositions import load_byte_change_dispositions
    from pursue_index.paths import repo_root

    return load_byte_change_dispositions(repo_root() / "data" / "byte-change-dispositions.jsonl")


download_app = typer.Typer(name="download", help="Download assets referenced by a manifest.")


@download_app.command("run")
def download_run(
    manifest: Path = _OPT_MANIFEST,
    worklist: Path = _OPT_WORKLIST,
) -> None:
    """Download every PDF/IMG (and optionally video) referenced by ``manifest``."""
    from pursue_index.byte_dispositions import ByteDispositionError
    from pursue_index.download.downloader import DownloadBatchError, download_all  # lazy import

    settings.ensure_dirs()
    m = _scoped_manifest(manifest, worklist)
    refresh = _bytes_changed_shas(worklist)
    outcomes: dict[str, str] = {}
    try:
        asyncio.run(
            download_all(
                m, refresh_shas=refresh, registry_shas=_registry_shas(), outcomes=outcomes,
                dispositions=_dispositions(),
            )
        )
    except ByteDispositionError as exc:
        typer.echo(f"byte-change dispositions unreadable: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    except DownloadBatchError as exc:
        typer.echo(f"download failed for {exc}", err=True)
        raise typer.Exit(code=1) from exc
    for kind, note in (
        ("no-registry-row", "downloaded unchecked (not yet archived)"),
        ("dispositioned-resave", "downloaded over a stale registry row (reviewed re-save)"),
    ):
        n = sum(1 for v in outcomes.values() if v == kind)
        if n:
            typer.echo(f"{kind}: {n} card(s) {note}")


ocr_app = typer.Typer(name="ocr", help="OCR downloaded PDFs.")


_OPT_ENGINE = typer.Option(
    None,
    "--engine",
    help="OCR engine. Operated: 'llm-dots' (Sonnet 4.6 vision primary + "
    "per-page local dots.mocr fallback on a content-filter 400 — needs "
    "PURSUE_DOTS_PYTHON). Also selectable: 'dots' (dots.mocr alone), 'llm' "
    "(Anthropic vision alone). Retired (do not use): 'tesseract', 'surya', "
    "'auto'. Defaults to PURSUE_OCR_ENGINE (llm-dots).",
)
_OPT_FORCE = typer.Option(
    False,
    "--force",
    help="Re-OCR cards even if meta.json says status=ok. Required to "
    "re-run a card with a different engine.",
)
_OPT_CONCURRENCY = typer.Option(
    None,
    "--concurrency",
    help="How many cards are open at once. Operated: --engine llm-dots --concurrency 48 "
    "(also PURSUE_OCR_LLM_CONCURRENCY env var); defaults to 48 if unset. Requests in "
    "flight are bounded by --page-concurrency.",
)
_OPT_PAGE_CONCURRENCY = typer.Option(
    None,
    "--page-concurrency",
    min=1,
    help="How many pages are in flight at once across all open cards, for the 'llm' and "
    "'llm-dots' engines. Defaults to PURSUE_PAGE_CONCURRENCY. Set 1 to force serial.",
)
_OPT_BUDGET = typer.Option(
    None,
    "--budget-usd",
    help="Hard cost cap for the run. Required for the paid engines ('llm', 'llm-dots', "
    f"'auto'), and at least ${OCR_MIN_CAP_USD:.2f}, one page's first request plus its "
    "retry; ignored by the local ones. Requests in flight count at their worst case, so "
    "up to one request's cost may be incurred past the cap. Once it is reached nothing more "
    "is sent, unfinished cards keep their previous pages, and the command exits 2.",
)
_OPT_RETRY_REFUSED = typer.Option(
    False,
    "--retry-refused",
    help="Send pages again that the content filter blocked in an earlier run, under the cap. "
    "Without it they are not sent: 'llm-dots' reads them with dots.mocr, and the other paid "
    "engines fail the card. Cards already done also need --force.",
)


@ocr_app.command("run")
def ocr_run(
    manifest: Path = _OPT_MANIFEST,
    engine: str = _OPT_ENGINE,
    force: bool = _OPT_FORCE,
    concurrency: int = _OPT_CONCURRENCY,
    page_concurrency: int = _OPT_PAGE_CONCURRENCY,
    worklist: Path = _OPT_WORKLIST,
    budget_usd: float = _OPT_BUDGET,
    retry_refused: bool = _OPT_RETRY_REFUSED,
) -> None:
    """OCR every PDF that hasn't been processed yet.

    Exits 1, naming the cards, if any card failed; those keep their previous
    pages. Also exits 1, before any card is opened, if the engine needs an API
    key and none is configured. Exits 2 if the cost cap was reached, or if a
    paid engine was given none.
    """
    settings.ensure_dirs()
    m = _scoped_manifest(manifest, worklist)
    budget = ocr_budget_or_exit(engine, budget_usd, retry_refused=retry_refused)
    run_ocr(
        m, budget, engine=engine, force=force, concurrency=concurrency,
        page_concurrency=page_concurrency,
    )


@ocr_app.command("staleness")
def ocr_staleness(
    manifest: Path = _OPT_MANIFEST,
    worklist: Path = _OPT_WORKLIST,
) -> None:
    """Flag cards whose OCR rows carry more than one model, or a model
    other than the currently operated one (R7C.16 / #171)."""
    from pursue_index.ocr.model_staleness import build_staleness_report
    from pursue_index.ocr.pipeline import card_ocr_dir

    m = _scoped_manifest(manifest, worklist)
    statuses = build_staleness_report(m, card_ocr_dir, settings.ocr_llm_model)
    flagged = [s for s in statuses if s.flagged]
    for status in flagged:
        typer.echo(f"{status.card_id}: models={list(status.distinct_llm_models)}")
    if flagged:
        typer.echo(f"{len(flagged)} card(s) flagged for model staleness.")
        raise typer.Exit(code=1)
    typer.echo(f"{len(statuses)} card(s) checked; no model staleness found.")
