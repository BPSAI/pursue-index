"""The coverage report and spend line ``pursue vision run`` prints."""

from __future__ import annotations

from rich.console import Console
from rich.markup import escape

from pursue_index.vision.run import VisionRunReport

console = Console()


def print_report(report: VisionRunReport) -> None:
    if report.stopped:
        console.print(
            f"[red]error:[/red] stopped: {escape(report.stopped)}. No further calls were made.",
            soft_wrap=True,
        )
    console.print(
        f"[cyan]vision coverage:[/cyan] {len(report.produced)} produced / "
        f"{len(report.eligible)} eligible"
    )
    if report.failures:
        console.print(
            f"[red]![/red] {len(report.failures)} item(s) could not be examined "
            f"and were skipped:"
        )
        for (card_id, row_key, page), reason in report.failures:
            console.print(f"  [red]-[/red] {_unit_label(card_id, row_key, page)}: {reason}")
    if report.empty:
        console.print(
            f"[red]![/red] {len(report.empty)} item(s) were examined but described "
            f"nothing and remain uncovered:"
        )
        for card_id, row_key, page in report.empty:
            console.print(f"  [red]-[/red] {_unit_label(card_id, row_key, page)}")
    if report.missing:
        console.print(
            f"[red]![/red] {len(report.missing)} eligible item(s) have no "
            f"observation sidecar (operator-attended vision run required):"
        )
        for card_id, row_key, page in sorted(report.missing):
            console.print(f"  [red]-[/red] {_unit_label(card_id, row_key, page)}")


def _unit_label(card_id: str, row_key: str, page: int) -> str:
    """One coverage unit, naming its row only when the card_id has more than one."""
    return f"{card_id}{f' [{row_key}]' if row_key else ''} p{page}"


def spend_line(report: VisionRunReport, budget_usd: float) -> str:
    """The cap's ceiling-metered figure, with the list-price estimate beside it."""
    listed = (
        f" (≈ ${report.spent_list_usd:.4f} at list)"
        if report.spent_list_usd is not None else ""
    )
    return (
        f"[cyan]vision spend:[/cyan] ${report.spent_usd:.4f} metered at ceiling "
        f"rates{listed} of ${budget_usd:.2f}"
    )
