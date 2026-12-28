"""Whether a dollar cap is usable: a leaf, stdlib only.

It lives outside ``pursue_index.cli`` so non-CLI code (``config.paid_run``, and
through it ``transcribe._wire`` and the client) can check a cap without
importing the CLI package. ``cli.cost_cap`` re-exports it beside its typer
option callback.
"""

from __future__ import annotations

import math


def is_usable_cap(value: float, *, allow_zero: bool = False) -> bool:
    """True for a finite amount above 0.

    No spend ever compares as more than ``inf`` or ``nan``, so either would
    switch the cap off. ``allow_zero`` is for a command that sends nothing at 0.
    """
    return math.isfinite(value) and (value > 0 or (allow_zero and value == 0))
