"""Append a paid run's spend row, or exit 3 naming the fields that were not written."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from pursue_index.config import settings
from pursue_index.config.paid_run import SPEND_ROW_FIELDS, append_spend_row

console = Console()


def ledger_path() -> Path:
    """``settings.spend_ledger_path``, else ``{data_root}/logs/spend-ledger.jsonl``."""
    return settings.spend_ledger_path or settings.logs_dir / "spend-ledger.jsonl"


def record_spend(
    *, what: str, usd_meter: float, cap_usd: float, approval: str, key_source: str, tool: str
) -> None:
    """Append the row to the configured ledger. A failed write prints a red error
    (the field set, not the path) and exits 3; the run's own outputs stay."""
    try:
        append_spend_row(
            ledger_path(), what=what, usd_meter=usd_meter,
            cap_usd=cap_usd, approval=approval, key_source=key_source, tool=tool,
        )
    except OSError as exc:
        console.print(
            "[red]error:[/red] the run finished but its spend row could not be appended "
            f"to the spend ledger (fields: {', '.join(SPEND_ROW_FIELDS)}). The run's "
            "outputs are kept. Fix: make the ledger writable "
            "(PURSUE_SPEND_LEDGER_PATH) and record the spend by hand."
        )
        raise typer.Exit(code=3) from exc


def record_embed_spend(
    summary: Any, embedder: Any, model: str | None, approval: str, cap_usd: float
) -> None:
    """The embed run's row: its pages and the summary's billed cost."""
    record_spend(
        what=f"embed run {getattr(embedder, 'model', None) or model or settings.embed_model}"
        f": {summary.embedded} pages",
        usd_meter=summary.spent_usd, cap_usd=cap_usd, approval=approval,
        key_source=getattr(embedder, "key_source", "unknown"), tool="embed run",
    )


def record_transcribe_spend(
    card_id: str, budget: Any, approval: str, key_source: str
) -> None:
    """The live smoke's row. Nothing is appended while ``budget.spent_usd`` is 0:
    the budget charges once a file has been sent, so none was."""
    if budget.spent_usd <= 0:
        return
    record_spend(
        what=f"transcribe {card_id}", usd_meter=budget.spent_usd, cap_usd=budget.cap_usd,
        approval=approval, key_source=key_source, tool="transcribe run",
    )
