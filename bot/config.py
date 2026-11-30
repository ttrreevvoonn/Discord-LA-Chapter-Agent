"""Runtime configuration, loaded from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


@dataclass(frozen=True)
class Weights:
    """How much each action counts toward a member's engagement score."""

    message: float = 1.0
    reaction: float = 0.5
    rsvp: float = 2.0


@dataclass(frozen=True)
class Config:
    token: str
    guild_id: int
    report_channel_id: int | None
    ignore_channel_ids: frozenset[int]
    db_path: str
    timezone: ZoneInfo
    report_hour: int
    weekly_report_weekday: int  # 0 = Monday
    weights: Weights
    top_n: int
    exclude_roles_from_rankings: tuple[str, ...]
    zapier_webhook_url: str | None


def _opt_int(name: str) -> int | None:
    value = (os.getenv(name) or "").strip()
    return int(value) if value else None


def _int_set(name: str) -> frozenset[int]:
    raw = (os.getenv(name) or "").replace(" ", "")
    return frozenset(int(x) for x in raw.split(",") if x)


def _str_tuple(name: str, default: str = "") -> tuple[str, ...]:
    raw = os.getenv(name) or default
    return tuple(x.strip() for x in raw.split(",") if x.strip())


def _float(name: str, default: float) -> float:
    value = (os.getenv(name) or "").strip()
    return float(value) if value else default


def load_config() -> Config:
    load_dotenv()
    token = (os.getenv("DISCORD_TOKEN") or "").strip()
    guild_id = _opt_int("GUILD_ID")
    if not token or guild_id is None:
        raise RuntimeError("DISCORD_TOKEN and GUILD_ID must be set (see .env.example).")

    return Config(
        token=token,
        guild_id=guild_id,
        report_channel_id=_opt_int("REPORT_CHANNEL_ID"),
        ignore_channel_ids=_int_set("IGNORE_CHANNEL_IDS"),
        db_path=os.getenv("DB_PATH") or "data/agent.db",
        timezone=ZoneInfo(os.getenv("TIMEZONE") or "America/Los_Angeles"),
        report_hour=_opt_int("REPORT_HOUR") if _opt_int("REPORT_HOUR") is not None else 9,
        weekly_report_weekday=(
            _opt_int("WEEKLY_REPORT_WEEKDAY") if _opt_int("WEEKLY_REPORT_WEEKDAY") is not None else 0
        ),
        weights=Weights(
            message=_float("WEIGHT_MESSAGE", 1.0),
            reaction=_float("WEIGHT_REACTION", 0.5),
            rsvp=_float("WEIGHT_EVENT_RSVP", 2.0),
        ),
        top_n=_opt_int("TOP_N") or 10,
        exclude_roles_from_rankings=_str_tuple(
            "EXCLUDE_ROLES_FROM_RANKINGS", "Board Member,Sponsor Member"
        ),
        zapier_webhook_url=(os.getenv("ZAPIER_WEBHOOK_URL") or "").strip() or None,
    )
