"""A paid vision run probes first on a prior, records its cost, and preflights on the interval."""

from __future__ import annotations

from collections import OrderedDict
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from pursue_index.cli import cost_log, vision_live
from pursue_index.cli.commands import app
from pursue_index.vendor.cost_estimate import read_records, records
from pursue_index.vision.client import VISION_MODEL
from pursue_index.vision.cost_plan import metered_over_list
from pursue_index.vision.eligibility import EligibleItem
from pursue_index.vision.redescribe import RedescribePlan
from pursue_index.vision.run import run_vision
from pursue_index.vision.spend import LIST_RATES_BY_MODEL, RATES_BY_MODEL, worst_case_call_usd
from tests.unit.test_vision_cli import _img_card, _patch_seams, _write_manifest

USAGE = {"input_tokens": 1_000, "output_tokens": 500, "cache_creation_input_tokens": 200}
LIST_CALL_USD = (1_000 * 5 + 200 * 5 * 1.25 + 500 * 25) / 1e6


def _imgs(n: int) -> list[EligibleItem]:
    return [EligibleItem(f"c{k}", 1, "img_card", Path("a.jpg"), "Photo") for k in range(n)]


def _run(items, tmp_path: Path, examine, log: list | None = None, **kw):
    said: list[str] = []
    sink = log if log is not None else said
    report = run_vision(
        items, tmp_path / "obs", load_image_fn=lambda i: i,
        examine_fn=examine, budget_usd=50.0,
        cost_log=tmp_path / "history" / "cost-records.jsonl",
        announce=lambda m: sink.append(("say", m)), **kw,
    )
    return report, sink


def _result(usage=USAGE) -> dict:
    out = {"description": "x"}
    if usage is not None:
        out["_usage"] = dict(usage)
    return out


def test_a_prior_probes_three_items_then_prints_the_probe_based_estimate(
    tmp_path: Path,
) -> None:
    events: list = []

    def examine(_img):
        events.append(("call", None))
        return _result()

    report, _ = _run(_imgs(5), tmp_path, examine, events)
    says = [(n, m) for n, (k, m) in enumerate(events) if k == "say"]
    kinds = [k for k, _ in events]
    assert kinds[:1] == ["say"]  # the probe plan comes first
    assert "probe" in says[0][1] and "3 item(s)" in says[0][1]
    assert kinds[1:4] == ["call"] * 3  # then exactly three calls
    assert kinds[4] == "say"  # the full-run estimate, before the rest
    assert "expected_basis probe" in events[4][1]
    assert "cap $" in events[4][1] and "hard stop, ceiling rates" in events[4][1]
    assert kinds[5:7] == ["call", "call"]
    assert report.ok


def test_the_probe_estimate_is_the_measured_per_item_list_cost_over_the_run(
    tmp_path: Path,
) -> None:
    _, events = _run(_imgs(10), tmp_path, lambda _i: _result())
    probe_msg = next(m for k, m in events if k == "say" and "expected_basis probe" in m)
    assert f"${10 * LIST_CALL_USD:.2f}" in probe_msg
    assert "history_n 3" in probe_msg


def test_a_probe_with_no_usage_stops_the_run_before_the_rest(tmp_path: Path) -> None:
    calls: list[int] = []

    def examine(_img):
        calls.append(1)
        return _result(usage=None)

    report, _ = _run(_imgs(8), tmp_path, examine)
    assert len(calls) == 3
    assert report.stopped and "no measured probe items" in report.stopped
    assert not report.ok
    assert not (tmp_path / "history" / "cost-records.jsonl").exists() or all(
        r["tokens_in"] is None for r in read_records(tmp_path / "history" / "cost-records.jsonl")
    )


def test_a_history_basis_does_not_probe(tmp_path: Path) -> None:
    log = tmp_path / "history" / "cost-records.jsonl"
    for k in range(3):
        records.append_line(log, {
            "schema": "cost-record/v1", "run_id": f"h{k}", "task_type": "vision-img-card",
            "model": VISION_MODEL, "items": 1, "expected_usd": 1.0, "expected_lo_usd": 0.5,
            "expected_hi_usd": 2.0, "expected_basis": "probe", "history_n": 3, "cap_usd": 5.0,
            "actual_list_usd": 0.02,
        })
    events: list = []

    def examine(_img):
        events.append("call")
        return _result()

    _, said = _run(_imgs(5), tmp_path, examine)
    assert all("probe" not in m.lower() for _, m in said)
    assert events == ["call"] * 5


