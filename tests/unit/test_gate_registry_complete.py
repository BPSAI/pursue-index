"""Meta-test: no undeclared ship-path check, no blocking read of backup state.

Four surfaces run ship-path checks: the ``ship-ready`` prerequisites in the
Makefile, the steps of ``release-gate.yml``, the ``test:*`` scripts in
``web/package.json`` and the autopilot's step table. Every entry must have a
row in ``gates/checks.yaml`` (or be declared setup that checks nothing), and
no ``block`` row may read backup-archive state unless it is the byte-history
subset-of-manifest row, carries a valid ``exempt:``, or is recorded as
``unruled`` awaiting a ruling.

The first tests feed fixtures to the same parsers; the rest run on the repo.
This file replaces the hand-pinned ``test_release_gate_mirror.py``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pursue_index.gates.registry import Registry, load_registry
from tests.support import gate_audit as audit
from tests.support import gate_surfaces as surfaces

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "gates" / "checks.yaml"

_FIXTURE_REGISTRY = """\
version: 1
checks:
  - id: ship-env
    cmd: make ship-env
    class: block
    harm: wrong
    reason: builds from the wrong code
    reads: [interpreter]
    decision: D-100-E7 row 4
    surfaces: {ship-ready: [ship-env, recipe]}
  - id: snapshot-mirror
    cmd: pytest tests/unit/test_snapshot_mirror_coverage.py -v
    class: block
    harm: wrong
    reason: mirrors disagree
    reads: [manifest]
    decision: D-100-E7 row 15
    surfaces: {release-gate: "1+2+3+4"}
  - id: web-test-lib
    cmd: cd web && npm run test:lib
    class: block
    harm: broken
    reason: site library tests
    reads: [web sources]
    decision: D-100-E7 row 22
    surfaces: {release-gate: "5c"}
setup:
  - {surface: release-gate, entry: Install Python test deps, reason: installs deps}
"""

_FIXTURE_WORKFLOW = """\
jobs:
  release-gate:
    steps:
      - uses: actions/checkout@abc
      - name: Install Python test deps
        run: pip install -e . pytest
      - name: 1+2+3+4 — Snapshot mirror coherence
        run: pytest tests/unit/test_snapshot_mirror_coverage.py -v
      - name: 5c — ALTR invariant tests
        run: npm run test:lib
