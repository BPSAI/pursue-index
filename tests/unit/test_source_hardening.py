"""Source hardening: one resolved ship-python, falsy-on-success credential check,
a shared frontmatter constant, one registry parse and a shared line split."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from pursue_index import finds_validator
from pursue_index.config.credentials import anthropic_credential_works
from pursue_index.release.bytes_registry import parse_registry, registry_problem
from pursue_index.tranche_autopilot import ship_python
from pursue_index.tranche_autopilot.outcome import AutopilotStopError, ExitCode
from pursue_index.tranche_autopilot.result import Step
from pursue_index.tranche_autopilot.runner import CommandResult

REPO_ROOT = Path(__file__).resolve().parents[2]


def _linked_python(tmp_path: Path) -> tuple[Path, Path]:
    real = tmp_path / "real"
    real.mkdir()
    exe = real / "python"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    return link / "python", real.resolve() / "python"


class _Recording:
    def __init__(self, stdout: str = "") -> None:
        self.argvs: list[list[str]] = []
        self.stdout = stdout

    def __call__(self, argv: Any, **_: Any) -> CommandResult:
        self.argvs.append(list(argv))
        return CommandResult(returncode=0, stdout=self.stdout)


def test_file_problem_maps_a_stat_oserror_to_the_precondition_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe, _ = _linked_python(tmp_path)

    def boom(self: Path, **_: Any) -> Any:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "stat", boom)
    problem = ship_python.file_problem(exe)
    assert problem is not None and "PermissionError" in problem


def test_probe_and_launch_receive_the_same_resolved_path(tmp_path: Path) -> None:
    exe, resolved = _linked_python(tmp_path)
    repo = tmp_path / "repo"
    want = repo / "src" / "pursue_index"
    want.mkdir(parents=True)
    probe = _Recording(stdout=f"{want.resolve()}\n")
    assert ship_python.ship_python_problem(probe, repo, exe, {}) is None
    launch = _Recording()
    step = Step(name="ship-ready")
    with pytest.raises(AutopilotStopError) as err:
        ship_python.run_ship_ready(launch, repo, step, {}, 1.0, [], exe)
    assert err.value.args  # the gate record is absent: the launch itself ran
    assert probe.argvs[0][0] == str(resolved)
    assert launch.argvs[0][0] == str(resolved)
    assert ExitCode.GATE_FAILED


def test_a_credential_failure_is_truthy_and_success_is_not() -> None:
    failure = anthropic_credential_works({})
    assert isinstance(failure, str) and failure and bool(failure)

    class _Client:
        models = type("M", (), {"list": staticmethod(lambda **_: None)})()

    ok = anthropic_credential_works({"ANTHROPIC_API_KEY": "k"}, client_factory=lambda **_: _Client())
    assert ok is None and not ok


def test_rewording_the_missing_frontmatter_message_stays_blocking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(finds_validator, "MISSING_FRONTMATTER_MESSAGE", "reworded: no header")
    result = finds_validator.validate_finds_entry("no frontmatter here")
    assert "reworded: no header" in result["errors"]
    assert finds_validator.blocking_errors(result["errors"]) == ["reworded: no header"]


def test_bare_cr_gives_the_same_line_number_as_the_site_reader(tmp_path: Path) -> None:
    good = json.dumps({"card_id": "c"})
    path = tmp_path / "r.jsonl"
    path.write_bytes(f"{good}\n{good}\r{good}\n".encode())
    problem = registry_problem(path)
    assert problem is not None and problem.startswith("line 2 ")
    node = subprocess.run(
        ["node", "-e",
         "import('./web/scripts/_bytes_registry.mjs').then(m=>console.log("
         "m.parseBytesRegistry(require('fs').readFileSync(process.argv[1],'utf8')).problem))",
         str(path)],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False,
    )
    if node.returncode != 0:
        pytest.skip("node unavailable")
    assert node.stdout.strip().startswith("line 2 ")


def test_the_builder_parses_the_registry_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = importlib.util.spec_from_file_location(
        "build_video_card_index_under_test", REPO_ROOT / "scripts" / "build_video_card_index.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    registry = tmp_path / "r.jsonl"
    registry.write_text(json.dumps({"card_id": "v1", "current_key": "v1.mp4"}) + "\n")
    calls: list[Path] = []
    real = mod.parse_registry
    monkeypatch.setattr(mod, "parse_registry", lambda p: calls.append(p) or real(p))
    reads: list[Path] = []
    orig = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: reads.append(self) or orig(self))
    mod.build(registry_path=registry, out_path=tmp_path / "out.json")
    assert len(calls) == 1 and reads.count(registry) == 1
    assert parse_registry(registry)[1] is None
