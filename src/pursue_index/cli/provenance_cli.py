"""`pursue provenance report` — Phase-A coverage summary.

A thin, read-only CLI over :mod:`pursue_index.provenance_report`. It runs the
resolution chain (Tier-0 sweep + era bucketing + identifier resolver) and prints
the coverage split: how many cards carry a prior-release claim, how many are
resolved by era alone, how many are unresolved, and how many are flagged for the
later page-image comparison. It publishes nothing — the optional ``--json-out``
is refused if it points anywhere under ``web/``.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from pursue_index import ntrs_source
from pursue_index.ntrs_claims_load import resolve_ntrs_claims
from pursue_index.paths import repo_root
from pursue_index.provenance_report import (
    POSITIVE_TIER_PRECEDENCE,
    CoverageReport,
    build_report,
    load_catalogue,
)
from pursue_index.text_control import console_text

console = Console()

provenance_app = typer.Typer(
    name="provenance",
    help="Provenance coverage report over the Phase-A resolution chain.",
)


def _default_manifest() -> Path:
    return repo_root() / "data" / "manifests" / "latest.json"


def _reject_web_path(path: Path) -> None:
    """Refuse any output path under ``web/`` — this command never publishes."""
    resolved = path.resolve()
    web_root = (repo_root() / "web").resolve()
    if resolved == web_root or web_root in resolved.parents:
        console.print(
            f"[red]error:[/red] this is a report-only command; it refuses to "
            f"write under web/ ({path})."
        )
        raise typer.Exit(code=2)


def _print_coverage(report: CoverageReport) -> None:
    """Render the split and the per-tier breakdown in files, then the row totals."""
    table = Table(title=f"Provenance coverage — {report.file_count} files")
    table.add_column("Resolution route")
    table.add_column("Files", justify="right")
    table.add_row("prior-release claim (Tier-0 + identifier resolver + NTRS)", str(report.resolved_by_claim))
    for tier in POSITIVE_TIER_PRECEDENCE:
        count = report.tier_counts.get(tier.value)
        if count:
            table.add_row(f"  · {tier.value}", str(count))
    table.add_row("era alone (2015+ no-prior-release)", str(report.resolved_by_era))
    table.add_row("unresolved", str(report.unresolved))
    console.print(table)
    console.print(
        f"Of {report.file_count} files, [bold]{report.resolved_by_claim}[/bold] carry a "
        f"provenance claim; [bold]{report.page_image_flagged}[/bold] files are flagged for "
        "page-image comparison (Phase B)."
    )
    split = report.row_counts
    console.print(
        f"File partition (unit: files, {report.file_count} total): "
        f"claim {report.resolved_by_claim}, era {report.resolved_by_era}, unresolved {report.unresolved}."
    )
    routes = ", ".join(f"{route} {count}" for route, count in split.items())
    console.print(f"Row partition (unit: rows, {report.card_row_count} total): {routes}.")
    console.print(
        f"Partially resolved (unit: files, unresolved files with at least one era row): "
        f"{len(report.partially_resolved_files)}."
    )


def _print_unresolved(report: CoverageReport) -> None:
    """List the unresolved cards, grouped by the era they sit in."""
    if not report.unresolved:
        console.print("[green]No unresolved cards — every card was resolved.[/green]")
        return
    console.print(
        f"\n[bold]{report.unresolved} unresolved files[/bold] "
        f"(by era, in files: {report.unresolved_by_era}); "
        f"{len(report.unresolved_rows())} unresolved rows listed"
    )
    for outcome in report.unresolved_rows():
        # Era, card_id and title are all government-CSV text, printed as the
        # characters they contain: console_text drops the control bytes a
        # terminal would read as instructions, and escape() hands the result to
        # rich as data rather than as its markup language.
        era = console_text(outcome.era)
        card_id = console_text(outcome.card_id)
        console.print(f"  [dim]{escape(era)}[/dim]  {escape(card_id)}  {escape(console_text(outcome.title))}")


@provenance_app.command("report")
def provenance_report_cmd(
    manifest: Path = typer.Option(
        _default_manifest,
        "--manifest",
        exists=True,
        dir_okay=False,
        help="Manifest to resolve. Defaults to data/manifests/latest.json.",
    ),
    json_out: Path = typer.Option(
        None,
        "--json-out",
        help="Optional path for the JSON summary. Never accepted under web/.",
    ),
) -> None:
    """Run the resolution chain and report Phase-A coverage. Report only."""
    if json_out is not None:
        _reject_web_path(json_out)
    manifest_data = json.loads(manifest.read_text())
    ntrs = resolve_ntrs_claims(repo_root(), manifest_data)
    if ntrs.notice:
        console.print(escape(ntrs.notice), soft_wrap=True)
    report = build_report(manifest_data, load_catalogue(repo_root()), ntrs.claims)
    _print_coverage(report)
    _print_unresolved(report)
    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps({**report.to_dict(), **ntrs.summary_fields()}, indent=2) + "\n")
        console.print(f"\n[green]✔[/green] summary written to {json_out}")


@provenance_app.command("ntrs")
def provenance_ntrs_cmd(
    refresh: bool = typer.Option(False, "--refresh", help="Search every card again, not only new or changed ones."),
) -> None:
    """Search NASA NTRS for new or changed unresolved NASA cards and write data/provenance/ntrs-claims.json."""
    code = ntrs_source.main(refresh)
    if code:
        raise typer.Exit(code=code)
