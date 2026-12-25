"""R2C1.7: no gate marker from an aborted run; a crash after the pointer PUT is run-wide; unlisted ends a streak."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


import _r2_card as r2_card

from tests.unit.r2_verify_harness import OLD_BODY, World, url


@pytest.fixture
def w(tmp_path, monkeypatch) -> World:
    return World(tmp_path, monkeypatch)


def _worklist(w: World, *ids: str) -> str:
    path = w.tmp / "worklist.txt"
    path.write_text("".join(f"{i}\n" for i in ids))
    return str(path)


def _crash_head(w, monkeypatch, exc_for):
    orig = w._head

    def head(u, *args, **kw):
        exc = exc_for(str(u))
        if exc is not None:
            raise exc
        return orig(u, *args, **kw)

    monkeypatch.setattr(r2_card, "head_asset", head)


def _gate(w) -> list[str]:
    return ["--fail-on-drift", "--dispositions", str(w.dispositions), "--run-record", str(w.record)]


def _marker(w) -> Path:
    return w.tmp / "drift-gate-passes.jsonl"


def test_a_breaker_stopped_gate_run_writes_no_pass_marker(w, monkeypatch):
    for n in (1, 2, 3, 4):
        w.add_card(n)
    _crash_head(w, monkeypatch, lambda u: RuntimeError("boom"))
    assert w.run(*_gate(w)) != 0
    assert not _marker(w).exists()


def test_a_run_wide_stopped_gate_run_writes_no_pass_marker(w, monkeypatch):
    w.add_card(1)
    err_cls = type("NoCredentialsError", (Exception,), {})
    _crash_head(w, monkeypatch, lambda u: err_cls("no creds"))
    assert w.run(*_gate(w)) != 0
    assert not _marker(w).exists()


def test_a_completed_passing_gate_run_still_writes_the_marker(w):
    w.add_card(1, prior=OLD_BODY, body=OLD_BODY)
    assert w.run(*_gate(w)) == 0
    assert len(_marker(w).read_text().splitlines()) == 1


def test_a_crash_after_the_pointer_put_stops_uncharged_and_names_the_card(w, tmp_path, monkeypatch, capsys):
    ids = [w.add_card(n) for n in (1, 2, 3)]
    puts: list[str] = []
    monkeypatch.setattr(r2_card, "put_archive_and_current", lambda c, b, a, cur, *x: puts.append(cur) or False)

    def boom(*_a, **_k):
        raise RuntimeError("registry write failed")

    monkeypatch.setattr(r2_card, "_record_or_dryrun", boom)
    out = tmp_path / "failed.json"
    assert w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out)) != 0
    assert json.loads(out.read_text()) == {"failed": []}
    assert url(2) not in w.fetched  # the run stopped at the first card
    assert puts == [f"{ids[0]}.pdf"]  # the pointer is not rolled back, nor retried
    o = capsys.readouterr().out
    assert "STOPPED" in o and ids[0] in o and "pointer" in o


def test_a_crash_before_the_put_is_still_charged_per_card(w, tmp_path, monkeypatch):
    ids = [w.add_card(n) for n in (1, 2, 3)]
    calls: list[str] = []

    def put(client, bucket, archive_key, current_key, *rest):
        calls.append(current_key)
        if current_key == f"{ids[1]}.pdf":
            raise RuntimeError("put failed")
        return False

    monkeypatch.setattr(r2_card, "put_archive_and_current", put)
    out = tmp_path / "failed.json"
    assert w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out)) != 0
    assert json.loads(out.read_text()) == {"failed": [ids[1]]}
    assert calls == [f"{i}.pdf" for i in ids]  # the card after the crash still ran


def test_crash_unlisted_crash_unlisted_crash_does_not_trip_the_breaker(w, tmp_path, monkeypatch, capsys):
    ids = [w.add_card(n) for n in range(1, 7)]
    for card in w.cards:
        if card["card_id"] in (ids[1], ids[3]):
            card["asset_url"] = f"https://rogue.example.org/{card['asset_filename']}"
    approved = tmp_path / "approved.json"
    approved.write_text(json.dumps({"comment": "c", "hosts": ["www.war.gov"]}))
    _crash_head(w, monkeypatch, lambda u: RuntimeError("boom") if u in (url(1), url(3), url(5), url(6)) else None)
    crashed = [ids[0], ids[2], ids[4], ids[5]]
    out = tmp_path / "failed.json"
    w.run("--worklist", _worklist(w, *ids), "--failed-out", str(out), "--approved-hosts", str(approved))
    assert "STOPPED" not in capsys.readouterr().out
    assert [i for i in json.loads(out.read_text())["failed"] if i in crashed] == crashed
