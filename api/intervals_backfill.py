# intervals_backfill.py — 12 weeks in full, 12 months as totals, then a poll.

"""One connected athlete. The hub is called only through IntervalsClient.

Progress is stored, so a restart continues from the cursor. It does not
start again at today. Polling uses N40's recent_sync_due. A due webhook
row is fetched in this step, before the poll wait. This module does not
call Strava and does not open a socket.

A closed flag does nothing. A hub row stays unconfirmed, so it does not
count. Tokens stay inside the client.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from api.errors import ApiError
from api.intervals_client import IntervalsClientError
from api.intervals_config import configured
from api.strava_flow import recent_sync_due
from ui.intervals_store import (
    IntervalsStoreError,
    connection_prefs,
    get_backfill,
    get_budget,
    list_activities,
    put_activities,
    put_backfill,
    put_budget,
)

# 12 weeks and 12 months, inclusive of today, in UTC days.
RECENT_DAYS = 84
OLDER_DAYS = 365
CHUNK_DAYS = 7
# One step, one catch-up, and one UTC day. Each is far under the daily budget.
STEP_CAP = 8
RUN_CAP = 160
DAY_CAP = 160
CATCH_UP_SECONDS = 600

REASON_FLAG_OFF = "activity_intervals_flag_off"
REASON_OFFLINE = "activity_intervals_not_connected"
REASON_UNCONFIGURED = "activity_intervals_unconfigured"
REASON_WAIT = "activity_intervals_poll_wait"
REASON_BUDGET = "activity_intervals_budget"
REASON_WORK = "activity_intervals_backfill"
REASON_PAUSED = "activity_intervals_paused"
REASON_DONE = "activity_intervals_caught_up"

_RUN = "Run"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_STOP = ("stop", "wait", "idle")


class Backfill:
    """Fill one athlete, then poll. clock() is an aware datetime.

    The clock is the hub client's clock when none is passed. sleep is
    the client's sleep, so the rate gate is what spreads the calls.
    """

    def __init__(self, hub, store, clock=None) -> None:
        self.hub = hub
        self.store = store
        self.clock = clock if clock is not None else hub.clock
        self._open = None
        self.step_calls = 0
        self.saved = 0

    def step(self, user_id: str) -> dict:
        """At most STEP_CAP hub calls. A closed flag does not call the hub."""
        if not configured():
            return _result(REASON_FLAG_OFF, 0, "", 0)
        try:
            return self._step(user_id)
        except IntervalsStoreError:
            return _result(REASON_PAUSED, self.step_calls, "", self.saved)

    def _step(self, user_id: str) -> dict:
        prefs = connection_prefs(self.store, user_id)
        if not prefs.get("connected"):
            return _result(REASON_OFFLINE, 0, "", 0)
        athlete = prefs.get("athlete_id") or ""
        if _ID.fullmatch(athlete) is None:
            return _result(REASON_OFFLINE, 0, "", 0)
        self.step_calls = 0
        self.saved = 0
        self._drain_webhook(user_id, athlete)
        progress = self._load(user_id)
        if progress["mode"] == "poll" and self._open is None and not self._poll_ready(progress):
            if self.step_calls == 0:
                return _result(REASON_WAIT, 0, "poll", 0)
            return _result(REASON_WORK, self.step_calls, "poll", self.saved)
        if self._blocked():
            return _result(REASON_BUDGET, 0, progress["mode"], 0)
        outcome = "idle"
        while self.step_calls < STEP_CAP and not self._blocked():
            outcome = self._one(user_id, athlete, progress)
            if outcome in _STOP:
                break
        reason = REASON_WORK
        if outcome == "stop":
            reason = REASON_PAUSED
        elif outcome == "wait" and self.step_calls == 0:
            reason = REASON_WAIT
        elif self.step_calls == 0 and self._blocked():
            reason = REASON_BUDGET
        return _result(reason, self.step_calls, progress["mode"], self.saved)

    def capped(self) -> bool:
        """True when this process or this UTC day is already at the backfill cap."""
        if not configured():
            return False
        return self._blocked()

    def catch_up(self, user_id: str) -> dict:
        """Repeat steps until the windows are stored, or a cap stops them.

        The injected clock must move when the client sleeps. Ten minutes
        on that clock is the long stop. RUN_CAP stops a single run first.
        """
        if not configured():
            return self.step(user_id)
        started = self._moment()
        total = 0
        last = _result(REASON_DONE, 0, "", 0)
        while total < RUN_CAP:
            if (self._moment() - started).total_seconds() >= CATCH_UP_SECONDS:
                break
            last = self.step(user_id)
            total += last["calls"]
            if last["calls"] == 0 or last["mode"] == "poll":
                break
            if last["reason_code"] in (REASON_BUDGET, REASON_FLAG_OFF, REASON_OFFLINE, REASON_WAIT, REASON_PAUSED):
                break
        done = dict(last)
        done["calls"] = total
        if done["mode"] == "poll" and done["reason_code"] != REASON_BUDGET:
            done["reason_code"] = REASON_DONE
        return done

    def _one(self, user_id: str, athlete: str, progress: dict) -> str:
        today = self._today()
        cursor = _parse_day(progress["cursor_day"]) or today
        if cursor > today:
            cursor = today
        mode = _place(cursor, today)
        progress["cursor_day"] = cursor.isoformat()
        progress["mode"] = mode
        if mode == "poll":
            return self._poll_one(user_id, athlete, progress)
        floor = _floor(today, RECENT_DAYS if mode == "recent" else OLDER_DAYS)
        bounds = _chunk(cursor, floor)
        if bounds is None:
            self._enter_poll(progress)
            return "advanced"
        oldest, newest = bounds
        if self._open is None or self._open.get("user") != user_id or self._open.get("newest") != newest.isoformat():
            body, status = self._hub(
                user_id,
                "/api/v1/athlete/" + athlete + "/activities",
                {"oldest": oldest.isoformat(), "newest": newest.isoformat()},
            )
            if status != "ok" or not isinstance(body, list):
                return "stop"
            self._open = self._queue(user_id, body, newest, oldest, mode == "recent")
            return "listed"
        if self._open["ids"]:
            return self._detail_next(user_id)
        self._advance(progress, oldest, today)
        return "advanced"

    def _poll_one(self, user_id: str, athlete: str, progress: dict) -> str:
        if self._open is None:
            if not self._poll_ready(progress):
                return "wait"
            today = self._today()
            oldest = today - timedelta(days=1)
            body, status = self._hub(
                user_id,
                "/api/v1/athlete/" + athlete + "/activities",
                {"oldest": oldest.isoformat(), "newest": today.isoformat()},
            )
            if status != "ok" or not isinstance(body, list):
                return "stop"
            self._open = self._queue(user_id, body, today, oldest, True)
            return "listed"
        if self._open["ids"]:
            return self._detail_next(user_id)
        progress["last_polled_at"] = self._stamp()
        self._save(progress)
        self._open = None
        return "idle"

    def _detail_next(self, user_id: str) -> str:
        ident = self._open["ids"].pop(0)
        summary = self._open["summaries"][ident]
        body, status = self._hub(user_id, "/api/v1/activity/" + ident)
        if status != "ok" or not isinstance(body, dict):
            self._open["ids"].insert(0, ident)
            return "stop"
        known = self._known(user_id)
        current = known.get(ident)
        if current is not None and current.get("confirmed") is True:
            return "detailed"
        merged = dict(summary)
        for key in ("name", "start_date_local", "distance", "moving_time", "elapsed_time"):
            if isinstance(body, dict) and body.get(key) is not None:
                merged[key] = body[key]
        merged["id"] = ident
        merged["type"] = _RUN
        put_activities(self.store, user_id, [_summary_row(merged, _splits(body))])
        return "detailed"

    def _queue(self, user_id: str, body: list, newest: date, oldest: date, want_splits: bool) -> dict:
        known = self._known(user_id)
        ids = []
        summaries = {}
        seen = set()
        for item in body:
            if not isinstance(item, dict) or item.get("type") != _RUN:
                continue
            ident = _activity_id(item.get("id"))
            day = _parse_day(_day_text(item.get("start_date_local")))
            if ident is None or day is None or day < oldest or day > newest or ident in seen:
                continue
            seen.add(ident)
            current = known.get(ident)
            if current is not None and current.get("confirmed") is True:
                continue
            if current is None:
                put_activities(self.store, user_id, [_summary_row(item, None)])
                known[ident] = {"activity_id": ident, "confirmed": False, "splits": None}
                self.saved += 1
            elif not isinstance(current.get("splits"), list):
                known[ident] = current
            if want_splits and not isinstance(known[ident].get("splits"), list):
                ids.append(ident)
                summaries[ident] = item
        return {
            "user": user_id,
            "newest": newest.isoformat(),
            "oldest": oldest.isoformat(),
            "ids": ids,
            "summaries": summaries,
        }

    def _advance(self, progress: dict, oldest: date, today: date) -> None:
        nxt = oldest - timedelta(days=1)
        progress["cursor_day"] = nxt.isoformat()
        progress["mode"] = _place(nxt, today)
        if progress["mode"] == "poll" and not progress.get("last_polled_at"):
            progress["last_polled_at"] = self._stamp()
        self._save(progress)
        self._open = None

    def _enter_poll(self, progress: dict) -> None:
        progress["mode"] = "poll"
        if not progress.get("last_polled_at"):
            progress["last_polled_at"] = self._stamp()
        self._save(progress)
        self._open = None

    def _hub(self, user_id: str, path: str, query: dict | None = None):
        if self._blocked():
            return None, "budget"
        before = self.hub.budget.count
        failed = False
        result = None
        try:
            result = self.hub.call(self.store, user_id, "GET", path, query=query)
        except (IntervalsClientError, ApiError):
            failed = True
        delta = self.hub.budget.count - before
        if delta < 0:
            delta = 0
        self._charge(delta)
        self.step_calls += delta
        if failed or not isinstance(result, dict) or result.get("ok") is not True:
            return None, "paused"
        return result.get("body"), "ok"

    def _blocked(self) -> bool:
        if self._persisted() >= DAY_CAP:
            return True
        if self.hub.budget.count >= DAY_CAP:
            return True
        return not self.hub.budget.available(self._moment())

    def _persisted(self) -> int:
        row = get_budget(self.store)
        if row.get("calls_day") != self._today().isoformat():
            return 0
        calls = row.get("calls")
        if isinstance(calls, bool) or not isinstance(calls, int):
            return 0
        return calls

    def _charge(self, delta: int) -> None:
        if delta <= 0:
            return
        today = self._today().isoformat()
        calls = self._persisted() + delta
        if calls > 1000:
            calls = 1000
        put_budget(self.store, calls=calls, calls_day=today)

    def _load(self, user_id: str) -> dict:
        today = self._today()
        row = get_backfill(self.store, user_id)
        if row is None:
            progress = {
                "user_id": user_id,
                "cursor_day": today.isoformat(),
                "mode": "recent",
                "last_polled_at": "",
            }
            self._save(progress)
            return progress
        cursor = _parse_day(row.get("cursor_day")) or today
        if cursor > today:
            cursor = today
        row["user_id"] = user_id
        row["cursor_day"] = cursor.isoformat()
        row["mode"] = _place(cursor, today)
        if row["mode"] == "poll" and not row.get("last_polled_at"):
            row["last_polled_at"] = self._stamp()
            self._save(row)
        return row

    def _save(self, progress: dict) -> None:
        put_backfill(
            self.store,
            progress["user_id"],
            {
                "cursor_day": progress.get("cursor_day") or "",
                "mode": progress.get("mode") or "recent",
                "last_polled_at": progress.get("last_polled_at") or "",
            },
        )

    def _known(self, user_id: str) -> dict:
        found = {}
        for row in list_activities(self.store, user_id):
            found[row.get("activity_id")] = row
        return found

    def _poll_ready(self, progress: dict) -> bool:
        stamp = progress.get("last_polled_at") or ""
        if not stamp:
            return True
        return recent_sync_due(stamp, int(self._moment().timestamp()))

    def _moment(self) -> datetime:
        moment = self.clock()
        if not isinstance(moment, datetime):
            return datetime.now(timezone.utc)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc)

    def _today(self) -> date:
        return self._moment().date()

    def _stamp(self) -> str:
        return self._moment().strftime("%Y-%m-%dT%H:%M:%S+00:00")

    def _drain_webhook(self, user_id: str, athlete: str) -> int:
        """Fetch webhook rows that have waited. A missing table does not stop the step."""
        from api.intervals_webhook import drain_pending

        try:
            return drain_pending(self, user_id, athlete)
        except IntervalsStoreError:
            return 0


def store_hub_activity(store, user_id: str, body: dict) -> bool:
    """Store one fetched hub activity as an unconfirmed row.

    A confirmed row is left as written. A ride is not stored.
    True means a row was written. The row does not count.
    """
    if not isinstance(body, dict):
        return False
    if body.get("type") not in (None, "", _RUN):
        return False
    ident = _activity_id(body.get("id"))
    if ident is None:
        return False
    for row in list_activities(store, user_id):
        if row.get("activity_id") == ident and row.get("confirmed") is True:
            return False
    item = dict(body)
    item["id"] = ident
    item["type"] = _RUN
    put_activities(store, user_id, [_summary_row(item, _splits(body))])
    return True


def _result(reason: str, calls: int, mode: str, stored: int) -> dict:
    return {
        "reason_code": reason,
        "calls": calls,
        "mode": mode,
        "stored": stored,
    }


def _floor(today: date, days: int) -> date:
    return today - timedelta(days=days - 1)


def _place(cursor: date, today: date) -> str:
    if cursor >= _floor(today, RECENT_DAYS):
        return "recent"
    if cursor >= _floor(today, OLDER_DAYS):
        return "older"
    return "poll"


def _chunk(cursor: date, floor: date) -> tuple[date, date] | None:
    if cursor < floor:
        return None
    oldest = cursor - timedelta(days=CHUNK_DAYS - 1)
    if oldest < floor:
        oldest = floor
    return oldest, cursor


def _summary_row(item: dict, splits: list | None) -> dict:
    distance = _positive(item.get("distance"), whole=False)
    moving = _positive(item.get("moving_time"), whole=True)
    elapsed = _positive(item.get("elapsed_time"), whole=True)
    row = {
        "activity_id": _activity_id(item.get("id")) or "",
        "name": _name(item.get("name")),
        "sport_type": _RUN,
        "start_local": _day_text(item.get("start_date_local")),
        "confirmed": False,
        "reason_code": "activity_intervals_hub",
        "ontology_version": "",
        "splits": splits,
    }
    if distance is not None:
        row["distance_m"] = distance
    if moving is not None:
        row["moving_seconds"] = moving
    if elapsed is not None:
        row["elapsed_seconds"] = elapsed
    return row


def _splits(body: dict) -> list:
    raw = body.get("icu_intervals") if isinstance(body, dict) else None
    if not isinstance(raw, list):
        return []
    steps = []
    for item in raw:
        if len(steps) >= 40:
            break
        if not isinstance(item, dict):
            continue
        step = {}
        role = item.get("type")
        if isinstance(role, str):
            folded = role.strip().lower().replace(" ", "_").replace("-", "_")
            if folded == "work":
                step["role"] = "work"
            elif folded == "recovery":
                step["role"] = "rest"
            elif folded and len(folded) <= 40 and folded.replace("_", "").isalnum():
                step["role"] = folded
        distance = _positive(item.get("distance"), whole=False)
        if distance is not None:
            step["distance_m"] = distance
        seconds = item.get("elapsed_time")
        if isinstance(seconds, bool):
            seconds = None
        if isinstance(seconds, (int, float)) and seconds > 0:
            step["seconds"] = int(seconds) if isinstance(seconds, int) or seconds == int(seconds) else seconds
        if step:
            steps.append(step)
    return steps


def _activity_id(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
    else:
        return None
    if _ID.fullmatch(text) is None:
        return None
    return text


def _name(value: object) -> str:
    if not isinstance(value, str):
        return "Run"
    text = "".join(char for char in value.strip() if 32 <= ord(char) < 127)[:80]
    if not text or text.startswith("f2."):
        return "Run"
    return text


def _positive(value: object, *, whole: bool):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if whole and not isinstance(value, int):
        return None
    if value != value or value <= 0:
        return None
    return value


def _day_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if len(text) >= 10 and _DATE.fullmatch(text[:10]):
        return text[:10]
    if len(text) <= 40 and text and not text.startswith("f2."):
        return text
    return ""


def _parse_day(value: object) -> date | None:
    if not isinstance(value, str) or _DATE.fullmatch(value) is None:
        return None
    try:
        return date(int(value[0:4]), int(value[5:7]), int(value[8:10]))
    except ValueError:
        return None
