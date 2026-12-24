"""Meta-test: no undeclared ship-path check, no blocking read of backup state.

``make ship-ready`` and ``release-gate.yml`` run their checks through
``scripts/run_gates.py`` only (``test_gate_surfaces_runner.py`` holds them to
that), so what they run is the registry's rows by construction. Here:

* every ``test:*`` script in ``web/package.json`` has a row, and every row's
  ``npm run test:*`` names a script that exists;
* every entry of the autopilot's step table has a row or is declared setup,
  and no row names a step the autopilot no longer has;
* no ``block`` row reads backup-archive state unless it is the byte-history
  subset-of-manifest row, carries a valid ``exempt:``, or is recorded as
  ``unruled`` awaiting a ruling, or ``ruled`` (its ruling keeps it blocking).

The first tests feed fixtures to the same parsers; the rest run on the repo.
This file and ``test_gate_surfaces_runner.py`` replace the hand-pinned
``test_release_gate_mirror.py``.
"""

from __future__ import annotations

from dataclasses import replace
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
  - id: snapshot-mirror
    cmd: pytest tests/unit/test_snapshot_mirror_coverage.py -v
    class: block
    harm: wrong
    reason: mirrors disagree
    reads: [manifest]
    decision: D-100-E7 row 15
    surfaces: {release-gate: "1+2+3+4", autopilot: preflight}
  - id: web-test-lib
    cmd: cd web && npm run test:lib
    class: block
    harm: broken
    reason: site library tests
    reads: [web sources]
    decision: D-100-E7 row 22
    surfaces: {release-gate: "5c"}
