"""Two live vision runs never share an output folder.

Each would see the same items as undescribed and pay for them twice, and one
would write over the other's pages.
"""

from __future__ import annotations

import fcntl
import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

import pursue_index
from pursue_index.cli.commands import app
from tests.unit.test_vision_cli import _examination, _img_card, _patch_seams, _write_manifest
from tests.unit.test_vision_redescribe import _write_sidecar

CARD = "a1a1a1a1a1a1a1a1"
LOCK = ".vision-run.lock"
CAPPED = ["--budget-usd", "5", "--confirm-live"]


def _is_locked(out: Path) -> bool:
    with (out / LOCK).open() as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


class _Cli:
    """``pursue vision run`` over one image card, with the paid call faked."""

    def __init__(self, tmp_path: Path) -> None:
        self.out = tmp_path / "o"
        self.manifest = tmp_path / "m.json"
        self.worklist = tmp_path / "wl.txt"
        self.locked_during_call: list[bool] = []
        self.error: BaseException | None = None

    def examine(self, item, **_kw) -> dict:
        self.locked_during_call.append(_is_locked(self.out))
        if self.error is not None:
            raise self.error
        return _examination(item)

    def __call__(self, *flags: str):
        self.locked_during_call.clear()
        return CliRunner().invoke(
            app, ["vision", "run", "--manifest", str(self.manifest), "--out", str(self.out), *flags]
        )


@pytest.fixture
def cli(tmp_path: Path, monkeypatch) -> _Cli:
    made = _Cli(tmp_path)
    _patch_seams(monkeypatch, made.examine)
    _write_manifest(made.manifest, [_img_card(CARD)])
    made.worklist.write_text(f"# tranche: {'0' * 64}\n{CARD}\n")
    return made


def _live_paths(cli: _Cli) -> dict[str, list[str]]:
    return {
        "live": ["--live", *CAPPED],
        "run": ["--run"],
        "smoke": ["--live-smoke", CARD],
        "redescribe": ["--redescribe", "--worklist", str(cli.worklist), *CAPPED],
    }


@pytest.mark.parametrize("path", ["live", "run", "smoke", "redescribe"])
def test_a_second_run_stops_before_any_call(cli: _Cli, path: str, monkeypatch) -> None:
    if path == "redescribe":
        _ready_to_redescribe(cli, monkeypatch)
    cli.out.mkdir(exist_ok=True)
    before = {p.name: p.read_bytes() for p in cli.out.glob("*.json")}
    with (cli.out / LOCK).open("w") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX)
        holder.write("4242\n")
        holder.flush()
        result = cli(*_live_paths(cli)[path])
    assert cli.locked_during_call == []
    assert result.exit_code == 1, result.output
    output = result.output.replace("\n", "")
    assert LOCK in output and "pid 4242" in output
    assert {p.name: p.read_bytes() for p in cli.out.glob("*.json")} == before


def _ready_to_redescribe(cli: _Cli, monkeypatch) -> None:
    """Give the card a sidecar to supersede and an image to read."""
    from pursue_index.vision import redescribe

    _write_sidecar(cli.out, CARD)
    monkeypatch.setattr(redescribe, "resolve_img_path", lambda *_a: (cli.manifest, ""))


@pytest.mark.parametrize("path", ["live", "run", "smoke", "redescribe"])
def test_the_lock_is_held_during_the_calls_and_released_after(
    cli: _Cli, path: str, monkeypatch
) -> None:
    if path == "redescribe":
        _ready_to_redescribe(cli, monkeypatch)
    result = cli(*_live_paths(cli)[path])
    assert result.exit_code == 0, result.output
    assert cli.locked_during_call and all(cli.locked_during_call)
    assert not _is_locked(cli.out)


def test_the_lock_is_released_after_an_exception(cli: _Cli) -> None:
    cli.error = KeyboardInterrupt()
    assert cli("--live", *CAPPED).exit_code != 0
    assert cli.locked_during_call == [True]
    assert not _is_locked(cli.out)
    cli.error = None
    assert cli("--live", *CAPPED).exit_code == 0


def test_the_lock_file_names_the_running_process(cli: _Cli, monkeypatch) -> None:
    seen: list[str] = []

    def examine(item, **_kw) -> dict:
        seen.append((cli.out / LOCK).read_text().strip())
        return _examination(item)

    _patch_seams(monkeypatch, examine)
    cli("--live", *CAPPED)
    assert seen == [str(os.getpid())]


def test_a_process_that_died_holding_the_lock_does_not_block(cli: _Cli) -> None:
    died = (
        "import os, sys; from pathlib import Path;"
        "from pursue_index.vision.run_lock import run_lock;"
        "run_lock(Path(sys.argv[1])).__enter__(); os._exit(7)"
    )
    src = Path(pursue_index.__file__).resolve().parents[1]
    done = subprocess.run(
        [sys.executable, "-B", "-c", died, str(cli.out)],
        env={**os.environ, "PYTHONPATH": str(src)}, timeout=60,
    )
    assert done.returncode == 7
    assert (cli.out / LOCK).read_text().strip()  # its pid is still there
    assert cli("--live", *CAPPED).exit_code == 0


def test_a_lock_that_cannot_be_taken_stops_the_run(cli: _Cli, tmp_path: Path) -> None:
    """A symlink in its place is not followed, so nothing else is written over."""
    other = tmp_path / "other"
    other.write_text("keep")
    cli.out.mkdir()
    (cli.out / LOCK).symlink_to(other)
    result = cli("--live", *CAPPED)
    assert (result.exit_code, cli.locked_during_call) == (1, [])
    assert LOCK in result.output.replace("\n", "")
    assert other.read_text() == "keep"


def test_the_preview_needs_no_lock(cli: _Cli) -> None:
    cli()
    assert not cli.out.exists()
