"""The itemised cost estimate ``pursue vision run`` prints in its no-spend preview."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.markup import escape

from pursue_index.cli import cost_log
from pursue_index.vendor.cost_estimate import CostRecordError
from pursue_index.vision.client import VISION_MODEL
from pursue_index.vision.cost_plan import plans_from_log
from pursue_index.vision.eligibility import EligibleItem
from pursue_index.vision.estimate import cap_line, expected_line, itemise

console = Console()


def print_estimate(outstanding: list[EligibleItem]) -> None:
    """What describing the outstanding items would cost, by kind: two numbers, never blended.

    *expected* is the list-rate cost from history (or the prior formula, probed first);
    the *cap* is the ceiling-rate hard stop ``--budget-usd`` is held to.
    """
    if not outstanding:
        return
    try:
        plans = plans_from_log(outstanding, cost_log.cost_log_path(), VISION_MODEL)
    except CostRecordError as exc:
        console.print(f"[red]error:[/red] cost history unreadable: {escape(str(exc))}", soft_wrap=True)
        raise typer.Exit(code=1) from exc
    console.print(
        f"[cyan]estimated cost with {VISION_MODEL}[/cyan] "
        "(expected at list rates; cap at the ceiling rates --budget-usd is metered at):"
    )
    for line in itemise(outstanding):
        console.print(f"  {line.label}: {line.items} item(s) on {line.cards} card(s)")
        kp = plans.get(line.kind)
        if kp is None:
            console.print(f"    no list rate for {VISION_MODEL}: no expected figure")
            continue
        console.print(f"    {escape(expected_line(kp.estimate))}")
        if kp.probe_items:
            console.print(f"    probe first: {kp.probe_items} item(s) before the rest of the run")
        console.print(f"    {cap_line(kp.estimate)}")
    expected = sum(kp.estimate.expected_usd for kp in plans.values())
    cap = sum(kp.estimate.cap_usd for kp in plans.values())
    console.print(
        f"  total: {len(outstanding)} item(s), expected ${expected:,.2f}, cap ${cap:,.2f}"
    )
    console.print("[yellow]preview only:[/yellow] no calls made.")
