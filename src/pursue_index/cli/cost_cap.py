"""The check that dollar caps, and the rates held against them, go through."""

from __future__ import annotations

import typer

from pursue_index.cost_cap import is_usable_cap

__all__ = ["is_usable_cap", "require_usable_cap"]


def require_usable_cap(value: float | None) -> float | None:
    """Option callback: refuse an unusable cap (exit 2, naming the option).

    ``None`` means the option was not given, which the command itself handles.
    """
    if value is not None and not is_usable_cap(value):
        raise typer.BadParameter(f"{value} is not a finite amount greater than 0.")
    return value
