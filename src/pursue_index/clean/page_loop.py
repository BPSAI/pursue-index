"""Run a card's pages several at a time under a cost cap, saving each as it ends.

A page is paid for once its response arrives, so it is saved then and not held
back for earlier pages. Rows are therefore in completion order, and readers sort
by page (``pursue_index.page_rows``).

The cap has to hold while requests are in flight, when their cost is not yet
known. Each page therefore reserves the most it could cost until it returns,
every attempt the retry policy may send included, and a new one starts only
while spend plus reservations is within the cap. Near the cap that narrows to
one page at a time, so a run passes the cap by at most one page, the same as a
serial loop that checks after each page.

A page that fails is settled at what its requests cost (``api_billing``), so a
request that was sent and then lost still counts.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field

from pursue_index.anthropic_retry import UNCERTAIN_RETRIES
from pursue_index.api_billing import require_cap
from pursue_index.clean.client import Usage

_NO_USAGE = Usage(0, 0, 0, 0)
# Throttled attempts are free, so only these can each be billed.
MAX_BILLED_ATTEMPTS = 1 + UNCERTAIN_RETRIES


@dataclass(frozen=True)
class PageInput:
    """One page to process, and the most one request for it can cost."""

    page: int
    raw_text: str
    max_cost_usd: float

    @property
    def reserve_usd(self) -> float:
        """The most the page can cost: every attempt that may be billed."""
        return self.max_cost_usd * MAX_BILLED_ATTEMPTS


@dataclass(frozen=True)
class PageOutcome:
    """The sidecar row for one page and what producing it cost.

    A page whose request failed has an ``error`` and no row to save, and still
    the cost of the requests it sent.
    """

    row: dict
    cleaned: bool
    usage: Usage = _NO_USAGE
    cost_usd: float = 0.0
    error: BaseException | None = None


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
    _errors: dict[int, BaseException] = field(default_factory=dict)

    def __post_init__(self) -> None:
        require_cap(self.budget_usd, "the clean cap")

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
                        self._in_flight[executor.submit(self.work, item)] = item
                    self._settle_next()
            finally:
                while self._in_flight:
                    self._settle_next()
        if self._errors:
            raise self._errors[min(self._errors)]

    def _stopped(self) -> bool:
        return bool(self._errors) or self.over_budget_page is not None

    def _has_room(self) -> bool:
        reserved = sum(item.reserve_usd for item in self._in_flight.values())
        return len(self._in_flight) < self.limit and (
            not self._in_flight or self.spent_usd + reserved <= self.budget_usd
        )

    def _settle_next(self) -> None:
        """Wait until a request finishes, then settle every finished one."""
        for future in wait(self._in_flight, return_when=FIRST_COMPLETED).done:
            self._settle(self._in_flight.pop(future), future)

    def _settle(self, item: PageInput, future: Future[PageOutcome]) -> None:
        """Save the page and replace its reservation with its real cost.

        ``work`` reports a failed request in its outcome, with what it cost. An
        exception it raised itself says nothing of what was sent, so it keeps
        the whole reservation.
        """
        error = future.exception()
        if error is not None:
            outcome = PageOutcome({}, cleaned=False, cost_usd=item.reserve_usd, error=error)
        else:
            outcome = future.result()
        self.spent_usd += outcome.cost_usd
        if self.spent_usd > self.budget_usd and self.over_budget_page is None:
            self.over_budget_page = item.page
        if outcome.error is not None:
            self._errors[item.page] = outcome.error
            return
        try:
            self.save(outcome)
        except Exception as exc:  # noqa: BLE001 - raised by run() once the others are saved
            self._errors[item.page] = exc
