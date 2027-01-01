"""Where the paid runs' ``cost-record/v1`` history lives."""

from __future__ import annotations

from pathlib import Path

from pursue_index.config import settings

COST_LOG_NAME = "cost-records.jsonl"


def cost_log_path() -> Path:
    """``{data_root}/logs/cost-records.jsonl``; a missing file means no history."""
    return settings.logs_dir / COST_LOG_NAME
