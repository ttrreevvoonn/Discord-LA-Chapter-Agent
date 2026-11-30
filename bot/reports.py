"""Assemble weekly and monthly report data. Pure functions: no Discord imports."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from . import db, metrics
from .config import Config
from .periods import Period, last_7_days, previous_month

DAY = 24 * 60 * 60


@dataclass
class WeeklyReport:
    label: str
    key: str
    active_members: int
    total_members: int
    new_members: int
    retention: metrics.Retention  # joined in last 30 days, active in last 7
    top_channels: list[tuple[int, int]]
    events: list[metrics.EventStat]


@dataclass
class MonthlyReport:
    label: str
    key: str
    active_members: int
    total_members: int
    new_members: int
    retention: metrics.Retention  # joined that month, active in the last 30 days
    top_channels: list[tuple[int, int]]
    events: list[metrics.EventStat]
    role_counts: dict[str, int]
    role_deltas: dict[str, int | None]  # None = no earlier snapshot to compare with
    top_engaged: list[tuple[int, float]]
    lowest_engaged: list[tuple[int, float]]
    zero_activity_count: int
    ranked_pool: int  # how many members were eligible for the rankings


def weekly_report(conn: sqlite3.Connection, cfg: Config, now: datetime, total_members: int) -> WeeklyReport:
    p: Period = last_7_days(now)
    now_ts = int(now.timestamp())
    return WeeklyReport(
        label=p.label,
        key=p.key,
        active_members=len(metrics.active_member_ids(conn, p.start, p.end)),
        total_members=total_members,
        new_members=metrics.new_members(conn, p.start, p.end),
        retention=metrics.new_member_retention(conn, now_ts - 30 * DAY, now_ts, p.start, p.end),
        top_channels=metrics.top_channels(conn, p.start, p.end, 5),
        events=metrics.event_attendance(conn, p.start, p.end),
    )


def monthly_report(
    conn: sqlite3.Connection,
    cfg: Config,
    now: datetime,
    total_members: int,
    ranking_member_ids: list[int],
    role_counts: dict[str, int],
) -> MonthlyReport:
    p: Period = previous_month(now)
    now_ts = int(now.timestamp())

    previous = db.get_previous_role_snapshot(conn, p.key)
    deltas = {name: (n - previous[name] if name in previous else None) for name, n in role_counts.items()}
    if not previous:
        deltas = {name: None for name in role_counts}
    db.save_role_snapshot(conn, p.key, role_counts)

    scores = metrics.engagement_scores(conn, p.start, p.end, cfg.weights, ranking_member_ids)
    top, bottom, zero = metrics.rank_members(conn, scores, cfg.top_n)

    return MonthlyReport(
        label=p.label,
        key=p.key,
        active_members=len(metrics.active_member_ids(conn, p.start, p.end)),
        total_members=total_members,
        new_members=metrics.new_members(conn, p.start, p.end),
        retention=metrics.new_member_retention(conn, p.start, p.end, now_ts - 30 * DAY, now_ts),
        top_channels=metrics.top_channels(conn, p.start, p.end, 5),
        events=metrics.event_attendance(conn, p.start, p.end),
        role_counts=role_counts,
        role_deltas=deltas,
        top_engaged=top,
        lowest_engaged=bottom,
        zero_activity_count=zero,
        ranked_pool=len(ranking_member_ids),
    )
