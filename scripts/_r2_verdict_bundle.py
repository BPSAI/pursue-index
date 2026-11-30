"""Operator verdicts the byte-drift gate reads (interface only; behaviour follows)."""

from __future__ import annotations

from pathlib import Path


class VerdictBundleError(Exception):
    """The verdict bundle is unreadable or of an unsupported schema."""


def load_verdicts(path: Path) -> dict:
    return {}
