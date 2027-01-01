"""Suite-wide isolation from the invoking shell's configuration.

The suite must give the same result whether or not the shell that runs it has
``PURSUE_*`` variables exported or a ``.env`` next to the working directory.

At import time, before anything imports ``pursue_index`` (whose
``__init__`` builds the settings singleton and configures logging from it),
this module:

* removes every ``PURSUE_*`` variable from ``os.environ`` for the session;
* sets ``NO_PURSUE_DOTENV=1``, the test-only switch ``Settings`` reads when
  its class is defined, so neither this interpreter nor any subprocess it
  spawns (scripts, the ``pursue`` CLI) reads a ``.env`` file. The name is
  deliberately outside the ``PURSUE_`` prefix so the strip never removes it;
* sets ``COLUMNS=200``, so CLI output (argparse help, rich/typer messages)
  wraps the same way whatever the invoking terminal's width. A narrow shell
  otherwise splits asserted phrases across lines.

Every test then additionally starts with no ``PURSUE_*`` variable (a test's
own ``monkeypatch.setenv`` runs after this and wins) and an unbuilt lazy
``settings`` singleton, so nothing cached by an earlier test leaks in.
"""

from __future__ import annotations

import os
import sys

_PRELOADED = "pursue_index" in sys.modules

for _name in list(os.environ):
    if _name.upper().startswith("PURSUE_"):
        del os.environ[_name]
os.environ["NO_PURSUE_DOTENV"] = "1"
os.environ["COLUMNS"] = "200"

from collections.abc import Iterator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

import pursue_index  # noqa: E402
from pursue_index.config.settings import Settings, settings  # noqa: E402


def reset_pursue_settings() -> None:
    """Drop the lazy ``settings`` singleton's cached ``Settings`` so the next
    attribute access rebuilds it from the current environment."""
    settings.__dict__.pop("_settings", None)


if _PRELOADED:
    # Something imported the package before this conftest stripped the
    # environment; rebuild settings and logging from the clean state.
    Settings.model_config["env_file"] = None
    reset_pursue_settings()
    pursue_index._configure_logging()


@pytest.fixture(autouse=True)
def _hermetic_pursue_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in list(os.environ):
        if name.upper().startswith("PURSUE_"):
            monkeypatch.delenv(name)
    # A named sign-in in the caller's shell would win over every test's key.
    monkeypatch.delenv("ANTHROPIC_PROFILE", raising=False)
    monkeypatch.setenv("NO_PURSUE_DOTENV", "1")
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    reset_pursue_settings()
    yield
    reset_pursue_settings()


class MemoryKeyring:
    """An in-memory keyring backend, built lazily so ``keyring`` loads only here."""

    @staticmethod
    def make(entries: dict[tuple[str, str], str] | None = None) -> object:
        from keyring.backend import KeyringBackend

        class _Memory(KeyringBackend):
            priority = 1  # type: ignore[assignment]

            def __init__(self) -> None:
                super().__init__()
                self.entries = dict(entries or {})

            def get_password(self, service: str, username: str) -> str | None:
                return self.entries.get((service, username))

            def set_password(self, service: str, username: str, password: str) -> None:
                self.entries[(service, username)] = password

            def delete_password(self, service: str, username: str) -> None:
                self.entries.pop((service, username), None)

        return _Memory()


@pytest.fixture(autouse=True)
def _empty_keyring() -> Iterator[None]:
    """No test reads the operator's real OS keyring: each starts with an empty one."""
    import keyring

    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring.make())  # type: ignore[arg-type]
    yield
    keyring.set_keyring(previous)


@pytest.fixture(autouse=True)
def _cost_log_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No test reads or appends the checkout's own cost history: each starts
    with an empty one under its own ``tmp_path``. A test that wants a history
    writes to the returned path (or patches ``cost_log_path`` itself)."""
    from pursue_index.cli import cost_log

    path = tmp_path / "cost-history" / cost_log.COST_LOG_NAME
    monkeypatch.setattr(cost_log, "cost_log_path", lambda: path)
    return path


@pytest.fixture
def pursue_data_root(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An existing, empty data root exported as ``PURSUE_DATA_ROOT``, for
    tests that drive a real (non-dry) promotion, which refuses without one."""
    root = tmp_path_factory.mktemp("data-root")
    monkeypatch.setenv("PURSUE_DATA_ROOT", str(root))
    return root


class RealOverlayReached(AssertionError):
    """A test read the repo's real ``data/date_resolutions.json``."""


class _RealOverlaySentinel(type(Path())):  # type: ignore[misc]
    """Stands in for ``DEFAULT_DATE_RESOLUTIONS``: any use is a test that did
    not pin its own overlay, so it would change behaviour once the real file
    exists."""

    def exists(self, *a: object, **k: object) -> bool:  # type: ignore[override]
        raise RealOverlayReached(
            "this test reached the real default date-resolutions overlay; "
            "pass an explicit --date-resolutions (an empty temp file or a fixture)")

    read_text = read_bytes = open = exists  # type: ignore[assignment]


@pytest.fixture(autouse=True)
def _no_real_date_resolutions(monkeypatch: pytest.MonkeyPatch) -> None:
    """Poison the scripts' default overlay path for every test."""
    for name in ("poll_snapshot", "tranche_diff"):
        mod = sys.modules.get(name)
        if mod is not None and hasattr(mod, "DEFAULT_DATE_RESOLUTIONS"):
            monkeypatch.setattr(mod, "DEFAULT_DATE_RESOLUTIONS",
                                _RealOverlaySentinel("/nonexistent/real-date_resolutions.json"))


def empty_overlay(directory: Path) -> Path:
    """An explicit, empty date-resolutions overlay file inside ``directory``,
    for tests that must not depend on the repo's real overlay."""
    path = directory / "empty_date_resolutions.json"
    path.write_text('{"entries": []}\n', encoding="utf-8")
    return path
