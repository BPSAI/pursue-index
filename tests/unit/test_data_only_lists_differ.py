"""Pin why the two data-only lists differ.

``scripts/ci_code_paths_changed.py`` (``SKIP_SAFE_PREFIXES``) and
``scripts/workflow_tests_mode.py`` (``DATA_ROOTS``) each keep their own list of
data paths, on purpose:

- the skip-safe list decides whether the whole suite runs, so it is the
  narrower of the two;
- the data-root list only downgrades one check from block to warn.

Finds and OG images are validated by the suite, so they must never be
skip-safe. Each script is loaded alone from the base commit, so neither may
import a shared module. These tests fail if a later edit aligns the lists or
makes either script import a project module.
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
CLASSIFIER_PATH = ROOT / "scripts" / "ci_code_paths_changed.py"
MODE_PATH = ROOT / "scripts" / "workflow_tests_mode.py"

FINDS_AND_OG = ("web/src/content/finds/example.mdx", "web/public/og/example.png")


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


classifier = _load("ci_code_paths_changed", CLASSIFIER_PATH)
mode = _load("workflow_tests_mode", MODE_PATH)


def test_every_skip_safe_prefix_except_docs_is_a_data_root() -> None:
    skip_safe = [p for p in classifier.SKIP_SAFE_PREFIXES if p != "docs/"]
    missing = [p for p in skip_safe if p not in mode.DATA_ROOTS]
    assert not missing, (
        f"{missing} are skip-safe in ci_code_paths_changed.py but not in "
        "workflow_tests_mode.py DATA_ROOTS. A skip-safe path must also be a data "
        "root so the workflow tests treat it as data; otherwise a data-only PR "
        "blocks on a path the suite already skips."
    )


def test_finds_and_og_are_data_roots() -> None:
    for prefix in ("web/src/content/finds/", "web/public/og/"):
        assert prefix in mode.DATA_ROOTS, (
            f"{prefix} must stay in workflow_tests_mode.py DATA_ROOTS: the "
            "workflow tests read it as data, and the suite validates it."
        )


def test_finds_and_og_are_not_skip_safe() -> None:
    for path in FINDS_AND_OG:
        assert classifier.needs_tests(path) is True, (
            f"{path} must not be skip-safe in ci_code_paths_changed.py: the suite "
            "validates finds and OG content (test_finds_validator.py, "
            "test_finds_citations.py, test_finds_og_image.py, "
            "test_build_finds_og_images.py), so skipping it would hide a broken "
            "finds or OG change."
        )


def test_no_skip_safe_prefix_covers_finds_or_og() -> None:
    for prefix in classifier.SKIP_SAFE_PREFIXES:
        for path in FINDS_AND_OG:
            assert not path.startswith(prefix), (
                f"SKIP_SAFE_PREFIXES entry {prefix!r} covers {path}. Finds and OG "
                "content are validated by the suite and must never be skip-safe."
            )


def _third_party_or_project_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    bad: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative import: a project module by definition
                bad.add("." * node.level + (node.module or ""))
                continue
            names = [node.module or ""]
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if top not in sys.stdlib_module_names:
                bad.add(name)
    return bad


def test_ci_code_paths_script_imports_stdlib_only() -> None:
    bad = _third_party_or_project_imports(CLASSIFIER_PATH)
    assert not bad, (
        f"scripts/ci_code_paths_changed.py imports {sorted(bad)}. The workflow runs "
        "the BASE copy of this file alone (git show ... > $RUNNER_TEMP/...), so it "
        "cannot import a shared list or any project module. Keep the lists "
        "self-contained."
    )


def test_workflow_tests_mode_script_imports_stdlib_only() -> None:
    bad = _third_party_or_project_imports(MODE_PATH)
    assert not bad, (
        f"scripts/workflow_tests_mode.py imports {sorted(bad)}. The workflow runs "
        "the BASE copy of this file alone, so it cannot import a shared list or any "
        "project module. Keep the lists self-contained."
    )
