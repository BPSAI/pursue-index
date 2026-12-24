"""R2C1.1: per-card crash accounting, probation guards, refused-host exit, clock skew, pace default."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import _r2_card as r2_card
import r2_archive_assets as r2
from _r2_crash import is_run_wide
from _r2_ledger import split_held

from tests.unit.r2_verify_harness import OLD_BODY, World, card_id, url


@pytest.fixture
def w(tmp_path, monkeypatch) -> World:
    return World(tmp_path, monkeypatch)


def _worklist(w: World, *ids: str) -> str:
    path = w.tmp / "worklist.txt"
    path.write_text("".join(f"{i}\n" for i in ids))
    return str(path)


def test_a_crashing_card_is_charged_later_cards_run_and_the_exit_is_nonzero(w, tmp_path, monkeypatch):
    a, b, c = w.add_card(1), w.add_card(2), w.add_card(3)
    orig = w._head

    def head(u, *args, **kw):
        if str(u) == url(2):
            raise RuntimeError("upload boom")
        return orig(u, *args, **kw)

    monkeypatch.setattr(r2_card, "head_asset", head)
    out = tmp_path / "failed.json"
    rc = w.run("--worklist", _worklist(w, a, b, c), "--failed-out", str(out))
    assert rc != 0
    assert json.loads(out.read_text()) == {"failed": [b]}
    assert url(3) in w.fetched  # the card after the crash was still processed


def test_a_run_wide_error_stops_the_run_without_charging_a_card(w, tmp_path, monkeypatch):
    a = w.add_card(1)

    def boom(*_a, **_k):
        raise OSError("registry unreadable")

    monkeypatch.setattr(r2, "load_registry", boom)
    out = tmp_path / "failed.json"
    with pytest.raises(OSError):
        w.run("--worklist", _worklist(w, a), "--failed-out", str(out))
    assert not out.exists()


def test_probation_without_a_scope_is_refused(w, tmp_path, capsys):
    w.add_card(1)
    prob = tmp_path / "prob.txt"
    prob.write_text("")
    with pytest.raises(SystemExit) as exc:
        w.run("--probation", str(prob))
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "--probation" in err and "--worklist" in err and "--tranche" in err


def test_probation_with_full_hash_is_refused(w, tmp_path, capsys):
    w.add_card(1)
    prob = tmp_path / "prob.txt"
    prob.write_text("")
    with pytest.raises(SystemExit) as exc:
        w.run("--probation", str(prob), "--full-hash", "--max-bytes-per-run", "100")
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "--probation" in err and "--full-hash" in err


def test_an_unscoped_run_with_a_refused_redirect_host_exits_nonzero(w, monkeypatch):
    from _r2_hosts import check_host

    w.add_card(1)

    def fetch(u, dest, **limits):
        check_host("https://evil.example.net/c1.pdf", frozenset({"www.war.gov"}))

    monkeypatch.setattr(r2_card, "fetch_asset", fetch)
    assert w.run() != 0


T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def test_a_future_last_charged_is_due_and_warns_naming_the_card(capsys):
    cid = card_id(1)
    ledger = {cid: {"count": 3, "asset_url": "u", "last_charged": (T0 + timedelta(days=2)).isoformat()}}
    held, due = split_held(ledger, [cid], {cid: "u"}, 3, T0)
    assert held == [] and due == [cid]
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and cid in err


def test_an_unreadable_probation_file_exits_2_with_a_clean_error(w, tmp_path, capsys):
    w.add_card(1)
    rc = w.run("--worklist", _worklist(w, card_id(1)), "--probation", str(tmp_path / "nope.txt"))
    assert rc == 2
    err = capsys.readouterr().err
    assert "ERROR" in err and "nope.txt" in err and "Traceback" not in err


def test_pace_seconds_defaults_to_one(w):
    assert r2._parse_args(["--manifest", "m"]).pace_seconds == 1.0


def _crash_head(w, monkeypatch, exc_for):
    orig = w._head

    def head(u, *args, **kw):
        exc = exc_for(str(u))
        if exc is not None:
            raise exc
        return orig(u, *args, **kw)

    monkeypatch.setattr(r2_card, "head_asset", head)


def test_is_run_wide_classifies_by_class_name_and_error_code():
    def make(name, **attrs):
        return type(name, (Exception,), attrs)("x")

    for name in ("NoCredentialsError", "PartialCredentialsError", "EndpointConnectionError"):
        assert is_run_wide(make(name))
    for code in ("AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch", "NoSuchBucket", "ExpiredToken"):
        assert is_run_wide(make("ClientError", response={"Error": {"Code": code}}))
    assert not is_run_wide(make("ClientError", response={"Error": {"Code": "SlowDown"}}))
    assert not is_run_wide(RuntimeError("boom"))


def test_a_run_wide_card_error_stops_the_run_and_charges_no_card(w, tmp_path, monkeypatch, capsys):
    ids = [w.add_card(n) for n in (1, 2, 3)]
    err_cls = type("NoCredentialsError", (Exception,), {})
    _crash_head(w, monkeypatch, lambda u: err_cls("no creds") if u == url(2) else None)
    out = tmp_path / "failed.json"
    rc = w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out))
    assert rc != 0
    assert json.loads(out.read_text()) == {"failed": []}
    assert url(3) not in w.fetched
    assert "NoCredentialsError" in capsys.readouterr().out


def test_three_crashes_then_a_successful_probe_charge_the_three_and_the_run_continues(
    w, tmp_path, monkeypatch, capsys
):
    ids = [w.add_card(n) for n in (1, 2, 3, 4, 5)]
    _crash_head(w, monkeypatch, lambda u: RuntimeError("boom") if u in (url(1), url(2), url(3)) else None)
    out = tmp_path / "failed.json"
    rc = w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out))
    assert rc != 0
    assert json.loads(out.read_text())["failed"] == ids[:3]
    assert url(4) in w.fetched and url(5) in w.fetched  # the probe and the card after it
    assert "probe" in capsys.readouterr().out


def test_four_consecutive_crashes_stop_the_run_and_charge_none(w, tmp_path, monkeypatch, capsys):
    ids = [w.add_card(n) for n in (1, 2, 3, 4, 5)]
    _crash_head(w, monkeypatch, lambda u: RuntimeError("boom") if u != url(5) else None)
    out = tmp_path / "failed.json"
    rc = w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out))
    assert rc != 0
    assert json.loads(out.read_text()) == {"failed": []}
    assert url(5) not in w.fetched
    o = capsys.readouterr().out
    assert "circuit breaker" in o and "probe" in o and "STOPPED" in o


def test_a_four_crash_full_hash_run_writes_no_complete_record(w, monkeypatch):
    for n in (1, 2, 3, 4):
        w.add_card(n)
    _crash_head(w, monkeypatch, lambda u: RuntimeError("boom"))
    assert w.run(*_full(w)) != 0
    assert not w.record.exists()


def test_a_run_wide_error_stops_at_once_at_any_streak_length(w, tmp_path, monkeypatch):
    err_cls = type("NoCredentialsError", (Exception,), {})
    for crashed_before in (0, 1, 2, 3):
        ids = [w.add_card(n) for n in range(1, 6)]
        run_wide_url = url(crashed_before + 1)

        def exc_for(u, run_wide_url=run_wide_url, crashed_before=crashed_before):
            if u == run_wide_url:
                return err_cls("no creds")
            return RuntimeError("boom") if u in [url(n) for n in range(1, crashed_before + 1)] else None

        _crash_head(w, monkeypatch, exc_for)
        out = tmp_path / f"failed{crashed_before}.json"
        assert w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out)) != 0
        assert json.loads(out.read_text()) == {"failed": []}
        assert url(crashed_before + 2) not in w.fetched


def test_a_streak_of_three_ending_the_card_list_is_charged_at_the_end(w, tmp_path, monkeypatch):
    ids = [w.add_card(n) for n in (1, 2, 3)]
    _crash_head(w, monkeypatch, lambda u: RuntimeError("boom"))
    out = tmp_path / "failed.json"
    assert w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out)) != 0
    assert json.loads(out.read_text())["failed"] == ids


def test_a_success_resets_the_consecutive_crash_count(w, tmp_path, monkeypatch):
    ids = [w.add_card(n) for n in range(1, 6)]
    _crash_head(w, monkeypatch, lambda u: RuntimeError("boom") if u in (url(1), url(2), url(4), url(5)) else None)
    out = tmp_path / "failed.json"
    w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out))
    assert json.loads(out.read_text())["failed"] == [ids[0], ids[1], ids[3], ids[4]]


def test_a_crash_message_with_a_newline_and_workflow_command_is_escaped(w, monkeypatch, capsys):
    a = w.add_card(1)
    _crash_head(w, monkeypatch, lambda u: RuntimeError("bad\n::error::pwned"))
    w.run("--worklist", _worklist(w, a))
    lines = capsys.readouterr().out.splitlines()
    assert any("crash" in ln and "%0A" in ln for ln in lines)
    assert not any(ln.startswith("::") for ln in lines)


def test_a_crash_after_drift_is_appended_leaves_no_drift_entry(w, tmp_path, monkeypatch):
    a = w.add_card(1, prior=OLD_BODY, head_matches_prior=False)

    def boom(*_a, **_k):
        raise RuntimeError("registry write failed")

    monkeypatch.setattr(r2_card, "_record_or_dryrun", boom)
    drift = tmp_path / "drift.json"
    w.run("--worklist", _worklist(w, a), "--drift-out", str(drift))
    assert not drift.exists() or a not in drift.read_text()


# ---- R2C1.4: an aborted full-hash run is not a complete run -------------------------------


def _full(w):
    return ["--full-hash", "--max-bytes-per-run", "1000000", "--run-record", str(w.record)]


def test_a_full_hash_run_stopped_by_the_breaker_writes_no_complete_record(w, monkeypatch, capsys):
    for n in (1, 2, 3, 4):
        w.add_card(n)
    _crash_head(w, monkeypatch, lambda u: RuntimeError("boom"))
    rc = w.run(*_full(w))
    assert rc != 0
    assert not w.record.exists()
    assert "run stopped early" in capsys.readouterr().err


def test_a_full_hash_run_stopped_by_a_run_wide_error_writes_no_complete_record(w, monkeypatch):
    for n in (1, 2):
        w.add_card(n)
    err_cls = type("NoCredentialsError", (Exception,), {})
    _crash_head(w, monkeypatch, lambda u: err_cls("no creds") if u == url(1) else None)
    rc = w.run(*_full(w))
    assert rc != 0
    assert not w.record.exists()


def test_a_complete_full_hash_run_still_appends_its_record(w):
    w.add_card(1)
    assert w.run(*_full(w)) == 0
    lines = w.record.read_text().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["cards_hashed"] == 1


class _Over(r2_card.FetchOverCapError):
    def __str__(self) -> str:
        return "big\n::error::pwned"


def test_the_hard_ceiling_line_escapes_a_workflow_command_and_newline(w, monkeypatch, capsys):
    w.add_card(1)

    def fetch(u, dest, **limits):
        raise _Over(observed=1, cap=1, declared=True)

    monkeypatch.setattr(r2_card, "fetch_asset", fetch)
    w.run()
    lines = capsys.readouterr().out.splitlines()
    assert any("over the hard ceiling" in ln and "%0A" in ln for ln in lines)
    assert not any(ln.startswith("::") or "\n::" in ln for ln in lines)
