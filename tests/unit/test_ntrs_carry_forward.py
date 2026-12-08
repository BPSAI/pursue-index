"""NTRS results survive a manifest change for every card that did not change.

Only a new or changed card is searched again. The release rebuild carries the
results over offline; the networked search asks only for what is left.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from pursue_index import ntrs_carry, ntrs_source
from pursue_index.cli.provenance_cli import provenance_app
from pursue_index.ntrs_claims_load import resolve_ntrs_claims
from tests.support.ntrs_fakes import TODAY, Net, Resp, card, variant

LATER = date(2026, 12, 8)
EARLY = variant(distributionDate="2026-04-01T04:00:00.0000000+00:00")
KEPT = "a0a0a0a0a0a0a012"
NEW = "b0b0b0b0b0b0b012"
GEMINI = "NASA-UAP-D098, Gemini 7 Transcript, 1965"


def _manifest(root: Path, sha: str, *cards: dict[str, Any]) -> dict[str, Any]:
    manifest = {"cards": list(cards), "csv_sha256": sha * 64, "source_url": "https://example.test/m"}
    path = root / "data" / "manifests" / "latest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest))
    return manifest


def _stored(root: Path) -> dict[str, Any]:
    return json.loads((root / ntrs_source.OUTPUT_PATH).read_text())


def _searched(root: Path, *cards: dict[str, Any], reply: Any = EARLY) -> dict[str, Any]:
    """A repo whose NTRS results were made for manifest ``a``."""
    _manifest(root, "a", *cards)
    assert ntrs_source.run(root, Net(Resp(200, reply)).fetcher(), TODAY) == 0
    return _stored(root)


def test_a_manifest_change_that_keeps_a_card_keeps_its_result(tmp_path: Path) -> None:
    before = _searched(tmp_path, card())
    manifest = _manifest(tmp_path, "b", card(card_id=NEW, title=GEMINI), card())
    assert ntrs_carry.carry(tmp_path) == 0
    after = _stored(tmp_path)
    assert after["csv_sha256"] == "b" * 64
    assert after["searches"] == before["searches"]
    assert after["claims"] == before["claims"]
    assert after["fetch"] == before["fetch"]
    assert after["unsearched_row_count"] == 1
    outcome = resolve_ntrs_claims(tmp_path, manifest)
    assert outcome.applied and [c.row_key for c in outcome.claims] == [f"{KEPT}#0"]


def test_only_the_new_card_is_searched(tmp_path: Path) -> None:
    _searched(tmp_path, card())
    _manifest(tmp_path, "b", card(), card(card_id=NEW, title=GEMINI))
    net = Net()
    assert ntrs_source.run(tmp_path, net.fetcher(), LATER) == 0
    assert len(net.urls) == 1 and "Gemini" in net.urls[0]
    after = _stored(tmp_path)
    assert [(s["card_id"], s["searched_date"]) for s in after["searches"]] == [
        (KEPT, TODAY.isoformat()), (NEW, LATER.isoformat()),
    ]
    assert after["claim_count"] == 1
    assert after["unsearched_row_count"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"title": "NASA-UAP-D099, Apollo 12 Medical Debriefing Annex"},
        {"release_date": "3/1/2026"},
        {"asset_filename": "replaced.pdf"},
        {"card_id": NEW},
    ],
)
def test_a_changed_card_loses_its_result_and_is_searched_again(tmp_path: Path, change: dict[str, Any]) -> None:
    _searched(tmp_path, card())
    _manifest(tmp_path, "b", card(**change))
    assert ntrs_carry.carry(tmp_path) == 0
    assert _stored(tmp_path)["searches"] == _stored(tmp_path)["claims"] == []
    net = Net()
    assert ntrs_source.run(tmp_path, net.fetcher(), LATER) == 0
    assert len(net.urls) == 1


def test_a_video_that_was_replaced_is_a_changed_card(tmp_path: Path) -> None:
    video = {"asset_url": None, "asset_filename": None}
    _searched(tmp_path, card(**video, dvids_video_id="1001"))
    _manifest(tmp_path, "b", card(**video, dvids_video_id="1002"))
    assert ntrs_carry.carry(tmp_path) == 0
    assert _stored(tmp_path)["searches"] == []


def test_a_field_the_search_does_not_read_is_not_a_change(tmp_path: Path) -> None:
    before = _searched(tmp_path, card())
    described = card(release_date="5/8/26", description="This document was previously released.")
    _manifest(tmp_path, "b", described)
    assert ntrs_carry.carry(tmp_path) == 0
    assert _stored(tmp_path)["searches"] == before["searches"]


def test_a_result_follows_its_row_when_row_numbers_shift(tmp_path: Path) -> None:
    _searched(tmp_path, card(), card())
    inserted = card(title=GEMINI)
    _manifest(tmp_path, "b", inserted, card(), card())
    assert ntrs_carry.carry(tmp_path) == 0
    after = _stored(tmp_path)
    assert [s["row_key"] for s in after["searches"]] == [f"{KEPT}#1", f"{KEPT}#2"]
    assert [c["row_key"] for c in after["claims"]] == [f"{KEPT}#1", f"{KEPT}#2"]
    assert "search_shared_from" not in after["searches"][0]
    assert after["searches"][1]["search_shared_from"] == f"{KEPT}#1"


def test_a_row_without_a_card_id_takes_its_new_file_key(tmp_path: Path) -> None:
    _searched(tmp_path, card(card_id=""))
    _manifest(tmp_path, "b", card(card_id="", title=GEMINI, asset_filename="g.pdf"), card(card_id=""))
    assert ntrs_carry.carry(tmp_path) == 0
    after = _stored(tmp_path)
    for record in (after["searches"][0], after["claims"][0]):
        assert (record["card_id"], record["row_key"]) == ("no-card-id-1", "no-card-id-1#0")


def test_carrying_twice_changes_nothing(tmp_path: Path) -> None:
    _searched(tmp_path, card())
    _manifest(tmp_path, "b", card(), card(card_id=NEW, title=GEMINI))
    ntrs_carry.carry(tmp_path)
    once = (tmp_path / ntrs_source.OUTPUT_PATH).read_bytes()
    ntrs_carry.carry(tmp_path)
    assert (tmp_path / ntrs_source.OUTPUT_PATH).read_bytes() == once


# --- files written before a search recorded its card -------------------------


def _without_identity(root: Path) -> None:
    data = _stored(root)
    for search in data["searches"]:
        del search["card_identity"]
    del data["unsearched_row_count"]
    (root / ntrs_source.OUTPUT_PATH).write_text(json.dumps(data))


def test_an_older_file_for_this_manifest_gains_the_identity(tmp_path: Path) -> None:
    before = _searched(tmp_path, card())
    _without_identity(tmp_path)
    assert ntrs_carry.carry(tmp_path) == 0
    assert _stored(tmp_path) == before


def test_an_older_file_for_another_manifest_is_left_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _searched(tmp_path, card())
    _without_identity(tmp_path)
    before = (tmp_path / ntrs_source.OUTPUT_PATH).read_bytes()
    _manifest(tmp_path, "b", card())
    assert ntrs_carry.carry(tmp_path) == 0
    assert (tmp_path / ntrs_source.OUTPUT_PATH).read_bytes() == before
    assert "pursue provenance ntrs" in capsys.readouterr().out


def test_no_stored_file_is_not_an_error(tmp_path: Path) -> None:
    _manifest(tmp_path, "a", card())
    assert ntrs_carry.carry(tmp_path) == 0
    assert not (tmp_path / ntrs_source.OUTPUT_PATH).exists()


# --- asking for everything again ---------------------------------------------


def test_refresh_searches_every_card_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _searched(tmp_path, card())
    net = Net()
    monkeypatch.setenv("PURSUE_REPO_ROOT", str(tmp_path))
    monkeypatch.setattr(ntrs_source, "default_get", net.get)
    monkeypatch.setattr(ntrs_source, "load_ntrs_hosts", lambda root: frozenset({"ntrs.nasa.gov"}))
    monkeypatch.setattr("pursue_index.ntrs_fetch.time.sleep", lambda s: None)
    assert CliRunner().invoke(provenance_app, ["ntrs"]).exit_code == 0
    assert net.urls == []
    assert CliRunner().invoke(provenance_app, ["ntrs", "--refresh"]).exit_code == 0
    assert len(net.urls) == 1
    assert _stored(tmp_path)["claim_count"] == 0
