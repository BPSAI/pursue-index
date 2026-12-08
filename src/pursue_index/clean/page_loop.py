"""Run a card's pages several at a time under a cost cap, saving in page order.

The cap has to hold while requests are in flight, when their cost is not yet
known. Each request therefore reserves the most it could cost until it returns,
and a new one starts only while spend plus reservations is within the cap. Near
the cap that narrows to one request at a time, so a run passes the cap by at
most one page, the same as a serial loop that checks after each page.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field

from pursue_index.clean.client import Usage

# Finished pages wait in memory for earlier ones so the sidecar stays in page
# order. This bounds how many paid pages a killed process can lose that way.
_MAX_UNSAVED_PER_SLOT = 4

_NO_USAGE = Usage(0, 0, 0, 0)


@dataclass(frozen=True)
class PageInput:
    """One page to process, and the most its request can cost."""

    page: int
    raw_text: str
    max_cost_usd: float


@dataclass(frozen=True)
class PageOutcome:
    """The sidecar row for one page and what producing it cost."""

    row: dict
    cleaned: bool
    usage: Usage = _NO_USAGE
    cost_usd: float = 0.0


@dataclass
class PageLoop:
    """One card's run. ``save`` is only ever called from the calling thread."""

    work: Callable[[PageInput], PageOutcome]
    save: Callable[[PageOutcome], None]
    limit: int
    budget_usd: float
    spent_usd: float
    over_budget_page: int | None = None
    _in_flight: dict[Future[PageOutcome], PageInput] = field(default_factory=dict)
    _unsaved: deque[Future[PageOutcome]] = field(default_factory=deque)
    _failed: bool = False
    _error: BaseException | None = None

    def run(self, pages: Iterable[PageInput]) -> None:
        """Process ``pages``, stopping early once the cap is passed or one fails.

        Requests already sent are always waited for and saved, whatever ended
        the run: they are paid for. The lowest failing page's error is raised.
        """
        queue = deque(pages)
        with ThreadPoolExecutor(self.limit, thread_name_prefix="clean") as executor:
            try:
                while (queue and not self._stopped()) or self._in_flight:
                    while queue and not self._stopped() and self._has_room():
                        item = queue.popleft()
                        future = executor.submit(self.work, item)
                        self._in_flight[future] = item
                        self._unsaved.append(future)
                    self._settle(wait(self._in_flight, return_when=FIRST_COMPLETED).done)
                    self._save_ready()
            finally:
                self._settle(wait(self._in_flight).done)
                self._save_ready()
        if self._error is not None:
            raise self._error

    def _stopped(self) -> bool:
        return self._failed or self.over_budget_page is not None

    def _has_room(self) -> bool:
        reserved = sum(item.max_cost_usd for item in self._in_flight.values())
        return (
            len(self._in_flight) < self.limit
            and len(self._unsaved) < self.limit * _MAX_UNSAVED_PER_SLOT
            and (not self._in_flight or self.spent_usd + reserved <= self.budget_usd)
        )

    def _settle(self, done: Iterable[Future[PageOutcome]]) -> None:
        """Replace each finished request's reservation with its real cost."""
        for future in done:
            item = self._in_flight.pop(future)
            if future.exception() is not None:
                self._failed = True
                continue
            self.spent_usd += future.result().cost_usd
            if self.spent_usd > self.budget_usd and self.over_budget_page is None:
                self.over_budget_page = item.page

    def _save_ready(self) -> None:
        while self._unsaved and self._unsaved[0].done():
            future = self._unsaved.popleft()
            error = future.exception()
            if error is None:
                self.save(future.result())
            elif self._error is None:
                self._error = error
