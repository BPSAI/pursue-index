"""Only a host off the approved list raises ``FetchRefusedError``; every other refusal is charged."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import _r2_hosts
from _r2_url import FetchLimitError, FetchRefusedError


def _address(monkeypatch):
    def refuse(*_a, **_k):
        raise _r2_hosts.NonPublicAddressError("resolves to a non-public address")

    monkeypatch.setattr(_r2_hosts, "public_addresses", refuse)
    _r2_hosts.check_resolved("https://www.war.gov/a.pdf", frozenset({"www.war.gov"}))


REFUSALS = {
    "host": lambda mp: _r2_hosts.check_host("https://evil.example.net/a", frozenset({"www.war.gov"})),
    "scheme": lambda mp: _r2_hosts.check_scheme("http://www.war.gov/a"),
    "redirect scheme": lambda mp: _r2_hosts.check_hop("https://www.war.gov/a", "http://www.war.gov/b"),
    "redirect port": lambda mp: _r2_hosts.check_hop("https://www.war.gov/a", "https://www.war.gov:8443/b"),
    "address": _address,
}


def test_an_unapproved_host_raises_fetch_refused_error(monkeypatch):
    with pytest.raises(FetchRefusedError):
        REFUSALS["host"](monkeypatch)


@pytest.mark.parametrize("site", [k for k in REFUSALS if k != "host"])
def test_every_other_refusal_is_a_plain_fetch_limit_error(site, monkeypatch):
    with pytest.raises(FetchLimitError) as caught:
        REFUSALS[site](monkeypatch)
    assert not isinstance(caught.value, FetchRefusedError)


def test_refused_is_a_fetch_limit_error():
    assert issubclass(FetchRefusedError, FetchLimitError)
