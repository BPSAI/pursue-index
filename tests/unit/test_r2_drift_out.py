"""``--drift-out PATH`` writes this run's drift triples to a file and changes nothing else."""

from __future__ import annotations

import pytest

from tests.unit.r2_verify_harness import NEW_BODY, OLD_BODY, World, sha


@pytest.fixture
def w(tmp_path, monkeypatch) -> World:
    return World(tmp_path, monkeypatch)


def _drifted(w: World, n: int) -> str:
    # HEAD reports a different size, so the run fetches; bytes differ from the prior row.
    cid = w.add_card(n, prior=OLD_BODY, body=NEW_BODY, head_matches_prior=False)
    w.head[w.cards[-1]["asset_url"]] = (len(NEW_BODY), '"e2"')
    return cid


def _mixed(w: World) -> list[str]:
    """Two drifted cards around an unchanged one and a net-new one."""
    first = _drifted(w, 1)
    w.add_card(2, prior=OLD_BODY, body=OLD_BODY)  # HEAD matches: skipped
    w.add_card(3, body=NEW_BODY)  # no prior row: net-new, not drift
    second = _drifted(w, 4)
    return [first, second]


def _run(w: World, *args: str) -> int:
    """``main``'s exit code, also when argument parsing exits."""
    try:
        return w.run(*args)
    except SystemExit as exc:
        return int(exc.code or 0)


def _read(path) -> str:
    assert path.exists(), f"{path.name} was not written"
    return path.read_text()


def _without_times(rows: list[dict]) -> list[dict]:
    return [{k: v for k, v in r.items() if k != "fetched_at"} for r in rows]


def test_the_file_holds_exactly_the_drift_triples_in_order(w, tmp_path):
    first, second = _mixed(w)
    out = tmp_path / "drift.txt"
    _run(w, "--drift-out", str(out))
    expected = "".join(
        f"{cid} {sha(OLD_BODY)} {sha(NEW_BODY)}\n" for cid in (first, second)
    )
    assert _read(out) == expected


def test_no_drift_writes_an_empty_file(w, tmp_path):
    w.add_card(1, prior=OLD_BODY, body=OLD_BODY)
    w.add_card(2, body=NEW_BODY)
    out = tmp_path / "drift.txt"
    _run(w, "--drift-out", str(out))
    assert _read(out) == ""


def test_the_file_is_written_alongside_fail_on_drift(w, tmp_path):
    cid = _drifted(w, 1)
    out = tmp_path / "drift.txt"
    rc = _run(w, "--drift-out", str(out), "--fail-on-drift", "--dispositions", str(w.dispositions))
    assert rc == 1
    assert _read(out) == f"{cid} {sha(OLD_BODY)} {sha(NEW_BODY)}\n"


@pytest.mark.parametrize("extra", [(), ("--fail-on-drift",)])
def test_the_flag_leaves_exit_code_rows_and_output_unchanged(tmp_path, monkeypatch, capsys, extra):
    results = []
    for name, flag in (("plain", ()), ("with", ("--drift-out", str(tmp_path / "d.txt")))):
        sub = tmp_path / name
        sub.mkdir()
        w = World(sub, monkeypatch)
        _mixed(w)
        disp = ("--dispositions", str(w.dispositions)) if extra else ()
        rc = _run(w, *flag, *extra, *disp)
        captured = capsys.readouterr()
        out = captured.out.replace(str(sub), "<tmp>")
        err = captured.err.replace(str(sub), "<tmp>")
        results.append((rc, _without_times(w.registry_rows()), out, err))
    assert results[0] == results[1]
    assert (tmp_path / "d.txt").exists()
