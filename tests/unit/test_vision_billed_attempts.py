"""``pursue vision run --live`` counts a call the way every paid stage does.

A call the API turned away unread is free: throttled, its key or model refused,
too large, or invalid. A content-filter block reached the model, so it counts
at the item's worst case, as does any call lost after it was sent.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from pursue_index.vision import client
from pursue_index.vision.eligibility import EligibleItem
from pursue_index.vision.run import run_vision
from pursue_index.vision.spend import worst_case_call_usd
from tests.support import api_errors as err

_WORST = worst_case_call_usd(client.VISION_MODEL)


def _spent(tmp_path: Path, failure: Callable[[], Exception]) -> float:
    def examine(_img: object) -> dict[str, Any]:
        raise failure()

    item = EligibleItem("img0", 1, "img_card", Path("x"), "T")
    report = run_vision(
        [item], tmp_path, examine_fn=examine, load_image_fn=lambda i: i, budget_usd=1.0
    )
    assert len(report.failures) == 1
    return report.spent_usd


@pytest.mark.parametrize("refused", [
    lambda: err.status_error(401), lambda: err.status_error(403),
    lambda: err.status_error(404), lambda: err.status_error(413),
    lambda: err.status_error(429), lambda: err.status_error(529),
    lambda: err.status_error(400, err.CREDIT_MESSAGE, "invalid_request_error"),
    err.never_connected,
])
def test_a_call_refused_unread_is_free(refused: Callable[[], Exception], tmp_path: Path) -> None:
    assert _spent(tmp_path, refused) == 0.0


@pytest.mark.parametrize("lost", [
    err.filter_block, err.timeout, err.reset, lambda: err.status_error(500),
])
def test_a_call_that_reached_the_model_counts_at_the_worst_case(
    lost: Callable[[], Exception], tmp_path: Path
) -> None:
    assert _spent(tmp_path, lost) == pytest.approx(_WORST)
