"""The check that dollar caps, and the rates held against them, go through."""

from __future__ import annotations

import math

import typer


def is_usable_cap(value: float, *, allow_zero: bool = False) -> bool:
    """True for a finite amount above 0.

    No spend ever compares as more than ``inf`` or ``nan``, so either would
    switch the cap off. ``allow_zero`` is for a command that sends nothing at 0.
    """
    return math.isfinite(value) and (value > 0 or (allow_zero and value == 0))


def require_usable_cap(value: float | None) -> float | None:
    """Option callback: refuse an unusable cap (exit 2, naming the option).

    ``None`` means the option was not given, which the command itself handles.
    """
    if value is not None and not is_usable_cap(value):
        raise typer.BadParameter(f"{value} is not a finite amount greater than 0.")
    return value
