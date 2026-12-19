# sync_cooldown.py — the five-minute recent-sync wait.

"""A recent pull waits this long after the last successful sync.

The same wait is used by the Intervals backfill poll. No source client
is imported here.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

# Recent auto-sync waits this long before calling again (N40).
RECENT_COOLDOWN_SECONDS = 5 * 60


def _last_sync_epoch(value: object) -> int | None:
    """Unix seconds from a stored last_sync_at, or None when missing."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value == int(value):
        return int(value)
    if isinstance(value, str) and value:
        if value.isdigit():
            return int(value)
        text = value.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp())
    return None


def recent_sync_due(last_sync_at: object, now: int | None = None) -> bool:
    """True when a recent pull is allowed (no last sync, or cooldown elapsed)."""
    last = _last_sync_epoch(last_sync_at)
    if last is None:
        return True
    clock = int(time.time()) if now is None else int(now)
    return clock - last >= RECENT_COOLDOWN_SECONDS