def test_fewer_pending_than_the_probe_probes_only_those(tmp_path: Path) -> None:
    _, events = _run(_imgs(2), tmp_path, lambda _i: _result())
    assert "2 item(s)" in next(m for k, m in events if k == "say")


def test_a_paid_run_appends_one_valid_record_per_kind(tmp_path: Path) -> None:
    pages = [
        EligibleItem(f"p{k}", 2, "image_only_page", Path("a.pdf"), "Doc") for k in range(2)
    ]

    def examine(_img):
        return _result({"input_tokens": 100, "output_tokens": 50})

    run_vision(
        [*_imgs(4), *pages], tmp_path / "obs", load_image_fn=lambda i: i,
        examine_fn=lambda i: _result() if i.kind == "img_card" else examine(i),
        budget_usd=50.0, cost_log=tmp_path / "h.jsonl", announce=lambda _m: None,
    )
    rows = read_records(tmp_path / "h.jsonl")  # validates every line against the schema
    assert sorted(r["task_type"] for r in rows) == ["vision-image-only-page", "vision-img-card"]
    img = next(r for r in rows if r["task_type"] == "vision-img-card")
    assert img["items"] == 4 and img["model"] == VISION_MODEL
    assert img["tokens_in"] == 4_000 and img["tokens_out"] == 2_000
    assert img["tokens_cache_write"] == 800
    assert img["tokens_cache_read"] is None  # the usage never reported it: null, not 0
    assert img["actual_list_usd"] == pytest.approx(4 * LIST_CALL_USD)
    metered = RATES_BY_MODEL[VISION_MODEL]
    assert img["actual_metered_usd"] == pytest.approx(
        4 * (1_000 * metered.input + 200 * metered.input * 1.25 + 500 * metered.output) / 1e6
    )
    assert img["actual_billed_usd"] is None
    assert img["expected_basis"] == "probe"
    assert img["cap_usd"] == pytest.approx(4 * worst_case_call_usd(VISION_MODEL))
    assert LIST_RATES_BY_MODEL[VISION_MODEL].input == 5.0


def test_a_live_cli_run_records_and_leaves_the_spend_ledger_alone(
    tmp_path: Path, monkeypatch, _cost_log_in_tmp: Path
) -> None:
    _patch_seams(monkeypatch, lambda *_a, **_k: {
        "image_type": "photo", "description": "d", "visible_text": "", "observations": [],
        "_usage": dict(USAGE),
    })
    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setenv("PURSUE_SPEND_LEDGER_PATH", str(ledger))
    manifest = tmp_path / "m.json"
    _write_manifest(manifest, [_img_card("imgA"), _img_card("imgB")])
    result = CliRunner().invoke(app, [
        "vision", "run", "--manifest", str(manifest), "--out", str(tmp_path / "o"),
        "--live", "--confirm-live", "--budget-usd", "5.0",
    ])
    assert result.exit_code == 0, result.output
    assert "probe" in result.output and "expected_basis probe" in result.output
    (row,) = read_records(cost_log.cost_log_path())
    assert row["task_type"] == "vision-img-card" and row["items"] == 2
    assert not ledger.exists()  # the live vision path never wrote one; still untouched


def test_there_is_no_no_probe_option(tmp_path: Path) -> None:
    manifest = tmp_path / "m.json"
    _write_manifest(manifest, [_img_card("imgA")])
    result = CliRunner().invoke(app, [
        "vision", "run", "--manifest", str(manifest), "--out", str(tmp_path / "o"),
        "--live", "--confirm-live", "--budget-usd", "5.0", "--no-probe",
    ])
    assert result.exit_code == 2


def _redescribe_plan(pages: int) -> RedescribePlan:
    plan = RedescribePlan()
    plan.items_by_card = OrderedDict(
        (f"{n:016x}", [EligibleItem(f"{n:016x}", 1, "img_card", Path("a.jpg"), "T")])
        for n in range(pages)
    )
    return plan


def _plan_100(monkeypatch) -> None:
    monkeypatch.setattr(vision_live, "check_method_exceptions", lambda *_a: None)
    monkeypatch.setattr(vision_live, "plan_redescribe", lambda *_a: _redescribe_plan(100))


