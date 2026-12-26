"""``scripts/r2_archive_backlog.py``: tranche cards still lacking a registry row (poll retry)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import r2_archive_backlog as backlog  # noqa: E402

CUR = "cd" * 32
OLD = "ef" * 32


def _card(n: int, asset_type: str = "PDF", ext: str = "pdf", url: bool = True) -> dict:
    return {
        "card_id": f"{n:016x}", "title": f"t{n}", "asset_type": asset_type, "agency": "A",
        "asset_url": f"https://www.war.gov/medialink/ufo/c{n}.{ext}" if url else None,
        "asset_filename": f"c{n}.{ext}",
    }


def _row(card: dict) -> dict:
    return {
        "card_id": card["card_id"], "asset_url": card["asset_url"],
        "asset_filename": card["asset_filename"], "byte_sha256": "1" * 64, "byte_size": 3,
        "fetched_at": "2026-12-01T00:00:00+00:00",
    }


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.snaps = root / "snapshots"
        self.diffs = root / "tranche-diffs"
        self.registry = root / "registry.jsonl"
        self.last_known = root / "last-known-csv-sha.txt"
        self.worklist = root / "out" / "worklist.txt"
        for d in (self.snaps, self.diffs):
            d.mkdir()
        self.registry.write_text("")
        self.last_known.write_text(f"{CUR}  2026-12-11T22:04:57Z\n")

    def snapshot(self, sha: str, cards: list[dict], fetched_at: str = "2026-12-11T00:00:00Z"):
        body = {"source_url": "https://www.war.gov/x.csv", "fetched_at": fetched_at,
                "csv_sha256": sha, "cards": cards}
        (self.snaps / f"{sha}.json").write_text(json.dumps(body))

    def diff(self, sha: str, ids: list[str], bucket: str = "new_content") -> None:
        body = {"tranche_sha256": sha, bucket: [{"new_card_id": i} for i in ids]}
        (self.diffs / f"tranche-diff-{sha[:12]}.json").write_text(json.dumps(body))

    def rows(self, *cards: dict) -> None:
        self.registry.write_text("".join(json.dumps(_row(c)) + "\n" for c in cards))

    def run(self, *extra: str) -> int:
        return backlog.main([
            "--registry", str(self.registry), "--snapshots-dir", str(self.snaps),
            "--tranche-diffs-dir", str(self.diffs), "--last-known-sha", str(self.last_known),
            "--worklist-out", str(self.worklist), *extra,
        ])

    def listed(self) -> list[str]:
        return [ln for ln in self.worklist.read_text().splitlines() if ln and ln[0] != "#"]


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(tmp_path)


def test_a_tranche_pdf_without_a_registry_row_is_listed(repo, capsys):
    a, b = _card(1), _card(2)
    repo.snapshot(CUR, [a, b])
    repo.diff(CUR, [a["card_id"], b["card_id"]])
    repo.rows(b)
    assert repo.run() == 0
    assert repo.listed() == [a["card_id"]]
    out = capsys.readouterr().out
    assert "count=1" in out and f"manifest={repo.snaps / f'{CUR}.json'}" in out


def test_only_pdf_img_cards_with_a_url_in_the_current_listing_are_listed(repo):
    pdf, img, vid = _card(1), _card(2, "IMG", "jpg"), _card(3, "VID", "mp4")
    no_url, gone = _card(4, url=False), _card(5)
    repo.snapshot(CUR, [pdf, img, vid, no_url])
    repo.diff(CUR, [c["card_id"] for c in (pdf, img, vid, no_url)])
    repo.diff(OLD, [gone["card_id"]], bucket="restored_unknown")  # no longer listed upstream
    assert repo.run() == 0
    assert repo.listed() == sorted([pdf["card_id"], img["card_id"]])


def test_cards_no_tranche_diff_names_are_not_listed(repo):
    repo.snapshot(CUR, [_card(1)])
    assert repo.run() == 0
    assert repo.listed() == []


def test_an_empty_backlog_prints_count_zero(repo, capsys):
    a = _card(1)
    repo.snapshot(CUR, [a])
    repo.diff(CUR, [a["card_id"]])
    repo.rows(a)
    assert repo.run() == 0
    assert "count=0" in capsys.readouterr().out and repo.listed() == []


def test_without_a_snapshot_of_the_last_known_sha_the_newest_snapshot_is_used(repo, capsys):
    a = _card(1)
    repo.snapshot(OLD, [a], fetched_at="2026-12-20T00:00:00Z")
    repo.snapshot("aa" * 32, [], fetched_at="2026-01-01T00:00:00Z")
    repo.diff(OLD, [a["card_id"]])
    (repo.snaps / "index.json").write_text(json.dumps({"snapshots": [
        {"filename": f"{s}.json", "csv_sha256": s, "fetched_at": t}
        for s, t in ((OLD, "2026-12-20T00:00:00Z"), ("aa" * 32, "2026-01-01T00:00:00Z"))
    ]}))
    assert repo.run() == 0
    captured = capsys.readouterr()
    assert repo.listed() == [a["card_id"]] and "newest snapshot" in captured.err


def test_no_usable_snapshot_is_a_loud_error(repo, capsys):
    assert repo.run() == 1
    assert "snapshot" in capsys.readouterr().err


def test_a_row_in_any_given_registry_counts_as_present(repo):
    a, b = _card(1), _card(2)
    repo.snapshot(CUR, [a, b])
    repo.diff(CUR, [a["card_id"], b["card_id"]])
    repo.rows(a)  # main's registry has a; the branch's registry has b
    branch = repo.root / "branch-registry.jsonl"
    branch.write_text(json.dumps(_row(b)) + "\n")
    assert repo.run("--registry", str(branch)) == 0
    assert repo.listed() == []


# --- malformed input refuses cleanly ------------------------------------------------------


@pytest.mark.parametrize("content", ["", "  \n\t\n"])
def test_an_empty_last_known_file_takes_the_newest_snapshot_fallback(repo, capsys, content):
    a = _card(1)
    repo.snapshot(OLD, [a], fetched_at="2026-12-20T00:00:00Z")
    repo.diff(OLD, [a["card_id"]])
    (repo.snaps / "index.json").write_text(json.dumps({"snapshots": [
        {"filename": f"{OLD}.json", "csv_sha256": OLD, "fetched_at": "2026-12-20T00:00:00Z"},
    ]}))
    repo.last_known.write_text(content)
    assert repo.run() == 0
    assert repo.listed() == [a["card_id"]]
    assert "using the newest snapshot" in capsys.readouterr().err


def _one_error_line(capsys, name: str) -> None:
    err = capsys.readouterr().err
    lines = [ln for ln in err.splitlines() if "[r2-backlog] ERROR:" in ln]
    assert len(lines) == 1 and name in lines[0]
    assert "Traceback" not in err


def test_a_malformed_manifest_snapshot_is_refused_cleanly(repo, capsys):
    (repo.snaps / f"{CUR}.json").write_text('{"cards": "not-a-list"}')
    assert repo.run() == 1
    _one_error_line(capsys, f"{CUR}.json")


def test_a_malformed_tranche_diff_is_refused_cleanly(repo, capsys):
    repo.snapshot(CUR, [_card(1)])
    (repo.diffs / f"tranche-diff-{CUR[:12]}.json").write_text("{not json")
    assert repo.run() == 1
    _one_error_line(capsys, f"tranche-diff-{CUR[:12]}.json")


def test_a_tranche_diff_of_the_wrong_shape_is_refused_cleanly(repo, capsys):
    repo.snapshot(CUR, [_card(1)])
    (repo.diffs / f"tranche-diff-{CUR[:12]}.json").write_text("[1, 2]")
    assert repo.run() == 1
    _one_error_line(capsys, f"tranche-diff-{CUR[:12]}.json")


def test_a_malformed_registry_is_refused_cleanly(repo, capsys):
    repo.snapshot(CUR, [_card(1)])
    repo.registry.write_text("[1, 2]\n")
    assert repo.run() == 1
    _one_error_line(capsys, "registry.jsonl")
