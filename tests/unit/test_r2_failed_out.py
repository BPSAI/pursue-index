"""``--failed-out``: the cards a scoped archive run tried and failed (never a refused host)."""

from __future__ import annotations

import json

import pytest

from tests.unit.r2_verify_harness import NEW_BODY, World, card_id, url


@pytest.fixture
def w(tmp_path, monkeypatch) -> World:
    return World(tmp_path, monkeypatch)


def _worklist(w: World, *ids: str) -> str:
    path = w.tmp / "worklist.txt"
    path.write_text("".join(f"{i}\n" for i in ids))
    return str(path)


def test_no_file_when_the_run_exits_before_processing_cards(w, tmp_path):
    a = w.add_card(1)
    w.creds = False
    out = tmp_path / "failed.json"
    rc = w.run("--worklist", _worklist(w, a), "--require-credentials", "--failed-out", str(out))
    assert rc == 1 and not out.exists()


def test_a_fetch_failure_is_listed_and_a_refused_host_is_not(w, tmp_path, capsys):
    ok, bad_fetch, refused = w.add_card(1), w.add_card(2), w.add_card(3)
    del w.bodies[url(2)]  # the fetch raises
    w.cards[2]["asset_url"] = "https://evil.example.net/c3.pdf"
    w.bodies[w.cards[2]["asset_url"]] = NEW_BODY
    out = tmp_path / "failed.json"
    rc = w.run("--worklist", _worklist(w, ok, bad_fetch, refused), "--failed-out", str(out))
    assert rc != 0
    assert json.loads(out.read_text()) == {"failed": [bad_fetch]}
    assert "unlisted_host=1" in capsys.readouterr().out
    assert card_id(3) not in out.read_text()


def test_no_file_for_an_unscoped_or_dry_run(w, tmp_path):
    w.add_card(1)
    out = tmp_path / "failed.json"
    assert w.run("--failed-out", str(out)) == 0
    assert not out.exists()
    assert w.run("--worklist", _worklist(w, card_id(1)), "--dry-run", "--failed-out", str(out)) == 0
    assert not out.exists()
