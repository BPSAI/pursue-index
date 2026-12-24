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

_CHARGED = "2026-12-01T12:00:00+00:00"
_NOW = "2026-12-01T13:00:00+00:00"


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(tmp_path)


def _ledger(repo: Repo, data) -> Path:
    path = repo.root / "ledger.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


def _e(n: int, url: str | None = None, card: dict | None = None) -> dict:
    """A ledger entry; ``card`` supplies the current asset URL."""
    return {"count": n, "asset_url": url if url is not None else card["asset_url"],
            "last_charged": _CHARGED}


def _record(repo: Repo, ledger: Path, ids: list[str], failed: list[str] | None = None,
            failed_raw: str | None = None, absent: bool = False) -> int:
    """Record pass; by default every worklist card counts as failed."""
    wl = repo.root / "wl.txt"
    wl.write_text("".join(f"{i}\n" for i in ids))
    fin = repo.root / "failed.json"
    if absent:
        fin.unlink(missing_ok=True)
    else:
        fin.write_text(failed_raw if failed_raw is not None
                       else json.dumps({"failed": ids if failed is None else failed}))
    return backlog.main([
        "--record", "--worklist", str(wl), "--registry", str(repo.registry),
        "--snapshots-dir", str(repo.snaps), "--last-known-sha", str(repo.last_known),
        "--ledger", str(ledger), "--failed-in", str(fin), "--now", _CHARGED,
    ])


def _setup(repo: Repo, *cards: dict) -> None:
    repo.snapshot(CUR, list(cards))
    repo.diff(CUR, [c["card_id"] for c in cards])


def test_a_card_at_the_cap_is_quarantined_and_warned(repo, capsys):
    a, b = _card(1), _card(2)
    _setup(repo, a, b)
    ledger = _ledger(repo, {a["card_id"]: _e(3, card=a), b["card_id"]: _e(2, card=b)})
    assert repo.run("--ledger", str(ledger), "--now", _NOW) == 0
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
    ledger = _ledger(repo, {a["card_id"]: _e(1, card=a), b["card_id"]: _e(2, card=b), d: _e(2, "u")})
    assert _record(repo, ledger, [a["card_id"], b["card_id"]]) == 0
    out = capsys.readouterr().out
    assert "failed=1" in out and "recovered=1" in out and "dropped=0" in out
    saved = json.loads(ledger.read_text())
    assert saved == {a["card_id"]: _e(2, card=a), d: _e(2, "u")}
    assert ledger.read_text().endswith("\n")


