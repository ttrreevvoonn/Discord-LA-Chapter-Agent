"""Weekly and monthly reports: slash commands for on-demand use, plus a daily scheduler."""
from __future__ import annotations

import datetime as dt
import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import db, formatting, notify, reports

log = logging.getLogger(__name__)


class Reports(commands.Cog):
    report = app_commands.Group(
        name="report",
        description="Chapter engagement reports (board only)",
        default_permissions=discord.Permissions(manage_guild=True),
        guild_only=True,
    )

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        cfg = bot.cfg
        self.scheduler.change_interval(time=dt.time(hour=cfg.report_hour, tzinfo=cfg.timezone))
        self.scheduler.start()

    async def cog_unload(self) -> None:
        self.scheduler.cancel()

    # --- data helpers ------------------------------------------------------------------

    def _guild(self) -> discord.Guild:
        guild = self.bot.get_guild(self.bot.cfg.guild_id)
        if guild is None:
            raise RuntimeError("Bot is not in the configured guild")
        return guild

    def _humans(self, guild: discord.Guild) -> list[discord.Member]:
        return [m for m in guild.members if not m.bot]

    def _ranking_ids(self, guild: discord.Guild) -> list[int]:
        excluded = {r.lower() for r in self.bot.cfg.exclude_roles_from_rankings}
        return [m.id for m in self._humans(guild) if not any(r.name.lower() in excluded for r in m.roles)]

    def _role_counts(self, guild: discord.Guild) -> dict[str, int]:
        return {
            r.name: sum(1 for m in r.members if not m.bot)
            for r in guild.roles
            if not r.is_default() and not r.managed
        }

    def build_weekly(self) -> reports.WeeklyReport:
        guild = self._guild()
        now = dt.datetime.now(self.bot.cfg.timezone)
        return reports.weekly_report(self.bot.conn, self.bot.cfg, now, len(self._humans(guild)))

    def build_monthly(self) -> reports.MonthlyReport:
        guild = self._guild()
        now = dt.datetime.now(self.bot.cfg.timezone)
        return reports.monthly_report(
            self.bot.conn,
            self.bot.cfg,
            now,
            len(self._humans(guild)),
            self._ranking_ids(guild),
            self._role_counts(guild),
        )

    # --- slash commands (replies are ephemeral: rankings stay private) ----------------

    @report.command(name="weekly", description="Active members, new members, retention, top channels, events")
    async def weekly(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(embeds=formatting.weekly_embeds(self.build_weekly()), ephemeral=True)

    @report.command(name="monthly", description="Role breakdown, top and lowest engaged members, and more")
    async def monthly(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(embeds=formatting.monthly_embeds(self.build_monthly()), ephemeral=True)

    # --- scheduler ----------------------------------------------------------------------

    @tasks.loop(time=dt.time(hour=9))  # real time is set in __init__ from config
    async def scheduler(self) -> None:
        cfg = self.bot.cfg
        channel = self.bot.get_channel(cfg.report_channel_id) if cfg.report_channel_id else None
        if channel is None:
            log.warning("REPORT_CHANNEL_ID not set or not visible; skipping scheduled report.")
            return
        now = dt.datetime.now(cfg.timezone)
        now_ts = int(time.time())

        if now.weekday() == cfg.weekly_report_weekday:
            key = f"weekly:{now:%Y-%m-%d}"
            if not db.report_already_posted(self.bot.conn, key):
                rep = self.build_weekly()
                await channel.send(embeds=formatting.weekly_embeds(rep))
                db.mark_report_posted(self.bot.conn, key, now_ts)
                await notify.post_to_zapier(cfg.zapier_webhook_url, "weekly", rep)

        if now.day == 1:
            key = f"monthly:{now:%Y-%m}"
            if not db.report_already_posted(self.bot.conn, key):
                rep = self.build_monthly()
                await channel.send(embeds=formatting.monthly_embeds(rep))
                db.mark_report_posted(self.bot.conn, key, now_ts)
                await notify.post_to_zapier(cfg.zapier_webhook_url, "monthly", rep)

    @scheduler.before_loop
    async def _wait_until_ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Reports(bot))
