"""The vendored cost estimator is byte-identical to its manifest and behaves as specified."""

from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

import pytest

from pursue_index.vendor import cost_estimate as ce
from pursue_index.vendor.cost_estimate import records, schema

VENDOR = Path(ce.__file__).resolve().parent.parent
PACKAGE = VENDOR / "cost_estimate"
MANIFEST = json.loads((VENDOR / "vendor-manifest.json").read_text(encoding="utf-8"))
LIST_RATES = (5.0, 25.0)
MODEL = "m-1"


def test_every_copied_file_matches_the_manifest_sha256() -> None:
    for entry in MANIFEST["files"]:
        data = (VENDOR / entry["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], entry["path"]


def test_no_file_is_missing_or_extra() -> None:
    listed = {entry["path"] for entry in MANIFEST["files"]}
    on_disk = {
        f"cost_estimate/{p.name}"
        for p in PACKAGE.iterdir()
        if p.is_file() and p.suffix != ".pyc"
    }
    assert on_disk == listed
    assert len(listed) == 8


def test_the_package_imports_only_the_stdlib() -> None:
    allowed = set(sys.stdlib_module_names) | {"__future__"}
    for path in PACKAGE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                roots = {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots = {(node.module or "").split(".")[0]}
            else:
                continue
            assert roots <= allowed, (path.name, roots - allowed)


def test_the_packaged_schema_loads_through_the_vendored_loader() -> None:
    loaded = schema.packaged()
    assert loaded.doc["properties"]["schema"]["const"] == "cost-record/v1"


def _rec(run_id: str, usd: float | None, *, basis: str = "history", items: int = 10, **kw):
    return {
        "schema": "cost-record/v1", "run_id": run_id, "task_type": "t", "model": MODEL,
        "items": items, "expected_basis": basis, "actual_list_usd": usd, **kw,
    }


def test_history_of_ten_gives_the_median_and_the_p10_p90_interval() -> None:
    history = [_rec(f"r{n}", float(n), items=1) for n in range(1, 11)]
    est = ce.estimate("t", MODEL, 100, history, prior_per_item=9.0, ceiling_per_item=20.0)
    assert est.expected_basis == "history"
    assert est.history_n == 10
    assert est.expected_usd == pytest.approx(550.0)
    assert est.expected_lo_usd == pytest.approx(190.0)
    assert est.expected_hi_usd == pytest.approx(910.0)
    assert est.cap_usd == pytest.approx(2000.0)


def test_a_backfill_record_counts_as_history_only_with_its_tokens_priced() -> None:
    backfill = {
        "task_type": "t", "model": MODEL, "items": 10, "actual_list_usd": None,
        "tokens_in": 16_000, "tokens_out": 5_750,
    }
    with_rates = ce.estimate("t", MODEL, 1, [backfill], prior_per_item=1.0,
                             ceiling_per_item=2.0, list_rates=LIST_RATES)
    without = ce.estimate("t", MODEL, 1, [backfill], prior_per_item=1.0, ceiling_per_item=2.0)
    assert (with_rates.history_n, without.history_n) == (1, 0)
    assert with_rates.expected_basis == "prior"  # one run is below MIN_HISTORY
    assert ce.plan("t", MODEL, 500, [backfill], prior_per_item=1.0, ceiling_per_item=2.0,
                   list_rates=LIST_RATES).probe_items == 3


def test_null_is_absent_and_zero_is_zero() -> None:
    rows = [{"tokens_in": None}, {"tokens_in": 0}, {"tokens_in": 5}]
    assert records.present(rows[0], "tokens_in") is False
    assert records.present(rows[1], "tokens_in") is True
    assert records.total(rows, "tokens_in") == 5
    assert records.total(rows[:1], "tokens_in") is None
    assert records.total(rows[1:2], "tokens_in") == 0


def test_calibration_flags_a_skewed_key() -> None:
    est = ce.estimate("t", MODEL, 10, [], prior_per_item=1.0, ceiling_per_item=2.0)
    rows = []
    for n in range(3):
        rows.append({**est.as_dict(), "run_id": f"r{n}", "actual_list_usd": 30.0})
    (row,) = ce.calibration(rows)
    assert row.skewed is True
    assert row.median_ratio == pytest.approx(3.0)


def test_plan_refuses_no_probe_without_a_pinned_writer() -> None:
    with pytest.raises(ce.CostEstimateRefusal):
        ce.plan("t", MODEL, 5, [], prior_per_item=1.0, ceiling_per_item=2.0,
                no_probe=True, reason="long enough reason")
