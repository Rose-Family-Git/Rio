# intervals_client.py — Intervals.icu HTTP client. Rate gate and backoff.

"""Injected transport, clock, and sleep. This module does not open a socket.

The access token is read only through server_tokens. It is not logged,
returned, or placed on an exception. There is no second grant.
No route is registered here. The daily count lives on the shared stored
budget. The rate window stays on the injected MemoryBudget, in this process.
A store that cannot be read or written does not call the hub.
"""

from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from api.errors import ApiError
from api.insight_flow import reject_score
from api.intervals_config import ENV_CLIENT_SECRET, INTERVALS_USER_AGENT, configured, credential
from ui.intervals_store import IntervalsStoreError, get_budget, put_budget, server_tokens

PER_SECOND = 5
ENV_DAILY_CAP = "RIO_INTERVALS_DAILY_CAP"
ENV_BACKFILL_DAILY_CAP = "RIO_INTERVALS_BACKFILL_DAILY_CAP"
DEFAULT_DAILY_CAP = 4000
DEFAULT_BACKFILL_DAILY_CAP = 1500
# Existing imports treat this name as an int. The live total is daily_cap().
# 8000 keeps the earlier check DAY_CAP < DAILY_BUDGET // 4 when DAY_CAP is 1500.
DAILY_BUDGET = 8000
BACKOFF_STEPS = (1, 2, 4)
RETRY_CAP_SECONDS = 8
MAX_ATTEMPTS = 4
LOW_PAUSE_CAP = 60
_SECRET_SCAN = 8
_METHODS = frozenset({"GET", "POST", "PUT", "DELETE"})
_BLOCKED = ("oauth", "token", "refresh")
_SCORE_WORDS = ("score", "probability", "readiness")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_QUERY_KEYS = ("oldest", "newest", "types")
_STREAM_TYPES = "time,heartrate,cadence,velocity_smooth,altitude"

API_ROOT = "https://intervals.icu"
HEADER_LIMIT = "X-RateLimit-Limit"
HEADER_REMAINING = "X-RateLimit-Remaining"
HEADER_RESET = "X-RateLimit-Reset"
HEADER_RETRY = "Retry-After"

MSG_SPENT = "Intervals.icu daily budget is spent."
MSG_BUSY = "Intervals.icu is busy."
MSG_DOWN = "Intervals.icu could not be reached."
MSG_NOT = "Intervals.icu is not connected."
MSG_OFF = "Intervals.icu is off."
MSG_REFUSED = "Intervals.icu could not be called."
MSG_SCORE = "A plan with a score is rejected."


def _env_cap(name: str, default: int) -> int:
    """A positive integer from the environment. Anything else is the default."""
    raw = os.environ.get(name, "")
    if not isinstance(raw, str):
        return default
    text = raw.strip()
    if not text or not text.isdigit():
        return default
    value = int(text)
    if value <= 0:
        return default
    return value


def daily_cap() -> int:
    """Total hub calls allowed in one UTC day. Default 4000."""
    return _env_cap(ENV_DAILY_CAP, DEFAULT_DAILY_CAP)


def backfill_daily_cap() -> int:
    """Backfill calls allowed in one UTC day. Default 1500, never above the total."""
    total = daily_cap()
    backfill = _env_cap(ENV_BACKFILL_DAILY_CAP, DEFAULT_BACKFILL_DAILY_CAP)
    if backfill > total:
        return total
    return backfill


