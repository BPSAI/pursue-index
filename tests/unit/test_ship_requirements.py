"""The ship-ready install is pinned: ``requirements-ship.txt`` matches ``pyproject.toml``.

``[tool.pursue.ship].extras`` names the extras the operator's ship-ready venv
installs, and ``make ship-lock`` compiles them into a hash-pinned
``requirements-ship.txt``. These checks read the two files only, so they catch
a stale lock without resolving anything.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "requirements-ship.txt"

# The host the lock is installed on. Markers naming anything else keep the
# running interpreter's values.
TARGET = {
    "python_version": "3.12",
    "python_full_version": "3.12.0",
    "sys_platform": "linux",
    "platform_system": "Linux",
    "platform_machine": "x86_64",
    "os_name": "posix",
    "implementation_name": "cpython",
    "platform_python_implementation": "CPython",
}

PIN = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?==")


def _pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _ship_extras() -> list[str]:
    return _pyproject()["tool"]["pursue"]["ship"]["extras"]


def _lock_lines() -> list[str]:
    return LOCK.read_text(encoding="utf-8").splitlines()


def _applies(requirement: Requirement) -> bool:
    return requirement.marker is None or requirement.marker.evaluate(TARGET)


def _pinned_names() -> set[str]:
    """Names pinned for the target host."""
    names = set()
    for line in _lock_lines():
        if not PIN.match(line):
            continue
        requirement = Requirement(line.rstrip(" \\"))
        if _applies(requirement):
            names.add(canonicalize_name(requirement.name))
    return names


def test_ship_extras_are_declared_optional_dependencies() -> None:
    extras = _ship_extras()

    assert isinstance(extras, list) and extras
    assert all(isinstance(name, str) and name for name in extras)
    assert set(extras) <= set(_pyproject()["project"]["optional-dependencies"])


def test_every_direct_requirement_is_pinned() -> None:
    project = _pyproject()["project"]
    requirements = list(project["dependencies"])
    for extra in _ship_extras():
        requirements += project["optional-dependencies"][extra]
    wanted = {
        canonicalize_name(r.name) for r in map(Requirement, requirements) if _applies(r)
    }

    assert sorted(wanted - _pinned_names()) == []


def test_every_pin_carries_a_hash() -> None:
    lines = _lock_lines()
    pins = [i for i, line in enumerate(lines) if PIN.match(line)]
    unhashed = [
        lines[i]
        for i in pins
        if not (
            lines[i].endswith("\\")
            and i + 1 < len(lines)
            and lines[i + 1].lstrip().startswith("--hash=sha256:")
        )
    ]

    assert pins
    assert unhashed == []


def test_header_compile_command_names_exactly_the_ship_extras() -> None:
    commands = [
        line for line in _lock_lines() if line.startswith("#") and "uv pip compile" in line
    ]

    assert len(commands) == 1
    assert sorted(re.findall(r"--extra[ =](\S+)", commands[0])) == sorted(_ship_extras())
    assert "--all-extras" not in commands[0]


def test_the_project_itself_is_not_pinned() -> None:
    assert "pursue-index" not in _pinned_names()
    assert not [line for line in _lock_lines() if line.startswith(("pursue-index==", "-e "))]


PINNED_INSTALL = "pip install --require-hashes --no-deps -r requirements-ship.txt"
# Where the ship-ready venv install is prescribed to the operator.
CONSUMERS = ("docs/runbooks/ship-tranche.md", "scripts/check_ship_env.py")


def test_the_ship_install_guidance_uses_the_pinned_lock() -> None:
    """The runbook and the ship-env guard's fix point at requirements-ship.txt, never an
    unpinned ``pip install -e '.[extras]'``."""
    for rel in CONSUMERS:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert PINNED_INSTALL in text, rel
        assert not re.search(r"pip install -e ['\"]?\.\[", text), rel
