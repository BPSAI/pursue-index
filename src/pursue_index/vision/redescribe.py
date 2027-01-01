"""``pursue vision run --redescribe``: re-examine pages that already have a pass.

``run_vision`` examines only *eligible* items (IMG assets, image-only PDF pages)
and skips anything a sidecar already covers. A re-describe is the opposite
question: for the listed cards, take exactly the pages their existing sidecars
describe — whatever kind of page, whether or not it carries OCR text — and
examine them again with the pinned model.

The result *supersedes* rather than overwrites. The sidecar's previous
``our_pass`` and ``pages`` are appended to ``superseded_passes`` (an earlier
entry is never dropped), the new pass and pages take the live positions, and
every other key — the curated ones — is carried over untouched.

A card is replaced only when *every* one of its pages was re-examined with
content. A card the budget, a failure or an empty reply cut short is left
byte-for-byte as it was, so a partial re-description can never displace a
complete one. The first sidecar that cannot be written ends the run before
another card is paid for.
"""

from __future__ import annotations

import json
import sys
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pursue_index import get_logger
from pursue_index.download.downloader import asset_path_for
from pursue_index.scrape.types import Manifest
from pursue_index.vision.client import VISION_MODEL
from pursue_index.vision.cost_plan import append_records, new_run_id, plans_from_log
from pursue_index.vision.eligibility import CoverageKey, EligibleItem, keyed_rows
from pursue_index.vision.img_source import expected_sha_for, load_registry, resolve_img_path
from pursue_index.vision.redescribe_card import examine_card
from pursue_index.vision.run import VisionRunReport
from pursue_index.vision.sidecar import ObservationsWriteError, is_card_id
from pursue_index.vision.spend import SpendBudget
from pursue_index.vision.supersede import (
    dry_supersede,
    supersede_sidecar,
    write_atomic,
)

log = get_logger(__name__)


@dataclass
class RedescribePlan:
    """What a re-describe would examine, and what stops it from starting."""

    items_by_card: OrderedDict[str, list[EligibleItem]] = field(default_factory=OrderedDict)
    refusals: list[str] = field(default_factory=list)
    # The sidecar each card was planned from; the write refuses if it changed.
    sidecars: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def card_count(self) -> int:
        return len(self.items_by_card)

    @property
    def page_count(self) -> int:
        return sum(len(v) for v in self.items_by_card.values())

    @property
    def items(self) -> list[EligibleItem]:
        return [i for v in self.items_by_card.values() for i in v]

    @property
    def keys(self) -> list[CoverageKey]:
        return [i.coverage_key for v in self.items_by_card.values() for i in v]


def _read_sidecar(path: Path) -> dict[str, Any] | str:
    """The parsed sidecar, or the reason it cannot be re-described."""
    if not path.exists():
        return "no existing sidecar — use --run for a card that has not been described"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return f"existing sidecar is not valid JSON ({exc})"
    if not isinstance(data, dict):
        return "existing sidecar is not a JSON object"
    return data


def _items_for_sidecar(
    card_id: str, sidecar: dict[str, Any], rows: dict[str, Any],
    registry: dict[str, dict],
) -> tuple[list[EligibleItem], list[str]]:
    """One item per page the sidecar describes, plus any reasons one cannot be built."""
    items: list[EligibleItem] = []
    problems: list[str] = []
    seen: dict[tuple[str, int], dict[str, Any]] = {}
    for page in sidecar.get("pages", []):
        if not isinstance(page, dict):
            continue
        if "page" not in page:
            problems.append(f"{card_id}: sidecar page has no page number")
            continue
        number = page["page"]
        if isinstance(number, bool) or not isinstance(number, int):
            problems.append(f"{card_id}: sidecar page has a malformed page number {number!r}")
            continue
        row_key = str(page.get("row_key", "") or "")
        earlier = seen.get((row_key, number))
        if earlier is not None:
            # One page is examined (and paid for) once; two entries that
            # disagree leave no telling which one the card means.
            if earlier != page:
                problems.append(
                    f"{card_id} p{number}: sidecar has conflicting entries for row {row_key!r}"
                )
            continue
        seen[(row_key, number)] = page
        row = rows.get(row_key)
        if row is None:
            path, why = None, "no manifest row"
        elif row.asset_type == "IMG":
            path, why = resolve_img_path(row, registry)
        else:
            path = asset_path_for(row)
            why = "no asset bytes"
        if path is None:
            problems.append(f"{card_id} p{number}: {why} for row {row_key!r}")
            continue
        items.append(EligibleItem(
            card_id=card_id, page=number,
            kind="img_card" if row.asset_type == "IMG" else "image_only_page",
            image_path=path, title=row.title, row_key=row_key,
            expected_sha256=(
                expected_sha_for(row, path, registry) if row.asset_type == "IMG" else None
            ),
        ))
    if not items and not problems:
        problems.append(f"{card_id}: existing sidecar describes no pages")
    return items, problems


