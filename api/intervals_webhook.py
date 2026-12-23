# intervals_webhook.py — Intervals.icu webhook. The body secret is checked first.

"""POST /intervals/webhook has no session cookie and no origin check.

The body is read with the same 1_000_000 byte cap as the hub read in
this file. The JSON field secret is compared with hmac.compare_digest
before the store is touched. A present X-RIO-Webhook-Secret header is
checked as well. An empty server secret keeps the route missing,
because configured() is false.

The activity id is activity.id on each event. A flat activity_id is
used only when that object has no id. athlete_id may be a string.

ACTIVITY_ANALYZED fetches that activity through the hub client and
stores an unconfirmed row. ACTIVITY_UPLOADED waits 180 seconds. The
backfill step fetches it then, using the injected clock. The same
event key is stored once.

The log line is the event type and the ids. The secret, the tokens,
the body, and the activity fields are not logged.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
from datetime import datetime, timezone

from api.errors import ApiError
from api.intervals_backfill import STEP_CAP, store_hub_activity
from api.intervals_client import IntervalsClientError
from api.intervals_config import ENV_WEBHOOK_SECRET, INTERVALS_USER_AGENT, configured, credential
from api.intervals_flow import clock_for, store_for
from ui.intervals_store import (
    IntervalsStoreError,
    drop_webhook_pending,
    list_connected,
    list_webhook_pending,
    put_webhook_event,
    put_webhook_pending,
    webhook_event_seen,
)

WEBHOOK_PATH = "/intervals/webhook"
HEADER_SECRET = "X-RIO-Webhook-Secret"
BODY_CAP = 1_000_000
DEFER_SECONDS = 180
MAX_EVENTS = 20
LOGGER_NAME = "rio.intervals"
SESSION_EXEMPT = True
CSRF_EXEMPT = True

_TYPES = ("ACTIVITY_UPLOADED", "ACTIVITY_ANALYZED")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
_LOG = logging.getLogger(LOGGER_NAME)


async def accept(request) -> dict:
    """One delivery. A closed flag is 404. A bad secret is 401 and writes nothing."""
    if not configured():
        raise ApiError(404, "Not Found")
    raw = await _capped_body(request)
    secret, events = _delivery(raw)
    if not _matches(secret):
        raise ApiError(401, "Unauthorized")
    if not _header_ok(request.headers.get(HEADER_SECRET)):
        raise ApiError(401, "Unauthorized")
    if not events:
        return {"ok": True}
    app = request.app
    try:
        store = store_for(app)
    except ApiError:
        raise ApiError(503, "Unavailable") from None
    hub = _hub_for(app)
    clock = clock_for(app)
    directory = getattr(app.state, "directory", None)
    for event in events:
        _handle(store, hub, clock, event, directory)
    return {"ok": True}


def drain_pending(job, user_id: str, athlete_id: str) -> int:
    """Fetch UPLOADED rows that have waited DEFER_SECONDS. The clock is the job's clock.

    A missing table returns 0, so a backfill step still runs before migration 048.
    """
    if _ID.fullmatch(athlete_id) is None:
        return 0
    try:
        rows = list_webhook_pending(job.store, user_id)
    except IntervalsStoreError:
        return 0
    moment = job._moment()
    done = 0
    for row in rows:
        if job.step_calls >= STEP_CAP or job._blocked():
            break
        if row.get("athlete_id") != athlete_id:
            continue
        activity_id = row.get("activity_id") or ""
        if not isinstance(activity_id, str) or _ID.fullmatch(activity_id) is None:
            continue
        uploaded = _parse_stamp(row.get("uploaded_at"))
        if uploaded is None or (moment - uploaded).total_seconds() < DEFER_SECONDS:
            continue
        if _seen(job.store, "ACTIVITY_ANALYZED", athlete_id, activity_id):
            _drop(job.store, user_id, activity_id)
            continue
        body, status = job._hub(user_id, "/api/v1/activity/" + activity_id)
        if status != "ok" or not isinstance(body, dict):
            break
        try:
            fetched = dict(body)
            fetched["id"] = activity_id
            if store_hub_activity(
                job.store,
                user_id,
                fetched,
                directory=getattr(job, "directory", None),
                today=job._today(),
                hub=getattr(job, "hub", None),
            ):
                job.saved += 1
            _drop(job.store, user_id, activity_id)
        except IntervalsStoreError:
            break
        done += 1
        _log("ACTIVITY_UPLOADED", athlete_id, activity_id)
    return done


def _matches(provided: object) -> bool:
    """Constant-time compare. A missing value is empty and does not match."""
    expected = credential(ENV_WEBHOOK_SECRET)
    if not expected:
        return False
    if isinstance(provided, str):
        got = provided.encode("utf-8")
    else:
        got = b""
    return hmac.compare_digest(got, expected.encode("utf-8"))


def _header_ok(provided: object) -> bool:
    """A blank header is absent. A present header has to match as well."""
    if not isinstance(provided, str) or provided == "":
        return True
    return _matches(provided)


async def _capped_body(request) -> bytes:
    """At most BODY_CAP bytes. A longer body is empty, so the secret does not match."""
    if _declared_over(request):
        return b""
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not isinstance(chunk, (bytes, bytearray)):
            return b""
        piece = bytes(chunk)
        total += len(piece)
        if total > BODY_CAP:
            return b""
        chunks.append(piece)
    return b"".join(chunks)


def _declared_over(request) -> bool:
    raw = request.headers.get("content-length")
    if not isinstance(raw, str) or not raw.strip():
        return False
    try:
        size = int(raw)
    except ValueError:
        return False
    return size > BODY_CAP


def _delivery(raw: object) -> tuple[object, list[dict]]:
    """The body secret and the events. A body that does not parse has no secret."""
    if not isinstance(raw, (bytes, bytearray)) or not raw.strip():
        return None, []
    try:
        payload = json.loads(raw)
    except Exception:
        return None, []
    secret = payload.get("secret") if isinstance(payload, dict) else None
    return secret, _events(payload)


def _events(payload: object) -> list[dict]:
    if isinstance(payload, dict) and isinstance(payload.get("events"), list):
        source = payload["events"]
    elif isinstance(payload, dict):
        source = [payload]
    elif isinstance(payload, list):
        source = payload
    else:
        return []
    found = []
    for item in source:
        if len(found) >= MAX_EVENTS:
            break
        parsed = _one(item)
        if parsed is not None:
            found.append(parsed)
    return found


def _one(item: object) -> dict | None:
    if not isinstance(item, dict):
        return None
    event_type = item.get("type")
    if event_type not in _TYPES:
        return None
    athlete_id = _ident(item.get("athlete_id"))
    activity_id = _activity_id(item)
    if athlete_id is None or activity_id is None:
        return None
    return {"type": event_type, "athlete_id": athlete_id, "activity_id": activity_id}


def _activity_id(item: dict) -> str | None:
    """activity.id when the nested object has one, otherwise the flat activity_id."""
    activity = item.get("activity")
    if isinstance(activity, dict):
        nested = _ident(activity.get("id"))
        if nested is not None:
            return nested
    return _ident(item.get("activity_id"))


def _ident(value: object) -> str | None:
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


def _handle(store, hub, clock, event: dict, directory=None) -> None:
    event_type = event["type"]
    athlete_id = event["athlete_id"]
    activity_id = event["activity_id"]
    try:
        if _seen(store, event_type, athlete_id, activity_id):
            return
        user_id = _user_for(store, athlete_id)
        if not user_id:
            _log(event_type, athlete_id, activity_id)
            return
        if event_type == "ACTIVITY_UPLOADED":
            _uploaded(store, user_id, athlete_id, activity_id, clock)
            return
        _analyzed(store, hub, user_id, athlete_id, activity_id, directory)
    except IntervalsStoreError:
        _log(event_type, athlete_id, activity_id, paused=True)


def _uploaded(store, user_id: str, athlete_id: str, activity_id: str, clock) -> None:
    if _seen(store, "ACTIVITY_ANALYZED", athlete_id, activity_id):
        _record(store, "ACTIVITY_UPLOADED", user_id, athlete_id, activity_id)
        _log("ACTIVITY_UPLOADED", athlete_id, activity_id)
        return
    waiting = list_webhook_pending(store, user_id)
    if not any(row.get("activity_id") == activity_id for row in waiting):
        put_webhook_pending(
            store,
            {
                "user_id": user_id,
                "athlete_id": athlete_id,
                "activity_id": activity_id,
                "uploaded_at": _stamp(_moment(clock)),
            },
        )
    _record(store, "ACTIVITY_UPLOADED", user_id, athlete_id, activity_id)
    _log("ACTIVITY_UPLOADED", athlete_id, activity_id)


def _analyzed(store, hub, user_id: str, athlete_id: str, activity_id: str, directory=None) -> None:
    body = _fetch(hub, store, user_id, activity_id)
    if body is None:
        _log("ACTIVITY_ANALYZED", athlete_id, activity_id, paused=True)
        return
    fetched = dict(body)
    fetched["id"] = activity_id
    store_hub_activity(store, user_id, fetched, directory=directory, hub=hub)
    _drop(store, user_id, activity_id)
    _record(store, "ACTIVITY_ANALYZED", user_id, athlete_id, activity_id)
    _log("ACTIVITY_ANALYZED", athlete_id, activity_id)


def _fetch(hub, store, user_id: str, activity_id: str) -> dict | None:
    try:
        result = hub.call(store, user_id, "GET", "/api/v1/activity/" + activity_id)
    except (IntervalsClientError, ApiError):
        return None
    if not isinstance(result, dict) or result.get("ok") is not True:
        return None
    body = result.get("body")
    if not isinstance(body, dict):
        return None
    return body


def _record(store, event_type: str, user_id: str, athlete_id: str, activity_id: str) -> None:
    put_webhook_event(
        store,
        {
            "event_key": _event_key(event_type, athlete_id, activity_id),
            "event_type": event_type,
            "athlete_id": athlete_id,
            "activity_id": activity_id,
            "user_id": user_id,
        },
    )


def _seen(store, event_type: str, athlete_id: str, activity_id: str) -> bool:
    return webhook_event_seen(store, _event_key(event_type, athlete_id, activity_id))


def _drop(store, user_id: str, activity_id: str) -> None:
    try:
        drop_webhook_pending(store, user_id, activity_id)
    except IntervalsStoreError:
        return


def _event_key(event_type: str, athlete_id: str, activity_id: str) -> str:
    return event_type + ":" + athlete_id + ":" + activity_id


def _user_for(store, athlete_id: str) -> str:
    for row in list_connected(store):
        if row.get("athlete_id") == athlete_id:
            return str(row.get("user_id") or "")
    return ""


def _moment(clock) -> datetime:
    moment = None
    if callable(clock):
        try:
            moment = clock()
        except Exception:
            moment = None
    if not isinstance(moment, datetime):
        moment = datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _parse_stamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc)


def _log(event_type: str, athlete_id: str, activity_id: str, paused: bool = False) -> None:
    """Type and ids only. A value that contains the secret is not logged."""
    parts = [event_type, athlete_id, activity_id]
    if paused:
        parts.append("paused")
    line = "webhook " + " ".join(parts)
    secret = credential(ENV_WEBHOOK_SECRET)
    if secret and secret in line:
        return
    _LOG.info("%s", line)


def _hub_for(app):
    """The injected hub client, or one process-wide client on the first live call."""
    found = getattr(app.state, "intervals_hub", None)
    if found is not None:
        return found
    from api.intervals_client import IntervalsClient

    clock = clock_for(app)

    def wall() -> datetime:
        return _moment(clock)

    def pause(seconds: float) -> None:
        import time

        time.sleep(seconds)

    client = IntervalsClient(_live_transport, wall, pause)
    app.state.intervals_hub = client
    return client


def _live_transport(method, url, headers):
    """One hub response. The token stays on the request and is not logged."""
    import urllib.error
    import urllib.request

    safe = {}
    for key, value in headers.items():
        if isinstance(key, str) and isinstance(value, str):
            safe[key] = value
    if not any(key.casefold() == "user-agent" for key in safe):
        safe["User-Agent"] = INTERVALS_USER_AGENT
    outgoing = urllib.request.Request(url, method=method, headers=safe)
    try:
        with urllib.request.urlopen(outgoing, timeout=20) as response:
            raw = response.read(BODY_CAP)
            body = json.loads(raw.decode("utf-8")) if raw else {}
            listed = {key: value for key, value in response.headers.items()}
            return response.status, listed, body
    except urllib.error.HTTPError as exc:
        return exc.code, {}, {}
    except Exception:
        return 0, {}, {}
