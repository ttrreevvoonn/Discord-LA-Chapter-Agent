"""Pure SQL metrics. No Discord imports, so everything here is unit-testable."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from .config import Weights

DEFAULT_EVENT_LENGTH = 2 * 60 * 60  # seconds, used when an event has no end time


@dataclass(frozen=True)
class Retention:
    cohort: int
    retained: int
    rate: float | None  # None when the cohort is empty


@dataclass(frozen=True)
class EventStat:
    name: str
    start_time: int
    rsvps: int
    attended: int | None  # None when the event has no voice/stage channel to measure


def active_member_ids(conn: sqlite3.Connection, start: int, end: int) -> set[int]:
    """Distinct people who posted a message or added a reaction in [start, end)."""
    rows = conn.execute(
        "SELECT author_id FROM messages WHERE created_at >= ? AND created_at < ? "
        "UNION SELECT user_id FROM reactions WHERE created_at >= ? AND created_at < ?",
        (start, end, start, end),
    )
    return {r[0] for r in rows}


def top_channels(conn: sqlite3.Connection, start: int, end: int, limit: int = 5) -> list[tuple[int, int]]:
    rows = conn.execute(
        "SELECT channel_id, COUNT(*) AS n FROM messages WHERE created_at >= ? AND created_at < ? "
        "GROUP BY channel_id ORDER BY n DESC, channel_id LIMIT ?",
        (start, end, limit),
    )
    return [(r[0], r[1]) for r in rows]


def new_members(conn: sqlite3.Connection, start: int, end: int) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM members WHERE joined_at >= ? AND joined_at < ?", (start, end)
    ).fetchone()[0]


def new_member_retention(
    conn: sqlite3.Connection,
    cohort_start: int,
    cohort_end: int,
    active_start: int,
    active_end: int,
) -> Retention:
    """Of members who joined in the cohort window, how many are still in the server
    AND were active (message/reaction) during the activity window."""
    cohort = conn.execute(
        "SELECT user_id, left_at FROM members WHERE joined_at >= ? AND joined_at < ?",
        (cohort_start, cohort_end),
    ).fetchall()
    if not cohort:
        return Retention(0, 0, None)
    active = active_member_ids(conn, active_start, active_end)
    retained = sum(1 for uid, left_at in cohort if left_at is None and uid in active)
    return Retention(len(cohort), retained, retained / len(cohort))


def event_attendance(conn: sqlite3.Connection, start: int, end: int) -> list[EventStat]:
    """RSVPs ("Interested") for every event starting in the window. Where the event
    has a voice/stage channel, `attended` counts distinct people who were in that
    channel while the event ran."""
    stats: list[EventStat] = []
    events = conn.execute(
        "SELECT event_id, name, start_time, end_time, channel_id FROM events "
        "WHERE start_time >= ? AND start_time < ? ORDER BY start_time",
        (start, end),
    ).fetchall()
    for event_id, name, start_time, end_time, channel_id in events:
        rsvps = conn.execute(
            "SELECT COUNT(DISTINCT user_id) FROM event_rsvps WHERE event_id = ?", (event_id,)
        ).fetchone()[0]
        attended = None
        if channel_id:
            ev_end = end_time or start_time + DEFAULT_EVENT_LENGTH
            attended = conn.execute(
                "SELECT COUNT(DISTINCT user_id) FROM voice_sessions "
                "WHERE channel_id = ? AND joined_at < ? AND COALESCE(left_at, ?) > ?",
                (channel_id, ev_end, ev_end + 1, start_time),
            ).fetchone()[0]
        stats.append(EventStat(name, start_time, rsvps, attended))
    return stats


def engagement_scores(
    conn: sqlite3.Connection,
    start: int,
    end: int,
    weights: Weights,
    member_ids: list[int],
) -> dict[int, float]:
    """Score every id in `member_ids` (including people with zero activity)."""
    scores = {uid: 0.0 for uid in member_ids}
    for uid, n in conn.execute(
        "SELECT author_id, COUNT(*) FROM messages WHERE created_at >= ? AND created_at < ? GROUP BY author_id",
        (start, end),
    ):
        if uid in scores:
            scores[uid] += n * weights.message
    for uid, n in conn.execute(
        "SELECT user_id, COUNT(*) FROM reactions WHERE created_at >= ? AND created_at < ? GROUP BY user_id",
        (start, end),
    ):
        if uid in scores:
            scores[uid] += n * weights.reaction
    for uid, n in conn.execute(
        "SELECT r.user_id, COUNT(*) FROM event_rsvps r JOIN events e ON e.event_id = r.event_id "
        "WHERE e.start_time >= ? AND e.start_time < ? GROUP BY r.user_id",
        (start, end),
    ):
        if uid in scores:
            scores[uid] += n * weights.rsvp
    return scores


def rank_members(
    conn: sqlite3.Connection, scores: dict[int, float], n: int
) -> tuple[list[tuple[int, float]], list[tuple[int, float]], int]:
    """Return (top n with score > 0, bottom n, count with zero activity).
    Ties in the bottom list put the longest-standing members first, since a
    long-tenured silent member is the most useful person to re-engage."""
    joined = dict(conn.execute("SELECT user_id, joined_at FROM members"))
    top = sorted(((u, s) for u, s in scores.items() if s > 0), key=lambda x: (-x[1], x[0]))[:n]
    bottom = sorted(scores.items(), key=lambda x: (x[1], joined.get(x[0], 0), x[0]))[:n]
    zero = sum(1 for s in scores.values() if s == 0)
    return top, bottom, zero
