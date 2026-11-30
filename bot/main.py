"""Entry point: `python -m bot.main`."""
from __future__ import annotations

import logging
import sqlite3

import discord
from discord.ext import commands

from . import db
from .config import Config, load_config

log = logging.getLogger("bot")


class AgentBot(commands.Bot):
    def __init__(self, cfg: Config, conn: sqlite3.Connection) -> None:
        intents = discord.Intents.default()
        intents.members = True  # privileged: enable "Server Members Intent" in the Developer Portal
        intents.message_content = True  # privileged: enable "Message Content Intent"
        super().__init__(command_prefix=commands.when_mentioned, intents=intents)
        self.cfg = cfg
        self.conn = conn

    async def setup_hook(self) -> None:
        for ext in ("bot.cogs.tracking", "bot.cogs.reports", "bot.cogs.admin"):
            await self.load_extension(ext)
        guild = discord.Object(id=self.cfg.guild_id)
        self.tree.copy_global_to(guild=guild)  # guild-scoped sync appears instantly
        await self.tree.sync(guild=guild)

    async def on_ready(self) -> None:
        log.info("Logged in as %s", self.user)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    conn = db.connect(cfg.db_path)
    AgentBot(cfg, conn).run(cfg.token, log_handler=None)


if __name__ == "__main__":
    main()