"""


@pytest.fixture
def fixture_repo(tmp_path: Path) -> dict[str, Path]:
    files = {
        "registry": ("checks.yaml", _FIXTURE_REGISTRY),
        "package": ("package.json", '{"scripts": {"test:lib": "node --test", "test": "x"}}'),
        "steps": ("steps.py", 'STEP_NAMES = ("preflight",)\n'),
    }
    out = {}
    for key, (name, text) in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
        out[key] = tmp_path / name
    return out


def test_fixture_repo_is_fully_declared(fixture_repo: dict[str, Path]) -> None:
    reg = load_registry(fixture_repo["registry"])
    scripts = surfaces.web_test_scripts(fixture_repo["package"])
    assert audit.undeclared_scripts(reg, scripts) == []
    assert audit.stale_scripts(reg, scripts) == []
    steps = surfaces.autopilot_entries(fixture_repo["steps"])
    assert steps == ["preflight"]
    assert audit.undeclared_entries(reg, "autopilot", steps) == []


def test_a_new_web_test_script_with_no_row_is_named(fixture_repo: dict[str, Path]) -> None:
    fixture_repo["package"].write_text(
        '{"scripts": {"test:lib": "node --test", "test:foo": "node --test foo"}}')
    reg = load_registry(fixture_repo["registry"])
    found = audit.undeclared_scripts(reg, surfaces.web_test_scripts(fixture_repo["package"]))
    assert found == ["web/package.json script 'test:foo' has no row in gates/checks.yaml"]


def test_a_row_naming_a_removed_web_script_is_named(fixture_repo: dict[str, Path]) -> None:
    fixture_repo["package"].write_text('{"scripts": {"test:other": "node --test"}}')
    reg = load_registry(fixture_repo["registry"])
    found = audit.stale_scripts(reg, surfaces.web_test_scripts(fixture_repo["package"]))
    assert found == ["row 'web-test-lib' runs web script 'test:lib', "
                     "which web/package.json does not define"]


def test_an_autopilot_step_with_no_row_is_named(fixture_repo: dict[str, Path]) -> None:
    fixture_repo["steps"].write_text('STEP_NAMES = ("preflight", "new-step")\n')
    reg = load_registry(fixture_repo["registry"])
    found = audit.undeclared_entries(reg, "autopilot",
                                     surfaces.autopilot_entries(fixture_repo["steps"]))
    assert found == ["autopilot entry 'new-step' has no row in gates/checks.yaml"]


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
            + row.format(id="scope-preview", reads="[asset-bytes-registry.jsonl]", cmd="pursue x")
            + exempt)
    (tmp_path / "c.yaml").write_text("version: 1\nchecks:\n" + body)
    assert audit.backup_read_violations(load_registry(tmp_path / "c.yaml")) == []


_RULED = ("ruled:\n  - {row: snapshot-mirror, ruling: \"the operator's ruling: a missing "
          "registry is a broken checkout, not backup state\"}\n")


def _reading_registry(fixture_repo: dict[str, Path], tail: str = "") -> Registry:
    text = fixture_repo["registry"].read_text().replace(
        "reads: [manifest]", "reads: [manifest, asset-bytes-registry.jsonl]")
    fixture_repo["registry"].write_text(text + tail)
    return load_registry(fixture_repo["registry"])


def test_a_ruled_block_row_reading_the_registry_is_excused(
        fixture_repo: dict[str, Path]) -> None:
    reg = _reading_registry(fixture_repo, _RULED)
    assert audit.backup_read_violations(reg) == []
    assert reg.row("snapshot-mirror").reads == ("manifest", "asset-bytes-registry.jsonl")
    assert audit.stale_unruled(reg) == []


def test_a_ruled_row_that_no_longer_reads_backup_state_is_named(
        fixture_repo: dict[str, Path]) -> None:
    fixture_repo["registry"].write_text(fixture_repo["registry"].read_text() + _RULED)
    found = audit.stale_unruled(load_registry(fixture_repo["registry"]))
    assert found == ["ruled row 'snapshot-mirror' no longer reads backup state "
                     "as a block row; remove it"]


# ---- the repo itself --------------------------------------------------------


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry(REGISTRY)


def test_every_autopilot_step_has_a_row(registry: Registry) -> None:
    entries = surfaces.autopilot_entries(
        ROOT / "src" / "pursue_index" / "tranche_autopilot" / "steps.py")
    assert entries, "parsed no autopilot entries"
    assert audit.undeclared_entries(registry, "autopilot", entries) == []
    assert audit.stale_bindings(registry, "autopilot", entries) == []


def test_every_web_test_script_has_a_row_and_every_row_a_script(registry: Registry) -> None:
    scripts = surfaces.web_test_scripts(ROOT / "web" / "package.json")
    assert scripts
    assert audit.undeclared_scripts(registry, scripts) == []
    assert audit.stale_scripts(registry, scripts) == []


def test_no_block_row_reads_backup_state(registry: Registry) -> None:
    assert audit.backup_read_violations(registry) == []
    assert audit.stale_unruled(registry) == []


def test_release_completeness_is_ruled_not_unruled(registry: Registry) -> None:
    ruled = {r.row: r.ruling for r in registry.ruled}
    assert "broken checkout" in ruled.get("release-completeness", "")
    assert "the operator" in ruled["release-completeness"]
    assert "release-completeness" not in {u.row for u in registry.unruled}


def test_an_edit_to_the_registry_runs_the_python_suite() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "ci_code_paths_changed", ROOT / "scripts" / "ci_code_paths_changed.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.needs_tests("gates/checks.yaml")


def test_test_target_uses_the_repo_interpreter() -> None:
    _, recipe = surfaces.make_target(ROOT / "Makefile", "test")
    assert recipe == ["$(PYTHON) -m pytest"]


def test_the_bytes_registry_readers_left_unruled(registry: Registry) -> None:
    # GR3.11: the byte-history run, the rebuild and the site build warn on a
    # missing or malformed bytes registry; only registry-root (GR3.10) waits.
    assert [u.row for u in registry.unruled] == ["registry-root"]
    for rid in ("byte-history-registry-file", "rebuild-derivatives", "astro-build",
                "python-suite"):
        row = registry.row(rid)
        assert row.cls == "warn" or "asset-bytes-registry.jsonl" not in row.reads, rid


def test_the_registry_root_rows_after_gr3_10(registry: Registry) -> None:
    assert "registry-root" not in {r.row for r in registry.ruled}
    post = registry.row("registry-root-on-promote")
    assert post.cls == "warn" and post.surfaces == {}
    assert "backup state" in post.reason and "post-merge" in post.reason


_PROSE = "the registry read is a byte-sha comparison of upstream bytes, not backup state"


def _exempt_registry(tmp_path: Path, rid: str, *, decision: str = "D-100-E7 row 2",
                     read: str = _PROSE) -> Registry:
    body = (f"  - id: {rid}\n    cmd: pursue x\n    class: block\n    harm: wrong\n"
            "    reason: r\n    reads: [asset-bytes-registry.jsonl]\n"
            "    decision: D-100-E7 row 2\n    surfaces: {autopilot: x}\n"
            f"    exempt: {{decision: '{decision}', read: '{read}'}}\n")
    (tmp_path / "c.yaml").write_text("version: 1\nchecks:\n" + body)
    return load_registry(tmp_path / "c.yaml")


def test_an_unlisted_row_cannot_excuse_itself_by_copying_the_prose(tmp_path: Path) -> None:
    assert "brand-new-row" not in audit.EXEMPT_ROWS
    found = audit.backup_read_violations(_exempt_registry(tmp_path, "brand-new-row"))
    assert found == ["block row 'brand-new-row' reads backup state "
                     "(asset-bytes-registry.jsonl) with no valid exempt"]


def test_an_allowlisted_row_is_excused_whatever_its_prose_says(tmp_path: Path) -> None:
    reg = _exempt_registry(tmp_path, "scope-preview", read="anything at all")
    assert audit.backup_read_violations(reg) == []


@pytest.mark.parametrize("decision, read", [("D-100-E7 row 2", " "), ("some other ruling", "x")])
def test_an_allowlisted_row_with_empty_read_or_bad_decision_is_not_excused(
        tmp_path: Path, decision: str, read: str) -> None:
    # The loader rejects an empty read, so swap the exempt in after loading.
    reg = _exempt_registry(tmp_path, "scope-preview")
    bad = replace(reg.rows[0], exempt={"decision": decision, "read": read})
    assert len(audit.backup_read_violations(replace(reg, rows=(bad,)))) == 1


def test_the_exempt_rows_are_exactly_the_allowlist(registry: Registry) -> None:
    carrying = {r.id for r in registry.rows if r.exempt}
    assert carrying == set(audit.EXEMPT_ROWS)
