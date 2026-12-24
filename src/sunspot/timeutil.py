"""Small date/time helpers for UTC-day alignment."""

from __future__ import annotations

from datetime import date, datetime, timezone


def utc_today() -> date:
    """Return the current UTC calendar date, independent of the local timezone."""
    return datetime.now(timezone.utc).date()
