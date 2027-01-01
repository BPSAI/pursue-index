"""A paid vision run's cost plan: what to expect, the probe, and the record it leaves.

The shared estimator (``vendor.cost_estimate``) does the arithmetic; this module
feeds it this repo's prior formula and ceiling, and writes the ``cost-record/v1``
line a finished run appends. The spend cap never reads anything here.
"""

from __future__ import annotations

import dataclasses
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pursue_index import get_logger
from pursue_index.vendor.cost_estimate import Estimate, estimate_from_probe, record
from pursue_index.vision.eligibility import EligibleItem
from pursue_index.vision.estimate import (
    KIND_LABELS,
    cap_line,
    expected_line,
    itemise,
    load_history,
    plan_kind,
    task_type,
)
from pursue_index.vision.spend import (
    LIST_RATES_BY_MODEL,
    SpendBudget,
    rates_for,
    worst_case_call_usd,
    worst_case_list_usd,
)

log = get_logger(__name__)


@dataclass
class KindPlan:
    """One kind of item: its estimate and how many of its items to probe first."""

    kind: str
    items: int
    estimate: Estimate
    probe_items: int

    @property
    def label(self) -> str:
        return KIND_LABELS.get(self.kind, self.kind)


def plans_for(
    items: Iterable[EligibleItem], history: list[dict[str, Any]], model: str
) -> dict[str, KindPlan]:
    """A plan per kind, in order of first appearance; empty for a model with no list rate."""
    plans: dict[str, KindPlan] = {}
    for line in itemise(items):
        made = plan_kind(line.kind, line.items, history, model)
        if made is not None:
            plans[line.kind] = KindPlan(line.kind, line.items, made.estimate, made.probe_items)
    return plans


def plans_from_log(
    items: Iterable[EligibleItem], cost_log: Path, model: str
) -> dict[str, KindPlan]:
    """``plans_for`` with the history read from ``cost_log`` (a missing file is none)."""
    return plans_for(items, load_history(cost_log), model)


def metered_over_list(model: str) -> float:
    """How much dearer a call is at the meter's (ceiling) rates than at list rates."""
    listed = worst_case_list_usd(model)
    return worst_case_call_usd(model) / listed if listed else 1.0


def new_run_id() -> str:
    return f"vision-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"


def announce_plan(kp: KindPlan, say: Callable[[str], None]) -> None:
    """What a kind is expected to cost; a prior says it is probing first."""
    if kp.probe_items:
        say(
            f"{kp.label}: {kp.items} item(s), no usable history "
            f"(expected_basis {kp.estimate.expected_basis}, history_n {kp.estimate.history_n}); "
            f"probe first: {kp.probe_items} item(s) before the rest. "
            f"Prior {expected_line(kp.estimate, with_basis=False)}; "
            f"{cap_line(kp.estimate)}"
        )
    else:
        say(f"{kp.label}: {kp.items} item(s), {expected_line(kp.estimate)}; {cap_line(kp.estimate)}")


def finish_probe(
    kp: KindPlan, probe_costs: Sequence[float | None], say: Callable[[str], None]
) -> None:
    """Replace the prior with the probe's measurement and say so.

    A probe item with no usage is left out. With none left, the module's refusal
    (``CostEstimateRefusal``) is raised, and the caller stops before the rest.
    """
    measured = [c for c in probe_costs if c is not None]
    kp.estimate = estimate_from_probe(
        task_type(kp.kind), kp.estimate.model, kp.items, measured,
        ceiling_per_item=worst_case_call_usd(kp.estimate.model),
    )
    say(
        f"{kp.label}: full-run estimate from the probe: "
        f"{expected_line(kp.estimate)}; {cap_line(kp.estimate)}"
    )


def _scaled(est: Estimate, items: int) -> Estimate:
    """The same per-item estimate over the ``items`` a run really measured."""
    k = items / est.items if est.items else 0.0
    return dataclasses.replace(
        est, items=items, expected_usd=est.expected_usd * k,
        expected_lo_usd=est.expected_lo_usd * k, expected_hi_usd=est.expected_hi_usd * k,
        cap_usd=est.cap_usd * k,
    )


def write_records(
    path: Path, plans: dict[str, KindPlan], budget: SpendBudget, run_id: str, source: str
) -> None:
    """Append one ``cost-record/v1`` line per kind the run made a measured call for.

    Counts come from the metered usage the responses reported; a class no response
    reported is ``null``, never ``0``. Billed cost is not known here, so it is ``null``.
    """
    listed = LIST_RATES_BY_MODEL.get(budget.model)
    metered = rates_for(budget.model)
    for kind, kp in plans.items():
        tally = budget.by_kind.get(kind)
        if tally is None or tally.calls == 0:
            continue
        t = tally.tokens

        def count(name: str, n: int, reported: set[str] = tally.reported) -> int | None:
            return n if name in reported else None

        record(
            path, run_id=run_id, estimate=_scaled(kp.estimate, tally.calls),
            actual_list_usd=None if listed is None else t.cost_usd(listed),
            actual_metered_usd=t.cost_usd(metered),
            actual_billed_usd=None,
            tokens_in=count("plain", t.plain),
            tokens_out=count("output", t.output),
            tokens_cache_read=count("cache_read", t.cache_read),
            tokens_cache_write=count("cache_write", t.cache_write),
            source=source, note=None,
        )


def append_records(
    path: Path, plans: dict[str, KindPlan], budget: SpendBudget, run_id: str, source: str
) -> str | None:
    """``write_records``, but a record that cannot be written comes back as a note, not a crash.

    The run's own outputs and its spend are already settled; the note is for the
    caller to print, so the lost record is named, not silent. It is not a run failure.
    """
    try:
        write_records(path, plans, budget, run_id, source)
    except (OSError, ValueError) as exc:  # ValueError: the vendored CostRecordError
        log.error("vision.cost_record.failed", error=str(exc))
        return f"the cost record was not appended ({type(exc).__name__})"
    return None
