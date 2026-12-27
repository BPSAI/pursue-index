"""Meta-test: each registry row's declared ``reads`` cover the backup tokens its
command reaches (GR3.12).

``tests/support/gate_reads_scan.py`` follows a row's ``cmd`` to the files it
runs, without running anything, and greps them for the backup tokens. A token
is declared when the row's ``cmd`` or the ``reads`` of a row sharing that cmd
names it: rows with one cmd are one command, and its backup reads are the
WARN lines a warn sibling declares. The fixtures build small repos in a temp
dir; the last test runs the scan on the repo.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from pursue_index.gates.registry import load_registry
from tests.support import gate_reads_scan as scan

ROOT = Path(__file__).resolve().parents[2]

_ROW = """\
  - id: {id}
    cmd: {cmd}
    class: {cls}
    reason: r
    reads: {reads}
    surfaces: {{}}
"""


def _registry(tmp: Path, *rows: dict[str, str]):
    body = "".join(_ROW.format(**{"cls": "warn", **r}) for r in rows)
    (tmp / "checks.yaml").write_text("version: 1\nchecks:\n" + body, encoding="utf-8")
    return load_registry(tmp / "checks.yaml")


def _write(tmp: Path, rel: str, text: str) -> None:
    path = tmp / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def web_repo(tmp_path: Path) -> Path:
    scripts = {"pretest:foo": "node scripts/check.mjs",
               "test:foo": "node --test scripts/foo.test.mjs"}
    _write(tmp_path, "web/package.json", json.dumps({"scripts": scripts}))
    _write(tmp_path, "web/scripts/check.mjs",
           "readFileSync('../data/asset-bytes-registry.jsonl');\n")
    _write(tmp_path, "web/scripts/foo.test.mjs", "import test from 'node:test';\n")
    return tmp_path


def test_a_pre_hook_reading_the_registry_undeclared_is_named(web_repo: Path) -> None:
    reg = _registry(web_repo, {"id": "web-test-foo", "cmd": "cd web && npm run test:foo",
                               "reads": "[web scripts]"})
    found = scan.undeclared_reads(reg, web_repo)
    assert found == ["row 'web-test-foo' reaches 'asset-bytes-registry.jsonl' in "
                     "web/scripts/check.mjs (via npm script 'pretest:foo'); "
                     "no row with its cmd declares it in reads"]


def test_a_pre_hook_read_declared_in_reads_passes(web_repo: Path) -> None:
    reg = _registry(web_repo, {"id": "web-test-foo", "cmd": "cd web && npm run test:foo",
                               "reads": "[web scripts, asset-bytes-registry.jsonl]"})
    assert scan.undeclared_reads(reg, web_repo) == []


def test_a_warn_sibling_with_the_same_cmd_declares_the_read(web_repo: Path) -> None:
    cmd = "cd web && npm run test:foo"
    reg = _registry(web_repo,
                    {"id": "foo", "cmd": cmd, "reads": "[web scripts]"},
                    {"id": "foo-registry", "cmd": cmd, "reads": "[asset-bytes-registry.jsonl]"})
    assert scan.undeclared_reads(reg, web_repo) == []


_MAKEFILE = """\
PYTHON ?= .venv/bin/python
top: guard
\t@echo "==> top"
# a make comment at column 0 does not end the recipe
\t@$(PYTHON) scripts/build.py
guard:
\t@$(PYTHON) scripts/registry_root.py --registry data/asset-bytes-registry.jsonl
"""


@pytest.fixture
def make_repo(tmp_path: Path) -> Path:
    _write(tmp_path, "Makefile", _MAKEFILE)
    _write(tmp_path, "scripts/build.py", "from scripts import _mirror\n")
    _write(tmp_path, "scripts/_mirror.py", 'MIRROR = "r2-mirror"\n')
    _write(tmp_path, "scripts/registry_root.py", "")
    return tmp_path


def test_make_follows_prerequisites_recipes_and_direct_imports(make_repo: Path) -> None:
    reg = _registry(make_repo, {"id": "top", "cmd": "make top", "reads": "[manifest]"})
    assert scan.undeclared_reads(reg, make_repo) == [
        "row 'top' reaches 'asset-bytes-registry.jsonl' in Makefile "
        "(via make target 'top' > make target 'guard'); no row with its cmd declares it in reads",
        "row 'top' reaches 'r2-mirror' in scripts/_mirror.py "
        "(via make target 'top' > import from scripts/build.py); "
        "no row with its cmd declares it in reads",
    ]


def test_a_recipe_continues_past_a_column_zero_comment(make_repo: Path) -> None:
    from tests.support.gate_surfaces import make_target

    _, recipe = make_target(make_repo / "Makefile", "top")
    assert recipe == ['@echo "==> top"', "@$(PYTHON) scripts/build.py"]


def test_a_prerequisite_the_runner_switches_off_is_not_followed(make_repo: Path) -> None:
    # run_gates.py sets RUN_GATES=1 for every row; under it this edge is gone.
    text = (make_repo / "Makefile").read_text().replace(
        "top: guard\n", "ifeq ($(RUN_GATES),)\ntop: guard\nendif\n"
        "ifneq ($(LABEL),)\ntop: label\nendif\nlabel:\n\t@$(PYTHON) scripts/label.py\ntop:\n")
    (make_repo / "Makefile").write_text(text)
    _write(make_repo, "scripts/label.py", "'BACKUP_R2_KEY'\n")
    reg = _registry(make_repo, {"id": "top", "cmd": "make top", "reads": "[r2-mirror]"})
    assert scan.undeclared_reads(reg, make_repo) == [
        "row 'top' reaches 'BACKUP_R2_' in scripts/label.py "
        "(via make target 'top' > make target 'label'); no row with its cmd declares it in reads"]


def test_comments_and_listed_non_reads_are_not_reads(web_repo: Path) -> None:
    _write(web_repo, "web/scripts/check.mjs",
           "// asset-bytes-registry.jsonl\n/*\n * jq data/asset-bytes-registry.jsonl\n */\n"
           "import { X } from './const.mjs';\n")
    _write(web_repo, "web/scripts/const.mjs", "# not js, but: r2-mirror\n")
    reg = _registry(web_repo, {"id": "foo", "cmd": "cd web && npm run test:foo",
                               "reads": "[web scripts]"})
    not_reads = {("web/scripts/const.mjs", "r2-mirror"): "defines a path; does not read it"}
    assert scan.undeclared_reads(reg, web_repo, not_reads=not_reads) == []
    assert scan.stale_not_reads(web_repo, not_reads) == []
    (web_repo / "web/scripts/const.mjs").write_text("")
    assert scan.stale_not_reads(web_repo, not_reads) == [
        "not-a-read entry ('web/scripts/const.mjs', 'r2-mirror') no longer holds the token; "
        "remove it"]


def test_pytest_files_named_in_the_cmd_are_read(tmp_path: Path) -> None:
    _write(tmp_path, "tests/unit/test_x.py", "import os\nos.environ['BACKUP_R2_BUCKET']\n")
    _write(tmp_path, "tests/unit/test_y.py", "")
    reg = _registry(tmp_path, {"id": "x", "cmd": "pytest tests/unit/test_x.py -v",
                               "reads": "[BACKUP_R2_ credentials]"},
                    {"id": "y", "cmd": "pytest tests/unit/test_y.py tests/unit/test_x.py",
                     "reads": "[code]"})
    assert scan.undeclared_reads(reg, tmp_path) == [
        "row 'y' reaches 'BACKUP_R2_' in tests/unit/test_x.py (via cmd); "
        "no row with its cmd declares it in reads"]


def test_a_post_hook_and_a_token_in_the_cmd_itself(web_repo: Path) -> None:
    pkg = web_repo / "web" / "package.json"
    pkg.write_text(json.dumps({"scripts": {
        "test:foo": "node --test scripts/foo.test.mjs",
        "posttest:foo": "node scripts/check.mjs",
        "test:strict": "node -e 'process.env.PURSUE_STRICT_INVARIANTS'"}}))
    reg = _registry(web_repo,
                    {"id": "foo", "cmd": "cd web && npm run test:foo", "reads": "[web scripts]"},
                    {"id": "strict", "cmd": "cd web && PURSUE_STRICT_INVARIANTS=1 npm run "
                     "test:strict", "reads": "[web scripts]"})
    assert scan.undeclared_reads(reg, web_repo) == [
        "row 'foo' reaches 'asset-bytes-registry.jsonl' in web/scripts/check.mjs "
        "(via npm script 'posttest:foo'); no row with its cmd declares it in reads"]


# ---- the repo itself --------------------------------------------------------


def test_every_row_declares_the_backup_tokens_its_command_reaches() -> None:
    registry = load_registry(ROOT / "gates" / "checks.yaml")
    assert scan.undeclared_reads(registry, ROOT) == []
    assert scan.stale_not_reads(ROOT) == []


def test_the_scan_sees_the_registry_reads_the_warn_rows_declare() -> None:
    # Without its warn siblings, each of these block rows' commands reads the
    # bytes registry undeclared: the scan must reach those reads, not pass empty.
    registry = load_registry(ROOT / "gates" / "checks.yaml")
    blocks = dataclasses.replace(registry, rows=tuple(
        r for r in registry.rows if r.cls == "block"))
    found = "\n".join(scan.undeclared_reads(blocks, ROOT))
    for row, via in (("astro-build", "npm script 'prebuild'"),
                     ("byte-history-in-manifest", "npm script 'test:byte-history'"),
                     ("rebuild-derivatives", "make target 'rebuild-derivatives'"),
                     ("web-test-card-provenance", "npm script 'test:card-provenance'")):
        assert f"row {row!r} reaches 'asset-bytes-registry.jsonl' in web/scripts/" in found, row
        assert via in found, via


def test_a_chained_else_ifeq_keeps_exactly_the_active_branch(tmp_path: Path) -> None:
    from tests.support.gate_surfaces import make_target

    mk = tmp_path / "Makefile"
    mk.write_text(
        "t:\n"
        "ifeq ($(A),)\n\t@echo a\n"
        "else ifneq ($(B),)\n\t@echo b\n"
        "else ifeq ($(C),)\n\t@echo c\n"
        "else\n\t@echo d\nendif\n", encoding="utf-8")

    def recipe(**defined: str) -> list[str]:
        return make_target(mk, "t", defined)[1]

    assert recipe(A="", B="x", C="") == ["@echo a"]
    assert recipe(A="1", B="x", C="") == ["@echo b"]
    assert recipe(A="1", B="", C="") == ["@echo c"]
    assert recipe(A="1", B="", C="x") == ["@echo d"]
    # An earlier branch left unknown keeps every later one.
    assert recipe(A="1", C="") == ["@echo b", "@echo c", "@echo d"]


def test_make_dash_c_and_dash_f_follow_that_makefile(tmp_path: Path) -> None:
    _write(tmp_path, "Makefile", "target:\n\t@echo 'root target'\n")
    _write(tmp_path, "sub/Makefile", "target:\n\t@python scripts/in_sub.py\n")
    _write(tmp_path, "sub/scripts/in_sub.py", "'BACKUP_R2_KEY'\n")
    _write(tmp_path, "other.mk", "target:\n\t@python o.py\n")
    _write(tmp_path, "o.py", "'r2-mirror'\n")
    reg = _registry(tmp_path,
                    {"id": "c", "cmd": "make -C sub target", "reads": "[x]"},
                    {"id": "f", "cmd": "make -f other.mk target", "reads": "[x]"})
    found = scan.undeclared_reads(reg, tmp_path)
    assert found == [
        "row 'c' reaches 'BACKUP_R2_' in sub/scripts/in_sub.py "
        "(via make target 'target'); no row with its cmd declares it in reads",
        "row 'f' reaches 'r2-mirror' in o.py "
        "(via make target 'target'); no row with its cmd declares it in reads",
    ]
