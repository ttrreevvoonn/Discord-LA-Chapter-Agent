from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from bot import db, metrics
from bot.config import Weights
from bot.periods import last_7_days, previous_month

DAY = 86400
T0 = 1_700_000_000  # arbitrary fixed "now"


@pytest.fixture()
def conn():
    return db.connect(":memory:")


def test_active_members_unions_messages_and_reactions(conn):
    db.record_message(conn, 1, 10, 100, T0 - DAY)
    db.record_message(conn, 2, 10, 100, T0 - DAY)  # same person twice
    db.record_reaction(conn, 1, 200, "👍", 10, T0 - DAY)  # reaction-only person
    db.record_message(conn, 3, 10, 300, T0 - 30 * DAY)  # outside window
    assert metrics.active_member_ids(conn, T0 - 7 * DAY, T0) == {100, 200}


def test_top_channels_ranks_by_message_count(conn):
    for i in range(3):
        db.record_message(conn, i, 10, 1, T0 - DAY)
    db.record_message(conn, 10, 20, 1, T0 - DAY)
    assert metrics.top_channels(conn, T0 - 7 * DAY, T0, 5) == [(10, 3), (20, 1)]


def test_new_members_counts_joiners_even_if_they_left(conn):
    db.upsert_member_join(conn, 1, T0 - 2 * DAY)
    db.upsert_member_join(conn, 2, T0 - 3 * DAY)
    db.mark_member_left(conn, 2, T0 - DAY)
    db.upsert_member_join(conn, 3, T0 - 40 * DAY)
    assert metrics.new_members(conn, T0 - 7 * DAY, T0) == 2


def test_new_member_retention_requires_present_and_active(conn):
    db.upsert_member_join(conn, 1, T0 - 10 * DAY)  # stays, active
    db.upsert_member_join(conn, 2, T0 - 10 * DAY)  # stays, silent
    db.upsert_member_join(conn, 3, T0 - 10 * DAY)  # active then left
    db.mark_member_left(conn, 3, T0 - DAY)
    db.record_message(conn, 1, 10, 1, T0 - DAY)
    db.record_message(conn, 2, 10, 3, T0 - 2 * DAY)
    r = metrics.new_member_retention(conn, T0 - 30 * DAY, T0, T0 - 7 * DAY, T0)
    assert (r.cohort, r.retained) == (3, 1)
    assert r.rate == pytest.approx(1 / 3)


def test_retention_empty_cohort_has_no_rate(conn):
    assert metrics.new_member_retention(conn, 0, 1, 0, 1).rate is None


def test_engagement_scores_include_zero_and_apply_weights(conn):
    w = Weights(message=1.0, reaction=0.5, rsvp=2.0)
    db.record_message(conn, 1, 10, 100, T0 - DAY)
    db.record_message(conn, 2, 10, 100, T0 - DAY)
    db.record_reaction(conn, 1, 100, "👍", 10, T0 - DAY)
    db.upsert_event(conn, 5, "Mixer", T0 - DAY, None, None)
    db.record_rsvp(conn, 5, 100, T0 - 2 * DAY)
    db.record_message(conn, 9, 10, 999, T0 - DAY)  # not in the ranked pool
    scores = metrics.engagement_scores(conn, T0 - 7 * DAY, T0, w, [100, 200])
    assert scores == {100: 2 + 0.5 + 2, 200: 0.0}


def test_rank_members_orders_and_tiebreaks_by_tenure(conn):
    db.upsert_member_join(conn, 1, T0 - 100 * DAY)  # oldest, silent
    db.upsert_member_join(conn, 2, T0 - 10 * DAY)  # newer, silent
    db.upsert_member_join(conn, 3, T0 - 50 * DAY)
    scores = {1: 0.0, 2: 0.0, 3: 5.0}
    top, bottom, zero = metrics.rank_members(conn, scores, 2)
    assert top == [(3, 5.0)]
    assert [uid for uid, _ in bottom] == [1, 2]
    assert zero == 2


def test_event_attendance_counts_rsvps_and_voice_overlap(conn):
    start = T0 - 3 * 3600
    db.upsert_event(conn, 1, "Study Hall", start, start + 3600, 77)
    db.upsert_event(conn, 2, "In-person Mixer", start, None, None)
    for uid in (1, 2, 3):
        db.record_rsvp(conn, 1, uid, start - DAY)
    db.record_rsvp(conn, 2, 1, start - DAY)
    # user 1 in the channel during the event; user 2 left before it began
    db.voice_join(conn, 1, 77, start + 60)
    db.voice_leave(conn, 1, start + 1800)
    db.voice_join(conn, 2, 77, start - 3600)
    db.voice_leave(conn, 2, start - 60)
    stats = metrics.event_attendance(conn, start - 1, start + 1)
    assert [(s.name, s.rsvps, s.attended) for s in stats] == [
        ("Study Hall", 3, 1),
        ("In-person Mixer", 1, None),
    ]


def test_sync_members_marks_departures_and_returns(conn):
    db.upsert_member_join(conn, 1, T0)
    db.upsert_member_join(conn, 2, T0)
    db.mark_member_left(conn, 2, T0 + 1)
    db.sync_members(conn, {2: T0, 3: T0 + 5}, T0 + 10)
    left = dict(conn.execute("SELECT user_id, left_at FROM members"))
    assert left[1] == T0 + 10  # gone
    assert left[2] is None  # rejoined while offline
    assert left[3] is None  # new


def test_role_snapshot_returns_most_recent_earlier_month(conn):
    db.save_role_snapshot(conn, "2026-09", {"A": 1})
    db.save_role_snapshot(conn, "2026-10", {"A": 4})
    assert db.get_previous_role_snapshot(conn, "2026-11") == {"A": 4}
    assert db.get_previous_role_snapshot(conn, "2026-09") == {}


def test_previous_month_crosses_year_boundary():
    tz = ZoneInfo("America/Los_Angeles")
    p = previous_month(datetime(2027, 1, 1, 9, 0, tzinfo=tz))
    assert p.key == "2026-12"
    assert p.label == "December 2026"
    assert p.end - p.start == 31 * DAY


def test_last_7_days_window():
    tz = ZoneInfo("America/Los_Angeles")
    p = last_7_days(datetime(2026, 11, 30, 9, 0, tzinfo=tz))
    assert p.end - p.start == 7 * DAY
    assert p.label == "Nov 23 – Nov 30"
