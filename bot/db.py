"""SQLite storage. Only IDs and timestamps are stored -- never message content."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    user_id   INTEGER PRIMARY KEY,
    joined_at INTEGER NOT NULL,
    left_at   INTEGER
);
CREATE TABLE IF NOT EXISTS messages (
    message_id INTEGER PRIMARY KEY,
    channel_id INTEGER NOT NULL,
    author_id  INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);
CREATE TABLE IF NOT EXISTS reactions (
    message_id INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    emoji      TEXT NOT NULL,
    channel_id INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (message_id, user_id, emoji)
);
CREATE INDEX IF NOT EXISTS idx_reactions_created ON reactions(created_at);
CREATE TABLE IF NOT EXISTS events (
    event_id   INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    start_time INTEGER NOT NULL,
    end_time   INTEGER,
    channel_id INTEGER
);
CREATE TABLE IF NOT EXISTS event_rsvps (
    event_id   INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (event_id, user_id)
);
CREATE TABLE IF NOT EXISTS voice_sessions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    joined_at  INTEGER NOT NULL,
    left_at    INTEGER
);
CREATE INDEX IF NOT EXISTS idx_voice_channel ON voice_sessions(channel_id, joined_at);
CREATE TABLE IF NOT EXISTS role_snapshots (
    month        TEXT NOT NULL,
    role_name    TEXT NOT NULL,
    member_count INTEGER NOT NULL,
    PRIMARY KEY (month, role_name)
);
CREATE TABLE IF NOT EXISTS report_log (
    report_key TEXT PRIMARY KEY,
    posted_at  INTEGER NOT NULL
);
"""


def connect(path: str) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


# --- members -----------------------------------------------------------------

def upsert_member_join(conn: sqlite3.Connection, user_id: int, joined_at: int) -> None:
    with conn:
        conn.execute(
            "INSERT INTO members(user_id, joined_at, left_at) VALUES (?, ?, NULL) "
            "ON CONFLICT(user_id) DO UPDATE SET joined_at = excluded.joined_at, left_at = NULL",
            (user_id, joined_at),
        )


def mark_member_left(conn: sqlite3.Connection, user_id: int, left_at: int) -> None:
    with conn:
        conn.execute("UPDATE members SET left_at = ? WHERE user_id = ?", (left_at, user_id))


def sync_members(conn: sqlite3.Connection, current: dict[int, int], now: int) -> None:
    """Reconcile the table with the guild's real member list (run on startup)."""
    with conn:
        conn.executemany(
            "INSERT OR IGNORE INTO members(user_id, joined_at) VALUES (?, ?)", current.items()
        )
        conn.executemany(
            "UPDATE members SET left_at = NULL WHERE user_id = ? AND left_at IS NOT NULL",
            [(uid,) for uid in current],
        )
        tracked = {r[0] for r in conn.execute("SELECT user_id FROM members WHERE left_at IS NULL")}
        conn.executemany(
            "UPDATE members SET left_at = ? WHERE user_id = ?",
            [(now, uid) for uid in tracked - set(current)],
        )


# --- activity ----------------------------------------------------------------

def record_message(conn: sqlite3.Connection, message_id: int, channel_id: int, author_id: int, created_at: int) -> None:
    record_messages(conn, [(message_id, channel_id, author_id, created_at)])


def record_messages(conn: sqlite3.Connection, rows: Iterable[tuple[int, int, int, int]]) -> None:
    with conn:
        conn.executemany(
            "INSERT OR IGNORE INTO messages(message_id, channel_id, author_id, created_at) VALUES (?, ?, ?, ?)",
            rows,
        )


def record_reaction(conn: sqlite3.Connection, message_id: int, user_id: int, emoji: str, channel_id: int, created_at: int) -> None:
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO reactions(message_id, user_id, emoji, channel_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (message_id, user_id, emoji, channel_id, created_at),
        )


# --- events & voice ------------------------------------------------------------

def upsert_event(conn: sqlite3.Connection, event_id: int, name: str, start_time: int, end_time: int | None, channel_id: int | None) -> None:
    with conn:
        conn.execute(
            "INSERT INTO events(event_id, name, start_time, end_time, channel_id) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(event_id) DO UPDATE SET name = excluded.name, start_time = excluded.start_time, "
            "end_time = excluded.end_time, channel_id = excluded.channel_id",
            (event_id, name, start_time, end_time, channel_id),
        )


def record_rsvp(conn: sqlite3.Connection, event_id: int, user_id: int, created_at: int) -> None:
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO event_rsvps(event_id, user_id, created_at) VALUES (?, ?, ?)",
            (event_id, user_id, created_at),
        )


def voice_join(conn: sqlite3.Connection, user_id: int, channel_id: int, now: int) -> None:
    with conn:
        conn.execute(
            "INSERT INTO voice_sessions(user_id, channel_id, joined_at) VALUES (?, ?, ?)",
            (user_id, channel_id, now),
        )


def voice_leave(conn: sqlite3.Connection, user_id: int, now: int) -> None:
    with conn:
        conn.execute(
            "UPDATE voice_sessions SET left_at = ? WHERE user_id = ? AND left_at IS NULL",
            (now, user_id),
        )


def close_open_voice(conn: sqlite3.Connection, now: int) -> None:
    with conn:
        conn.execute("UPDATE voice_sessions SET left_at = ? WHERE left_at IS NULL", (now,))


# --- report bookkeeping --------------------------------------------------------

def save_role_snapshot(conn: sqlite3.Connection, month: str, counts: dict[str, int]) -> None:
    with conn:
        conn.execute("DELETE FROM role_snapshots WHERE month = ?", (month,))
        conn.executemany(
            "INSERT INTO role_snapshots(month, role_name, member_count) VALUES (?, ?, ?)",
            [(month, name, n) for name, n in counts.items()],
        )


def get_previous_role_snapshot(conn: sqlite3.Connection, before_month: str) -> dict[str, int]:
    row = conn.execute(
        "SELECT month FROM role_snapshots WHERE month < ? ORDER BY month DESC LIMIT 1", (before_month,)
    ).fetchone()
    if row is None:
        return {}
    return dict(
        conn.execute("SELECT role_name, member_count FROM role_snapshots WHERE month = ?", (row[0],))
    )


def report_already_posted(conn: sqlite3.Connection, key: str) -> bool:
    return conn.execute("SELECT 1 FROM report_log WHERE report_key = ?", (key,)).fetchone() is not None


def mark_report_posted(conn: sqlite3.Connection, key: str, now: int) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO report_log(report_key, posted_at) VALUES (?, ?)", (key, now))
