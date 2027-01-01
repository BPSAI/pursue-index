"""Calibration: how far actual spend sits from the expected figure, per (task_type, model) (EST.1).

Stdlib only. The ratio is ``actual_list_usd / expected_usd`` of one record. A record with a
null on either side has no ratio but still counts in ``n`` (a probe, for example). A key is
``SKEWED`` when at least :data:`MIN_RUNS` runs carry a ratio and their median is outside
[:data:`LO`, :data:`HI`]. Backfilled records are grouped and reported apart from live ones.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from statistics import median
from typing import Any

LO, HI, MIN_RUNS = 0.67, 1.5, 3


@dataclass(frozen=True)
class Calibration:
    task_type: str
    model: str
    backfill: bool
    n: int
    ratio_n: int
    median_ratio: float | None
    skewed: bool
    ratios: tuple[tuple[str, float], ...]


def ratio(rec: Mapping[str, Any]) -> float | None:
    act, exp = rec.get("actual_list_usd"), rec.get("expected_usd")
    return None if act is None or not exp else act / exp


def calibration(records: Iterable[Mapping[str, Any]]) -> list[Calibration]:
    groups: dict[tuple[bool, str, str], list[Mapping[str, Any]]] = {}
    for r in records:
        key = (r.get("expected_basis") == "backfill", r["task_type"], r["model"])
        groups.setdefault(key, []).append(r)
    out = []
    for (bf, task, model), recs in sorted(groups.items()):
        ratios = tuple((r["run_id"], q) for r in recs if (q := ratio(r)) is not None)
        med = median(q for _, q in ratios) if ratios else None
        skewed = len(ratios) >= MIN_RUNS and not LO <= med <= HI
        out.append(Calibration(task, model, bf, len(recs), len(ratios), med, skewed, ratios))
    return out


def report(rows: Iterable[Calibration], source: str = "") -> str:
    """The text ``python -m <package> report`` prints."""
    rows = list(rows)
    lines = [
        f"cost-record report {source}".rstrip(),
        f"flag rule: median actual_list/expected outside [{LO}, {HI}] over >= {MIN_RUNS} runs",
    ]
    for title, bf in (("live runs", False), ("backfill (reported separately)", True)):
        sel = [r for r in rows if r.backfill is bf]
        lines.append(f"[{title}]" + ("" if sel else " none"))
        for r in sel:
            med = "n/a" if r.median_ratio is None else f"{r.median_ratio:.4f}"
            flag = "  SKEWED" if r.skewed else ""
            lines.append(
                f"  {r.task_type} / {r.model}: n={r.n} ratio_n={r.ratio_n} "
                f"median actual_list/expected={med}{flag}"
            )
            lines += [f"    {run}: {q:.4f} of expected" for run, q in r.ratios]
    return "\n".join(lines)
