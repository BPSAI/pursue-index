"""One in-flight page limit shared by every card in a run.

Cards differ in length by two orders of magnitude, so a per-card limit lets one
long document run serially while the other slots sit idle. Callers (one thread
per open card) hand their pages to a shared ``PagePool`` instead; a free slot
goes to whichever card has been waiting longest.
"""

from __future__ import annotations

import threading
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor, wait
from types import TracebackType
from typing import Any, TypeVar

Item = TypeVar("Item")
Result = TypeVar("Result")


def _failed(future: Future[Any]) -> bool:
    return future.done() and future.exception() is not None


class PagePool:
    """Runs page work on at most ``limit`` threads across all callers."""

    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError(f"page concurrency must be at least 1, got {limit}")
        self.limit = limit
        self._slots = threading.Semaphore(limit)
        self._executor = ThreadPoolExecutor(limit, thread_name_prefix="page")

    def __enter__(self) -> PagePool:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Wait for running pages and stop the threads. No pages may follow."""
        self._executor.shutdown(wait=True)

    def _submit(self, work: Callable[[Item], Result], item: Item) -> Future[Result]:
        """Wait for a free slot, then start ``work(item)`` in it."""
        self._slots.acquire()
        try:
            future = self._executor.submit(work, item)
        except BaseException:
            self._slots.release()
            raise
        future.add_done_callback(lambda _: self._slots.release())
        return future

    def map_ordered(
        self, work: Callable[[Item], Result], items: Iterable[Item]
    ) -> Iterator[Result]:
        """Yield ``work(item)`` for each item, in item order.

        An item is only started once it holds a slot, so nothing is prepared
        ahead of time. After a failure no further items start; the results
        before the lowest failing item are still yielded, then its exception
        is raised, exactly where a serial loop would have stopped.
        """
        pending: deque[Future[Result]] = deque()
        try:
            for item in items:
                pending.append(self._submit(work, item))
                while pending and pending[0].done():
                    yield pending.popleft().result()
                if any(_failed(f) for f in pending):
                    break
            while pending:
                yield pending.popleft().result()
        finally:
            wait(pending)
