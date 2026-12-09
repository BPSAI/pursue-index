"""The billing rule every paid stage shares (``pursue_index.api_billing``)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from pursue_index.api_billing import AttemptMeter, is_content_filter, was_unread
from tests.support import api_errors as err


@pytest.mark.parametrize(("make", "blocked"), [
    (err.filter_block, True),
    (lambda: err.status_error(422, "Output blocked by content filtering policy"), True),
    (lambda: err.status_error(500, "refused", "content_filter"), True),
    (lambda: err.status_error(500, "echoed: output blocked by content filtering"), False),
    (lambda: err.status_error(400, err.CREDIT_MESSAGE, "invalid_request_error"), False),
])
def test_a_filter_block_is_known_by_its_body(make: Callable[[], Any], blocked: bool) -> None:
    assert is_content_filter(make()) is blocked


@pytest.mark.parametrize(("make", "free"), [
    (lambda: err.status_error(401), True), (lambda: err.status_error(403), True),
    (lambda: err.status_error(404), True), (lambda: err.status_error(413), True),
    (lambda: err.status_error(429), True), (lambda: err.status_error(529), True),
    (lambda: err.status_error(400, err.CREDIT_MESSAGE, "invalid_request_error"), True),
    (err.never_connected, True),
    (err.filter_block, False), (err.timeout, False), (err.reset, False),
    (lambda: err.status_error(500), False), (lambda: err.status_error(408), False),
])
def test_only_a_request_turned_away_unread_is_free(
    make: Callable[[], Any], free: bool
) -> None:
    assert was_unread(make()) is free


def test_the_meter_counts_each_failed_attempt_that_may_have_been_billed() -> None:
    meter = AttemptMeter(worst_usd=0.5)
    for failure in (err.timeout(), err.status_error(429), err.filter_block()):
        with pytest.raises(type(failure)):
            meter(lambda f=failure: (_ for _ in ()).throw(f))
    assert meter(lambda: "answer") == "answer"
    assert meter.sent == 4
    assert meter.failed_usd == pytest.approx(1.0)
