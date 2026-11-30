"""Optional hand-off to Zapier: POST each finished report as JSON to a Catch Hook URL."""
from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Any

import aiohttp

log = logging.getLogger(__name__)


async def post_to_zapier(url: str | None, kind: str, report: Any) -> None:
    if not url:
        return
    payload = {"kind": kind, "report": asdict(report)}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.post(url, json=payload) as resp:
                if resp.status >= 400:
                    log.warning("Zapier webhook returned HTTP %s", resp.status)
    except aiohttp.ClientError:
        log.exception("Zapier webhook call failed")
