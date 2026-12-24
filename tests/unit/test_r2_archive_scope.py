"""``--worklist`` / ``--tranche`` scope ``r2_archive_assets.py`` to named cards (d003 retry)."""

from __future__ import annotations

import json

import pytest

from tests.unit.r2_verify_harness import World, card_id, url

TRANCHE_SHA = "ab" * 32


@pytest.fixture
def w(tmp_path, monkeypatch) -> World:
    world = World(tmp_path, monkeypatch)
    return world


def _worklist(w: World, *lines: str) -> str:
    path = w.tmp / "worklist.txt"
    path.write_text("\n".join(lines) + "\n")
    return str(path)


def test_worklist_processes_only_the_listed_cards(w, capsys):
    a, b = w.add_card(1), w.add_card(2)
    w.add_card(3)
    wl = _worklist(w, "# retry", "", a, f"  {b}  ")
    assert w.run("--worklist", wl, "--require-credentials") == 0
    assert sorted(w.fetched) == sorted([url(1), url(2)])
    assert "scope: 2 card" in capsys.readouterr().out


def test_an_unknown_worklist_card_id_fails_loudly_before_any_fetch(w, capsys):
    a = w.add_card(1)
    wl = _worklist(w, a, card_id(99))
    assert w.run("--worklist", wl) != 0
    assert w.fetched == [] and w.headed == []
    assert card_id(99) in capsys.readouterr().err


def test_worklist_intersects_with_asset_types(w):
    a = w.add_card(1)
    v = w.add_card(2, "VID", ext="mp4")
    assert w.run("--worklist", _worklist(w, a, v), "--asset-types", "PDF") == 0
    assert w.fetched == [url(1)]


@pytest.mark.parametrize(
    "extra",
    [
        ["--worklist", "x.txt", "--tranche", "abcdefabcdef"],
        ["--worklist", "x.txt", "--full-hash", "--max-bytes-per-run", "10"],
        ["--tranche", "abcdefabcdef", "--full-hash", "--max-bytes-per-run", "10"],
        ["--tranche", "not-a-sha"],
    ],
)
def test_scope_flag_combinations_are_refused(w, extra):
    with pytest.raises(SystemExit) as exc:
        w.run(*extra)
    assert exc.value.code != 0


def _write_diff(w: World, **buckets) -> None:
    diffs = w.tmp / "tranche-diffs"
    diffs.mkdir(exist_ok=True)
    body = {"tranche_sha256": TRANCHE_SHA, **buckets}
    (diffs / f"tranche-diff-{TRANCHE_SHA[:12]}.json").write_text(json.dumps(body))


def _tranche_args(w: World) -> list[str]:
    return ["--tranche", TRANCHE_SHA[:12], "--tranche-diffs-dir", str(w.tmp / "tranche-diffs")]


def test_tranche_scope_reads_new_content_and_restored_and_rename_ids(w):
    ids = [w.add_card(n) for n in range(1, 6)]
    _write_diff(
        w,
        new_content=[{"new_card_id": ids[0]}],
        restored_modified=[{"new_card_id": ids[1]}],
        restored_unknown=[{"new_card_id": ids[2]}],
        renames_confirmed=[{"new_card_id": ids[3], "old_card_id": card_id(77)}],
    )
    assert w.run(*_tranche_args(w)) == 0
    assert sorted(w.fetched) == sorted(url(n) for n in range(1, 5))


def test_a_missing_tranche_diff_is_a_loud_error(w, capsys):
    w.add_card(1)
    assert w.run(*_tranche_args(w)) != 0
    assert "no tranche diff" in capsys.readouterr().err
    assert w.fetched == []


def test_tranche_without_manifest_reads_the_tranche_snapshot(w):
    ids = [w.add_card(1), w.add_card(2)]
    _write_diff(w, new_content=[{"new_card_id": i} for i in ids])
    w.write()
    snaps = w.tmp / "snapshots"
    snaps.mkdir()
    (snaps / f"{TRANCHE_SHA}.json").write_text(w.manifest.read_text())
    w.manifest.write_text(w.manifest.read_text().replace(ids[0], card_id(50)))  # latest lacks it
    from r2_archive_assets import main

    rc = main(["--registry", str(w.registry), "--snapshots-dir", str(snaps), *_tranche_args(w)])
    assert rc == 0 and sorted(w.fetched) == [url(1), url(2)]


def test_a_scoped_run_without_credentials_fails(w, capsys):
    a = w.add_card(1)
    w.creds = False
    assert w.run("--worklist", _worklist(w, a)) == 1
    assert "credentials" in capsys.readouterr().err.lower()


def test_require_credentials_fails_an_unscoped_run_without_them(w, capsys):
    w.add_card(1)
    w.creds = False
    assert w.run() == 0  # the unscoped default still warns and skips
    assert w.run("--require-credentials") == 1


def test_a_scoped_dry_run_lists_the_scope_and_makes_no_request(w, capsys):
    a, b = w.add_card(1), w.add_card(2, "IMG", ext="jpg")
    w.creds = False
    assert w.run("--worklist", _worklist(w, a, b), "--asset-types", "PDF", "--dry-run") == 0
    out = capsys.readouterr().out
    assert w.fetched == [] and w.headed == []
    assert f"DRY-RUN scoped {a}" in out and b not in out.split("scope:")[1]


@pytest.mark.parametrize(
    ("scoped", "dry_run", "fail", "expected"),
    [(True, False, 2, 1), (True, True, 2, 0), (False, False, 2, 0), (True, False, 0, 0)],
)
def test_scoped_failure_outcome(monkeypatch, scoped, dry_run, fail, expected):
    import argparse

    import r2_archive_assets as mod

    monkeypatch.setattr(mod, "is_scoped", lambda _args: scoped)
    args = argparse.Namespace(dry_run=dry_run)
    assert mod.scoped_failure_outcome(args, {"fail": fail}) == expected
