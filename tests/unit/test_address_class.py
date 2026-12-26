"""The shared outbound address check: one stdlib-only definition every fetch path uses.

``pursue_index.address_class`` is loaded by file path from the scripts (the Wayback ones run
on a bare interpreter), so it must import only the standard library. No test here resolves a
real name: a resolver is passed in.
"""

from __future__ import annotations

import ast
import inspect
import ipaddress
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from pursue_index import address_class
from pursue_index.address_class import (
    NonPublicAddressError,
    UnresolvedHostError,
    is_public_address,
    literal_address,
    public_addresses,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
LEAF = REPO_ROOT / "src" / "pursue_index" / "address_class.py"
SCRIPTS = REPO_ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _imported_roots(path: Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Import):
            roots |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_the_leaf_imports_only_the_standard_library() -> None:
    extra = _imported_roots(LEAF) - set(sys.stdlib_module_names) - {"__future__"}
    assert not extra, f"address_class.py must stay stdlib-only, imports {sorted(extra)}"


def test_the_wayback_scripts_import_with_the_package_blocked() -> None:
    code = (
        "import sys\n"
        "sys.modules['pursue_index'] = None\n"
        f"sys.path.insert(0, {str(SCRIPTS)!r})\n"
        "import _wayback_cli, _wayback_sitemap\n"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr


def test_every_caller_runs_the_same_definition() -> None:
    import _address_check
    import _r2_hosts
    import _wayback_cli
    import _wayback_origin

    from pursue_index import redirect_hop

    assert Path(inspect.getsourcefile(_address_check.public_addresses)).resolve() == LEAF
    assert _r2_hosts.public_addresses is _address_check.public_addresses
    assert _wayback_origin.public_addresses is _address_check.public_addresses
    assert _wayback_cli.is_public_address is _address_check.is_public_address
    assert redirect_hop.public_addresses is address_class.public_addresses


@pytest.mark.parametrize(
    "ip",
    [
        "224.0.0.1", "239.255.255.250", "ff02::1", "ff0e::1", "fec0::1", "fe80::1",
        "169.254.169.254", "127.0.0.1", "::1", "0.0.0.0", "::", "10.0.0.1", "172.16.0.1",
        "192.168.1.1", "fc00::1", "100.64.0.1", "240.0.0.1", "255.255.255.255", "192.0.2.1",
        "2001:db8::1", "::ffff:127.0.0.1", "::ffff:224.0.0.1", "::127.0.0.1", "64:ff9b::808:808",
        "2002:808:808::1",
    ],
)
def test_non_public_addresses(ip: str) -> None:
    assert not is_public_address(ipaddress.ip_address(ip))


@pytest.mark.parametrize("ip", ["8.8.8.8", "93.184.216.34", "2606:4700:4700::1111", "::ffff:8.8.8.8"])
def test_public_addresses(ip: str) -> None:
    assert is_public_address(ipaddress.ip_address(ip))


@pytest.mark.parametrize(
    ("host", "expected"),
    [("127.0.0.1", "127.0.0.1"), ("[::1]", "::1"), ("fe80::1%eth0", "fe80::1"), ("example.com", None)],
)
def test_literal_address(host: str, expected: str | None) -> None:
    got = literal_address(host)
    assert (str(got) if got is not None else None) == expected


def _answers(*ips: str):
    def resolve(host, port):
        return [
            (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))
            for ip in ips
        ]

    return resolve


def test_all_answers_are_returned_once_in_order() -> None:
    assert public_addresses("h", 443, _answers("8.8.8.8", "1.1.1.1", "8.8.8.8")) == ["8.8.8.8", "1.1.1.1"]


def test_one_non_public_answer_refuses_the_host() -> None:
    with pytest.raises(NonPublicAddressError, match="non-public"):
        public_addresses("h", 443, _answers("8.8.8.8", "10.0.0.1"))


def test_no_answer_or_a_failed_lookup_is_unresolved() -> None:
    def fails(host, port):
        raise socket.gaierror("no such name")

    with pytest.raises(UnresolvedHostError):
        public_addresses("h", 443, _answers())
    with pytest.raises(UnresolvedHostError):
        public_addresses("h", 443, fails)


def test_the_default_resolver_is_looked_up_at_call_time(monkeypatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _answers("10.0.0.1"))
    with pytest.raises(NonPublicAddressError):
        public_addresses("h", 443)
