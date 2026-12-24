"""Charged vs uncharged refusals, the daily probation retry, and a crash-safe ``--failed-out``."""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import r2_archive_backlog as backlog
from _address_check import NonPublicAddressError, UnresolvedHostError

from tests.unit.r2_verify_harness import World, card_id, url
from tests.unit.test_r2_archive_backlog import CUR, Repo, _card

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "poll-pursue.yml"


@pytest.fixture
def w(tmp_path, monkeypatch) -> World:
    (tmp_path / "w").mkdir()
    return World(tmp_path / "w", monkeypatch)


@pytest.fixture
def repo(tmp_path) -> Repo:
    (tmp_path / "r").mkdir()
    return Repo(tmp_path / "r")


def _entry(card: dict, count: int = 3, charged: datetime = T0) -> dict:
    return {"count": count, "asset_url": card["asset_url"], "last_charged": charged.isoformat()}


def _ledger(repo: Repo, data) -> Path:
    path = repo.root / "ledger.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


def _list(repo: Repo, ledger: Path, now: datetime, probation: Path | None = None) -> int:
    extra = ["--probation-out", str(probation)] if probation else []
    return repo.run("--ledger", str(ledger), "--now", now.isoformat(), *extra)


def _record(repo: Repo, ledger: Path, ids: list[str], failed_path: Path, now: datetime) -> int:
    wl = repo.root / "wl.txt"
    wl.write_text("".join(f"{i}\n" for i in ids))
    return backlog.main([
        "--record", "--worklist", str(wl), "--registry", str(repo.registry),
        "--snapshots-dir", str(repo.snaps), "--last-known-sha", str(repo.last_known),
        "--ledger", str(ledger), "--failed-in", str(failed_path), "--now", now.isoformat(),
    ])


def _worklist(w: World, *ids: str) -> str:
    path = w.tmp / "worklist.txt"
    path.write_text("".join(f"{i}\n" for i in ids))
    return str(path)


def _raising_fetch(w: World, monkeypatch, exc_for) -> None:
    import r2_archive_assets as r2

    def fetch(u, dest, **limits):
        for n in range(1, 10):
            if str(u) == url(n) and (exc := exc_for(n)) is not None:
                raise exc
        return w._fetch(u, dest, **limits)

    monkeypatch.setattr(r2, "fetch_asset", fetch)


def _refusal_of(call) -> Exception:
    try:
        call()
    except Exception as exc:
        return exc
    raise AssertionError("no refusal raised")


def _unresolved(monkeypatch):
    import _r2_hosts

    def boom(*_a, **_k):
        raise UnresolvedHostError("host 'x' could not be resolved")

    monkeypatch.setattr(_r2_hosts, "public_addresses", boom)
    return _r2_hosts.check_resolved("https://www.war.gov/a.pdf", frozenset({"www.war.gov"}))


def test_an_unresolved_host_is_listed_failed_and_charged(w, repo, tmp_path, monkeypatch):
    a = w.add_card(1)
    _raising_fetch(w, monkeypatch, lambda n: _refusal_of(lambda: _unresolved(monkeypatch)) if n == 1 else None)
    out = tmp_path / "failed.json"
    assert w.run("--worklist", _worklist(w, a), "--failed-out", str(out)) != 0
    assert json.loads(out.read_text()) == {"failed": [a]}
    card = _card(1)
    repo.snapshot(CUR, [card])
    repo.diff(CUR, [card["card_id"]])
    ledger = repo.root / "ledger.json"
    assert _record(repo, ledger, [a], out, T0) == 0
    assert json.loads(ledger.read_text())[a] == _entry(card, 1)


def _redirect_http():
    from _r2_hosts import check_hop
    return lambda: check_hop(url(2), "http://www.war.gov/c2.pdf")


def _redirect_port():
    from _r2_hosts import check_hop
    return lambda: check_hop(url(2), "https://www.war.gov:8443/c2.pdf")


