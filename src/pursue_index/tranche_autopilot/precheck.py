"""The autopilot's pre-run checks, split out of ``engine``: the receipt (path,
load, eligibility assessment and its result-document form), the checkout
(clean tree, release branch) and the poll-freshness baseline. Each raises
``AutopilotStopError`` through ``stop`` when the run must not go on; the git
child env is passed in by the engine, which computes it once per run.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from pursue_index.poll_freshness import PollCheckError
from pursue_index.scrape.variants import VariantMismatchError, checkout_digest, variant_path
from pursue_index.tranche_autopilot.eligibility import Eligibility, ReceiptError, assess
from pursue_index.tranche_autopilot.gitops import GitError, current_branch, is_clean
from pursue_index.tranche_autopilot.outcome import AutopilotStopError, ExitCode, Outcome

if TYPE_CHECKING:
    from pathlib import Path

    from pursue_index.tranche_autopilot.engine import AutopilotConfig

__all__ = ["assess_receipt", "check_checkout", "eligibility_doc", "freshness_baseline",
           "load_receipt", "receipt_path", "stop"]

_PROTECTED_BRANCHES = frozenset({"main", "master"})


def receipt_path(repo_root: Path, tranche_sha: str) -> Path:
    """The receipt for the sha's snapshot made with the checkout's current
    date-resolution overlay (``variants``); the base name without one.

    Stops the run (``PRECONDITION``) when the sha's snapshots cannot be
    matched to that overlay -- none made with it, or an ambiguous prefix.
    """
    try:
        digest = checkout_digest(repo_root, tranche_sha)
    except VariantMismatchError as exc:
        raise stop(ExitCode.PRECONDITION, f"receipt unresolved: {exc}") from exc
    return variant_path(
        repo_root / "data" / "tranche-diffs" / f"tranche-diff-{tranche_sha[:12]}.json", digest)


def stop(code: ExitCode, message: str, outcome: str | None = None) -> AutopilotStopError:
    return AutopilotStopError(code, message, outcome)


def load_receipt(cfg: AutopilotConfig) -> dict[str, Any]:
    path = receipt_path(cfg.repo_root, cfg.tranche_sha)
    if not path.is_file():
        raise stop(ExitCode.AWAITING_POLL_PR,
                    f"waiting for poll PR: receipt missing: {path.name}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise stop(ExitCode.PRECONDITION, f"receipt unreadable: {exc}") from exc
    if not isinstance(doc, dict):
        raise stop(ExitCode.PRECONDITION, "receipt is not a JSON object")
    return doc


def check_checkout(cfg: AutopilotConfig, env: Mapping[str, str], inside: bool) -> str:
    """The branch to commit on; refuses a dirty tree, detached HEAD or main."""
    if inside:
        raise stop(ExitCode.PRECONDITION, "--result must be outside the checkout")
    try:
        clean = is_clean(cfg.runner, cfg.repo_root, env=env)
    except GitError as exc:
        raise stop(ExitCode.PRECONDITION, str(exc)) from exc
    if not clean:
        raise stop(ExitCode.PRECONDITION, "working tree is not clean")
    branch = current_branch(cfg.runner, cfg.repo_root, env=env)
    if branch is None or branch in _PROTECTED_BRANCHES:
        raise stop(ExitCode.PRECONDITION, "check out a release branch (not main, not detached)")
    return branch


def freshness_baseline(cfg: AutopilotConfig) -> int:
    try:
        behind = cfg.behind(cfg.repo_root)
    except PollCheckError as exc:
        raise stop(ExitCode.PRECONDITION, f"poll freshness unknown: {exc}") from exc
    if behind:
        raise stop(ExitCode.INELIGIBLE, f"superseded: checkout is {behind} poll commit(s) "
                    "behind origin/main", Outcome.SUPERSEDED)
    return behind


def assess_receipt(cfg: AutopilotConfig, receipt: dict[str, Any]) -> Eligibility:
    try:
        return assess(receipt, cfg.tranche_sha)
    except ReceiptError as exc:
        raise stop(ExitCode.PRECONDITION, f"receipt not usable: {exc}") from exc


def eligibility_doc(e: Eligibility | None) -> dict[str, Any]:
    if e is None:
        return {"verdict": "unknown", "reasons": [], "fields_changed": [], "summary": {},
                "field_change_cards": 0}
    return {"verdict": e.verdict, "reasons": e.reasons, "fields_changed": e.fields_changed,
            "summary": e.summary, "field_change_cards": e.field_change_cards}
