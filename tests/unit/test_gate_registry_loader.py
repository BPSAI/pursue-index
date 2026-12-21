"""The gate registry loader refuses a row that does not declare itself fully.

``gates/checks.yaml`` names every ship-path check, its class (``block`` or
``warn``) and why. These tests feed the loader small registries and check it
refuses each kind of incomplete or contradictory row, naming the row.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pursue_index.gates.registry import RegistryError, load_registry

_WARN_ROW = """\
  - id: {id}
    cmd: python scripts/x.py
    class: warn
    reason: completeness only
    reads: [manifest]
    surfaces:
      ship-ready: x
"""

_BLOCK_ROW = """\
  - id: b1
    cmd: python scripts/b.py
    class: block
    harm: wrong
    reason: the site would show the wrong card
    reads: [manifest]
    decision: D-100-E7 row 15
    surfaces:
      release-gate: "6a"
"""


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "checks.yaml"
    path.write_text("version: 1\nchecks:\n" + body, encoding="utf-8")
    return path


def test_a_valid_registry_loads_its_rows(tmp_path: Path) -> None:
    reg = load_registry(_write(tmp_path, _WARN_ROW.format(id="w1") + _BLOCK_ROW))
    assert [r.id for r in reg.rows] == ["w1", "b1"]
    block = reg.row("b1")
    assert block.cls == "block" and block.harm == "wrong"
    assert block.surfaces == {"release-gate": ("6a",)}


def test_a_missing_field_is_refused_naming_the_row(tmp_path: Path) -> None:
    body = _WARN_ROW.format(id="w1").replace("    reason: completeness only\n", "")
    with pytest.raises(RegistryError, match=r"w1.*reason"):
        load_registry(_write(tmp_path, body))


def test_an_unknown_class_is_refused(tmp_path: Path) -> None:
    body = _WARN_ROW.format(id="w1").replace("class: warn", "class: advisory")
    with pytest.raises(RegistryError, match=r"w1.*class.*advisory"):
        load_registry(_write(tmp_path, body))


@pytest.mark.parametrize("field", ["harm", "decision"])
def test_a_block_row_needs_harm_and_decision(tmp_path: Path, field: str) -> None:
    body = "\n".join(ln for ln in _BLOCK_ROW.splitlines() if not ln.strip().startswith(field))
    with pytest.raises(RegistryError, match=rf"b1.*{field}"):
        load_registry(_write(tmp_path, body + "\n"))


def test_a_duplicate_id_is_refused(tmp_path: Path) -> None:
    body = _WARN_ROW.format(id="w1") + _WARN_ROW.format(id="w1")
    with pytest.raises(RegistryError, match=r"duplicate id.*w1"):
        load_registry(_write(tmp_path, body))


def test_a_row_with_no_class_says_new_rows_default_to_warn(tmp_path: Path) -> None:
    body = _WARN_ROW.format(id="w1").replace("    class: warn\n", "")
    with pytest.raises(RegistryError, match=r"w1.*new rows default to `warn`"):
        load_registry(_write(tmp_path, body))


@pytest.mark.parametrize("head", ["", "version: 2\n", "version: '1'\n"])
def test_a_registry_that_is_not_version_1_is_refused(tmp_path: Path, head: str) -> None:
    path = tmp_path / "checks.yaml"
    path.write_text(head + "checks:\n" + _WARN_ROW.format(id="w1"), encoding="utf-8")
    with pytest.raises(RegistryError, match="version"):
        load_registry(path)
