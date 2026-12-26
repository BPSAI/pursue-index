"""The shared page pool: one in-flight limit, per-caller ordering.

Several cards hand their pages to one pool. The pool bounds how many pages are
in flight across all of them, gives each caller its results back in page order,
and fails a card the way a serial loop would: at its lowest failing page.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from pursue_index.page_pool import PagePool


class _Gauge:
    """Counts concurrent entries and remembers the highest count seen."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.live = 0
        self.peak = 0

    def __enter__(self) -> None:
        with self._lock:
            self.live += 1
            self.peak = max(self.peak, self.live)

    def __exit__(self, *_: object) -> None:
        with self._lock:
            self.live -= 1


def test_results_come_back_in_order_when_later_pages_finish_first() -> None:
    def work(n: int) -> int:
        time.sleep(0.03 if n % 4 == 1 else 0.0)
        return n * 10

    with PagePool(4) as pool:
        assert list(pool.map_ordered(work, range(1, 13))) == [n * 10 for n in range(1, 13)]


def test_one_card_runs_several_pages_at_once() -> None:
    """Every page waits for three others: a serial loop would time out."""
    barrier = threading.Barrier(4)

    with PagePool(4) as pool:
        out = list(pool.map_ordered(lambda n: (barrier.wait(5), n)[1], range(8)))

    assert out == list(range(8))


def test_the_limit_is_shared_by_every_caller() -> None:
    gauge = _Gauge()

    def work(n: int) -> int:
        with gauge:
            time.sleep(0.005)
        return n

    with PagePool(3) as pool, ThreadPoolExecutor(5) as cards:
        futures = [cards.submit(lambda: list(pool.map_ordered(work, range(10)))) for _ in range(5)]
        assert all(f.result(10) == list(range(10)) for f in futures)

    assert gauge.peak == 3


def test_a_small_card_is_not_queued_behind_a_large_one() -> None:
    finished: list[str] = []
    large_started = threading.Event()

    def large(_: int) -> None:
        large_started.set()
        time.sleep(0.005)

    with PagePool(2) as pool, ThreadPoolExecutor(2) as cards:

        def run(name: str, work, pages: int) -> None:  # type: ignore[no-untyped-def]
            list(pool.map_ordered(work, range(pages)))
            finished.append(name)

        big = cards.submit(run, "large", large, 100)
        assert large_started.wait(5)
        small = cards.submit(run, "small", lambda _: time.sleep(0.005), 3)
        small.result(10)
        big.result(10)

    assert finished == ["small", "large"]


def test_failure_surfaces_at_the_lowest_failing_page() -> None:
    """Page 5 fails first in time, page 3 later; a serial run stops at page 3."""
    page_5_failed = threading.Event()

    def work(n: int) -> int:
        if n == 5:
            page_5_failed.set()
            raise RuntimeError("page 5")
        if n == 3:
            assert page_5_failed.wait(5)
            raise RuntimeError("page 3")
        return n

    got: list[int] = []
    with PagePool(5) as pool, pytest.raises(RuntimeError, match="page 3"):
        for value in pool.map_ordered(work, range(1, 6)):
            got.append(value)

    assert got == [1, 2]


def test_no_new_pages_start_after_a_failure_and_the_pool_stays_usable() -> None:
    started: list[int] = []

    def work(n: int) -> int:
        started.append(n)
        if n == 1:
            raise RuntimeError("boom")
        time.sleep(0.02)
        return n

    with PagePool(2) as pool:
        with pytest.raises(RuntimeError, match="boom"):
            list(pool.map_ordered(work, range(1, 200)))
        assert len(started) <= 4
        assert list(pool.map_ordered(lambda n: n, range(5))) == list(range(5))


def test_the_limit_must_be_positive() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        PagePool(0)
