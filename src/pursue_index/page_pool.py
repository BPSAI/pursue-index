"""One in-flight page limit shared by every card in a run.

Cards differ in length by two orders of magnitude, so a per-card limit lets one
long document run serially while the other slots sit idle. Callers (one thread
per open card) hand their pages to a shared ``PagePool`` instead; a free slot
goes to whichever card has been waiting longest.

Work that needs a single slow resource goes through ``hand_off``: the page gives
its slot back and queues on a side lane that runs one page at a time, so pages
waiting for that resource never hold up the ones that do not need it.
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


class PoolStoppedError(RuntimeError):
    """The pool was stopped before this page could start."""


def _final(future: Future[Any]) -> Future[Any]:
    """The future that carries a page's result: the side lane's once the page
    has been handed off, otherwise the page's own."""
    if future.done() and future.exception() is None and isinstance(future.result(), Future):
        return future.result()  # type: ignore[no-any-return]
    return future


def _result(future: Future[Any]) -> Any:
    wait([future])
    return _final(future).result()


def _failed(future: Future[Any]) -> bool:
    final = _final(future)
    return final.done() and final.exception() is not None


def _finish(pending: Iterable[Future[Any]]) -> None:
    """Wait for pages whose results are no longer wanted, dropping those still
    queued on the side lane."""
    wait(pending)
    wait([final for final in map(_final, pending) if not final.cancel()])


class PagePool:
    """Runs page work on at most ``limit`` threads across all callers."""

    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError(f"page concurrency must be at least 1, got {limit}")
        self.limit = limit
        self._slots = threading.Semaphore(limit)
        self._executor = ThreadPoolExecutor(limit, thread_name_prefix="page")
        self._side_lane = ThreadPoolExecutor(1, thread_name_prefix="page-side")
        self._gate = threading.Lock()  # no page starts between a stop and its return
        self._stopped = False

    def __enter__(self) -> PagePool:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        # KeyboardInterrupt and cancellation are not ``Exception`` subclasses.
        if exc_type is not None and not issubclass(exc_type, Exception):
            self.stop()
        self.close()

    def stop(self) -> None:
        """Start no more pages. Those in flight finish and are returned; every
        caller with pages left then gets ``PoolStoppedError``."""
        with self._gate:
            self._stopped = True

    def close(self) -> None:
        """Wait for running pages and stop the threads. No pages may follow."""
        self._executor.shutdown(wait=True)
        self._side_lane.shutdown(wait=True)

    def _check_running(self) -> None:
        if self._stopped:
            raise PoolStoppedError("the run was stopped before all pages were started")

    def _submit(self, work: Callable[[Item], Any], item: Item) -> Future[Any]:
        """Wait for a free slot, then start ``work(item)`` in it."""
        self._slots.acquire()
        try:
            with self._gate:
                self._check_running()
                future = self._executor.submit(work, item)
        except BaseException:
            self._slots.release()
            raise
        future.add_done_callback(lambda _: self._slots.release())
        return future

    def hand_off(self, work: Callable[[], Result]) -> Future[Result]:
        """Finish a page on the side lane. Page work returns this future as its
        result, which frees the slot; the caller gets what ``work`` returns."""

        def run() -> Result:
            self._check_running()
            return work()

        return self._side_lane.submit(run)

    def map_ordered(
        self, work: Callable[[Item], Result | Future[Result]], items: Iterable[Item]
    ) -> Iterator[Result]:
        """Yield the result of ``work(item)`` for each item, in item order.

        An item is only started once it holds a slot, so nothing is prepared
        ahead of time. After a failure no further items start; the results
        before the lowest failing item are still yielded, then its exception
        is raised, exactly where a serial loop would have stopped. A stopped
        pool ends the same way, after the last item that was started.
        """
        pending: deque[Future[Any]] = deque()
        stopped: PoolStoppedError | None = None
        try:
            for item in items:
                try:
                    pending.append(self._submit(work, item))
                except PoolStoppedError as exc:
                    stopped = exc
                    break
                while pending and _final(pending[0]).done():
                    yield _result(pending.popleft())
                if any(_failed(f) for f in pending):
                    break
            while pending:
                yield _result(pending.popleft())
            if stopped is not None:
                raise stopped
        finally:
            _finish(pending)