def _non_public(monkeypatch):
    import _r2_hosts

    def refuse(*_a, **_k):
        raise NonPublicAddressError("resolves to a non-public address")

    monkeypatch.setattr(_r2_hosts, "public_addresses", refuse)
    return lambda: _r2_hosts.check_resolved("https://www.war.gov/a.pdf", frozenset({"www.war.gov"}))


@pytest.mark.parametrize("site", ["http", "port", "address", "unparseable"])
def test_every_refusal_but_an_unapproved_host_is_charged(w, tmp_path, monkeypatch, site):
    from _r2_hosts import check_hop

    ok, bad = w.add_card(1), w.add_card(2)
    call = {
        "http": _redirect_http(), "port": _redirect_port(), "address": _non_public(monkeypatch),
        "unparseable": lambda: check_hop(url(2), "https://user@www.war.gov/c2.pdf"),
    }[site]
    _raising_fetch(w, monkeypatch, lambda n: _refusal_of(call) if n == 2 else None)
    out = tmp_path / "failed.json"
    assert w.run("--worklist", _worklist(w, ok, bad), "--failed-out", str(out)) != 0
    assert json.loads(out.read_text()) == {"failed": [bad]}


def test_an_unapproved_redirect_or_manifest_host_is_not_charged_and_fails_the_run(w, tmp_path, monkeypatch):
    from _r2_hosts import check_host

    ok, redirected, listed = w.add_card(1), w.add_card(2), w.add_card(3)
    w.cards[2]["asset_url"] = "https://evil.example.net/c3.pdf"
    w.bodies[w.cards[2]["asset_url"]] = b"x"
    _raising_fetch(w, monkeypatch, lambda n: _refusal_of(
        lambda: check_host("https://evil.example.net/c2.pdf", frozenset({"www.war.gov"}))) if n == 2 else None)
    out = tmp_path / "failed.json"
    rc = w.run("--worklist", _worklist(w, ok, redirected, listed), "--failed-out", str(out))
    assert rc != 0
    assert json.loads(out.read_text()) == {"failed": []}


def test_the_summary_counts_refused_hosts_first_and_redirect(w, tmp_path, monkeypatch, capsys):
    from _r2_hosts import check_host

    w.add_card(1), w.add_card(2), w.add_card(3)
    w.cards[2]["asset_url"] = "https://evil.example.net/c3.pdf"
    _raising_fetch(w, monkeypatch, lambda n: _refusal_of(
        lambda: check_host("https://evil.example.net/c2.pdf", frozenset({"www.war.gov"}))) if n == 2 else None)
    assert w.run("--worklist", _worklist(w, card_id(1), card_id(2), card_id(3))) != 0
    out = capsys.readouterr().out
    assert "refused=2" in out and "unlisted_host=1" in out


def test_an_outage_heals_within_a_day(repo, tmp_path, capsys):
    a = _card(1)
    repo.snapshot(CUR, [a])
    repo.diff(CUR, [a["card_id"]])
    ledger = _ledger(repo, {a["card_id"]: _entry(a)})
    prob = repo.root / "prob.txt"
    assert _list(repo, ledger, T0 + timedelta(hours=23), prob) == 0
    out = capsys.readouterr().out
    assert repo.listed() == [] and prob.read_text() == "" and "probation=0" in out
    assert _list(repo, ledger, T0 + timedelta(hours=24), prob) == 0
    out = capsys.readouterr().out
    assert repo.listed() == [a["card_id"]] and prob.read_text().split() == [a["card_id"]]
    assert "count=1" in out and "probation=1" in out
    repo.rows(a)  # the retry archived it
    failed = repo.root / "failed.json"
    failed.write_text(json.dumps({"failed": []}))
    assert _record(repo, ledger, [a["card_id"]], failed, T0 + timedelta(hours=24)) == 0
    assert json.loads(ledger.read_text()) == {}


