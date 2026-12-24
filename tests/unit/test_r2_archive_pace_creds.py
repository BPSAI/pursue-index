"""Request pacing and the R2 account-id aliases of ``r2_archive_assets.py``."""

from __future__ import annotations

import sys
import types

import pytest

from tests.unit.r2_verify_harness import OLD_BODY, World


@pytest.fixture
def w(tmp_path, monkeypatch):
    world = World(tmp_path, monkeypatch)
    world.slept: list[float] = []
    monkeypatch.setattr("_r2_pace._sleep", world.slept.append)
    return world


def test_requests_to_the_asset_host_are_paced(w):
    w.add_card(1)  # net-new: HEAD then GET
    w.add_card(2)
    assert w.run("--pace-seconds", "0.5") == 0
    assert len(w.headed) + len(w.fetched) == 4
    assert w.slept == [0.5, 0.5, 0.5]  # between requests, never before the first


def test_the_head_pass_is_paced_too(w):
    for n in (1, 2, 3):
        w.add_card(n, prior=OLD_BODY)  # HEAD matches: no GET
    assert w.run("--pace-seconds", "2") == 0
    assert w.fetched == [] and w.slept == [2.0, 2.0]


def test_the_default_pace_is_one_second(w):
    w.add_card(1)
    assert w.run() == 0
    assert w.slept and set(w.slept) == {1.0}


def test_pace_zero_never_sleeps_and_a_negative_pace_is_refused(w):
    w.add_card(1)
    assert w.run("--pace-seconds", "0") == 0 and w.slept == []
    with pytest.raises(SystemExit):
        w.run("--pace-seconds", "-1")


def _fake_boto3(monkeypatch) -> list[dict]:
    calls: list[dict] = []
    mod = types.ModuleType("boto3")
    mod.client = lambda *a, **k: calls.append(k) or object()
    monkeypatch.setitem(sys.modules, "boto3", mod)
    for key in ("CF_ACCOUNT_ID", "PURSUE_CF_ACCOUNT_ID", "R2_ACCOUNT_ID"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("R2_ACCESS_KEY_ID", "k")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "s")
    return calls


def test_r2_account_id_is_accepted_as_the_primary_account(monkeypatch):
    from _r2_creds import make_r2_client

    calls = _fake_boto3(monkeypatch)
    monkeypatch.setenv("R2_ACCOUNT_ID", "acct3")
    assert make_r2_client() is not None
    assert calls[0]["endpoint_url"] == "https://acct3.r2.cloudflarestorage.com"


def test_account_id_precedence_is_cf_then_pursue_then_r2(monkeypatch):
    from _r2_creds import make_r2_client

    calls = _fake_boto3(monkeypatch)
    monkeypatch.setenv("R2_ACCOUNT_ID", "acct3")
    monkeypatch.setenv("PURSUE_CF_ACCOUNT_ID", "acct2")
    make_r2_client()
    monkeypatch.setenv("CF_ACCOUNT_ID", "acct1")
    make_r2_client()
    assert [c["endpoint_url"].split("//")[1].split(".")[0] for c in calls] == ["acct2", "acct1"]


def test_the_missing_credentials_message_names_every_account_alias(monkeypatch, capsys):
    from _r2_creds import make_r2_client

    _fake_boto3(monkeypatch)
    monkeypatch.delenv("R2_SECRET_ACCESS_KEY")
    assert make_r2_client() is None
    out = capsys.readouterr().out
    assert all(k in out for k in ("CF_ACCOUNT_ID", "PURSUE_CF_ACCOUNT_ID", "R2_ACCOUNT_ID"))


def test_a_scoped_run_with_a_failing_fetch_exits_one_but_an_unscoped_run_does_not(w, monkeypatch):
    a = w.add_card(1)

    def boom(u, dest, **_limits):
        raise RuntimeError("404")

    monkeypatch.setattr("r2_archive_assets.fetch_asset", boom)
    wl = w.tmp / "worklist.txt"
    wl.write_text(f"{a}\n")
    assert w.run("--worklist", str(wl)) == 1
    assert w.run() == 0  # unscoped: today's exit behaviour


def test_the_head_preflight_paces_each_redirect_hop(w, monkeypatch):
    w.add_card(1)
    seen: dict = {}

    def head_two_redirects(u, allowed_hosts=None, *, before_request=None):
        seen["before_request"] = before_request
        for _ in range(3):  # the original request plus two redirect hops
            if before_request is not None:
                before_request()
        return (None, None, None)

    waits: list[int] = []
    monkeypatch.setattr("r2_archive_assets.head_asset", head_two_redirects)

    def wait(self):
        waits.append(1)

    monkeypatch.setattr("_r2_pace.Pacer.wait", wait)
    assert w.run() == 0
    # Three paced HEAD hops (no separate wait before the HEAD) + one paced GET.
    assert len(waits) == 4
    assert seen["before_request"].__name__ == "wait"
    assert seen["before_request"].__self__.__class__.__name__ == "Pacer"


def test_the_archive_wires_the_pacer_into_the_fetch(w, monkeypatch):
    w.add_card(1)
    seen: list = []
    real = w._fetch

    def spy(u, dest, **limits):
        seen.append(limits.get("before_request"))
        return real(u, dest, **limits)

    monkeypatch.setattr("r2_archive_assets.fetch_asset", spy)
    assert w.run() == 0
    assert len(seen) == 1 and seen[0].__name__ == "wait"
    assert seen[0].__self__.__class__.__name__ == "Pacer"
