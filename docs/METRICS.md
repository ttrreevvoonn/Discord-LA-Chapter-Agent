# Metrics

Every metric excludes bots. Windows are half-open `[start, end)` in the configured timezone.
Only user IDs, channel IDs and timestamps are stored. Message content is never saved.

| Metric | Definition | Report |
|---|---|---|
| Weekly active members | Distinct people who posted a message or added a reaction in the last 7 days, shown against total human members | Weekly |
| Top channels | Channels ranked by message count in the period (top 5) | Weekly, Monthly |
| New members | Members whose join time falls in the period (includes people who have since left) | Weekly, Monthly |
| New-member retention | Of a cohort of joiners, how many are still in the server **and** active in an activity window. Weekly: joined in the last 30 days, active in the last 7. Monthly: joined in the previous month, active in the last 30 days | Weekly, Monthly |
| Event attendance | RSVPs ("Interested") for each Discord scheduled event starting in the period. For events on a voice or stage channel, also the distinct people who were in that channel while the event ran. In-person and external events show RSVPs only | Weekly, Monthly |
| Member / role breakdown | Human members per role at report time, with the change since the previous monthly snapshot | Monthly |
| Top engaged members | Highest engagement scores in the previous calendar month (score > 0) | Monthly |
| Lowest engaged members | Lowest scores among eligible members, including zero. Ties go to the longest-standing member first, since they are the best re-engagement targets | Monthly |

## Engagement score

`messages x WEIGHT_MESSAGE + reactions x WEIGHT_REACTION + event RSVPs x WEIGHT_EVENT_RSVP`

Defaults are 1.0 / 0.5 / 2.0. Members holding a role in `EXCLUDE_ROLES_FROM_RANKINGS` are left out of both
rankings (default: Board Member, Sponsor Member).

## Known limits

- History starts when the bot first runs. `/backfill` imports past messages but not reactions or RSVPs.
- Members who left before the bot was added are unknown, so older "new members" counts only include people still present.
- Reactions are counted when added; removals are ignored.
- Reaction-role reactions in #roles are not engagement. Put that channel in `IGNORE_CHANNEL_IDS`.
