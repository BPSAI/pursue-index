"""Run orchestration + coverage gate for the vision stage.

``preflight_coverage`` compares eligible-vs-produced with zero spend — the
verify-before-spend gate the CLI runs by default. ``run_vision`` produces (or
extends) sidecars for eligible items using injected ``examine_fn`` /
``load_image_fn`` seams, so tests drive it without any live API call or PDF
render. The coverage contract is ``produced ⊇ eligible(worklist)``; the report
exposes the shortfall the CLI turns into a non-zero exit.

Coverage is counted per ``(card_id, row_key, page)`` — the eligible *row*, not
the card. A card_id can be backed by more than one manifest row, and one row's
observation never stands in for another's. The shortfall is a list rather than
a set difference so the report always names as many outstanding units as there
are outstanding rows.

Examination is per-item skip-and-count: an item that cannot be loaded or
examined is recorded as a failure and the run continues, leaving that item
outstanding in the coverage report so the shortfall carries it. Each page is
committed as soon as it is described (``vision.persist``), so an interrupted
run keeps what it paid for and a resume buys only the rest. A sidecar or index
that is on disk but unreadable stops the run before its first call, and the
first one that cannot be written stops it before the next.

An examination that describes nothing is its own outcome: the call returned,
but the page carries no text a reader could retrieve, so it is recorded as
empty and stays outstanding rather than counting toward coverage.

``run_vision`` optionally takes ``budget_usd``, for the CLI's unattended
``--live`` path: spend is metered from each response's reported usage, and the
run stops *before* any call whose worst case would not fit under the cap,
rather than checking after the fact and tolerating overspend. A call that fails
is charged its worst case, since it may still be billed, unless the API turned
it away unread (``api_billing.was_unread``). Items the budget cuts off are simply never
examined, so they stay outstanding and the coverage report's shortfall names
them — the same path a failure or an empty result takes.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pursue_index import get_logger
from pursue_index.vendor.cost_estimate import CostEstimateRefusal
from pursue_index.vision.client import VISION_MODEL, refused_unbilled
from pursue_index.vision.clips import describes_clip, keyframe_fields
from pursue_index.vision.cost_plan import (
    KindPlan,
    announce_plan,
    append_records,
    finish_probe,
    new_run_id,
    plans_from_log,
)
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, CoverageKey, EligibleItem
from pursue_index.vision.persist import PageWriter, list_finished, require_usable
from pursue_index.vision.sidecar import (
    ObservationsWriteError,
    SidecarPage,
    UnreadableObservationsError,
    normalize_observations,
    page_has_content,
)
from pursue_index.vision.spend import SpendBudget

log = get_logger(__name__)


@dataclass
class VisionRunReport:
    """Eligible-vs-produced coverage for a vision run."""

    eligible: list[CoverageKey]
    produced: list[CoverageKey] = field(default_factory=list)
    failures: list[tuple[CoverageKey, str]] = field(default_factory=list)
    empty: list[CoverageKey] = field(default_factory=list)
    spent_usd: float = 0.0  # metered spend, set only for a budgeted run
    spent_list_usd: float | None = None  # the same at list rates, if the model has one
    stopped: str | None = None  # the file trouble that ended the run early, if any

    @property
    def missing(self) -> list[CoverageKey]:
        """Eligible units with no produced sidecar entry (the shortfall)."""
        done = set(self.produced)
        return [key for key in self.eligible if key not in done]

    @property
    def ok(self) -> bool:
        """True iff ``produced ⊇ eligible`` and every write landed."""
        return not self.missing and self.stopped is None


def produced_pages(
    out_dir: Path, items: Iterable[EligibleItem] = ()
) -> set[CoverageKey]:
    """Every ``(card_id, row_key, page)`` a sidecar under ``out_dir`` describes.

    Scans ``<card_id>.json`` files (ignoring ``index.json`` and anything
    malformed) so coverage reflects what is genuinely on disk. A page counts
    only when it carries content a reader could retrieve: an entry describing
    nothing is not something coverage can be counted from. A page entry
    without a ``row_key`` covers the single-row form of its card, which is the
    shape every card written before rows needed distinguishing already has.

    A keyframe in ``items`` counts only when its page was described from the
    clip the item names now, so a replaced clip is described again.
    """
    clips = {i.coverage_key: i.expected_sha256 for i in items if i.kind == VIDEO_KEYFRAME}
    produced: set[CoverageKey] = set()
    if not out_dir.exists():
        return produced
    for path in sorted(out_dir.glob("*.json")):
        if path.name == "index.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:  # bad JSON or bad UTF-8
            continue
        if not isinstance(data, dict):
            continue
        card_id = str(data.get("card_id", path.stem))
        for page in data.get("pages", []):
            if isinstance(page, dict) and "page" in page and page_has_content(page):
                key = (card_id, str(page.get("row_key", "") or ""), int(page["page"]))
                if key not in clips or describes_clip(page, clips[key]):
                    produced.add(key)
    return produced


def preflight_coverage(items: list[EligibleItem], out_dir: Path) -> VisionRunReport:
    """Report eligible-vs-produced without spending anything."""
    produced = produced_pages(out_dir, items)
    eligible = [i.coverage_key for i in items]
    return VisionRunReport(
        eligible=eligible, produced=[k for k in eligible if k in produced]
    )


def _group_by_card(items: list[EligibleItem]) -> OrderedDict[str, list[EligibleItem]]:
    grouped: OrderedDict[str, list[EligibleItem]] = OrderedDict()
    for item in items:
        grouped.setdefault(item.card_id, []).append(item)
    return grouped


def _examine_one(
    item: EligibleItem,
    examine_fn: Callable[[Any], dict[str, Any]],
    load_image_fn: Callable[[EligibleItem], Any],
    budget: SpendBudget | None,
) -> dict[str, Any]:
    """Examine one item and settle its metered cost against ``budget``.

    The ``_usage`` and ``_stop_reason`` the client attaches are records, not
    page data: they are removed here so they can never reach a sidecar. A call
    that raises is charged its worst case, unless the API refused it unbilled.
    An image that cannot be loaded sends nothing and costs nothing.
    """
    image = load_image_fn(item)
    if budget is not None:
        budget.reserve()
    try:
        result = dict(examine_fn(image))
    except Exception as exc:
        if budget is not None:
            budget.settle(None, unbilled=refused_unbilled(exc), kind=item.kind)
        raise
    usage = result.pop("_usage", None)
    result.pop("_stop_reason", None)
    if budget is not None:
        budget.settle(usage, kind=item.kind)
    result["observations"] = normalize_observations(result.get("observations"))
    return result


def _examine_new_pages(
    card_items: list[EligibleItem],
    produced: set[CoverageKey],
    examine_fn: Callable[[Any], dict[str, Any]],
    load_image_fn: Callable[[EligibleItem], Any],
    writer: PageWriter,
    empty: list[CoverageKey],
    budget: SpendBudget | None,
    attempted: set[CoverageKey] | None = None,
) -> bool:
    """Examine and commit every not-yet-produced item of one card.

    Each item stands alone: one that cannot be loaded or examined, or whose
    reply the page schema refuses, is appended to the writer's ``failures`` and
    the rest of the card still proceeds. A page that cannot be written raises
    out of here and ends the run. A result describing nothing is appended to
    ``empty``. Neither a failed nor an empty item is marked produced, so the
    coverage report carries it as outstanding.

    When ``budget`` is given, an item is examined only if a worst-case call
    still fits under the cap; otherwise it is left unexamined (also
    outstanding) and the return value is True, telling the caller to stop the
    run rather than start the next card.

    ``attempted`` holds the keys already tried this run (the probe's); they are
    skipped so no item is paid for twice, and every item tried is added to it.
    """
    for item in card_items:
        key = item.coverage_key
        if key in produced or (attempted is not None and key in attempted):
            continue
        if budget is not None and not budget.can_start():
            return True
        if attempted is not None:
            attempted.add(key)
        try:
            result = _examine_one(item, examine_fn, load_image_fn, budget)
            result.update(page=item.page, row_key=item.row_key, **keyframe_fields(item))
            SidecarPage.model_validate(result)
        except Exception as exc:  # one item's trouble is its own
            writer.failures.append((key, f"{type(exc).__name__}: {exc}"))
            log.warning(
                "vision.item.failed", card_id=item.card_id,
                row_key=item.row_key, page=item.page, error=str(exc),
            )
            continue
        if not page_has_content(result):
            empty.append(key)
            log.warning(
                "vision.item.empty", card_id=item.card_id,
                row_key=item.row_key, page=item.page,
            )
            continue
        writer.commit(item, result)
        produced.add(key)
    return False


def _probe_first(
    plans: dict[str, KindPlan],
    pending: list[EligibleItem],
    produced: set[CoverageKey],
    examine_fn: Callable[[Any], dict[str, Any]],
    load_image_fn: Callable[[EligibleItem], Any],
    writer: PageWriter,
    empty: list[CoverageKey],
    budget: SpendBudget,
    say: Callable[[str], None],
    attempted: set[CoverageKey],
) -> str | None:
    """Describe each prior kind's first few pending items, then re-estimate from them.

    Returns why the run must stop before the rest: the budget cut the probe short
    (an empty string, nothing to add), or a probe that measured nothing, which
    ``CostEstimateRefusal`` words. ``None`` means carry on.
    """
    for kp in plans.values():
        announce_plan(kp, say)
    for kp in plans.values():
        if not kp.probe_items:
            continue
        probe = [i for i in pending if i.kind == kp.kind][: kp.probe_items]
        tally = budget.by_kind.get(kp.kind)
        start = len(tally.list_costs) if tally else 0
        if _examine_new_pages(
            probe, produced, examine_fn, load_image_fn, writer, empty, budget, attempted
        ):
            return ""
        costs = budget.by_kind.get(kp.kind)
        try:
            finish_probe(kp, costs.list_costs[start:] if costs else [], say)
        except CostEstimateRefusal as exc:
            if all(
                i.coverage_key in produced or i in probe
                for i in pending if i.kind == kp.kind
            ):
                continue  # nothing is left to run on an estimate
            return str(exc)
    return None


def _examine_cards(
    items: list[EligibleItem],
    cards: OrderedDict[str, list[EligibleItem]],
    produced: set[CoverageKey],
    seams: tuple[Callable[[Any], dict[str, Any]], Callable[[EligibleItem], Any]],
    writer: PageWriter,
    empty: list[CoverageKey],
    budget: SpendBudget | None,
    costing: tuple[Path | None, Callable[[str], None]],
    plans: dict[str, KindPlan],
) -> str | None:
    """Probe the kinds that need it (when costed), then examine every card.

    Returns why the run ended early besides a file or budget stop, if it did.
    ``plans`` is filled for the cost record the caller appends afterwards.
    """
    examine_fn, load_image_fn = seams
    cost_log, say = costing
    attempted: set[CoverageKey] = set()
    if budget is not None and cost_log is not None:
        pending = [i for i in items if i.coverage_key not in produced]
        plans.update(plans_from_log(pending, cost_log, budget.model))
        halt = _probe_first(
            plans, pending, produced, examine_fn, load_image_fn, writer, empty, budget, say,
            attempted,
        )
        if halt is not None:
            return halt or None  # the probe ended the run before the rest
    for card_items in cards.values():
        if _examine_new_pages(
            card_items, produced, examine_fn, load_image_fn, writer, empty, budget, attempted
        ):
            break
    return None


def run_vision(
    items: list[EligibleItem],
    out_dir: Path,
    *,
    examine_fn: Callable[[Any], dict[str, Any]],
    load_image_fn: Callable[[EligibleItem], Any],
    model: str = VISION_MODEL,
    session_id: str | None = None,
    budget_usd: float | None = None,
    worst_case_item_usd: float | None = None,
    cost_log: Path | None = None,
    announce: Callable[[str], None] | None = None,
) -> VisionRunReport:
    """Produce/extend sidecars for eligible ``items``, then report coverage.

    Idempotent: units already present in a sidecar are skipped (no examine
    call), except keyframes described from another version of their clip. Each page is written to ``out_dir/<card_id>.json`` as it is described
    and its card listed in ``out_dir/index.json``, which is what consumers
    enumerate — so a card this run covers is a card a reader can retrieve.
    Cards finished by an earlier run are listed first, in case it was cut off
    between the two. Raises ``UnreadableObservationsError`` before any call if
    the index or one of these cards' sidecars is damaged, or if a sidecar would
    end up holding both image and video descriptions, and
    ``ObservationsWriteError`` if the index cannot list those cards. Once calls
    have been made, the same trouble ends the run and is named in the report's
    ``stopped``, so what was spent is still reported. Returns the coverage
    report recomputed from disk, with any per-item failures and empty results
    attached.

    ``budget_usd``, when given, bounds unattended spend as a hard cap on
    metered cost: each response's reported usage is priced at the model's
    rates (``vision.spend``), and the run stops before any call whose worst
    case (``worst_case_item_usd``, default derived from the model) would not
    fit in what is left, leaving it (and everything after it) outstanding.

    ``cost_log``, with a budget, turns on the cost plan: each kind's history is
    read from it, a kind with too little history is probed first (its first
    three pending items, then a re-estimate said through ``announce`` before the
    rest), and one ``cost-record/v1`` line per kind run is appended to it at the
    end. It raises ``CostRecordError`` before any call if the history is unreadable.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    cards = _group_by_card(items)
    require_usable(out_dir, cards)
    produced = produced_pages(out_dir, items)
    list_finished(out_dir / "index.json", items, produced)
    writer = PageWriter(out_dir, model, session_id)
    empty: list[CoverageKey] = []
    budget = (
        SpendBudget(budget_usd, model, worst_case_item_usd)
        if budget_usd is not None else None
    )
    stopped: str | None = None
    plans: dict[str, KindPlan] = {}
    run_id = new_run_id()
    say = announce or (lambda _m: None)
    try:
        stopped = _examine_cards(
            items, cards, produced, (examine_fn, load_image_fn), writer, empty, budget,
            (cost_log, say), plans,
        )
    except (ObservationsWriteError, UnreadableObservationsError) as exc:
        stopped = str(exc)
        log.error("vision.run.stopped", error=stopped)
    finally:
        if budget is not None and cost_log is not None:
            note = append_records(cost_log, plans, budget, run_id, "vision run")
            if note:
                say(f"warning: {note}")  # bookkeeping, not a reason to fail the run
    report = preflight_coverage(items, out_dir)
    report.stopped = stopped
    report.failures = writer.failures
    report.empty = empty
    report.spent_usd = budget.spent_usd if budget is not None else 0.0
    if budget is not None and budget.list_priced:
        report.spent_list_usd = budget.spent_list_usd
    return report
