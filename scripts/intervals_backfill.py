# intervals_backfill.py — one backfill pass for each connected athlete.

"""RIO_FEATURE_INTERVALS off, or a blank credential, means this job does nothing.

The hub is called only through api.intervals_client. One process stops
at the daily backfill cap, so this run cannot spend the whole budget.
A token is never printed.

Rules only. No model call.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.intervals_backfill import (  # noqa: E402
    REASON_FLAG_OFF,
    REASON_PAUSED,
    REASON_UNCONFIGURED,
    REASON_WORK,
    Backfill,
)
from api.intervals_config import INTERVALS_USER_AGENT, configured  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Run one catch-up per connected athlete. Prints one reason code."""
    del argv
    if not configured():
        print(REASON_FLAG_OFF)
        return 0
    url = os.environ.get("RIO_SUPABASE_URL", "").strip()
    service = os.environ.get("RIO_SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not service:
        print(REASON_UNCONFIGURED)
        return 0
    try:
        _run(url, service)
    except Exception:
        print(REASON_PAUSED)
        return 1
    print(REASON_WORK)
    return 0


def _run(url: str, service: str) -> None:
    from api.intervals_client import IntervalsClient
    from ui.cloud_store import supabase_client
    from ui.intervals_store import list_connected

    store = supabase_client(url, service)
    hub = IntervalsClient(_transport, _clock, time.sleep)
    job = Backfill(hub, store)
    for row in list_connected(store):
        if job.capped():
            break
        job.catch_up(row["user_id"])


def _clock() -> datetime:
    return datetime.now(timezone.utc)


def _transport(method, url, headers):
    """One hub response. The token stays in the request header and is not printed."""
    safe = {}
    for key, value in headers.items():
        if isinstance(key, str) and isinstance(value, str):
            safe[key] = value
    if not any(key.casefold() == "user-agent" for key in safe):
        safe["User-Agent"] = INTERVALS_USER_AGENT
    request = urllib.request.Request(url, method=method, headers=safe)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read(1_000_000)
            body = json.loads(raw.decode("utf-8")) if raw else {}
            return response.status, {key: value for key, value in response.headers.items()}, body
    except urllib.error.HTTPError as exc:
        return exc.code, {key: value for key, value in exc.headers.items()}, {}


if __name__ == "__main__":
    raise SystemExit(main())