def plan_redescribe(manifest: Manifest, card_ids: set[str], out_dir: Path) -> RedescribePlan:
    """Resolve the listed cards to exactly the pages their sidecars describe.

    Nothing here spends. Any card that cannot be re-described — no sidecar, not
    in the manifest, a page with no backing row — lands in ``refusals`` so the
    caller can refuse the whole invocation before a single call.
    """
    plan = RedescribePlan()
    rows_by_card = keyed_rows(manifest, card_ids)
    registry = load_registry()
    in_manifest = {c.card_id for c in manifest.cards}
    for card_id in sorted(card_ids):
        # Before any path is built from it: the id becomes a file name.
        if not is_card_id(card_id):
            plan.refusals.append(f"{card_id!r}: not a card id (16 lowercase hex characters)")
            continue
        if card_id not in in_manifest:
            plan.refusals.append(f"{card_id}: not in the manifest")
            continue
        sidecar = _read_sidecar(out_dir / f"{card_id}.json")
        if isinstance(sidecar, str):
            plan.refusals.append(f"{card_id}: {sidecar}")
            continue
        rows = rows_by_card.get(card_id)
        if not rows:
            plan.refusals.append(f"{card_id}: not an IMG/PDF card in the manifest")
            continue
        items, problems = _items_for_sidecar(card_id, sidecar, rows, registry)
        plan.refusals.extend(problems)
        if items and not problems:
            plan.items_by_card[card_id] = items
            plan.sidecars[card_id] = sidecar
    return plan


def _refusal_before_calls(
    plan: RedescribePlan, card_id: str, card_items: list[EligibleItem],
    path: Path, model: str,
) -> str | None:
    """Why this card cannot be superseded, checked before its first paid call."""
    existing = _read_sidecar(path)
    if isinstance(existing, str):
        return existing
    if card_id in plan.sidecars and existing != plan.sidecars[card_id]:
        return "sidecar changed since it was planned"
    return dry_supersede(existing, card_items, model)


def _write_card(
    plan: RedescribePlan, card_id: str, path: Path,
    pages: list[dict[str, Any]], model: str, now: str,
) -> None:
    """Supersede the planned sidecar; refuse if the file is no longer that copy."""
    planned = plan.sidecars.get(card_id)
    if planned is None:
        raise RuntimeError(f"{card_id}: no planned copy of the sidecar; not written over")
    current = _read_sidecar(path)
    if current != planned:
        raise RuntimeError(f"{card_id}: sidecar changed since it was planned; not written over")
    superseded = supersede_sidecar(planned, pages, model=model, now=now)
    try:
        write_atomic(path, superseded)
    except OSError as exc:
        raise ObservationsWriteError(path, exc) from exc


def _finish_card(
    plan: RedescribePlan, card_id: str, path: Path, pages: list[dict[str, Any]],
    model: str, now: str, failures: list[tuple[CoverageKey, str]], produced: list[CoverageKey],
) -> str | None:
    """Write one fully re-described card; a sidecar that cannot be written stops the run."""
    card_items = plan.items_by_card[card_id]
    try:
        _write_card(plan, card_id, path, pages, model, now)
    except Exception as exc:  # a refused card is its own trouble; a failed write is not
        reason = f"{type(exc).__name__}: {exc}"
        failures.extend((i.coverage_key, reason) for i in card_items)
        log.warning("vision.redescribe.not_written", card_id=card_id, error=str(exc))
        return str(exc) if isinstance(exc, ObservationsWriteError) else None
    produced.extend(i.coverage_key for i in card_items)
    log.info("vision.redescribe.written", card_id=card_id, pages=len(pages))
    return None


def redescribe_vision(
    plan: RedescribePlan,
    out_dir: Path,
    *,
    examine_fn: Callable[[Any], dict[str, Any]],
    load_image_fn: Callable[[EligibleItem], Any],
    model: str = VISION_MODEL,
    budget_usd: float,
    worst_case_item_usd: float | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    cost_log: Path | None = None,
) -> VisionRunReport:
    """Re-examine every planned page and supersede each fully-described card.

    Each card is stamped with the time its own examination finished (``clock``),
    and is refused for free, by name, if its sidecar can no longer be superseded.
    ``cost_log``, when given, receives one ``cost-record/v1`` line per kind of page
    examined; a re-describe is never probed (its preflight already compared the
    top of the expected interval with the budget).
    """
    budget = SpendBudget(budget_usd, model, worst_case_item_usd)
    plans = plans_from_log(plan.items, cost_log, model) if cost_log is not None else {}
    failures: list[tuple[CoverageKey, str]] = []
    empty: list[CoverageKey] = []
    produced: list[CoverageKey] = []
    stopped: str | None = None
    for card_id, card_items in plan.items_by_card.items():
        path = out_dir / f"{card_id}.json"
        refusal = _refusal_before_calls(plan, card_id, card_items, path, model)
        if refusal is not None:
            failures.extend(
                (i.coverage_key, f"{card_id}: refused before any call: {refusal}")
                for i in card_items
            )
            log.warning("vision.redescribe.refused", card_id=card_id, error=refusal)
            continue
        pages, exhausted = examine_card(
            card_items, examine_fn, load_image_fn, budget, failures, empty
        )
        if pages is not None:
            stopped = _finish_card(
                plan, card_id, path, pages, model, clock().isoformat(), failures, produced
            ) or stopped
        if exhausted or stopped:
            break
    if cost_log is not None:
        note = append_records(cost_log, plans, budget, new_run_id(), "vision redescribe")
        if note:  # bookkeeping, not a reason to fail a run that completed
            print(f"warning: {note}", file=sys.stderr)
    return VisionRunReport(
        eligible=plan.keys, produced=produced, failures=failures, empty=empty,
        spent_usd=budget.spent_usd,
        spent_list_usd=budget.spent_list_usd if budget.list_priced else None,
        stopped=stopped,
    )
