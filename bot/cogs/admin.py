"""Admin utilities."""
from __future__ import annotations

import datetime as dt
import logging

import discord
from discord import app_commands
from discord.ext import commands

from .. import db

log = logging.getLogger(__name__)


class Admin(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="backfill", description="Import recent message history so reports aren't empty on day one")
    @app_commands.describe(days="How many days back to import (default 30)")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def backfill(self, interaction: discord.Interaction, days: app_commands.Range[int, 1, 365] = 30) -> None:
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        after = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
        total = 0
        for channel in guild.text_channels:
            if channel.id in self.bot.cfg.ignore_channel_ids:
                continue
            if not channel.permissions_for(guild.me).read_message_history:
                continue
            rows = []
            async for msg in channel.history(after=after, limit=None, oldest_first=True):
                if not msg.author.bot:
                    rows.append((msg.id, channel.id, msg.author.id, int(msg.created_at.timestamp())))
            db.record_messages(self.bot.conn, rows)
            total += len(rows)
        log.info("Backfill imported %s messages from the last %s days", total, days)
        try:
            await interaction.followup.send(
                f"Imported {total} messages from the last {days} days. Reactions and RSVPs can't be backfilled.",
                ephemeral=True,
            )
        except discord.HTTPException:
            log.warning("Backfill finished but the interaction token had expired; check the logs.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Admin(bot))
