"""The address errors are one class whether the check is loaded as a package module or by path.

``scripts/_address_check.py`` loads ``src/pursue_index/address_class.py`` by file path so the
bare-interpreter scripts need no installed dependencies. An error raised on one side must be
caught by an ``except`` naming the class from the other side.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SCRIPTS = _REPO / "scripts"
_SRC = _REPO / "src"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _address_check  # noqa: E402

from pursue_index import address_class  # noqa: E402


def test_the_script_side_classes_are_the_package_classes() -> None:
    assert _address_check.NonPublicAddressError is address_class.NonPublicAddressError
    assert _address_check.UnresolvedHostError is address_class.UnresolvedHostError


def test_an_error_raised_script_side_is_caught_by_the_package_class() -> None:
    def resolve(host, port):
        return [(2, 1, 6, "", ("127.0.0.1", port))]

    with pytest.raises(address_class.NonPublicAddressError):
        _address_check.public_addresses("example.test", 443, resolve)


def test_an_unresolved_error_raised_package_side_is_caught_by_the_script_class() -> None:
    def resolve(host, port):
        raise OSError("no such host")

    with pytest.raises(_address_check.UnresolvedHostError):
        address_class.public_addresses("example.test", 443, resolve)


def test_a_bare_script_load_then_a_package_import_gives_one_class() -> None:
    code = (
        "import sys\n"
        f"sys.path.insert(0, {str(_SCRIPTS)!r})\n"
        f"sys.path.insert(0, {str(_SRC)!r})\n"
        "import _address_check\n"
        "from pursue_index import address_class\n"
        "assert _address_check.NonPublicAddressError is address_class.NonPublicAddressError\n"
        "assert _address_check.UnresolvedHostError is address_class.UnresolvedHostError\n"
    )
    out = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60
    )
    assert out.returncode == 0, out.stderr


def test_a_failed_load_leaves_no_module_entry(monkeypatch, tmp_path) -> None:
    name = "pursue_index.address_class"
    monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setattr(_address_check, "__file__", str(tmp_path / "scripts" / "_address_check.py"))
    leaf = tmp_path / "src" / "pursue_index"
    leaf.mkdir(parents=True)
    (leaf / "address_class.py").write_text("raise RuntimeError('load fails')\n")
    with pytest.raises(RuntimeError, match="load fails"):
        _address_check._load()
    assert name not in sys.modules


def test_a_load_does_not_remove_an_entry_that_was_already_there(monkeypatch) -> None:
    sentinel = object()
    monkeypatch.setitem(sys.modules, "pursue_index.address_class", sentinel)
    assert _address_check._load() is sentinel
    assert sys.modules["pursue_index.address_class"] is sentinel


def test_a_script_load_with_the_package_blocked_still_works() -> None:
    code = (
        "import sys\n"
        "sys.modules['pursue_index'] = None\n"
        f"sys.path.insert(0, {str(_SCRIPTS)!r})\n"
        "import _address_check\n"
        "assert issubclass(_address_check.UnresolvedHostError, _address_check.NonPublicAddressError)\n"
    )
    out = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60
    )
    assert out.returncode == 0, out.stderr
