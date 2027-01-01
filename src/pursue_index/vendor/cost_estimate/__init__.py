"""The shared cost estimator (EST.1, EST.1b). Stdlib only; vendored byte-identical.

Every import inside this package is relative and no file names the host package, so a consumer
copies the directory unchanged and pins it by ``docs/cost-estimate/vendor-manifest.json``.
The ``record`` and ``calibration`` names below are the functions; the submodules that hold them are
``records`` and ``calibrate``, so no name is both.
"""

from .calibrate import Calibration, calibration, report
from .estimator import (
    CAP_LABEL,
    MIN_HISTORY,
    PROBE_ITEMS,
    CostEstimateRefusal,
    Estimate,
    Plan,
    estimate,
    estimate_from_probe,
    per_item_cost,
    percentile,
    plan,
)
from .records import (
    SCHEMA,
    CostRecordError,
    append_line,
    present,
    read_records,
    record,
    total,
    validate,
)

__all__ = [
    "CAP_LABEL",
    "MIN_HISTORY",
    "PROBE_ITEMS",
    "SCHEMA",
    "Calibration",
    "CostEstimateRefusal",
    "CostRecordError",
    "Estimate",
    "Plan",
    "append_line",
    "calibration",
    "estimate",
    "estimate_from_probe",
    "per_item_cost",
    "percentile",
    "plan",
    "present",
    "read_records",
    "record",
    "report",
    "total",
    "validate",
]
