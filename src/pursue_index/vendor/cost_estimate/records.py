"""The ``cost-record/v1`` line: write it, read it, refuse what it must not carry (EST.1).

Stdlib only; vendored byte-identical with the rest of this package (see
``docs/cost-estimate/spec.md``). One JSONL line per paid run, flat fields, USD floats;
:func:`validate` is ``cost-record.schema.json``, read through ``schema.py``.
A token count that was not captured is ``null``, never ``0``; a reader treats ``null`` as
*absent* and ``0`` as *zero* (:func:`present`, :func:`total`).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .schema import packaged

SCHEMA = "cost-record/v1"
_MAJOR = re.compile(r"^cost-record/v(\d+)(?:\.\d+)?$")
BASES = ("history", "probe", "prior", "backfill")
USD_FIELDS = (
    "expected_usd",
    "expected_lo_usd",
    "expected_hi_usd",
    "cap_usd",
    "actual_list_usd",
    "actual_metered_usd",
    "actual_billed_usd",
)
TOKEN_FIELDS = ("tokens_in", "tokens_out", "tokens_cache_read", "tokens_cache_write")
FIELDS = (
    "schema",
    "recorded_at",
    "run_id",
    "task_type",
    "model",
    "items",
    *USD_FIELDS[:3],
    "expected_basis",
    "history_n",
    "cap_usd",
    *USD_FIELDS[4:],
    *TOKEN_FIELDS,
    "source",
    "note",
)


class CostRecordError(ValueError):
    """A record the reader or writer refuses; the message says what, why, fix and bypass."""


def _refuse(what: str, why: str, fix: str) -> CostRecordError:
    return CostRecordError(
        f"{what}. Why: {why}. Fix: {fix}. Bypass: none -- a record the reader "
        "cannot trust is not read; correct the line rather than skipping the check."
    )


def validate(rec: Mapping[str, Any], *, where: str = "record") -> None:
    """Raise :class:`CostRecordError` unless ``rec`` conforms to ``cost-record.schema.json``.

    The verdict is the schema interpreter's and nothing else's (EST.1c). The named refusals
    below only choose the message for a record the schema has already rejected.
    """
    errors = packaged().errors(dict(rec))
    if not errors:
        return
    if "cost_estimate_usd" in rec:
        raise _refuse(
            f"{where} carries `cost_estimate_usd`",
            "that is the harness's per-row price, not a run's cost; it cannot say whether "
            "it is list, metered or billed",
            "write `actual_list_usd`, `actual_metered_usd` and `actual_billed_usd` instead",
        )
    m = _MAJOR.match(str(rec.get("schema")))
    if not m or int(m.group(1)) != 1:
        raise _refuse(
            f"{where} has schema {rec.get('schema')!r}, and this reader knows only {SCHEMA!r}",
            "a different major version may mean different fields or units",
            "upgrade the reader (re-vendor the cost_estimate package from the current "
            "spec) or regenerate the record as v1",
        )
    unknown = sorted(set(rec) - set(FIELDS))
    if unknown:
        raise _refuse(
            f"{where} has unknown field(s) {unknown}",
            "v1 is flat and closed; a bare `actual_usd` hides which price it is",
            "use the v1 field names in docs/cost-estimate/spec.md",
        )
    raise _refuse(
        f"{where} does not conform to cost-record.schema.json: {'; '.join(errors[:3])}"
        + (f" (+{len(errors) - 3} more)" if len(errors) > 3 else ""),
        "calibration keys on (task_type, model), judges by expected_basis, and a line one reader "
        "accepts and another rejects breaks a consumer; USD fields are non-negative numbers "
        "(only a backfill record may leave `expected_*` null) and a token count is a "
        "non-negative integer or null (never 0 for unknown)",
        f"correct the record to the schema; bases are {list(BASES)}",
    )


def present(rec: Mapping[str, Any], key: str) -> bool:
    """``null`` (or missing) is absent; ``0`` is present and zero."""
    return rec.get(key) is not None


def total(records: Iterable[Mapping[str, Any]], key: str) -> float | int | None:
    """Sum ``key`` over the records that carry it; ``None`` when none does (not ``0``)."""
    vals = [r[key] for r in records if present(r, key)]
    return sum(vals) if vals else None


def _line(rec: Mapping[str, Any]) -> str:
    return json.dumps({k: rec.get(k) for k in FIELDS}, sort_keys=True)


def record(
    path: str | Path,
    *,
    run_id: str,
    estimate: Any,
    actual_list_usd: float | None = None,
    actual_metered_usd: float | None = None,
    actual_billed_usd: float | None = None,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
    tokens_cache_read: int | None = None,
    tokens_cache_write: int | None = None,
    recorded_at: str | None = None,
    source: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Append one ``cost-record/v1`` line to ``path`` (parents created) and return it."""
    rec = {
        "schema": SCHEMA,
        "recorded_at": recorded_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run_id": run_id,
        **estimate.as_dict(),
        "actual_list_usd": actual_list_usd,
        "actual_metered_usd": actual_metered_usd,
        "actual_billed_usd": actual_billed_usd,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "tokens_cache_read": tokens_cache_read,
        "tokens_cache_write": tokens_cache_write,
        "source": source,
        "note": note,
    }
    validate(rec, where=f"record for {run_id}")
    append_line(path, rec)
    return rec


def append_line(path: str | Path, rec: Mapping[str, Any]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(_line(rec) + "\n")


def read_records(path: str | Path) -> list[dict[str, Any]]:
    """Read every line, refusing the file on the first record :func:`validate` refuses."""
    out: list[dict[str, Any]] = []
    for n, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise _refuse(
                f"{path}:{n} is not JSON ({exc.msg})",
                "a JSONL history has one object per line",
                "repair or remove the line",
            ) from exc
        if not isinstance(rec, dict):
            raise _refuse(f"{path}:{n} is not an object", "one record per line", "repair the line")
        validate(rec, where=f"{path}:{n}")
        out.append(rec)
    return out
