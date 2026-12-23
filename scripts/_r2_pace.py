"""Request pacing for ``r2_archive_assets.py``: a fixed gap between asset-host requests.

Every HEAD and GET to the asset host waits ``seconds`` after the previous one (the first
request never waits). The sleep is looked up at call time, so tests replace ``_sleep``.
"""

from __future__ import annotations

import time

_sleep = time.sleep


class Pacer:
    """Sleeps ``seconds`` before every request but the first."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self._started = False

    def wait(self) -> None:
        if self._started and self.seconds > 0:
            _sleep(self.seconds)
        self._started = True
