"""``run_gates.py --entry``: one surface entry's rows, so a caller can scope a call.

The autopilot makes one runner call per check step. ``--entry`` selects the
rows whose ``surfaces.<surface>`` names that entry, so only the storage-verify
call needs the storage credentials (least privilege). A ``make`` row runs
under the runner's own interpreter, so the ship-env guard checks the
interpreter the ``python`` rows run under, whoever started the runner.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_entry_under_test",
                                                  ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


rg = _load("run_gates")
gp = _load("_gate_plan")

_REGISTRY = """\
version: 1
checks:
  - id: store
    cmd: echo store
    class: block
    harm: broken
    decision: D-100-E7 row 1
    reason: store reason
    reads: [x]
    surfaces: {autopilot: storage-verify}
  - id: build
    cmd: echo build
    class: block
    harm: wrong
    decision: D-100-E7 row 9
    reason: build reason
    reads: [x]
    surfaces: {autopilot: ship-ready, ship-ready: build}
  - id: web
    cmd: echo web
    class: warn
    reason: web reason
    reads: [x]
    after: [build]
    surfaces: {autopilot: ship-ready, release-gate: 5c}
"""


@pytest.fixture
def registry_path(tmp_path: Path) -> Path:
    path = tmp_path / "checks.yaml"
    path.write_text(_REGISTRY, encoding="utf-8")
    return path


def test_entry_selects_only_the_rows_bound_to_it(registry_path: Path) -> None:
    reg = gp.load(registry_path)
    assert [r.id for g in gp.plan(reg, "autopilot", "all", entry="ship-ready")
            for r in g.rows] == ["build", "web"]
    assert [r.id for g in gp.plan(reg, "autopilot", "all", entry="storage-verify")
            for r in g.rows] == ["store"]


def test_an_entry_no_row_binds_is_refused(registry_path: Path, capsys) -> None:
    with pytest.raises(gp.PlanError, match="no row on surface autopilot"):
        gp.plan(gp.load(registry_path), "autopilot", "all", entry="web-tests")
    code = rg.main(["--registry", str(registry_path), "--surface", "autopilot",
                    "--entry", "nope"])
    assert code == 2
    assert "--entry 'nope'" in capsys.readouterr().err


def test_an_entry_run_writes_only_its_rows_to_the_record(registry_path: Path,
                                                         tmp_path: Path, capsys) -> None:
    out = tmp_path / "rec.json"
    code = rg.main(["--registry", str(registry_path), "--surface", "autopilot",
                    "--class", "all", "--entry", "storage-verify", "--json", str(out)])
    assert code == 0
    doc = json.loads(out.read_text())
    assert [r["id"] for r in doc["rows"]] == ["store"]
    assert doc["entry"] == "storage-verify"


def test_make_rows_run_under_the_runners_interpreter(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PYTHON", "/some/other/python")
    env = rg._child_env(tmp_path)
    assert env["PYTHON"] == sys.executable
