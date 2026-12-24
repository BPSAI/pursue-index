"""Autopilot children get an allowlisted environment, never the parent's.

Every child gets process basics, the SSH agent, the non-secret PURSUE_*
settings, this package's PYTHONPATH and NO_PURSUE_DOTENV=1. Only
`pursue storage verify` also gets the storage credentials.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from pursue_index.tranche_autopilot import AutopilotConfig, ExitCode, run_autopilot
from pursue_index.tranche_autopilot.child_env import (
    IMPORT_VARS,
    PURSUE_ALLOWED,
    PURSUE_EXCLUDED,
    STORAGE_ACCOUNT_KEYS,
    STORAGE_KEYS,
    STORAGE_PRESENT,
    STORAGE_SECRET_KEYS,
    base_env,
    git_env,
    storage_env,
)
from tests.support.autopilot_fakes import SHA, FakeRunner, make_checkout, make_ship_python, receipt
from tests.support.autopilot_gate_fakes import gate_entry

_PARENT = {
    "PATH": "/usr/bin", "HOME": "/home/op", "SSH_AUTH_SOCK": "/tmp/agent",
    "PURSUE_DATA_ROOT": "/data", "PURSUE_LOG_LEVEL": "INFO", "PURSUE_CF_API_TOKEN": "x",
    "PURSUE_DB_URL": "postgres://u:p@h/db", "PURSUE_SOMETHING_NEW": "x",
    "ANTHROPIC_API_KEY": "x", "VOYAGE_API_KEY": "x", "GH_TOKEN": "x", "GITHUB_TOKEN": "x",
    "GIT_SSH_COMMAND": "x", "PYTHONPATH": "/evil", "LD_PRELOAD": "x",
    "R2_ACCESS_KEY_ID": "x", "R2_SECRET_ACCESS_KEY": "x", "BACKUP_R2_SECRET_ACCESS_KEY": "x",
}


def test_the_base_env_is_an_allowlist() -> None:
    env = base_env(_PARENT, "/pkg/src")
    # No SSH agent, no credential, and no PURSUE_* name off the allowlist.
    assert set(env) == {"PATH", "HOME", "PURSUE_DATA_ROOT", "PURSUE_LOG_LEVEL",
                        "NO_PURSUE_DOTENV", "PYTHONPATH"}
    assert env["NO_PURSUE_DOTENV"] == "1" and env["PYTHONPATH"] == "/pkg/src"


def test_the_storage_env_holds_only_storage_keys() -> None:
    assert set(storage_env(_PARENT)) == {"R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY",
                                         "BACKUP_R2_SECRET_ACCESS_KEY"}
    assert set(storage_env(_PARENT)) <= set(STORAGE_KEYS)


_SECRETS = {
    "R2_ACCESS_KEY_ID": "fixture-ak-1", "R2_SECRET_ACCESS_KEY": "fixture-sk-1",
    "BACKUP_R2_ACCESS_KEY_ID": "fixture-ak-2", "BACKUP_R2_SECRET_ACCESS_KEY": "fixture-sk-2",
}
_ACCOUNTS = {"R2_ACCOUNT_ID": "acct-primary", "BACKUP_R2_ACCOUNT_ID": "acct-backup"}
_FULL = {**_SECRETS, **_ACCOUNTS}


def test_the_split_tuples_union_to_the_storage_keys() -> None:
    assert set(STORAGE_SECRET_KEYS) | set(STORAGE_ACCOUNT_KEYS) == set(STORAGE_KEYS)
    assert not set(STORAGE_SECRET_KEYS) & set(STORAGE_ACCOUNT_KEYS)


def test_storage_env_passes_markers_for_secrets_and_accounts_unchanged() -> None:
    env = storage_env({**_FULL, "PATH": "/usr/bin"})
    assert not set(env.values()) & set(_SECRETS.values())
    assert {k: env[k] for k in _SECRETS} == dict.fromkeys(_SECRETS, STORAGE_PRESENT)
    assert {k: env[k] for k in _ACCOUNTS} == _ACCOUNTS
    assert set(env) == set(STORAGE_KEYS)


def test_an_unset_or_empty_secret_is_absent_from_the_storage_env() -> None:
    parent = {**_FULL, "R2_SECRET_ACCESS_KEY": "", "BACKUP_R2_ACCESS_KEY_ID": ""}
    del parent["BACKUP_R2_SECRET_ACCESS_KEY"]
    env = storage_env(parent)
    assert set(env) == {"R2_ACCESS_KEY_ID", "R2_ACCOUNT_ID", "BACKUP_R2_ACCOUNT_ID"}


def test_the_storage_verdict_is_the_same_with_markers() -> None:
    from pursue_index.storage.contract import verify_storage_contract

    same_acct = {**_FULL, "BACKUP_R2_ACCOUNT_ID": "acct-primary"}
    no_primary_secret = {k: v for k, v in _FULL.items() if k != "R2_SECRET_ACCESS_KEY"}
    no_backup = {k: v for k, v in _FULL.items() if not k.startswith("BACKUP_")}
    empty = {**_FULL, **dict.fromkeys(_SECRETS, "")}
    blank = {**_FULL, **dict.fromkeys(_SECRETS, "  \t ")}
    for parent in (_FULL, no_primary_secret, no_backup, same_acct, empty, blank):
        real = verify_storage_contract({"PURSUE_DATA_ROOT": "/x", **parent})
        marked = verify_storage_contract({"PURSUE_DATA_ROOT": "/x", **storage_env(parent)})
        assert (marked.ok, marked.missing, marked.same_account_backup) == (
            real.ok, real.missing, real.same_account_backup)
    assert verify_storage_contract({"PURSUE_DATA_ROOT": "/x", **storage_env(same_acct)}
                                   ).same_account_backup


def test_the_contract_counts_the_presence_marker_as_present() -> None:
    from pursue_index.storage.contract import verify_storage_contract

    assert STORAGE_PRESENT == "<set:presence-marker>"
    verdict = verify_storage_contract(
        {"PURSUE_DATA_ROOT": "/x", **dict.fromkeys(STORAGE_SECRET_KEYS, STORAGE_PRESENT),
         **_ACCOUNTS})
    assert verdict.ok and not verdict.missing


def test_git_env_drops_storage_and_import_names_and_keeps_path_and_home() -> None:
    parent = {"PATH": "/usr/bin", "HOME": "/home/op", "LANG": "C",
              **dict.fromkeys(STORAGE_KEYS, "v"), **dict.fromkeys(IMPORT_VARS, "v")}
    env = git_env(parent)
    assert not set(env) & (set(STORAGE_KEYS) | set(IMPORT_VARS))
    assert env["PATH"] == "/usr/bin" and env["HOME"] == "/home/op" and env["LANG"] == "C"


def test_the_subprocess_runner_requires_an_explicit_env(tmp_path: Path) -> None:
    import pytest

    from pursue_index.tranche_autopilot.runner import SubprocessRunner

    with pytest.raises(TypeError):
        SubprocessRunner()(["git", "--version"], cwd=tmp_path, timeout=5)  # type: ignore[call-arg]


def test_a_full_run_leaks_no_secret_through_any_call_or_record(
        tmp_path: Path, monkeypatch) -> None:
    for key, value in _SECRETS.items():
        monkeypatch.setenv(key, value)
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    (tmp_path / "root").mkdir()
    code = run_autopilot(AutopilotConfig(
        SHA, tmp_path / "result.json", repo, runner,
        base_env(_PARENT | _FULL | {"PURSUE_DATA_ROOT": str(tmp_path / "root")}, "/pkg/src"),
        lambda _r: 0, storage_env=storage_env(_PARENT | _FULL),
        ship_python=make_ship_python(tmp_path)))
    assert code == ExitCode.DONE
    assert runner.calls and all(env is not None for env in runner.envs)
    secrets = set(_SECRETS.values())
    for argv, env in zip(runner.calls, runner.envs, strict=True):
        assert not secrets & set(env.values()), argv
        assert not any(sec in arg for sec in secrets for arg in argv), argv
    texts = [tmp_path / "result.json", *(p for p in tmp_path.rglob("*")
                                         if p.is_file() and ".git" not in p.parts
                                         and p.suffix in {".json", ".md", ".txt"})]
    for path in texts:
        body = path.read_text(errors="ignore")
        assert not any(sec in body for sec in secrets), path


def test_the_storage_verify_call_receives_no_secret_value(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    (tmp_path / "root").mkdir()
    code = run_autopilot(AutopilotConfig(
        SHA, tmp_path / "result.json", repo, runner,
        base_env(_PARENT | _FULL | {"PURSUE_DATA_ROOT": str(tmp_path / "root")}, "/pkg/src"),
        lambda _r: 0, storage_env=storage_env(_PARENT | _FULL),
        ship_python=make_ship_python(tmp_path)))
    assert code == ExitCode.DONE
    seen = 0
    for argv, env in zip(runner.calls, runner.envs, strict=True):
        assert env is not None
        assert not set(env.values()) & set(_SECRETS.values()), argv
        if gate_entry(argv) == "storage-verify":
            seen += 1
            assert env["R2_SECRET_ACCESS_KEY"] == STORAGE_PRESENT
    assert seen == 1


def test_only_storage_verify_gets_the_storage_credentials(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    (tmp_path / "root").mkdir()
    code = run_autopilot(AutopilotConfig(
        SHA, tmp_path / "result.json", repo, runner,
        base_env(_PARENT | {"PURSUE_DATA_ROOT": str(tmp_path / "root")}, "/pkg/src"),
        lambda _r: 0, storage_env=storage_env(_PARENT), ship_python=make_ship_python(tmp_path)))
    assert code == ExitCode.DONE
    for argv, env in zip(runner.calls, runner.envs, strict=True):
        assert env is not None
        has_storage = "R2_SECRET_ACCESS_KEY" in env
        assert has_storage == (gate_entry(argv) == "storage-verify"), argv
        assert "SSH_AUTH_SOCK" not in env, argv
        assert "ANTHROPIC_API_KEY" not in env and "GH_TOKEN" not in env


def test_every_pursue_name_in_the_code_is_allowed_or_excluded() -> None:
    root = Path(__file__).resolve().parents[2]
    found = subprocess.run(
        ["git", "-C", str(root), "grep", "-ohE", r"PURSUE_[A-Za-z0-9_]+", "--",
         "src", "scripts", "Makefile", "web/scripts", "web/src"],
        capture_output=True, text=True, check=True).stdout.split()
    # Whole tokens only: web/src/data holds upstream text (e.g. a file named
    # "..._PURSUE_Final_...jpg"), and a mixed-case token is never an env name.
    names = {n for n in found if re.fullmatch(r"PURSUE_[A-Z0-9_]*[A-Z0-9]", n)}
    names -= {"PURSUE_ALLOWED", "PURSUE_EXCLUDED"}  # the lists themselves
    unclassified = names - set(PURSUE_ALLOWED) - set(PURSUE_EXCLUDED)
    assert not unclassified, f"classify these in tranche_autopilot/child_env.py: {unclassified}"


def test_the_storage_credentials_are_not_in_the_config_repr(tmp_path: Path) -> None:
    cfg = AutopilotConfig(SHA, tmp_path / "r.json", tmp_path, FakeRunner(tmp_path), {},
                          lambda _r: 0, storage_env={"R2_SECRET_ACCESS_KEY": "s3cr3t-value"})
    assert "s3cr3t-value" not in repr(cfg)



def test_a_local_url_rewrite_cannot_run_code_during_the_fetch(tmp_path: Path) -> None:
    """Real git: an insteadOf that rewrites the URL to ext:: or ssh is refused
    by the transport allowlist before anything runs (no network needed)."""
    import os

    from pursue_index.tranche_autopilot.child_env import FETCH_ENV, fetch_argv

    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    marker = tmp_path / "ran"
    for rewrite in (f"ext::sh -c touch% {marker}", "ssh://git@example.invalid/"):
        subprocess.run(["git", "-C", str(repo), "config", "--replace-all",
                        f"url.{rewrite}.insteadOf", "https://github.com/"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "core.sshCommand", f"touch {marker}"],
                       check=True)
        done = subprocess.run(fetch_argv("BPSAI/pursue-index"), cwd=repo, capture_output=True,
                              text=True, timeout=30,
                              env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), **FETCH_ENV})
        assert done.returncode != 0 and "not allowed" in done.stderr, done.stderr
        assert not marker.exists()
        subprocess.run(["git", "-C", str(repo), "config", "--unset-all",
                        f"url.{rewrite}.insteadOf"], check=True)


def _step_envs(tmp_path: Path) -> dict[str, dict[str, str]]:
    """The environment each child command got, keyed by the step's command."""
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    (tmp_path / "root").mkdir()
    code = run_autopilot(AutopilotConfig(
        SHA, tmp_path / "result.json", repo, runner,
        base_env(_PARENT | {"PURSUE_DATA_ROOT": str(tmp_path / "root")}, "/pkg/src"),
        lambda _r: 0, storage_env=storage_env(_PARENT), ship_python=make_ship_python(tmp_path)))
    assert code == ExitCode.DONE
    seen: dict[str, dict[str, str]] = {}
    for argv, env in zip(runner.calls, runner.envs, strict=True):
        if env is not None and argv[0] != "git":
            entry = gate_entry(argv)
            seen[f"gates {entry}" if entry else " ".join(argv[:3])] = dict(env)
    return seen


def test_each_step_gets_only_the_home_and_path_it_needs(tmp_path: Path) -> None:
    seen = _step_envs(tmp_path)

    # The release build and its web tests run tools found on PATH and keep
    # caches in HOME; they run in the ship-ready runner call.
    env = seen["gates ship-ready"]
    assert env["PATH"] == "/usr/bin" and env["HOME"] == "/home/op"
    assert not any(k.startswith(("make", "npm")) for k in seen)
    # The ingest commands find git on PATH; nothing they run reads HOME.
    for name in ("pursue ingest approve", "pursue ingest run"):
        env = next(e for k, e in seen.items() if k.startswith(name))
        assert env["PATH"] == "/usr/bin" and "HOME" not in env, name
    # The storage check holds the storage credentials and needs neither.
    env = seen["gates storage-verify"]
    assert "PATH" not in env and "HOME" not in env
    assert "R2_SECRET_ACCESS_KEY" in env
