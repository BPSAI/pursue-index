"""Retry-failure ledger: quarantine in the listing, record mode, malformed refusals."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import r2_archive_backlog as backlog  # noqa: E402

from tests.unit.test_r2_archive_backlog import CUR, Repo, _card  # noqa: E402


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(tmp_path)


def _ledger(repo: Repo, data) -> Path:
    path = repo.root / "ledger.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


def _record(repo: Repo, ledger: Path, ids: list[str]) -> int:
    wl = repo.root / "wl.txt"
    wl.write_text("".join(f"{i}\n" for i in ids))
    return backlog.main([
        "--record", "--worklist", str(wl), "--registry", str(repo.registry),
        "--snapshots-dir", str(repo.snaps), "--last-known-sha", str(repo.last_known),
        "--ledger", str(ledger),
    ])


def _setup(repo: Repo, *cards: dict) -> None:
    repo.snapshot(CUR, list(cards))
    repo.diff(CUR, [c["card_id"] for c in cards])


def test_a_card_at_the_cap_is_quarantined_and_warned(repo, capsys):
    a, b = _card(1), _card(2)
    _setup(repo, a, b)
    ledger = _ledger(repo, {a["card_id"]: 3, b["card_id"]: 2})
    assert repo.run("--ledger", str(ledger)) == 0
    assert repo.listed() == [b["card_id"]]
    cap = capsys.readouterr()
    out = cap.out
    assert "count=1" in out and "quarantined=1" in out
    assert "::warning" not in out  # stdout is $GITHUB_OUTPUT
    warnings = [ln for ln in cap.err.splitlines() if ln.startswith("::warning")]
    assert len(warnings) == 1 and a["card_id"] in warnings[0] and "3" in warnings[0]


def test_record_mode_counts_failures_and_clears_recovered(repo, capsys):
    a, b, c = _card(1), _card(2), _card(3)
    _setup(repo, a, b, c)
    repo.rows(b, c)  # c has a row but is not an ordinary failure; b recovered
    d = "d" * 16
    ledger = _ledger(repo, {a["card_id"]: 1, b["card_id"]: 2, d: 2})
    assert _record(repo, ledger, [a["card_id"], b["card_id"]]) == 0
    out = capsys.readouterr().out
    assert "failed=1" in out and "recovered=1" in out
    saved = json.loads(ledger.read_text())
    assert saved == {a["card_id"]: 2, d: 2}
    assert ledger.read_text().endswith("\n")


def test_a_missing_ledger_is_empty(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    assert repo.run("--ledger", str(repo.root / "none.json")) == 0
    assert repo.listed() == [a["card_id"]]
    ledger = repo.root / "none.json"
    assert _record(repo, ledger, [a["card_id"]]) == 0
    assert json.loads(ledger.read_text()) == {a["card_id"]: 1}


@pytest.mark.parametrize("bad", ["{not json", "[]", '{"x": -1}', '{"x": 1.5}', '{"x": true}', '{"x": "2"}'])
@pytest.mark.parametrize("mode", ["list", "record"])
def test_a_malformed_ledger_exits_2_cleanly(repo, capsys, bad, mode):
    a = _card(1)
    _setup(repo, a)
    ledger = _ledger(repo, bad)
    rc = repo.run("--ledger", str(ledger)) if mode == "list" else _record(repo, ledger, [a["card_id"]])
    assert rc == 2
    err = capsys.readouterr().err
    assert "ERROR" in err and "Traceback" not in err


def test_a_hostile_card_id_cannot_inject_a_workflow_command(repo, capsys):
    _setup(repo, _card(1))
    evil = "x%0A::set-env name=A,value=1\r\n::error::pwn"
    ledger = _ledger(repo, {evil: 5})
    from _r2_ledger import warning_line
    line = warning_line(evil, 5)
    assert len(line.splitlines()) == 1 and line.startswith("::warning::")
    body = line[len("::warning::"):]
    assert not any(ch in body for ch in ":,\r\n")
    assert repo.run("--ledger", str(ledger)) == 0
    cap = capsys.readouterr()
    assert not [ln for ln in (cap.out + cap.err).splitlines() if "set-env" in ln and ln.startswith("::")]


def test_three_failed_records_then_the_listing_excludes_the_card(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    ledger = repo.root / "ledger.json"
    for _ in range(3):
        assert _record(repo, ledger, [a["card_id"]]) == 0
    capsys.readouterr()
    assert repo.run("--ledger", str(ledger)) == 0
    out = capsys.readouterr().out
    assert "count=0" in out and "quarantined=1" in out and repo.listed() == []
