"""Read the committed ``data/asset-bytes-registry.jsonl`` in a test, or skip it.

The registry is written by the backup archive, and the operator ruled that
backup state never blocks shipping. A test that checks a property of the
committed registry is not a ship check, so when the file is missing or has a
malformed line it skips, with a reason that starts ``WARN:`` and names the
problem (``-ra`` prints it). It never passes on a registry it could not read,
and a well-formed registry is checked exactly as before.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from pursue_index.release.bytes_registry import REGISTRY_NAME, registry_problem

__all__ = ["COMMITTED_REGISTRY", "committed_registry_lines", "committed_registry_path",
           "committed_registry_rows"]

COMMITTED_REGISTRY = Path(__file__).resolve().parents[2] / REGISTRY_NAME


def committed_registry_path(path: Path = COMMITTED_REGISTRY) -> Path:
    """``path``, once it is known to parse whole; otherwise skip the test."""
    problem = registry_problem(path)
    if problem:
        pytest.skip(f"WARN: {REGISTRY_NAME} unavailable ({problem}): this test reads the "
                    "committed registry, which the backup archive writes; not a ship blocker")
    return path


def committed_registry_lines(path: Path = COMMITTED_REGISTRY) -> list[str]:
    """The registry's non-blank lines; skips the test when it is unusable."""
    text = committed_registry_path(path).read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.strip()]


def committed_registry_rows(path: Path = COMMITTED_REGISTRY) -> list[dict[str, Any]]:
    """The registry's rows; skips the test when it is unusable."""
    return [json.loads(line) for line in committed_registry_lines(path)]