def test_a_missing_ledger_is_empty(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    assert repo.run("--ledger", str(repo.root / "none.json"), "--now", _NOW) == 0
    assert repo.listed() == [a["card_id"]]
    ledger = repo.root / "none.json"
    assert _record(repo, ledger, [a["card_id"]]) == 0
    assert json.loads(ledger.read_text()) == {a["card_id"]: _e(1, card=a)}


@pytest.mark.parametrize("bad", [
    "{not json", "[]", '{"x": 2}', '{"x": -1}', '{"x": true}', '{"x": "2"}',
    '{"x": {"count": -1, "asset_url": "u"}}', '{"x": {"count": 1}}',
    '{"x": {"count": 1.5, "asset_url": "u"}}', '{"x": {"count": 1, "asset_url": 3}}',
    '{"x": {"count": 1, "asset_url": "u"}}',
])
@pytest.mark.parametrize("mode", ["list", "record"])
def test_a_malformed_ledger_exits_2_cleanly(repo, capsys, bad, mode):
    a = _card(1)
    _setup(repo, a)
    ledger = _ledger(repo, bad)
    rc = repo.run("--ledger", str(ledger), "--now", _NOW) if mode == "list" else _record(repo, ledger, [a["card_id"]])
    assert rc == 2
    err = capsys.readouterr().err
    assert "ERROR" in err and "Traceback" not in err


def test_a_hostile_card_id_cannot_inject_a_workflow_command(repo, capsys):
    _setup(repo, _card(1))
    evil = "x%0A::set-env name=A,value=1\r\n::error::pwn"
    ledger = _ledger(repo, {evil: _e(5, "u")})
    from _r2_ledger import warning_line
    line = warning_line(evil, 5)
    assert len(line.splitlines()) == 1 and line.startswith("::warning::")
    body = line[len("::warning::"):]
    assert not any(ch in body for ch in ":,\r\n")
    assert repo.run("--ledger", str(ledger), "--now", _NOW) == 0
    cap = capsys.readouterr()
    assert not [ln for ln in (cap.out + cap.err).splitlines() if "set-env" in ln and ln.startswith("::")]


def test_three_failed_records_then_the_listing_excludes_the_card(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    ledger = repo.root / "ledger.json"
    for _ in range(3):
        assert _record(repo, ledger, [a["card_id"]]) == 0
    capsys.readouterr()
    assert repo.run("--ledger", str(ledger), "--now", _NOW) == 0
    out = capsys.readouterr().out
    assert "count=0" in out and "quarantined=1" in out and repo.listed() == []


def _saved(ledger: Path) -> dict:
    return json.loads(ledger.read_text())


def test_only_failed_worklist_cards_are_charged_others_keep_their_counts(repo, capsys):
    a, b, c = _card(1), _card(2), _card(3)
    _setup(repo, a, b, c)
    ledger = _ledger(repo, {b["card_id"]: _e(1, card=b), c["card_id"]: _e(2, card=c)})
    ids = [a["card_id"], b["card_id"], c["card_id"]]
    assert _record(repo, ledger, ids, failed=[a["card_id"]]) == 0
    assert _saved(ledger) == {
        a["card_id"]: _e(1, card=a), b["card_id"]: _e(1, card=b), c["card_id"]: _e(2, card=c),
    }
    assert "failed=1" in capsys.readouterr().out


def test_an_absent_failed_in_file_leaves_the_ledger_byte_identical(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    ledger = _ledger(repo, {a["card_id"]: _e(2, card=a)})
    before = ledger.read_bytes()
    assert _record(repo, ledger, [a["card_id"]], absent=True) == 0
    assert ledger.read_bytes() == before
    assert "record: skipped (the archive run processed no cards)" in capsys.readouterr().out


@pytest.mark.parametrize("bad", ["{nope", "[]", '{"failed": "x"}', '{"failed": [1]}', "{}"])
def test_a_malformed_failed_in_file_exits_2_cleanly(repo, capsys, bad):
    a = _card(1)
    _setup(repo, a)
    ledger = _ledger(repo, {})
    assert _record(repo, ledger, [a["card_id"]], failed_raw=bad) == 2
    err = capsys.readouterr().err
    assert "ERROR" in err and "Traceback" not in err


def test_the_old_int_shaped_ledger_is_refused(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    ledger = _ledger(repo, {a["card_id"]: 2})
    assert _record(repo, ledger, [a["card_id"]]) == 2
    assert repo.run("--ledger", str(ledger), "--now", _NOW) == 2
    assert "ERROR" in capsys.readouterr().err


def test_a_refused_host_card_is_never_charged_or_quarantined(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    ledger = repo.root / "ledger.json"
    for _ in range(4):  # the archive run lists no failed card for a refused host
        assert _record(repo, ledger, [a["card_id"]], failed=[]) == 0
        assert not ledger.is_file() or a["card_id"] not in _saved(ledger)
        assert repo.run("--ledger", str(ledger), "--now", _NOW) == 0
        assert repo.listed() == [a["card_id"]]


def test_a_count_for_a_replaced_asset_does_not_quarantine(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    ledger = _ledger(repo, {a["card_id"]: _e(3, "https://www.war.gov/medialink/ufo/old.pdf")})
    assert repo.run("--ledger", str(ledger), "--now", _NOW) == 0
    assert repo.listed() == [a["card_id"]]
    out = capsys.readouterr().out
    assert "count=1" in out and "quarantined=0" in out
    assert _record(repo, ledger, [a["card_id"]]) == 0  # the next charge resets the entry
    assert _saved(ledger) == {a["card_id"]: _e(1, card=a)}


def test_record_removes_the_entry_of_an_off_worklist_card_that_now_has_a_row(repo, capsys):
    a, b = _card(1), _card(2)
    _setup(repo, a, b)
    repo.rows(b)
    ledger = _ledger(repo, {b["card_id"]: _e(2, card=b)})
    assert _record(repo, ledger, [a["card_id"]]) == 0
    assert _saved(ledger) == {a["card_id"]: _e(1, card=a)}
    assert "recovered=0" in capsys.readouterr().out


def test_a_worklist_card_gone_from_the_manifest_is_dropped_not_recovered(repo, capsys):
    a = _card(1)
    _setup(repo, a)
    gone = "e" * 16
    ledger = _ledger(repo, {gone: _e(2, "u")})
    assert _record(repo, ledger, [gone]) == 0
    out = capsys.readouterr().out
    assert "dropped=1" in out and "recovered=0" in out and "failed=0" in out
    assert _saved(ledger) == {}
