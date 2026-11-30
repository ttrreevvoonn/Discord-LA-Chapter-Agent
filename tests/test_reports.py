from datetime import datetime
from zoneinfo import ZoneInfo

from bot import db, reports
from bot.config import Config, Weights

TZ = ZoneInfo("America/Los_Angeles")
DAY = 86400


def make_cfg() -> Config:
    return Config(
        token="x",
        guild_id=1,
        report_channel_id=None,
        ignore_channel_ids=frozenset(),
        db_path=":memory:",
        timezone=TZ,
        report_hour=9,
        weekly_report_weekday=0,
        weights=Weights(),
        top_n=3,
        exclude_roles_from_rankings=(),
        zapier_webhook_url=None,
    )


def test_monthly_report_end_to_end():
    conn = db.connect(":memory:")
    now = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)
    nov_mid = int(datetime(2026, 11, 15, 12, 0, tzinfo=TZ).timestamp())

    for uid in (1, 2, 3):
        db.upsert_member_join(conn, uid, nov_mid - DAY)
    db.record_message(conn, 1, 10, 1, nov_mid)
    db.record_message(conn, 2, 10, 1, nov_mid)
    db.record_message(conn, 3, 11, 2, nov_mid)

    db.save_role_snapshot(conn, "2026-10", {"Student Member": 1})
    rep = reports.monthly_report(conn, make_cfg(), now, 3, [1, 2, 3], {"Student Member": 3})

    assert rep.key == "2026-11"
    assert rep.new_members == 3
    assert rep.active_members == 2
    assert rep.top_engaged[0] == (1, 2.0)
    assert rep.zero_activity_count == 1
    assert rep.lowest_engaged[0][0] == 3
    assert rep.role_deltas == {"Student Member": 2}
    assert rep.top_channels[0] == (10, 2)
    # the snapshot for this month was stored for next time
    assert db.get_previous_role_snapshot(conn, "2026-12") == {"Student Member": 3}


def test_first_monthly_report_has_no_role_deltas():
    conn = db.connect(":memory:")
    now = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)
    rep = reports.monthly_report(conn, make_cfg(), now, 0, [], {"Student Member": 3})
    assert rep.role_deltas == {"Student Member": None}


def test_weekly_report_counts_active_share():
    conn = db.connect(":memory:")
    now = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
    ts = int(now.timestamp()) - DAY
    db.upsert_member_join(conn, 1, ts)
    db.record_message(conn, 1, 10, 1, ts)
    rep = reports.weekly_report(conn, make_cfg(), now, 4)
    assert (rep.active_members, rep.total_members, rep.new_members) == (1, 4, 1)
    assert rep.retention.cohort == 1 and rep.retention.retained == 1
