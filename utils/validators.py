"""Input validation helpers for user forms and configuration values."""

from __future__ import annotations

from typing import Tuple


def validate_budget(budget: float) -> Tuple[bool, str]:
    if budget < 0:
        return False, "Budget cannot be negative."
    if budget == 0:
        return False, "Budget must be greater than zero to evaluate affordability."
    return True, ""


def validate_usage_hours(hours: float) -> Tuple[bool, str]:
    if hours < 0:
        return False, "Usage hours cannot be negative."
    if hours > 744:
        return False, "A single month has at most 744 hours (31 days × 24 hours)."
    return True, ""


def validate_storage_gb(capacity_gb: float) -> Tuple[bool, str]:
    if capacity_gb < 0:
        return False, "Storage capacity cannot be negative."
    return True, ""