def test_redescribe_preflight_refuses_when_the_interval_top_exceeds_the_budget(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    _plan_100(monkeypatch)  # expected $2.80, expected_hi $5.60, the cap far above both
    with pytest.raises(typer.Exit) as exc:
        vision_live._run_redescribe(object(), set(), tmp_path / "o", 4.0, False)
    assert exc.value.exit_code == 1
    out = capsys.readouterr().out
    assert "expected high" in out and "exceeds --budget-usd" in out


def test_redescribe_preflight_admits_a_run_only_the_cap_exceeds(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    _plan_100(monkeypatch)  # expected_hi $5.60 at list
    ratio = metered_over_list(VISION_MODEL)
    budget = 5.6 * ratio + 1.0  # fits at the meter's rates
    assert budget < 100 * worst_case_call_usd(VISION_MODEL)
    vision_live._run_redescribe(object(), set(), tmp_path / "o", budget, False)  # no exit
    out = capsys.readouterr().out
    assert "preflight only" in out
    assert "typical" not in out.lower()


def test_redescribe_preflight_refuses_when_only_the_list_figure_fits(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    _plan_100(monkeypatch)
    ratio = metered_over_list(VISION_MODEL)
    assert ratio > 1.0
    budget = 5.6 * (1 + ratio) / 2  # above the list figure, below the metered one
    assert 5.6 < budget < 5.6 * ratio
    with pytest.raises(typer.Exit) as exc:
        vision_live._run_redescribe(object(), set(), tmp_path / "o", budget, False)
    assert exc.value.exit_code == 1
    out = capsys.readouterr().out
    assert "at list" in out and "at the meter's rates" in out
    assert f"${5.6 * ratio:.2f}" in out and f"${budget:.2f}" in out


def test_a_probe_that_measures_nothing_stops_only_its_own_kind(tmp_path: Path) -> None:
    pages = [
        EligibleItem(f"p{k}", 2, "image_only_page", Path("a.pdf"), "Doc") for k in range(3)
    ]
    ran: list[str] = []

    def examine(item):
        ran.append(item.kind)
        return _result(usage=None) if item.kind == "image_only_page" else _result()

    run_vision(
        [*pages, *_imgs(6)], tmp_path / "obs", load_image_fn=lambda i: i,
        examine_fn=examine, budget_usd=50.0, cost_log=tmp_path / "h.jsonl",
        announce=lambda _m: None,
    )
    assert ran.count("img_card") == 6  # the other kind still ran in full


def test_an_exception_mid_run_still_writes_the_record(tmp_path: Path) -> None:
    calls: list[int] = []

    def examine(_i):
        calls.append(1)
        if len(calls) > 4:
            raise KeyboardInterrupt  # an interrupt is not caught per item
        return _result()

    with pytest.raises(KeyboardInterrupt):
        _run(_imgs(8), tmp_path, examine)
    rows = read_records(tmp_path / "history" / "cost-records.jsonl")
    assert rows and rows[0]["tokens_in"] is not None


def test_a_failed_record_append_does_not_fail_the_run(tmp_path: Path, monkeypatch) -> None:
    from pursue_index.vendor.cost_estimate import CostRecordError
    from pursue_index.vision import cost_plan

    def boom(*_a, **_k):
        raise CostRecordError("bad")

    monkeypatch.setattr(cost_plan, "write_records", boom)
    report, events = _run(_imgs(4), tmp_path, lambda _i: _result())
    assert report.stopped is None and report.ok
    assert any("warning" in m and "not appended" in m for k, m in events if k == "say")


def test_load_history_turns_an_unreadable_path_into_a_cost_record_error(tmp_path: Path) -> None:
    from pursue_index.vendor.cost_estimate import CostRecordError
    from pursue_index.vision.estimate import load_history

    bad = tmp_path / "bad.jsonl"
    bad.write_bytes(b"\xff\xfe\x00")
    for path in (tmp_path, bad):  # a directory; invalid UTF-8
        with pytest.raises(CostRecordError, match="Bypass"):
            load_history(path)


def test_a_probe_item_that_fails_or_comes_back_empty_is_tried_once_per_run(
    tmp_path: Path,
) -> None:
    items = _imgs(6)
    seen: dict[str, int] = {}

    def examine(item):
        seen[item.card_id] = seen.get(item.card_id, 0) + 1
        if item.card_id == "c0":
            raise RuntimeError("boom")
        if item.card_id == "c1":
            return {"description": "", "_usage": dict(USAGE)}
        return _result()

    report, _ = _run(items, tmp_path, examine)
    assert seen == {f"c{k}": 1 for k in range(6)}
    assert len(report.failures) == 1
    assert len(report.empty) == 1
