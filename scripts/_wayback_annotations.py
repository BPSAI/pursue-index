"""Escaping for values placed in GitHub Actions workflow commands."""

from __future__ import annotations


def escape_command(value: object) -> str:
    """Escape ``value`` so it cannot end or start a workflow command."""
    return str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
