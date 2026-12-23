"""What the runner runs on each surface, planned from the real registry.

* ``release-gate --class all`` runs the same commands the workflow's own
  steps ran before it called the runner, with the checks of committed bytes
  before the site build (its prebuild rewrites stamped files) and the checks
  of the built site after it.
* ``ship-ready`` keeps its build order (guard, completeness, build commit,
  builders, site build, stamp, the unit suite) from ``after:`` alone, and
  now also runs the release gate's web test rows (5c, 5d) and its six pytest
  rows locally.
"""

from __future__ import annotations

import pytest

from tests.support.gate_runner import plan_module, planned_ids

gp = plan_module()

# The commands release-gate.yml ran as its own steps before the runner
# (main at the registry PR), one per check. 4h wrote to $RUNNER_TEMP; it now
# writes to a mktemp file so the same row runs locally too. 5c ran four
# scripts in one step under PURSUE_STRICT_INVARIANTS=1 and the spec test
# reporter; only the byte-history tests read either, so only their command
# carries them.
RG_BEFORE = [
    "pytest tests/unit/test_snapshot_mirror_coverage.py -v",                       # 1+2+3+4
    "python scripts/build_llms_txt.py --check",                                    # 4b
    "pytest tests/integration/test_derived_payload_coverage.py -v",                # 4c
    "python scripts/check_asset_budget.py web/public",                             # 4d
    "python scripts/build_stamp.py verify --root .",                               # 4d.1
    "python scripts/build_retrieve_rows.py --check",                               # 4e
    "python scripts/workflow_tests_gate.py tests/unit/test_runbook_verify_deploy_isolated_import.py",          # 4f
    "python scripts/workflow_tests_gate.py tests/unit/test_workflow_scripts_dep_free_when_no_install.py",      # 4g
    'python scripts/build_qc_coverage.py --out "$(mktemp -t qc-coverage.XXXXXX.json)"',  # 4h
    "pytest tests/unit/test_finds_citations.py -v",                                # 5
    "python -m pursue_index.finds_validator",                                      # 5b
    "cd web && npm run build",                                                     # build
    "cd web && PURSUE_STRICT_INVARIANTS=1 NODE_OPTIONS=--test-reporter=spec "
    "npm run test:byte-history",                                                   # 5c
    "cd web && npm run test:card-provenance",                                      # 5c
    "cd web && npm run test:csv-archive",                                          # 5c
    "cd web && npm run test:lib",                                                  # 5c
    "cd web && npm run test:api-page",                                             # 5d
    "pytest tests/integration/test_card_page_coverage.py -v",                      # 6a
    "pytest tests/integration/test_alias_destinations.py -v",                      # 6b
    "python scripts/check_asset_budget.py web/dist",                               # 6c
    "cd worker && npm test",                                                       # 9
]
# One web test set (GR2.3): the two web scripts only the autopilot ran
# before now run on every surface, after the build like the other 5c rows.
RG_ADDED = [
    "cd web && npm run test:cards-summary",                                        # 5c
    "cd web && npm run test:deploy-stamp",                                         # 5c
]
RG_NOW = RG_BEFORE + RG_ADDED
_BUILD = "cd web && npm run build"


@pytest.fixture(scope="module")
def registry():
    return gp.load()


def _cmds(registry, surface: str, cls: str = "all") -> list[str]:
    return [g.cmd for g in gp.plan(registry, surface, cls)]


def test_release_gate_runs_the_commands_it_ran_before(registry) -> None:
    cmds = _cmds(registry, "release-gate")
    assert sorted(cmds) == sorted(RG_NOW)
    assert len(cmds) == len(set(cmds))  # each once


def test_release_gate_checks_committed_bytes_before_the_build(registry) -> None:
    cmds = _cmds(registry, "release-gate")
    build = RG_BEFORE.index(_BUILD)
    assert {c for c in cmds[:cmds.index(_BUILD)]} == set(RG_BEFORE[:build])


def test_release_gate_block_and_warn_steps_split_the_commands(registry) -> None:
    block, warn = _cmds(registry, "release-gate", "block"), _cmds(registry, "release-gate", "warn")
    assert not set(block) & set(warn)
    assert sorted(block + warn) == sorted(RG_NOW)


def _ids(registry, surface: str) -> list[str]:
    return planned_ids(surface, registry=registry)


def test_ship_ready_keeps_its_build_order(registry) -> None:
    ids = _ids(registry, "ship-ready")
    chain = ["release-completeness", "ocr-input-freshness", "build-commit",
             "rebuild-derivatives", "snapshot-rotate", "astro-build", "stamp",
             "python-suite"]
    assert [ids.index(i) for i in chain] == sorted(ids.index(i) for i in chain)
    assert ids.index("ship-env") == 0
    assert ids.index("registry-root") < ids.index("stamp")
    assert ids.index("stamp") < ids.index("ship-ready-stamp-verify")
    for built in ("card-page-coverage", "alias-destinations", "asset-budget-dist",
                  "web-test-api-page", "web-test-card-provenance"):
        assert ids.index("astro-build") < ids.index(built), built


def test_ship_ready_closes_with_the_stamp_verify(registry) -> None:
    # The closing check: nothing may run after it, as the old recipe line did.
    ids = _ids(registry, "ship-ready")
    assert ids[-1] == "ship-ready-stamp-verify", ids[ids.index("ship-ready-stamp-verify"):]


def test_ship_ready_runs_the_release_gate_web_and_pytest_rows(registry) -> None:
    local = set(_cmds(registry, "ship-ready"))
    web = {c for c in RG_NOW if "npm run test:" in c}
    assert web <= local
    pytest_rows = {c for c in RG_BEFORE if c.startswith(("pytest ", "python scripts/workflow_tests_gate.py "))}
    assert pytest_rows - local == {
        "python scripts/workflow_tests_gate.py tests/unit/test_runbook_verify_deploy_isolated_import.py",
        "python scripts/workflow_tests_gate.py tests/unit/test_workflow_scripts_dep_free_when_no_install.py"}


def test_runner_surfaces_hold_only_runnable_commands(registry) -> None:
    for surface in ("ship-ready", "release-gate"):
        for cmd in _cmds(registry, surface):
            assert not cmd.startswith("(in-process)") and "<sha>" not in cmd, cmd
