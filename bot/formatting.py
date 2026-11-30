"""Turn report dataclasses into Discord embeds. Embed mentions render as names but never ping."""
from __future__ import annotations

import discord

from .metrics import EventStat, Retention
from .reports import MonthlyReport, WeeklyReport

GOLD = 0xF5B800


def _pct(n: int, d: int) -> str:
    return f"{n / d * 100:.0f}%" if d else "—"


def _retention_text(r: Retention) -> str:
    if r.rate is None:
        return "No new members in this cohort"
    return f"{r.retained} of {r.cohort} ({r.rate * 100:.0f}%)"


def _channels_text(channels: list[tuple[int, int]]) -> str:
    if not channels:
        return "No activity recorded"
    return "\n".join(f"{i}. <#{cid}> — {n} messages" for i, (cid, n) in enumerate(channels, 1))


def _events_text(events: list[EventStat]) -> str:
    if not events:
        return "No events in this period"
    lines = []
    for ev in events[:8]:
        line = f"**{ev.name}** — {ev.rsvps} RSVPs"
        if ev.attended is not None:
            line += f", {ev.attended} attended (voice)"
        lines.append(line)
    return "\n".join(lines)


def _ranking_text(rows: list[tuple[int, float]]) -> str:
    if not rows:
        return "Nobody yet"
    return "\n".join(f"{i}. <@{uid}> — {score:g}" for i, (uid, score) in enumerate(rows, 1))


def weekly_embeds(rep: WeeklyReport) -> list[discord.Embed]:
    e = discord.Embed(title=f"Weekly pulse · {rep.label}", color=GOLD)
    e.add_field(
        name="Active members",
        value=f"{rep.active_members} of {rep.total_members} ({_pct(rep.active_members, rep.total_members)})",
    )
    e.add_field(name="New members", value=str(rep.new_members))
    e.add_field(name="New-member retention (last 30 days' joiners, active this week)", value=_retention_text(rep.retention), inline=False)
    e.add_field(name="Top channels", value=_channels_text(rep.top_channels), inline=False)
    e.add_field(name="Events", value=_events_text(rep.events), inline=False)
    return [e]


def monthly_embeds(rep: MonthlyReport) -> list[discord.Embed]:
    overview = discord.Embed(title=f"Monthly report · {rep.label}", color=GOLD)
    overview.add_field(
        name="Active members",
        value=f"{rep.active_members} of {rep.total_members} ({_pct(rep.active_members, rep.total_members)})",
    )
    overview.add_field(name="New members", value=str(rep.new_members))
    overview.add_field(name="New-member retention (that month's joiners, active in last 30 days)", value=_retention_text(rep.retention), inline=False)

    role_lines = []
    for name, count in sorted(rep.role_counts.items(), key=lambda x: (-x[1], x[0])):
        delta = rep.role_deltas.get(name)
        suffix = "" if delta is None else (f" ({delta:+d})" if delta else " (no change)")
        role_lines.append(f"**{name}** — {count}{suffix}")
    overview.add_field(name="Member / role breakdown", value="\n".join(role_lines)[:1024] or "No roles", inline=False)
    overview.add_field(name="Top channels", value=_channels_text(rep.top_channels), inline=False)
    overview.add_field(name="Events", value=_events_text(rep.events), inline=False)

    engagement = discord.Embed(title=f"Engagement rankings · {rep.label}", color=GOLD)
    engagement.add_field(name="Top engaged members", value=_ranking_text(rep.top_engaged)[:1024], inline=False)
    engagement.add_field(name="Lowest engaged members", value=_ranking_text(rep.lowest_engaged)[:1024], inline=False)
    engagement.set_footer(
        text=f"{rep.zero_activity_count} of {rep.ranked_pool} ranked members had no activity. "
        "Score = messages + reactions + event RSVPs, weighted. Board-only: use to re-engage, not to call people out."
    )
    return [overview, engagement]