"""


@pytest.fixture
def fixture_repo(tmp_path: Path) -> dict[str, Path]:
    files = {
        "registry": ("checks.yaml", _FIXTURE_REGISTRY),
        "makefile": ("Makefile", "ship-ready: ship-env\n\t@echo ok\n"),
        "workflow": ("release-gate.yml", _FIXTURE_WORKFLOW),
        "package": ("package.json", '{"scripts": {"test:lib": "node --test", "test": "x"}}'),
        "steps": ("steps.py", 'STEP_NAMES = ("preflight",)\n'),
    }
    out = {}
    for key, (name, text) in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
        out[key] = tmp_path / name
    return out


def _append(path: Path, text: str) -> None:
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def test_fixture_repo_is_fully_declared(fixture_repo: dict[str, Path]) -> None:
    reg = load_registry(fixture_repo["registry"])
    assert audit.undeclared_entries(
        reg, "ship-ready", surfaces.ship_ready_entries(fixture_repo["makefile"])) == []
    assert audit.undeclared_entries(
        reg, "release-gate", surfaces.release_gate_entries(fixture_repo["workflow"])) == []
    assert audit.undeclared_scripts(reg, surfaces.web_test_scripts(fixture_repo["package"])) == []
    assert surfaces.autopilot_entries(fixture_repo["steps"]) == ["preflight"]


def test_a_makefile_prerequisite_with_no_row_is_named(fixture_repo: dict[str, Path]) -> None:
    fixture_repo["makefile"].write_text("ship-ready: ship-env new-gate\n\t@echo ok\n")
    reg = load_registry(fixture_repo["registry"])
    found = audit.undeclared_entries(
        reg, "ship-ready", surfaces.ship_ready_entries(fixture_repo["makefile"]))
    assert found == ["ship-ready entry 'new-gate' has no row in gates/checks.yaml"]


def test_a_release_gate_step_with_no_row_is_named(fixture_repo: dict[str, Path]) -> None:
    _append(fixture_repo["workflow"], "      - name: 7z — a new step\n        run: true\n")
    reg = load_registry(fixture_repo["registry"])
    found = audit.undeclared_entries(
        reg, "release-gate", surfaces.release_gate_entries(fixture_repo["workflow"]))
    assert found == ["release-gate entry '7z' has no row in gates/checks.yaml"]


def test_a_new_web_test_script_with_no_row_is_named(fixture_repo: dict[str, Path]) -> None:
    fixture_repo["package"].write_text(
        '{"scripts": {"test:lib": "node --test", "test:foo": "node --test foo"}}')
    reg = load_registry(fixture_repo["registry"])
    found = audit.undeclared_scripts(reg, surfaces.web_test_scripts(fixture_repo["package"]))
    assert found == ["web/package.json script 'test:foo' has no row in gates/checks.yaml"]


def test_a_block_row_reading_the_backup_registry_is_named(fixture_repo: dict[str, Path]) -> None:
    text = fixture_repo["registry"].read_text().replace(
        "reads: [manifest]", "reads: [manifest, asset-bytes-registry.jsonl]")
    fixture_repo["registry"].write_text(text)
    found = audit.backup_read_violations(load_registry(fixture_repo["registry"]))
    assert found == ["block row 'snapshot-mirror' reads backup state "
                     "(asset-bytes-registry.jsonl) with no valid exempt"]


def test_the_subset_row_and_a_valid_exempt_may_read_backup_names(tmp_path: Path) -> None:
    row = ("  - id: {id}\n    cmd: {cmd}\n    class: block\n    harm: wrong\n    reason: r\n"
           "    reads: {reads}\n    decision: D-100-E7 row 2\n    surfaces: {{autopilot: x}}\n")
    exempt = ("    exempt: {decision: D-100-E7 row 2, "
              "read: 'byte-sha comparison of upstream bytes, not backup state'}\n")
    body = (row.format(id="byte-history-in-manifest", reads="[manifest, byte-history]",
                       cmd="PURSUE_STRICT_INVARIANTS=1 npm run test:byte-history")
            + row.format(id="scope", reads="[asset-bytes-registry.jsonl]", cmd="pursue x")
            + exempt)
    (tmp_path / "c.yaml").write_text("checks:\n" + body)
    assert audit.backup_read_violations(load_registry(tmp_path / "c.yaml")) == []


# ---- the repo itself --------------------------------------------------------


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry(REGISTRY)


def _repo_entries() -> dict[str, list[str]]:
    return {
        "ship-ready": surfaces.ship_ready_entries(ROOT / "Makefile"),
        "release-gate": surfaces.release_gate_entries(
            ROOT / ".github" / "workflows" / "release-gate.yml"),
        "autopilot": surfaces.autopilot_entries(
            ROOT / "src" / "pursue_index" / "tranche_autopilot" / "steps.py"),
    }


@pytest.mark.parametrize("surface", ["ship-ready", "release-gate", "autopilot"])
def test_every_surface_entry_has_a_row(registry: Registry, surface: str) -> None:
    entries = _repo_entries()[surface]
    assert entries, f"parsed no {surface} entries"
    assert audit.undeclared_entries(registry, surface, entries) == []
    assert audit.stale_bindings(registry, surface, entries) == []


def test_every_web_test_script_has_a_row(registry: Registry) -> None:
    scripts = surfaces.web_test_scripts(ROOT / "web" / "package.json")
    assert scripts
    assert audit.undeclared_scripts(registry, scripts) == []


def test_no_block_row_reads_backup_state(registry: Registry) -> None:
    assert audit.backup_read_violations(registry) == []
    assert audit.stale_unruled(registry) == []


def test_an_edit_to_the_registry_runs_the_python_suite() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "ci_code_paths_changed", ROOT / "scripts" / "ci_code_paths_changed.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.needs_tests("gates/checks.yaml")


# ---- carried over from test_release_gate_mirror.py (beyond "the step exists") ----

_GATE_MIRROR_FILES = {
    "tests/unit/test_snapshot_mirror_coverage.py",
    "tests/unit/test_finds_citations.py",
    "tests/unit/test_finds_validator.py",
    "tests/integration/test_card_page_coverage.py",
    "tests/integration/test_alias_destinations.py",
    "tests/integration/test_derived_payload_coverage.py",
}


def _gate_mirror_recipe() -> str:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    body = text.split("\ngate-mirror:\n", 1)[1]
    return "\n".join(ln for ln in body.split("\n\n", 1)[0].splitlines() if ln.startswith("\t"))


def test_gate_mirror_runs_the_release_gate_pytest_rows(registry: Registry) -> None:
    """The six release-gate pytest steps are the rows gate-mirror selects, and it runs them."""
    pinned = {r.cmd.split()[1] for r in registry.rows
              if "gate-mirror" in r.surfaces.get("ship-ready", ())
              and "release-gate" in r.surfaces and r.cmd.startswith("pytest ")}
    assert pinned == _GATE_MIRROR_FILES
    recipe = _gate_mirror_recipe()
    assert [f for f in sorted(pinned) if f not in recipe] == []


def test_ship_ready_prerequisite_order() -> None:
    """The unit suite runs after the build it may read, before the CI mirror."""
    assert surfaces.ship_ready_entries(ROOT / "Makefile") == [
        "ship-env", "release-completeness", "ocr-input-freshness", "build-commit",
        "rebuild-derivatives", "registry-root", "snapshot-rotate", "astro-build", "stamp",
        "asset-budget", "test", "gate-mirror", "arch-check", "staleness", surfaces.RECIPE,
    ]


def test_test_target_uses_the_repo_interpreter() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    recipe = makefile.split("\ntest:\n", 1)[1].split("\n", 2)[0]
    assert recipe.strip() == "$(PYTHON) -m pytest"