def _run_probation(w, tmp_path, ids, probation_ids, *extra):
    prob = tmp_path / "prob.txt"
    prob.write_text("".join(f"{i}\n" for i in probation_ids))
    out = tmp_path / "failed.json"
    rc = w.run("--worklist", _worklist(w, *ids), "--probation", str(prob), "--failed-out", str(out), *extra)
    return rc, out


def test_a_permanent_404_stays_quarantined_with_a_daily_warning(w, repo, tmp_path, capsys):
    a = w.add_card(1)
    del w.bodies[url(1)]  # the fetch fails every time
    card = _card(1)
    repo.snapshot(CUR, [card])
    repo.diff(CUR, [a])
    ledger = _ledger(repo, {a: _entry(card, 3)})
    due = T0 + timedelta(hours=25)
    rc, out = _run_probation(w, tmp_path, [a], [a])
    assert rc == 0
    warns = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("::warning::")]
    assert len(warns) == 1 and a in warns[0]
    assert json.loads(out.read_text()) == {"failed": [a]}
    assert _record(repo, ledger, [a], out, due) == 0
    assert json.loads(ledger.read_text())[a] == _entry(card, 4, due)
    assert _list(repo, ledger, due + timedelta(hours=1)) == 0
    assert repo.listed() == []


def test_a_probation_failure_beside_an_ordinary_failure_still_exits_1(w, tmp_path):
    p, o = w.add_card(1), w.add_card(2)
    del w.bodies[url(1)], w.bodies[url(2)]
    rc, _out = _run_probation(w, tmp_path, [p, o], [p])
    assert rc == 1


def test_a_crash_still_leaves_the_failed_out_file_and_propagates(w, tmp_path, monkeypatch):
    import r2_archive_assets as r2

    a, b, c = w.add_card(1), w.add_card(2), w.add_card(3)
    del w.bodies[url(1)]
    orig = w._head

    def head(u, *args, **kw):
        if str(u) == url(3):
            raise RuntimeError("boom")
        return orig(u, *args, **kw)

    monkeypatch.setattr(r2, "head_asset", head)
    out = tmp_path / "failed.json"
    with pytest.raises(RuntimeError):
        w.run("--worklist", _worklist(w, a, b, c), "--failed-out", str(out))
    assert json.loads(out.read_text()) == {"failed": [a]}


@pytest.mark.parametrize("bad", [
    {"count": 3, "asset_url": "u"},
    {"count": 3, "asset_url": "u", "last_charged": "yesterday"},
    {"count": 3, "asset_url": "u", "last_charged": 5},
])
@pytest.mark.parametrize("mode", ["list", "record"])
def test_a_ledger_entry_without_a_usable_last_charged_exits_2(repo, capsys, bad, mode):
    a = _card(1)
    repo.snapshot(CUR, [a])
    repo.diff(CUR, [a["card_id"]])
    ledger = _ledger(repo, {a["card_id"]: bad})
    if mode == "list":
        rc = _list(repo, ledger, T0)
    else:
        failed = repo.root / "f.json"
        failed.write_text(json.dumps({"failed": []}))
        rc = _record(repo, ledger, [a["card_id"]], failed, T0)
    assert rc == 2
    err = capsys.readouterr().err
    assert "ERROR" in err and "Traceback" not in err


def test_a_missing_probation_file_exits_2_cleanly(w, tmp_path, capsys):
    w.add_card(1)
    with pytest.raises(SystemExit) as exc:
        w.run("--worklist", _worklist(w, card_id(1)), "--probation", str(tmp_path / "nope.txt"))
    assert exc.value.code == 2
    assert "Traceback" not in capsys.readouterr().err


def _steps() -> list[dict]:
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]["poll"]["steps"]


def test_the_listing_and_retry_steps_share_the_probation_path() -> None:
    by_id = {s.get("id"): s for s in _steps()}
    listing = re.search(r'--probation-out ("[^"]+")', by_id["r2_backlog"]["run"])
    retry = re.search(r'--probation ("[^"]+")', by_id["r2_retry"]["run"])
    assert listing and retry and listing[1] == retry[1]