def utc_day(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime("%Y-%m-%d")


def read_shared_budget(store, now: datetime) -> dict | None:
    """Today's shared counts. None means the store could not be read."""
    try:
        row = get_budget(store)
    except Exception:
        return None
    if not isinstance(row, dict):
        return None
    day = utc_day(now)
    calls = row.get("calls")
    backfill_calls = row.get("backfill_calls", 0)
    if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0:
        calls = 0
    if isinstance(backfill_calls, bool) or not isinstance(backfill_calls, int) or backfill_calls < 0:
        backfill_calls = 0
    if row.get("calls_day") != day:
        calls = 0
        backfill_calls = 0
    return {"calls": calls, "backfill_calls": backfill_calls, "calls_day": day}


def shared_available(store, now: datetime) -> bool:
    """True when the stored total still has room. A failed read is not available."""
    row = read_shared_budget(store, now)
    if row is None:
        return False
    return row["calls"] < daily_cap()


def shared_reserve(store, budget: "MemoryBudget", now: datetime) -> bool:
    """Count one hub call on the shared total. False when spent or the store fails."""
    row = read_shared_budget(store, now)
    if row is None or row["calls"] >= daily_cap():
        if row is not None:
            budget.day = row["calls_day"]
            budget.count = row["calls"]
        return False
    nxt = row["calls"] + 1
    try:
        put_budget(
            store,
            calls=nxt,
            calls_day=row["calls_day"],
            backfill_calls=row["backfill_calls"],
        )
    except (IntervalsStoreError, Exception):
        return False
    budget.day = row["calls_day"]
    budget.count = nxt
    budget.sent.append(now)
    return True


class IntervalsClientError(Exception):
    """A fixed sentence. It is never built from a token or a hub body."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


class MemoryBudget:
    """Rate window in this process. The daily count is a mirror of the shared store.

    One caller at a time. A new UTC date drops the mirrored count. Two clients
    share the daily total through the store, not through this object.
    """

    def __init__(self) -> None:
        self.day = ""
        self.count = 0
        self.sent: list[datetime] = []
        self.pause_until: datetime | None = None

    def available(self, now: datetime) -> bool:
        self._roll(now)
        return self.count < daily_cap()

    def reserve(self, now: datetime) -> bool:
        """Count one call in this process. False when today's mirrored budget is spent."""
        self._roll(now)
        if self.count >= daily_cap():
            return False
        self.count += 1
        self.sent.append(now)
        return True

    def _roll(self, now: datetime) -> None:
        day = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
        if day != self.day:
            self.day = day
            self.count = 0


class IntervalsClient:
    """One hub call at a time, behind the rate gate.

    transport(method, url, headers) returns (status, headers, body).
    clock() returns an aware datetime. sleep(seconds) must let that
    clock move forward by the same amount. Tests supply all three.
    """

    def __init__(self, transport, clock, sleep, budget: MemoryBudget | None = None) -> None:
        if not callable(transport) or not callable(clock) or not callable(sleep):
            raise IntervalsClientError(MSG_DOWN)
        if budget is None:
            budget = MemoryBudget()
        if not isinstance(budget, MemoryBudget):
            raise IntervalsClientError(MSG_DOWN)
        self.transport = transport
        self.clock = clock
        self.sleep = sleep
        self.budget = budget

    def call(self, store, user_id: str, method: str, path: str, *, query: dict | None = None) -> dict:
        """One hub call, or the fixed daily refusal when the budget is spent.

        query, when set, may carry oldest and newest as YYYY-MM-DD, or
        types for one activity streams call. The path itself still cannot
        contain a question mark.
        """
        if not configured():
            raise IntervalsClientError(MSG_OFF)
        verb = _method(method)
        url = _url(path, query)
        if verb is None or url is None:
            raise IntervalsClientError(MSG_REFUSED)
        if not shared_available(store, self._now()):
            return _spent()
        token = _open_token(store, user_id)
        secret = credential(ENV_CLIENT_SECRET)
        if _text_has(url, token) or _text_has(url, secret):
            raise IntervalsClientError(MSG_REFUSED)
        attempts = 0
        while attempts < MAX_ATTEMPTS:
            self._pace()
            headers = _request_headers(token)
            if _headers_leak(headers, secret):
                raise IntervalsClientError(MSG_REFUSED)
            if not shared_reserve(store, self.budget, self._now()):
                return _spent()
            status, response_headers, body = self._send(verb, url, headers)
            self._note(response_headers)
            attempts += 1
            if status != 429:
                return self._finish(status, body, token, secret)
            if attempts >= MAX_ATTEMPTS:
                return {"ok": False, "status": 429, "detail": MSG_BUSY}
            self._backoff(response_headers, attempts)
        return {"ok": False, "status": 429, "detail": MSG_BUSY}

    def _pace(self) -> None:
        for _ in range(8):
            now = self._now()
            wait = self._wait(now)
            if wait <= 0:
                return
            if wait > LOW_PAUSE_CAP:
                wait = float(LOW_PAUSE_CAP)
            self._sleep_for(wait)
        if self._wait(self._now()) > 0:
            raise IntervalsClientError(MSG_BUSY)

    def _wait(self, now: datetime) -> float:
        pause = 0.0
        until = self.budget.pause_until
        if isinstance(until, datetime):
            if until.tzinfo is None:
                until = until.replace(tzinfo=timezone.utc)
            gap = (until.astimezone(timezone.utc) - now).total_seconds()
            if gap > 0:
                pause = gap
        recent = [stamp for stamp in self.budget.sent if (now - stamp).total_seconds() < 1]
        self.budget.sent = recent
        rate = 0.0
        if len(recent) >= PER_SECOND:
            rate = 1 - (now - recent[0]).total_seconds()
            if rate < 0:
                rate = 0.0
        return pause if pause > rate else rate

    def _note(self, headers: dict) -> None:
        seconds = _low_pause_seconds(headers)
        if seconds is None:
            return
        moment = self._now() + timedelta(seconds=seconds)
        current = self.budget.pause_until
        if current is None or moment > current:
            self.budget.pause_until = moment

    def _backoff(self, headers: dict, attempts: int) -> None:
        parsed = _retry_after(_header(headers, HEADER_RETRY), self._now())
        if parsed is None:
            parsed = float(BACKOFF_STEPS[attempts - 1])
        if parsed > RETRY_CAP_SECONDS:
            parsed = float(RETRY_CAP_SECONDS)
        self._sleep_for(parsed)

    def _sleep_for(self, seconds: float) -> None:
        amount = _amount(seconds)
        if not amount:
            return
        before = self._now()
        failed = False
        try:
            self.sleep(amount)
        except Exception:
            failed = True
        if failed or self._now() <= before:
            raise IntervalsClientError(MSG_BUSY)

    def _send(self, method: str, url: str, headers: dict):
        failed = False
        result = None
        try:
            result = self.transport(method, url, headers)
        except Exception:
            failed = True
        if failed or not isinstance(result, tuple) or len(result) != 3:
            raise IntervalsClientError(MSG_DOWN)
        status, response_headers, body = result
        if isinstance(status, bool) or not isinstance(status, int):
            raise IntervalsClientError(MSG_DOWN)
        if not isinstance(response_headers, dict):
            response_headers = {}
        return status, response_headers, body

    def _finish(self, status: int, body: object, token: str, secret: str) -> dict:
        if status < 200 or status >= 300:
            return {"ok": False, "status": status, "detail": MSG_DOWN}
        if body is None:
            body = {}
        if not isinstance(body, (dict, list)):
            raise IntervalsClientError(MSG_DOWN)
        reject_score(body)
        if _score_word(body):
            raise ApiError(400, MSG_SCORE)
        if _leaks(body, token, secret):
            raise IntervalsClientError(MSG_DOWN)
        return {"ok": True, "status": status, "body": body}

    def _now(self) -> datetime:
        failed = False
        moment = None
        try:
            moment = self.clock()
        except Exception:
            failed = True
        if failed or not isinstance(moment, datetime):
            raise IntervalsClientError(MSG_DOWN)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc)


