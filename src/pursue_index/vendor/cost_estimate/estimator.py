"""One shared cost estimator: expected cost from history, a labeled cap, probe-first (EST.1).

Stdlib only and price-agnostic: callers pass per-item USD at the rates they choose (use
:func:`per_item_cost` to turn tokens and $/Mtok rates into one). Two numbers, never blended:

- **expected** -- what the run should cost at *list* rates: the median per-item list cost of
  matching history times the items, with the 10th and 90th percentiles as the interval. With
  fewer than :data:`MIN_HISTORY` matching records it is the caller's ``prior_per_item`` (interval
  0.5x..2x) and the run is probed first; after a probe it is the probe's measured median.
- **cap (hard stop)** -- ``ceiling_per_item`` times the items: the worst the run may book.

Nothing here is ever labeled "typical". See ``docs/cost-estimate/spec.md``.
CLI: ``python -m <package> {plan,report,backfill}`` (see :mod:`.cli`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from statistics import median
from typing import Any

from .calibrate import Calibration, calibration, report  # noqa: F401
from .records import read_records, record  # noqa: F401

MIN_HISTORY = 3
PROBE_ITEMS = 3
PRIOR_BAND = (0.5, 2.0)
CAP_LABEL = "cap (hard stop)"
BYPASS_TYPE = "budget_override"
MIN_REASON_CHARS = 10


class CostEstimateRefusal(ValueError):
    """A refusal that states what, why, fix and bypass; the CLI exits 2 on it."""


def per_item_cost(
    tokens_in: float, tokens_out: float, rate_in_per_mtok: float, rate_out_per_mtok: float
) -> float:
    """USD for one item at the given $/Mtok rates."""
    return (tokens_in * rate_in_per_mtok + tokens_out * rate_out_per_mtok) / 1_000_000


def percentile(values: Sequence[float], p: float) -> float:
    """Linear interpolation at position ``(n-1)*p`` of the sorted values (p in [0, 1])."""
    s = sorted(values)
    pos = (len(s) - 1) * p
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


@dataclass(frozen=True)
class Estimate:
    task_type: str
    model: str
    items: int
    expected_usd: float
    expected_lo_usd: float
    expected_hi_usd: float
    expected_basis: str  # history | probe | prior
    history_n: int
    cap_usd: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def lines(self) -> list[str]:
        """The two labeled lines a launch prints."""
        src = {
            "history": f"from {self.history_n} runs",
            "probe": f"from a {self.history_n}-item probe",
            "prior": f"from {self.history_n} runs, so the prior formula at list; probe first",
        }
        return [
            f"expected ({src[self.expected_basis]}): ${self.expected_usd:,.4f} "
            f"[${self.expected_lo_usd:,.4f} - ${self.expected_hi_usd:,.4f}] at list rates",
            f"{CAP_LABEL}: ${self.cap_usd:,.4f}",
        ]


@dataclass(frozen=True)
class Plan:
    estimate: Estimate
    probe_items: int
    bypassed: bool = False


def _per_item_history(
    task_type: str,
    model: str,
    history: Sequence[Mapping[str, Any]],
    list_rates: tuple[float, float] | None = None,
) -> list[float]:
    """Per-item list cost of each matching record (backfilled ones included).

    ``actual_list_usd / items`` when set; else, with ``list_rates`` and both token counts, the
    tokens priced at the caller's rates; else the record is skipped (never counted as $0).
    """
    out: list[float] = []
    for r in history:
        items = r.get("items") or 0
        if r.get("task_type") != task_type or r.get("model") != model or items <= 0:
            continue
        if r.get("actual_list_usd") is not None:
            out.append(r["actual_list_usd"] / items)
        elif (
            list_rates is not None
            and r.get("tokens_in") is not None
            and r.get("tokens_out") is not None
        ):
            out.append(per_item_cost(r["tokens_in"] / items, r["tokens_out"] / items, *list_rates))
    return out


def _build(task_type, model, items, costs, basis, cap) -> Estimate:
    return Estimate(
        task_type,
        model,
        items,
        median(costs) * items,
        percentile(costs, 0.10) * items,
        percentile(costs, 0.90) * items,
        basis,
        len(costs),
        cap,
    )


def estimate(
    task_type: str,
    model: str,
    items: int,
    history: Sequence[Mapping[str, Any]],
    *,
    prior_per_item: float,
    ceiling_per_item: float,
    list_rates: tuple[float, float] | None = None,
) -> Estimate:
    """Expected (list-rate) cost and cap (ceiling) for ``items`` items.

    ``list_rates`` (``$/Mtok`` in, out) prices token-only history records; without it they are
    skipped.
    """
    cap = ceiling_per_item * items
    costs = _per_item_history(task_type, model, history, list_rates)
    if len(costs) >= MIN_HISTORY:
        return _build(task_type, model, items, costs, "history", cap)
    lo, hi = PRIOR_BAND
    return Estimate(
        task_type,
        model,
        items,
        prior_per_item * items,
        prior_per_item * items * lo,
        prior_per_item * items * hi,
        "prior",
        len(costs),
        cap,
    )


def estimate_from_probe(
    task_type: str, model: str, items: int, probe_costs: Sequence[float], *, ceiling_per_item: float
) -> Estimate:
    """The full-run estimate from a probe's measured per-item list costs (basis ``probe``)."""
    if not probe_costs:
        raise CostEstimateRefusal(
            "estimate_from_probe got no measured probe items. Why: a probe with no usage says "
            "nothing about the run. Fix: run the probe items and pass each one's measured cost. "
            "Bypass: plan(..., no_probe=True, reason=...) keeps the prior and writes an audit row."
        )
    return _build(task_type, model, items, list(probe_costs), "probe", ceiling_per_item * items)


