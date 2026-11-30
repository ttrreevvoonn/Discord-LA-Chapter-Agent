"""Reporting windows. All boundaries are epoch seconds; windows are [start, end)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Period:
    start: int
    end: int
    label: str
    key: str  # e.g. "2026-11" for months, "2026-11-30" for weeks


def last_7_days(now: datetime) -> Period:
    start = now - timedelta(days=7)
    return Period(
        start=int(start.timestamp()),
        end=int(now.timestamp()),
        label=f"{start:%b} {start.day} – {now:%b} {now.day}",
        key=f"{now:%Y-%m-%d}",
    )


def previous_month(now: datetime) -> Period:
    first_this = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    first_prev = (first_this - timedelta(days=1)).replace(day=1)
    return Period(
        start=int(first_prev.timestamp()),
        end=int(first_this.timestamp()),
        label=f"{first_prev:%B %Y}",
        key=f"{first_prev:%Y-%m}",
    )
