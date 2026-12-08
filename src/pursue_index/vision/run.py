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
outstanding in the coverage report so the shortfall carries it. Committing a
card is bounded the same way, so one card that cannot be written costs only
its own pages.

An examination that describes nothing is its own outcome: the call returned,
but the page carries no text a reader could retrieve, so it is recorded as
empty and stays outstanding rather than counting toward coverage.

``run_vision`` optionally takes ``budget_usd``, for the CLI's unattended
``--live`` path: spend is metered from each response's reported usage, and the
run stops *before* any call whose worst case would not fit under the cap,
rather than checking after the fact and tolerating overspend. Items the budget cuts off are simply never examined,
so they stay outstanding and the coverage report's shortfall names them —
the same path a failure or an empty result takes.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pursue_index import get_logger
from pursue_index.vision.client import VISION_MODEL
from pursue_index.vision.clips import keyframe_fields, with_clips
from pursue_index.vision.eligibility import CoverageKey, EligibleItem
from pursue_index.vision.index import register_cards
from pursue_index.vision.sidecar import (
    build_sidecar,
    normalize_observations,
    page_has_content,
    validate_sidecar,
)
from pursue_index.vision.spend import SpendBudget

log = get_logger(__name__)

# Flat pre-call reservation for budget bookkeeping (order of magnitude, same
# stance as ``release.ship.estimate_cost_usd``). It is only what is held while
# a call is in flight: ``vision.spend`` replaces it with the response's metered
# cost, and refuses to start a call whose worst case would pass the cap.
ESTIMATED_COST_PER_CALL_USD = 0.02


@dataclass
class VisionRunReport:
    """Eligible-vs-produced coverage for a vision run."""

    eligible: list[CoverageKey]
    produced: list[CoverageKey] = field(default_factory=list)
    failures: list[tuple[CoverageKey, str]] = field(default_factory=list)
    empty: list[CoverageKey] = field(default_factory=list)
    spent_usd: float = 0.0  # metered spend, set only for a budgeted run
    spent_list_usd: float | None = None  # the same at list rates, if the model has one

    @property
    def missing(self) -> list[CoverageKey]:
        """Eligible units with no produced sidecar entry (the shortfall)."""
        done = set(self.produced)
        return [key for key in self.eligible if key not in done]

    @property
    def ok(self) -> bool:
        """True iff ``produced ⊇ eligible`` — the coverage gate passes."""
        return not self.missing


def produced_pages(out_dir: Path) -> set[CoverageKey]:
    """Every ``(card_id, row_key, page)`` a sidecar under ``out_dir`` describes.

    Scans ``<card_id>.json`` files (ignoring ``index.json`` and anything
    malformed) so coverage reflects what is genuinely on disk. A page counts
    only when it carries content a reader could retrieve: an entry describing
    nothing is not something coverage can be counted from. A page entry
    without a ``row_key`` covers the single-row form of its card, which is the
    shape every card written before rows needed distinguishing already has.
    """
    produced: set[CoverageKey] = set()
    if not out_dir.exists():
        return produced
    for path in sorted(out_dir.glob("*.json")):
        if path.name == "index.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        card_id = str(data.get("card_id", path.stem))
        for page in data.get("pages", []):
            if isinstance(page, dict) and "page" in page and page_has_content(page):
                row_key = str(page.get("row_key", "") or "")
                produced.add((card_id, row_key, int(page["page"])))
    return produced


