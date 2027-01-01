"""``python -m <package> {plan,report,backfill}`` (EST.1). Stdlib only."""

from __future__ import annotations

import argparse
import importlib
import sys
from collections.abc import Sequence
from pathlib import Path

from .calibrate import calibration, report
from .estimator import CostEstimateRefusal, plan
from .records import read_records


def _backfill():
    """The host's ``cost_backfill.backfill``: a sibling of this package, not part of it."""
    try:
        return importlib.import_module("..cost_backfill", __package__).backfill
    except (ImportError, ValueError) as exc:
        raise CostEstimateRefusal(
            "backfill is not part of the vendored estimator. Why: it reads the host repo's "
            "run folders, which only the host has. Fix: run it in the repo that owns the "
            "history. Bypass: none."
        ) from exc


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog=f"python -m {__package__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="dry run: print expected, cap and the probe decision")
    for a, t in (
        ("task-type", str),
        ("model", str),
        ("items", int),
        ("prior-per-item", float),
        ("ceiling-per-item", float),
    ):
        p.add_argument(f"--{a}", type=t, required=True)
    p.add_argument("--history", type=Path)
    p.add_argument("--no-probe", action="store_true")
    p.add_argument("--reason")
    r = sub.add_parser("report", help="calibration per (task_type, model)")
    r.add_argument("records", type=Path)
    b = sub.add_parser("backfill", help="backfill the history from runs/*/RUN-RECORD.json")
    b.add_argument("--runs", type=Path, default=Path("runs"))
    b.add_argument("--out", type=Path, default=Path("data/cost-records.jsonl"))
    return ap


def _plan(args: argparse.Namespace) -> None:
    hist = read_records(args.history) if args.history else []
    pl = plan(
        args.task_type,
        args.model,
        args.items,
        hist,
        prior_per_item=args.prior_per_item,
        ceiling_per_item=args.ceiling_per_item,
        no_probe=args.no_probe,
        reason=args.reason,
    )
    print("\n".join(pl.estimate.lines()))
    print(f"probe first: {pl.probe_items} item(s)" if pl.probe_items else "no probe")


def run(argv: Sequence[str] | None = None) -> int:
    """Exit 0 on success, 2 on a refusal (stderr carries what / why / fix / bypass)."""
    args = _parser().parse_args(argv)
    try:
        if args.cmd == "report":
            print(report(calibration(read_records(args.records)), str(args.records)))
        elif args.cmd == "backfill":
            n = _backfill()(args.runs, args.out)
            print(f"backfilled {n} new record(s) into {args.out}")
        else:
            _plan(args)
    except (CostEstimateRefusal, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    return 0