def _spent() -> dict:
    return {"ok": False, "refused": True, "detail": MSG_SPENT}


def _open_token(store, user_id: str) -> str:
    failed = False
    opened = None
    try:
        opened = server_tokens(store, user_id)
    except Exception:
        failed = True
    token = opened.get("access_token") if isinstance(opened, dict) else None
    if failed or not isinstance(token, str) or not _token_ok(token):
        raise IntervalsClientError(MSG_NOT)
    return token


def _request_headers(token: str) -> dict:
    return {
        "Accept": "application/json",
        "Authorization": "Bearer " + token,
        "User-Agent": INTERVALS_USER_AGENT,
    }


def _method(method: object) -> str | None:
    if not isinstance(method, str):
        return None
    verb = method.strip().upper()
    if verb not in _METHODS:
        return None
    return verb


def _url(path: object, query: object = None) -> str | None:
    if not isinstance(path, str) or not path.startswith("/api/v1/"):
        return None
    if path != path.strip() or ".." in path or "\\" in path or "?" in path or "#" in path:
        return None
    folded = path.casefold()
    if any(part in folded for part in _BLOCKED):
        return None
    if any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in path):
        return None
    if query is None:
        return API_ROOT + path
    built = _query(query)
    if built is None:
        return None
    if not built:
        return API_ROOT + path
    return API_ROOT + path + "?" + built


