"""Promote-and-build path for ``pursue ingest run`` (R7C.2 / #169).

Split out of ``ingest_cli.py`` to keep ``run_cmd`` a thin handler: gate
the tranche, locate its approved snapshot, and -- for a real (non-dry)
run -- promote it to every deploy-side surface and run the operator-local
poster/thumb builders. ``run_cmd`` only calls `promote_and_report` when
``--dry-run`` is absent, so a dry run never reaches any of this.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import typer

from pursue_index.cli.ingest_audit import check_tranche
from pursue_index.config.settings import settings
from pursue_index.ingest import is_tranche_approved
from pursue_index.ingest_run import locate_snapshot, promote_snapshot
from pursue_index.paths import UntrustedRootError, repo_root
from pursue_index.poll_freshness import (
    BehindPollerError,
    PollCheckError,
    refuse_if_behind,
    require_reason,
)
from pursue_index.scrape.variants import VariantMismatchError


def split_override_reasons(
    allow_behind: bool, skip_audit: bool, shared: str | None,
    behind_reason: str | None, skip_audit_reason: str | None,
) -> tuple[str | None, str | None]:
    """The reason recorded for each override flag: ``(behind, skip_audit)``.

    Each flag takes its own option. The shared ``--reason`` is accepted only
    when exactly one override is set; with both set, each needs its own reason
    (12+ characters) and a shared one is refused (exit 2).
    """
    if allow_behind and skip_audit:
        if shared is not None:
            if behind_reason and skip_audit_reason:
                typer.echo("--reason cannot be combined with --behind-reason and "
                           "--skip-audit-reason; remove --reason", err=True)
            else:
                typer.echo("--reason is ambiguous with both --allow-behind and --skip-audit; "
                           "pass --behind-reason and --skip-audit-reason", err=True)
            raise typer.Exit(2)
        for flag, option, value in (("--allow-behind", "--behind-reason", behind_reason),
                                    ("--skip-audit", "--skip-audit-reason", skip_audit_reason)):
            try:
                require_reason(value, option)
            except ValueError as exc:
                typer.echo(f"{flag}: {exc}", err=True)
                raise typer.Exit(2) from exc
        return behind_reason, skip_audit_reason
    return behind_reason or shared, skip_audit_reason or shared


def behind_option(shared: str | None, behind_reason: str | None) -> str:
    """The flag the ``--allow-behind`` reason came from, for error messages."""
    return "--reason" if shared is not None and not behind_reason else "--behind-reason"


def skip_audit_option(shared: str | None, skip_audit_reason: str | None) -> str:
    """The flag the ``--skip-audit`` reason came from, for error messages."""
    return "--reason" if shared is not None and not skip_audit_reason else "--skip-audit-reason"


def override_reasons(
    allow_behind: bool, skip_audit: bool, shared: str | None,
    behind_reason: str | None, skip_audit_reason: str | None,
) -> tuple[str | None, str | None, str, str]:
    """``(behind reason, skip-audit reason, behind flag, skip-audit flag)`` for ``approve``:
    the reason recorded for each override (``split_override_reasons``) and the flag each came
    from, for error messages."""
    behind_why, skip_why = split_override_reasons(
        allow_behind, skip_audit, shared, behind_reason, skip_audit_reason)
    return (behind_why, skip_why, behind_option(shared, behind_reason),
            skip_audit_option(shared, skip_audit_reason))


def enforce_poll_freshness(
    allow_behind: bool, reason: str | None, tranche_sha: str | None = None,
    option: str = "--behind-reason",
) -> None:
    """Refuse the calling command if this checkout is behind origin/main on
    the paths the poller writes, or if that cannot be determined. See
    `pursue_index.poll_freshness`. ``option`` is the flag the reason came
    from, named if it is too short."""
    if allow_behind:
        try:
            reason = require_reason(reason, option)
        except ValueError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(2) from exc
    this_repo_root = _resolve_root_or_exit()
    try:
        refuse_if_behind(
            this_repo_root,
            allow_behind=allow_behind,
            reason=reason,
            audit_log=this_repo_root / "data" / "poll-behind-audit-log.jsonl",
            tranche_sha=tranche_sha,
        )
    except BehindPollerError as exc:
        typer.echo(
            f"refusing — {exc}. Use --allow-behind --behind-reason <text> to override.",
            err=True,
        )
        raise typer.Exit(4) from exc
    except PollCheckError as exc:
        typer.echo(f"refusing — could not verify poll freshness: {exc}", err=True)
        raise typer.Exit(4) from exc


def _resolve_root_or_exit() -> Path:
    try:
        return repo_root()
    except UntrustedRootError as exc:
        typer.echo(f"refusing — {exc}", err=True)
        raise typer.Exit(4) from exc


def gate_resolve_and_promote(
    tranche: str, log: Path, snapshots_dir: Path, diff_dir: Path, manifest: Path,
    dry_run: bool, allow_behind: bool, reason: str | None,
    date_resolutions: Path | None = None, option: str = "--behind-reason",
    before_promote: Callable[[], None] = lambda: None,
) -> Path:
    """Poll-freshness + approval gate, snapshot resolution, and -- for a
    real (non-dry) run -- promotion, unless ``before_promote`` exits first.
    Returns the resolved snapshot."""
    check_tranche(tranche)
    enforce_poll_freshness(allow_behind, reason, tranche, option)
    snapshot = resolve_approved_snapshot(tranche, log, snapshots_dir, diff_dir, date_resolutions)
    if not dry_run:
        before_promote()
        promote_and_report(snapshot, manifest)
    return snapshot


def resolve_approved_snapshot(
    tranche: str, log: Path, snapshots_dir: Path, diff_dir: Path,
    date_resolutions: Path | None = None,
) -> Path:
    """Gate + snapshot resolution for ``run``. Raises ``typer.Exit`` on failure.

    ``date_resolutions`` is the overlay file; None reads the checkout's, which
    is refused (exit 2) for a non-standard ``snapshots_dir``."""
    if not is_tranche_approved(log, tranche):
        typer.echo(
            f"refusing to ingest — tranche {tranche[:12]} is not approved.\n"
            f"  Review the tranche-diff at {diff_dir}/tranche-diff-{tranche[:12]}.md\n"
            f"  then run `pursue ingest approve --tranche {tranche} --note ...`",
            err=True,
        )
        raise typer.Exit(1)
    try:
        snapshot = locate_snapshot(tranche, snapshots_dir, date_resolutions)
    except VariantMismatchError as exc:
        typer.echo(f"refusing to ingest — {exc}", err=True)
        raise typer.Exit(2) from exc
    if snapshot is None:
        typer.echo(
            f"refusing to ingest — no snapshot found in {snapshots_dir} for {tranche[:12]}",
            err=True,
        )
        raise typer.Exit(2)
    return snapshot


def require_data_root() -> Path:
    """Refuse a real promotion unless ``PURSUE_DATA_ROOT`` names a directory.

    The poster/thumb builders that run right after promotion read the data
    root. Left unset, it silently falls back to the checkout's ``data/``,
    where the builders find nothing and fail only after the manifest has
    already been promoted. Checking first keeps a misconfigured run from
    promoting at all. The value may come from the environment or ``.env``.
    """
    if "data_root" not in settings.model_fields_set:
        typer.echo(
            "refusing to promote — PURSUE_DATA_ROOT is not set. The derived "
            "builders that run after promotion read it; set it (environment "
            "or .env) to the data root and re-run. --dry-run does not need it.",
            err=True,
        )
        raise typer.Exit(5)
    data_root = settings.data_root
    if not data_root.is_dir():
        typer.echo(
            f"refusing to promote — PURSUE_DATA_ROOT ({data_root}) is not a "
            "directory. Mount or fix it and re-run. --dry-run does not need it.",
            err=True,
        )
        raise typer.Exit(5)
    return data_root


def promote_and_report(snapshot: Path, manifest: Path) -> None:
    """Promote ``snapshot`` to every deploy-side surface and run the
    operator-local poster/thumb builders. Refuses (exit 5) before touching
    anything when the data root is unset or missing; see `require_data_root`.

    The manifest mirror always lands -- a builder failure never rolls it
    back, and this prints the promotion confirmation before checking the
    builders. But a failed builder leaves a derived payload (an A/V
    poster, a PDF thumb) stale with no further signal downstream, so this
    now exits non-zero naming the builder instead of only warning.
    """
    require_data_root()
    failed = promote_snapshot(snapshot, manifest)
    typer.echo(f"promoted snapshot to {manifest}")
    if failed:
        names = ", ".join(failed)
        typer.echo(
            f"builder failure: {names} exited non-zero after promotion — "
            "the manifest mirror stands, but the derived payload is stale. "
            "See builder output above; re-run the builder directly once fixed.",
            err=True,
        )
        raise typer.Exit(1)
