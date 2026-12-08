"""The itemised cost estimate ``pursue vision run`` prints in its no-spend preview."""

from __future__ import annotations

from rich.console import Console

from pursue_index.vision.client import VISION_MODEL
from pursue_index.vision.eligibility import EligibleItem
from pursue_index.vision.estimate import (
    estimate_cost_usd,
    itemise,
    typical_list_call_usd,
    worst_case_usd,
)

console = Console()


def print_estimate(outstanding: list[EligibleItem]) -> None:
    """What describing the outstanding items would cost: items x per-item rate, by kind."""
    if not outstanding:
        return
    total = len(outstanding)
    per_item = estimate_cost_usd(1)
    console.print(
        f"[cyan]estimated cost with {VISION_MODEL}[/cyan] "
        "(typical call, at the ceiling rates --budget-usd is metered at):"
    )
    for line in itemise(outstanding):
        console.print(
            f"  {line.label}: {line.items} item(s) on {line.cards} card(s) x "
            f"${per_item:.4f} = ${line.typical_usd:.2f} (worst case ${line.worst_case_usd:.2f})"
        )
    listed = typical_list_call_usd()
    at_list = f", ≈ ${total * listed:.2f} at list price" if listed is not None else ""
    console.print(
        f"  total: {total} item(s), ${estimate_cost_usd(total):.2f} typical{at_list}, "
        f"worst case ${worst_case_usd(total):.2f}"
    )
    console.print("[yellow]preview only:[/yellow] no calls made.")
