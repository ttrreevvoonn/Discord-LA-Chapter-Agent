"""Records activity (IDs and timestamps only) so reports can be computed later."""
from __future__ import annotations

import logging
import time

import discord
from discord.ext import commands

from .. import db

log = logging.getLogger(__name__)


def _ts(dt) -> int:
    return int(dt.timestamp())


class Tracking(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._synced = False

    def _in_scope(self, guild_id: int | None, channel_id: int) -> bool:
        return guild_id == self.bot.cfg.guild_id and channel_id not in self.bot.cfg.ignore_channel_ids

    # --- startup reconciliation --------------------------------------------------

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._synced:
            return
        guild = self.bot.get_guild(self.bot.cfg.guild_id)
        if guild is None:
            log.error("Bot is not in guild %s; check GUILD_ID and that the bot was invited.", self.bot.cfg.guild_id)
            return
        now = int(time.time())
        conn = self.bot.conn
        db.sync_members(
            conn, {m.id: _ts(m.joined_at) if m.joined_at else now for m in guild.members if not m.bot}, now
        )
        for ev in guild.scheduled_events:
            self._store_event(ev)
        db.close_open_voice(conn, now)
        for vc in [*guild.voice_channels, *guild.stage_channels]:
            for m in vc.members:
                if not m.bot:
                    db.voice_join(conn, m.id, vc.id, now)
        self._synced = True
        log.info("Startup sync complete for %s", guild.name)

    # --- messages & reactions ------------------------------------------------------

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        if not self._in_scope(message.guild.id, message.channel.id):
            return
        db.record_message(self.bot.conn, message.id, message.channel.id, message.author.id, _ts(message.created_at))

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if payload.member is not None and payload.member.bot:
            return
        if not self._in_scope(payload.guild_id, payload.channel_id):
            return
        db.record_reaction(
            self.bot.conn, payload.message_id, payload.user_id, str(payload.emoji), payload.channel_id, int(time.time())
        )

    # --- membership ------------------------------------------------------------------

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot or member.guild.id != self.bot.cfg.guild_id:
            return
        db.upsert_member_join(self.bot.conn, member.id, _ts(member.joined_at) if member.joined_at else int(time.time()))

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if member.bot or member.guild.id != self.bot.cfg.guild_id:
            return
        db.mark_member_left(self.bot.conn, member.id, int(time.time()))

    # --- scheduled events & voice ------------------------------------------------------

    def _store_event(self, ev: discord.ScheduledEvent) -> None:
        db.upsert_event(
            self.bot.conn,
            ev.id,
            ev.name,
            _ts(ev.start_time),
            _ts(ev.end_time) if ev.end_time else None,
            ev.channel.id if ev.channel else None,
        )

    @commands.Cog.listener()
    async def on_scheduled_event_create(self, ev: discord.ScheduledEvent) -> None:
        if ev.guild.id == self.bot.cfg.guild_id:
            self._store_event(ev)

    @commands.Cog.listener()
    async def on_scheduled_event_update(self, before: discord.ScheduledEvent, after: discord.ScheduledEvent) -> None:
        if after.guild.id == self.bot.cfg.guild_id:
            self._store_event(after)

    @commands.Cog.listener()
    async def on_scheduled_event_user_add(self, ev: discord.ScheduledEvent, user: discord.User) -> None:
        if ev.guild.id != self.bot.cfg.guild_id or user.bot:
            return
        self._store_event(ev)  # make sure the event row exists before the RSVP
        db.record_rsvp(self.bot.conn, ev.id, user.id, int(time.time()))

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        if member.bot or member.guild.id != self.bot.cfg.guild_id or before.channel == after.channel:
            return
        now = int(time.time())
        if before.channel:
            db.voice_leave(self.bot.conn, member.id, now)
        if after.channel:
            db.voice_join(self.bot.conn, member.id, after.channel.id, now)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Tracking(bot))