def _query(query: object) -> str | None:
    """oldest and newest dates, or the streams types list. Anything else refuses the call."""
    if not isinstance(query, dict):
        return None
    if any(key not in _QUERY_KEYS for key in query):
        return None
    if "types" in query and (("oldest" in query) or ("newest" in query)):
        return None
    parts = []
    for key in _QUERY_KEYS:
        if key not in query:
            continue
        value = query[key]
        if key == "types":
            if value != _STREAM_TYPES:
                return None
            parts.append("types=" + _STREAM_TYPES)
            continue
        if not isinstance(value, str) or _DATE.fullmatch(value) is None:
            return None
        parts.append(key + "=" + value)
    return "&".join(parts)


def _token_ok(token: object) -> bool:
    if not isinstance(token, str) or not token or len(token) > 4000 or token.startswith("f2."):
        return False
    return not any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in token)


def _header(headers: dict, name: str) -> str:
    folded = name.casefold()
    for key, value in headers.items():
        if not isinstance(key, str) or key.casefold() != folded:
            continue
        if isinstance(value, bool):
            return ""
        if isinstance(value, int):
            return str(value)
        if isinstance(value, str):
            return value.strip()
        return ""
    return ""


def _whole(raw: str) -> int | None:
    if not raw or len(raw) > 9 or not raw.isdigit():
        return None
    return int(raw)


def _windows(raw: str) -> tuple[int, ...] | None:
    """One integer, or a comma pair. None means missing or unusable.

    Intervals.icu documents X-RateLimit-Limit as '<15m limit>,<daily limit>'
    and X-RateLimit-Remaining as the matching remaining counts. Spaces around
    the comma are trimmed. A plain single integer keeps the earlier parse.
    """
    if not raw:
        return None
    if "," not in raw:
        value = _whole(raw)
        if value is None:
            return None
        return (value,)
    parts = [part.strip() for part in raw.split(",")]
    if len(parts) != 2:
        return None
    first = _whole(parts[0])
    second = _whole(parts[1])
    if first is None or second is None:
        return None
    return (first, second)


def _window_low(limit: int, remaining: int) -> bool:
    """True when remaining is under 10% of a positive limit."""
    if limit <= 0:
        return False
    return remaining * 10 < limit


def _low_pause_seconds(headers: dict) -> int | None:
    """Seconds to wait when remaining is under 10% of limit. None means no pause.

    A comma pair pauses when either window is under 10%. A missing, empty,
    or unparseable Limit or Remaining header means no pause. X-RateLimit-Reset
    is optional: a missing or unusable value still pauses for one second.
    """
    limits = _windows(_header(headers, HEADER_LIMIT))
    remaining = _windows(_header(headers, HEADER_REMAINING))
    if limits is None or remaining is None or len(limits) != len(remaining):
        return None
    if not any(_window_low(limit, left) for limit, left in zip(limits, remaining)):
        return None
    reset = _whole(_header(headers, HEADER_RESET))
    if reset is not None and 1 <= reset <= LOW_PAUSE_CAP:
        return reset
    return 1


def _retry_after(raw: str, now: datetime) -> float | None:
    """Seconds from Retry-After. None means the header was missing or unusable."""
    if not raw:
        return None
    number = _delta_seconds(raw)
    if number is not None:
        return number
    parsed = _http_date(raw)
    if parsed is None:
        return None
    delta = (parsed - now).total_seconds()
    if delta <= 0:
        return None
    return delta


def _delta_seconds(raw: str) -> float | None:
    try:
        number = float(raw)
    except ValueError:
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def _http_date(raw: str) -> datetime | None:
    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if not isinstance(parsed, datetime):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _amount(seconds: float) -> int | float:
    ms = int(round(seconds * 1000))
    if ms <= 0:
        return 0
    if ms % 1000 == 0:
        return ms // 1000
    return ms / 1000


def _text_has(text: str, secret: str) -> bool:
    return bool(secret) and secret in text


def _headers_leak(headers: dict, secret: str) -> bool:
    if len(secret) < _SECRET_SCAN:
        return False
    return any(isinstance(value, str) and secret in value for value in headers.values())


def _leaks(value: object, token: str, secret: str) -> bool:
    failed = False
    try:
        raw = json.dumps(value)
    except Exception:
        failed = True
        raw = ""
    if failed:
        return True
    return _text_has(raw, token) or (len(secret) >= _SECRET_SCAN and secret in raw)


def _score_word(value: object) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                return True
            folded = key.casefold().replace("-", "_")
            if any(word in folded for word in _SCORE_WORDS):
                return True
            if _score_word(item):
                return True
        return False
    if isinstance(value, list):
        return any(_score_word(item) for item in value)
    return False
