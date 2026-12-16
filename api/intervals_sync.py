# intervals_sync.py — one test sync through the hub client.

"""The route stays behind the flag. This module places the hub call.

The call uses the shared hub client, so the rate gate and the daily
budget are the ones the backfill already uses. A wait returns before
the call. Tokens stay inside the client and off this result.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from api.intervals_backfill import DAY_CAP
from api.intervals_client import (
    DAILY_BUDGET,
    MSG_BUSY,
    MSG_DOWN,
    MSG_NOT,
    MSG_SPENT,
    IntervalsClient,
    IntervalsClientError,
)
from ui.intervals_store import (
    IntervalsStoreError,
    connection_prefs,
    get_backfill,
    get_oauth,
    get_budget,
    put_budget,
)

_ATHLETE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$")
_SYNCING = frozenset({"recent", "older"})
_ERROR_LINES = frozenset({MSG_BUSY, MSG_DOWN, MSG_NOT, MSG_SPENT, "Intervals.icu could not be saved."})
_WAIT_CAP = 60


def run_test_sync(app, store, user_id: str) -> dict:
    """One hub read, or the wait when the gate cannot run it now."""
    try:
        prefs = connection_prefs(store, user_id)
    except IntervalsStoreError:
        return _saved(app)
    if not isinstance(prefs, dict) or prefs.get("connected") is not True:
        return _result(409, {"detail": MSG_NOT})
    athlete = prefs.get("athlete_id")
    if not isinstance(athlete, str) or _ATHLETE.fullmatch(athlete) is None:
        return _result(409, {"detail": MSG_NOT})
    hub = _hub_for(app)
    try:
        now = hub._now()
    except Exception:
        return _down(app)
    room = _room(store, now)
    if room <= 0 or not _memory_open(hub, now):
        return _spent(app)
    wait = wait_seconds(hub)
    if wait:
        _remember(app, "")
        return _result(429, {"detail": MSG_BUSY, "wait": wait})
    before = _count(hub)
    failed = False
    result = None
    try:
        result = hub.call(store, user_id, "GET", "/api/v1/athlete/" + athlete)
    except IntervalsClientError:
        failed = True
    except Exception:
        failed = True
    try:
        after = hub._now()
    except Exception:
        after = now
    _charge(store, after, min(_count(hub) - before, room))
    if failed or not isinstance(result, dict) or result.get("ok") is not True:
        detail = result.get("detail") if isinstance(result, dict) else ""
        if detail == MSG_SPENT:
            return _spent(app)
        if detail == MSG_BUSY:
            _remember(app, MSG_BUSY)
            return _result(429, {"detail": MSG_BUSY})
        return _down(app)
    _remember(app, "")
    return _result(200, {"ok": True})


def describe_status(store, user_id: str, prefs: dict, hub, error: object) -> dict:
    """Prefs, plus a sync fact when one is already stored. A quiet account stays as it was."""
    if not isinstance(prefs, dict):
        return prefs
    if prefs.get("connected") is not True:
        if _connecting(store, user_id):
            noted = dict(prefs)
            noted["sync"] = "connecting"
            return noted
        return prefs
    wait = wait_seconds(hub)
    if wait:
        noted = dict(prefs)
        noted["sync"] = "paused"
        noted["wait"] = wait
        return noted
    if isinstance(error, str) and error in _ERROR_LINES:
        noted = dict(prefs)
        noted["sync"] = "error"
        noted["detail"] = error
        return noted
    progress = _progress(store, user_id)
    if not isinstance(progress, dict):
        return prefs
    mode = progress.get("mode")
    if mode in _SYNCING:
        noted = dict(prefs)
        noted["sync"] = "syncing"
        return noted
    stamp = progress.get("last_polled_at")
    if mode == "poll" and isinstance(stamp, str) and _STAMP.fullmatch(stamp):
        noted = dict(prefs)
        noted["sync"] = "synced"
        noted["last_sync"] = stamp
        return noted
    return prefs


def wait_seconds(hub) -> int:
    """Whole seconds until the gate can run. Zero means it can run now."""
    if hub is None:
        return 0
    try:
        raw = hub._wait(hub._now())
    except Exception:
        return 0
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 0
    if raw <= 0:
        return 0
    whole = int(raw)
    if raw > whole:
        whole += 1
    if whole < 1:
        whole = 1
    if whole > _WAIT_CAP:
        whole = _WAIT_CAP
    return whole


def _hub_for(app):
    found = getattr(app.state, "intervals_hub", None)
    if found is not None:
        return found
    client = IntervalsClient(_live_transport, _wall, _pause)
    app.state.intervals_hub = client
    return client


def _connecting(store, user_id: str) -> bool:
    try:
        row = get_oauth(store, user_id)
    except IntervalsStoreError:
        return False
    return isinstance(row, dict) and bool(row.get("state"))


def _progress(store, user_id: str):
    try:
        return get_backfill(store, user_id)
    except IntervalsStoreError:
        return None


def _memory_open(hub, now: datetime) -> bool:
    try:
        return bool(hub.budget.available(now))
    except Exception:
        return False


def _count(hub) -> int:
    try:
        count = hub.budget.count
    except Exception:
        return 0
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return 0
    if count > DAILY_BUDGET:
        return DAILY_BUDGET
    return count


def _room(store, now: datetime) -> int:
    """How many calls today's shared cap still allows. A missing read allows none."""
    try:
        row = get_budget(store)
    except IntervalsStoreError:
        return 0
    today = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
    calls = 0
    if isinstance(row, dict) and row.get("calls_day") == today:
        found = row.get("calls")
        if isinstance(found, bool) or not isinstance(found, int) or found < 0:
            return 0
        calls = found
    if calls >= DAY_CAP:
        return 0
    return DAY_CAP - calls