def preflight_coverage(items: list[EligibleItem], out_dir: Path) -> VisionRunReport:
    """Report eligible-vs-produced without spending anything."""
    produced = produced_pages(out_dir)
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
    page data: they are removed here so they can never reach a sidecar. A call that raises
    keeps the flat reservation charged.
    """
    result = dict(examine_fn(load_image_fn(item)))
    usage = result.pop("_usage", None)
    result.pop("_stop_reason", None)
    if budget is not None:
        budget.settle(usage)
    result["observations"] = normalize_observations(result.get("observations"))
    return result


def _examine_new_pages(
    card_items: list[EligibleItem],
    produced: set[CoverageKey],
    examine_fn: Callable[[Any], dict[str, Any]],
    load_image_fn: Callable[[EligibleItem], Any],
    failures: list[tuple[CoverageKey, str]],
    empty: list[CoverageKey],
    budget: SpendBudget | None,
) -> tuple[list[dict[str, Any]], bool]:
    """Examine every not-yet-produced item, returning normalized page dicts.

    Each item stands alone: one that cannot be loaded or examined is appended
    to ``failures`` and the rest of the card still proceeds. The result's
    ``observations`` are normalized inside that same boundary, so a reply
    whose shape differs from the requested one becomes a valid page rather
    than reaching the schema unchecked. A result describing nothing is
    appended to ``empty``. Neither a failed nor an empty item is marked
    produced, so the coverage report carries it as outstanding.

    When ``budget`` is given, an item is examined only if a worst-case call
    still fits under the cap; otherwise it is left unexamined (also
    outstanding) and the second return value becomes True, telling the caller
    to stop the run rather than start the next card.
    """
    new_pages: list[dict[str, Any]] = []
    for item in card_items:
        key = item.coverage_key
        if key in produced:
            continue
        if budget is not None:
            if not budget.can_start():
                return new_pages, True
            budget.reserve()
        try:
            result = _examine_one(item, examine_fn, load_image_fn, budget)
        except Exception as exc:  # one item's trouble is its own
            failures.append((key, f"{type(exc).__name__}: {exc}"))
            log.warning(
                "vision.item.failed", card_id=item.card_id,
                row_key=item.row_key, page=item.page, error=str(exc),
            )
            continue
        result.update(page=item.page, row_key=item.row_key, **keyframe_fields(item))
        if not page_has_content(result):
            empty.append(key)
            log.warning(
                "vision.item.empty", card_id=item.card_id,
                row_key=item.row_key, page=item.page,
            )
            continue
        new_pages.append(result)
        produced.add(key)
    return new_pages, False


def _write_card_sidecar(
    path: Path,
    card_id: str,
    title: str,
    new_pages: list[dict[str, Any]],
    model: str,
    session_id: str | None,
) -> None:
    """Write a fresh sidecar or append new pages to an existing one.

    A video sidecar's per-clip text is rebuilt from all its keyframe pages, so
    a clip completed by a later run reads the same as one done in a single run.
    """
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        existing["pages"] = list(existing.get("pages", [])) + new_pages
        validate_sidecar(existing)
        sidecar = existing
    else:
        sidecar = build_sidecar(
            card_id=card_id, title=title, model=model,
            pages=new_pages, session_id=session_id,
        )
    path.write_text(json.dumps(with_clips(sidecar), indent=2) + "\n", encoding="utf-8")


def _persist_card(
    out_dir: Path,
    card_id: str,
    card_items: list[EligibleItem],
    new_pages: list[dict[str, Any]],
    model: str,
    session_id: str | None,
    failures: list[tuple[CoverageKey, str]],
) -> bool:
    """Commit one card's new pages, bounding the write to that card.

    Persistence is bounded the same way examination is: a card whose existing
    sidecar cannot be read, or whose merged result does not satisfy the
    schema, is recorded against the pages it would have carried and skipped,
    so every other card of the run still lands and the shortfall names exactly
    what remains outstanding. Returns whether the card was committed, which is
    what makes it eligible to be listed in the index.
    """
    try:
        _write_card_sidecar(
            out_dir / f"{card_id}.json", card_id, card_items[0].title,
            new_pages, model, session_id,
        )
    except Exception as exc:  # one card's trouble is its own
        reason = f"{type(exc).__name__}: {exc}"
        for page in new_pages:
            failures.append(
                ((card_id, str(page.get("row_key", "")), int(page["page"])), reason)
            )
        log.warning("vision.card.not_written", card_id=card_id, error=str(exc))
        return False
    log.info("vision.card.written", card_id=card_id, pages=len(new_pages))
    return True


def run_vision(
    items: list[EligibleItem],
    out_dir: Path,
    *,
    examine_fn: Callable[[Any], dict[str, Any]],
    load_image_fn: Callable[[EligibleItem], Any],
    model: str = VISION_MODEL,
    session_id: str | None = None,
    budget_usd: float | None = None,
    cost_per_item_usd: float = ESTIMATED_COST_PER_CALL_USD,
    worst_case_item_usd: float | None = None,
) -> VisionRunReport:
    """Produce/extend sidecars for eligible ``items``, then report coverage.

    Idempotent: units already present in a sidecar are skipped (no examine
    call). Sidecars are written to ``out_dir/<card_id>.json`` and every
    committed card is listed in ``out_dir/index.json``, which is what
    consumers enumerate — so a card this run covers is a card a reader can
    retrieve. Returns the coverage report recomputed from disk, with any
    per-item failures and empty results attached.

    ``budget_usd``, when given, bounds unattended spend as a hard cap on
    metered cost: each response's reported usage is priced at the model's
    rates (``vision.spend``), and the run stops before any call whose worst
    case (``worst_case_item_usd``, default derived from the model) would not
    fit in what is left, leaving it (and everything after it) outstanding.
    ``cost_per_item_usd`` is only the reservation held during a call.
    A card already in progress when the cap is hit still has its completed
    pages written — the cutoff lands between items, not mid-write.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    produced = produced_pages(out_dir)
    failures: list[tuple[CoverageKey, str]] = []
    empty: list[CoverageKey] = []
    committed: list[str] = []
    budget = (
        SpendBudget(budget_usd, model, cost_per_item_usd, worst_case_item_usd)
        if budget_usd is not None else None
    )
    for card_id, card_items in _group_by_card(items).items():
        new_pages, exhausted = _examine_new_pages(
            card_items, produced, examine_fn, load_image_fn, failures, empty,
            budget,
        )
        if new_pages and _persist_card(
            out_dir, card_id, card_items, new_pages, model, session_id, failures
        ):
            committed.append(card_id)
        if exhausted:
            break
    if committed:
        register_cards(out_dir / "index.json", committed)
    report = preflight_coverage(items, out_dir)
    report.failures = failures
    report.empty = empty
    report.spent_usd = budget.spent_usd if budget is not None else 0.0
    if budget is not None and budget.list_priced:
        report.spent_list_usd = budget.spent_list_usd
    return report
