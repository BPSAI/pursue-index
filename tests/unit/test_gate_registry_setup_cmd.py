"""A ``setup:`` entry may declare the command(s) its surface step starts.

``cmd`` is one command template string or a list of them. The loader keeps
them as a tuple and refuses an empty string, an empty list or a non-string
item, saying what is wrong, why, how to fix it and that there is no bypass.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pursue_index.gates.registry import RegistryError, load_registry

_ROW = """\
  - id: w1
    cmd: python scripts/x.py
    class: warn
    reason: completeness only
    reads: [manifest]
    surfaces:
      ship-ready: x
"""


def _load(tmp_path: Path, setup_line: str):
    path = tmp_path / "checks.yaml"
    path.write_text(f"version: 1\nchecks:\n{_ROW}setup:\n  - {setup_line}\n", encoding="utf-8")
    return load_registry(path)


def test_a_setup_entry_without_cmd_has_an_empty_cmd(tmp_path: Path) -> None:
    reg = _load(tmp_path, "{surface: autopilot, entry: e, reason: r}")
    assert reg.setup[0].cmd == ()


def test_a_setup_cmd_string_becomes_a_one_tuple(tmp_path: Path) -> None:
    reg = _load(tmp_path, "{surface: autopilot, entry: e, reason: r, cmd: pursue ingest run}")
    assert reg.setup[0].cmd == ("pursue ingest run",)


def test_a_setup_cmd_list_becomes_a_tuple(tmp_path: Path) -> None:
    reg = _load(tmp_path, "{surface: autopilot, entry: e, reason: r, cmd: [git status, git add]}")
    assert reg.setup[0].cmd == ("git status", "git add")


@pytest.mark.parametrize("cmd", ['""', '"   "', "[]", "[git status, '']", "[git status, 3]",
                                 "3", "null", "{a: b}"])
def test_a_bad_setup_cmd_is_refused_with_what_why_and_fix(tmp_path: Path, cmd: str) -> None:
    with pytest.raises(RegistryError) as err:
        _load(tmp_path, f"{{surface: autopilot, entry: e, reason: r, cmd: {cmd}}}")
    message = str(err.value)
    assert "setup entry 'e'" in message and "cmd" in message          # what
    assert "non-empty" in message                                      # why
    assert "fix:" in message and "omit" in message                     # fix
    assert "no bypass" in message                                      # bypass