def _charge(store, now: datetime, delta: int) -> None:
    if isinstance(delta, bool) or not isinstance(delta, int) or delta <= 0:
        return
    today = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
    try:
        row = get_budget(store)
    except IntervalsStoreError:
        return
    calls = 0
    if isinstance(row, dict) and row.get("calls_day") == today:
        found = row.get("calls")
        if isinstance(found, int) and not isinstance(found, bool) and found > 0:
            calls = found
    calls += delta
    if calls > DAY_CAP:
        calls = DAY_CAP
    try:
        put_budget(store, calls=calls, calls_day=today)
    except IntervalsStoreError:
        return


def _remember(app, message: str) -> None:
    if message not in _ERROR_LINES:
        message = ""
    try:
        app.state.intervals_sync_error = message
    except Exception:
        return


def _spent(app) -> dict:
    _remember(app, MSG_SPENT)
    return _result(429, {"detail": MSG_SPENT})


def _down(app) -> dict:
    _remember(app, MSG_DOWN)
    return _result(503, {"detail": MSG_DOWN})


def _saved(app) -> dict:
    message = "Intervals.icu could not be saved."
    _remember(app, message)
    return _result(503, {"detail": message})


def _result(status: int, content: dict) -> dict:
    return {"status": status, "content": content}


def _wall() -> datetime:
    return datetime.now(timezone.utc)


def _pause(seconds: float) -> None:
    import time

    time.sleep(seconds)


def _live_transport(method, url, headers):
    """One hub response. The token stays on the request."""
    import urllib.error
    import urllib.request

    safe = {}
    for key, value in headers.items():
        if isinstance(key, str) and isinstance(value, str):
            safe[key] = value
    outgoing = urllib.request.Request(url, method=method, headers=safe)
    try:
        with urllib.request.urlopen(outgoing, timeout=20) as response:
            raw = response.read(65536)
            body = json.loads(raw.decode("utf-8")) if raw else {}
            listed = {key: value for key, value in response.headers.items()}
            return response.status, listed, body
    except urllib.error.HTTPError as exc:
        code = int(getattr(exc, "code", 0) or 0)
        return code, {}, {}
    except Exception:
        return 0, {}, {}