def plan(
    task_type: str,
    model: str,
    items: int,
    history: Sequence[Mapping[str, Any]],
    *,
    prior_per_item: float,
    ceiling_per_item: float,
    no_probe: bool = False,
    reason: str | None = None,
    bypass_writer: Callable[..., None] | None = None,
    list_rates: tuple[float, float] | None = None,
) -> Plan:
    """Estimate and decide the probe: ``min(3, items)`` items whenever the basis is ``prior``.

    ``bypass_writer`` is the host's audited writer, passed from the host's own code only; no CLI
    flag or environment variable selects it, and without one ``no_probe`` is refused.
    """
    est = estimate(
        task_type,
        model,
        items,
        history,
        prior_per_item=prior_per_item,
        ceiling_per_item=ceiling_per_item,
        list_rates=list_rates,
    )
    if est.expected_basis != "prior":
        return Plan(est, 0)
    if not no_probe:
        return Plan(est, min(PROBE_ITEMS, items))
    if len("".join((reason or "").split())) < MIN_REASON_CHARS:
        raise CostEstimateRefusal(
            f"--no-probe refused: {task_type}/{model} has {est.history_n} matching runs (needs "
            f"{MIN_HISTORY} for a history-based estimate) and no usable --reason. Why: with no "
            "history the expected figure is only the prior formula, and a probe is what replaces "
            "it with a measurement. Fix: drop --no-probe, or probe first. Bypass: add --reason "
            f"'<at least {MIN_REASON_CHARS} non-whitespace characters>'; it is written to the "
            "audited bypass ledger."
        )
    if bypass_writer is None:
        raise CostEstimateRefusal(
            "--no-probe refused: no host-pinned bypass writer was passed. Why: an unprobed run on "
            "a prior must leave an audit row, and the writer is pinned in the host's code, not "
            "named by a flag or an environment variable, so it cannot be swapped for a no-op. "
            "Fix: probe first, or call plan(..., bypass_writer=<the host's audited writer>) from "
            "host code. Bypass: none; without a pinned writer the refusal stands."
        )
    bypass_writer(
        command="cost_estimate --no-probe",
        target=task_type,
        reason=f"--reason: {reason}",
        bypass_type=BYPASS_TYPE,
        metadata={"model": model, "items": items, "history_n": est.history_n},
    )
    return Plan(est, 0, bypassed=True)


def main(argv: Sequence[str] | None = None) -> int:
    """The CLI (``plan``, ``report``, ``backfill``); lives in :mod:`.cli`."""
    from .cli import run

    return run(argv)

