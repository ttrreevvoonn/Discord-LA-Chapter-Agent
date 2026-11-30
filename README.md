# Discord-LA-Chapter-Agent

An AI agent to help with managing the NABA LA Discord Server and encouraging engagement in the server by the members.

Today it tracks engagement and posts weekly and monthly reports to a private board channel. Posting, channel
creation and event creation are planned next.

## What it reports

- **Weekly:** active members, new members, new-member retention, top channels, event attendance
- **Monthly:** all of the above, plus member/role breakdown (with month-over-month change), top engaged members, and lowest engaged members

Definitions are in [docs/METRICS.md](docs/METRICS.md).

## Slash commands (require Manage Server)

| Command | What it does |
|---|---|
| `/report weekly` | Weekly report, visible only to you |
| `/report monthly` | Monthly report, visible only to you |
| `/backfill days:30` | Import recent message history so the first reports aren't empty |

Scheduled reports post to `REPORT_CHANNEL_ID` once a day at `REPORT_HOUR`: weekly on `WEEKLY_REPORT_WEEKDAY`, monthly on the 1st.

## Setup

### 1. Create the bot (Discord Developer Portal)

1. discord.com/developers/applications -> **New Application**.
2. **Bot** tab -> **Reset Token** and copy it. Keep it private.
3. On the same tab, enable **Server Members Intent** and **Message Content Intent**.
4. **OAuth2 -> URL Generator**: scopes `bot` and `applications.commands`. Permissions: View Channels, Send Messages, Embed Links, Read Message History, Manage Channels, Manage Events.
5. Open the generated URL and add the bot to the NABA LA server.

### 2. Configure

```bash
cp .env.example .env   # then fill in DISCORD_TOKEN, GUILD_ID, REPORT_CHANNEL_ID
```

Turn on Developer Mode in Discord (Settings -> Advanced) to right-click and copy server and channel IDs.
Set `REPORT_CHANNEL_ID` to a board-only channel and add it to `IGNORE_CHANNEL_IDS` along with #roles.

### 3. Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
python -m bot.main
```

Then run `/backfill` once in Discord.

### 4. Deploy

The bot must stay online and needs a persistent disk for its SQLite file. A Dockerfile is included:

```bash
docker build -t discord-la-agent .
docker run -d --restart unless-stopped --env-file .env -v agent-data:/data discord-la-agent
```

Put the token in the host's secret/environment settings. Don't bake it into the image.

## Zapier

Create a Zap with a **Webhooks by Zapier -> Catch Hook** trigger and set its URL as `ZAPIER_WEBHOOK_URL`.
Each finished report is POSTed as JSON (`{"kind": "weekly" | "monthly", "report": {...}}`), which a Zap can
send to Google Sheets, email, and so on.

## Privacy

- Stores only user IDs, channel IDs and timestamps. Never message content.
- Reports and rankings are shown only in the private board channel or as ephemeral replies.
- The lowest-engaged list is meant for re-engagement outreach, not for calling people out.
- This repo is public. `.env` and the `data/` folder are git-ignored. Never commit a token.

## Layout

```
bot/
  main.py        entry point, intents, cog loading
  config.py      environment-driven settings
  db.py          SQLite schema and writes
  metrics.py     SQL metrics (pure, tested)
  reports.py     weekly/monthly report assembly (pure, tested)
  formatting.py  report -> Discord embeds
  notify.py      optional Zapier webhook
  cogs/          tracking (events), reports (commands + scheduler), admin (/backfill)
tests/           pytest suite
docs/METRICS.md  metric definitions
```
