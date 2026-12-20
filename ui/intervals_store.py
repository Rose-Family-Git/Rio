# intervals_store.py — Intervals.icu rows. Tokens are sealed before they are written.

"""Service-role store. The client is injected. This module does not call the network.

PREFS_KEYS are the only connection fields a response may carry.
RIO_INTERVALS_TOKEN_KEY seals access and refresh tokens with Fernet
(cryptography, already pinned in requirements.txt). A missing key stores nothing.
Strava tables are not read or written. No route is registered here.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
from datetime import datetime, timezone
from decimal import Decimal

from ui.intervals_permission import INTERVALS_SCOPE

ENV_TOKEN_KEY = "RIO_INTERVALS_TOKEN_KEY"
TABLE_OAUTH = "intervals_oauth"
TABLE_CONNECTIONS = "connections"
TABLE_ACTIVITIES = "intervals_activities"
TABLE_BACKFILL = "intervals_backfill"
TABLE_BUDGET = "intervals_backfill_budget"
TABLE_WEBHOOK_EVENTS = "intervals_webhook_events"
TABLE_WEBHOOK_PENDING = "intervals_webhook_pending"
BUDGET_ID = "global"
_WEBHOOK_TYPES = ("ACTIVITY_UPLOADED", "ACTIVITY_ANALYZED")

# Outward connection fields. Tokens are not among them.
PREFS_KEYS = ("connected", "athlete_id", "scope", "status")

REASON_HUB = "activity_intervals_hub"
REASON_CONFIRMED = "activity_runner_confirmed"
REASON_FLAG_OFF = "activity_intervals_flag_off"
REASON_STRAVA = "activity_strava_excluded"
REASON_CODES = (REASON_HUB, REASON_CONFIRMED, REASON_FLAG_OFF, REASON_STRAVA)
ONTOLOGY_VERSIONS = ("v0.1", "rio/v0.3")
SOURCE = "intervals"

_TOKEN_KEYS = ("access_token", "refresh_token")
_SCORE_KEYS = ("score", "probability", "readiness", "readiness_score")
_OAUTH_KEYS = ("nonce", "state", "redirect_uri", "expires_at")
_ACTIVITY_KEYS = (
    "activity_id",
    "name",
    "sport_type",
    "start_local",
    "distance_m",
    "moving_seconds",
    "elapsed_seconds",
    "confirmed",
    "reason_code",
    "ontology_version",
    "splits",
    "started_at",
    "device_name",
    "hub_source",
    "strava_stub",
    "classification",
    "reference",
    "average_hr",
    "max_hr",
    "hr_stream_status",
)
_HR_STORE_KEYS = ("average_hr", "max_hr", "hr_stream_status")
_HR_MIN = 30
_HR_MAX = 230
_CLASSIFY_KEYS = (
    "family",
    "reason_codes",
    "confidence",
    "ontology_version",
    "read_confirmed",
)
_REFERENCE_KEYS = ("seconds", "reason_codes", "ontology_version")
_FAMILIES = frozenset(
    {
        "max_velocity",
        "speed",
        "speed_endurance",
        "anaerobic_capacity",
        "aerobic_power",
        "threshold",
        "steady",
        "aerobic",
        "tempo",
        "long_run",
        "race_readiness",
        "unsure",
    }
)
_SPLIT_KEYS = ("role", "distance_m", "seconds", "trigger", "wkt_step")
_BACKFILL_MODES = ("recent", "older", "poll")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$")
_ERRORS = {
    "key": "intervals token key is not set",
    "seal": "intervals token could not be sealed",
    "open": "intervals token could not be opened",
    "scope": "intervals scope was refused",
    "user": "intervals user id was refused",
    "athlete": "intervals athlete id was refused",
    "oauth": "intervals oauth was refused",
    "activity": "intervals activity was refused",
    "token": "intervals token was refused",
    "score": "a score was refused",
    "io": "intervals store could not finish",
}
_TOKEN_LIMIT = 4000


class IntervalsStoreError(Exception):
    """Fixed sentences. The message is never built from a token or a row."""

    def __init__(self, code: str) -> None:
        super().__init__(_ERRORS[code])
        self.code = code


def token_key() -> str:
    """The app key. Empty when RIO_INTERVALS_TOKEN_KEY is unset or blank."""
    raw = os.environ.get(ENV_TOKEN_KEY, "")
    if not isinstance(raw, str):
        return ""
    return raw.strip()


def seal_secret(plaintext: str, key: str | None = None) -> str:
    """Seal one token. The result starts with f2. The plaintext is not returned."""
    app_key = token_key() if key is None else key
    if not isinstance(plaintext, str) or not plaintext or len(plaintext) > _TOKEN_LIMIT:
        raise IntervalsStoreError("token")
    if plaintext.startswith("f2."):
        raise IntervalsStoreError("token")
    if not isinstance(app_key, str) or not app_key.strip():
        raise IntervalsStoreError("key")
    box = _box(app_key.strip())
    try:
        sealed = box.encrypt(plaintext.encode("utf-8"))
        text = "f2." + sealed.decode("ascii")
    except Exception:
        raise IntervalsStoreError("seal") from None
    if not text.startswith("f2."):
        raise IntervalsStoreError("seal")
    return text


def open_secret(sealed: str, key: str | None = None) -> str:
    """Open one sealed token on the server. Callers must not put it on a response."""
    app_key = token_key() if key is None else key
    if not isinstance(sealed, str) or not sealed.startswith("f2."):
        raise IntervalsStoreError("open")
    if not isinstance(app_key, str) or not app_key.strip():
        raise IntervalsStoreError("key")
    box = _box(app_key.strip())
    try:
        raw = box.decrypt(sealed[3:].encode("ascii"))
        opened = raw.decode("utf-8")
    except Exception:
        raise IntervalsStoreError("open") from None
    if not opened:
        raise IntervalsStoreError("open")
    return opened


def put_oauth(client, user_id: str, fields: dict) -> None:
    """Store the oauth nonce. A token key on the dict is refused. Nothing is returned."""
    _refuse_score(fields)
    _refuse_token_keys(fields)
    if not isinstance(fields, dict):
        raise IntervalsStoreError("oauth")
    unknown = [key for key in fields if key not in _OAUTH_KEYS]
    if unknown:
        raise IntervalsStoreError("oauth")
    owner = _plain(user_id, 80, required=True, code="user")
    nonce = _plain(fields.get("nonce"), 128, required=True, code="oauth")
    state = _plain(fields.get("state"), 128, required=True, code="oauth")
    redirect_uri = _plain(fields.get("redirect_uri"), 300, required=False, code="oauth")
    expires_at = _plain(fields.get("expires_at"), 40, required=True, code="oauth")
    _write(
        client,
        TABLE_OAUTH,
        {
            "user_id": owner,
            "nonce": nonce,
            "state": state,
            "redirect_uri": redirect_uri,
            "expires_at": expires_at,
            "updated_at": _now(),
        },
    )


def get_oauth(client, user_id: str) -> dict | None:
    """Nonce, state, redirect, and expiry. Token columns are not copied."""
    owner = _plain(user_id, 80, required=True, code="user")
    rows = _read(client, TABLE_OAUTH, [("user_id", owner)])
    if not rows:
        return None
    row = rows[0]
    return {
        "user_id": owner,
        "nonce": _public_text(row.get("nonce"), 128),
        "state": _public_text(row.get("state"), 128),
        "redirect_uri": _public_text(row.get("redirect_uri"), 300),
        "expires_at": _public_text(row.get("expires_at"), 40),
    }


def put_connection(
    client,
    user_id: str,
    *,
    access_token: str,
    athlete_id: str,
    scope: str,
    refresh_token: str = "",
    expires_at: str | None = None,
) -> None:
    """Seal the tokens, then write the connection. Returns nothing."""
    owner = _plain(user_id, 80, required=True, code="user")
    if scope != INTERVALS_SCOPE:
        raise IntervalsStoreError("scope")
    athlete = _plain(athlete_id, 80, required=True, code="athlete")
    _refuse_equal(athlete, (access_token, refresh_token), "athlete")
    sealed_access = seal_secret(access_token)
    sealed_refresh = ""
    if refresh_token:
        sealed_refresh = seal_secret(refresh_token)
    elif not isinstance(refresh_token, str):
        raise IntervalsStoreError("token")
    expiry = None
    if expires_at is not None and expires_at != "":
        expiry = _plain(expires_at, 40, required=True, code="oauth")
        _refuse_equal(expiry, (access_token, refresh_token), "oauth")
    _write(
        client,
        TABLE_CONNECTIONS,
        {
            "user_id": owner,
            "athlete_id": athlete,
            "scope": INTERVALS_SCOPE,
            "status": "connected",
            "access_token": sealed_access,
            "refresh_token": sealed_refresh,
            "expires_at": expiry,
            "updated_at": _now(),
        },
    )


def connection_prefs(client, user_id: str) -> dict:
    """The prefs keys only. A token is not a value and not a key."""
    owner = _plain(user_id, 80, required=True, code="user")
    rows = _read(client, TABLE_CONNECTIONS, [("user_id", owner)])
    if not rows:
        return _disconnected()
    row = rows[0]
    access = row.get("access_token")
    sealed = isinstance(access, str) and access.startswith("f2.") and access != ""
    status = row.get("status")
    scope = row.get("scope")
    if not sealed or status != "connected" or scope != INTERVALS_SCOPE:
        return _disconnected()
    athlete = _public_text(row.get("athlete_id"), 80)
    if not athlete:
        return _disconnected()
    prefs = {
        "connected": True,
        "athlete_id": athlete,
        "scope": INTERVALS_SCOPE,
        "status": "connected",
    }
    if tuple(prefs) != PREFS_KEYS:
        raise IntervalsStoreError("io")
    return prefs


def server_tokens(client, user_id: str) -> dict | None:
    """Plaintext tokens for a server caller. Do not place this dict on a response."""
    owner = _plain(user_id, 80, required=True, code="user")
    rows = _read(client, TABLE_CONNECTIONS, [("user_id", owner)])
    if not rows:
        return None
    row = rows[0]
    access = row.get("access_token")
    refresh = row.get("refresh_token")
    if not isinstance(access, str) or not access.startswith("f2."):
        raise IntervalsStoreError("open")
    opened = {"access_token": open_secret(access)}
    if refresh in ("", None):
        opened["refresh_token"] = ""
    elif isinstance(refresh, str) and refresh.startswith("f2."):
        opened["refresh_token"] = open_secret(refresh)
    else:
        raise IntervalsStoreError("open")
    return opened


def put_activities(client, user_id: str, rows: list) -> None:
    """Store hub activities. Unknown, token, and score keys are refused. No mark is written."""
    owner = _plain(user_id, 80, required=True, code="user")
    if not isinstance(rows, list):
        raise IntervalsStoreError("activity")
    payload = [_activity_row(owner, row) for row in rows]
    for row in payload:
        _write_activity(client, row)


def list_activities(client, user_id: str) -> list:
    """Stored activities for one account. Token keys are not copied. Order is activity_id."""
    owner = _plain(user_id, 80, required=True, code="user")
    rows = _read(client, TABLE_ACTIVITIES, [("user_id", owner)])
    shown = []
    for row in rows:
        _refuse_score(row)
        item = {key: row.get(key) for key in _ACTIVITY_KEYS if key != "splits"}
        item["splits"] = _public_splits(row.get("splits"))
        item["started_at"] = _public_text(row.get("started_at"), 40)
        item["device_name"] = _public_text(row.get("device_name"), 80)
        item["hub_source"] = _public_text(row.get("hub_source"), 40)
        item["strava_stub"] = row.get("strava_stub") is True
        item["classification"] = _public_classification(row.get("classification"))
        item["reference"] = _public_reference(row.get("reference"))
        item["average_hr"] = _public_bpm(row.get("average_hr"))
        item["max_hr"] = _public_bpm(row.get("max_hr"))
        item["hr_stream_status"] = row.get("hr_stream_status") if isinstance(row.get("hr_stream_status"), str) else None
        item["user_id"] = owner
        item["source"] = SOURCE
        shown.append(item)
    shown.sort(key=lambda item: str(item.get("activity_id") or ""))
    return shown


def activity_counts(row: object) -> bool:
    """True only after the runner confirms. A hub row, a flag-off row, and a Strava row do not."""
    if not isinstance(row, dict):
        return False
    return row.get("confirmed") is True and row.get("reason_code") == REASON_CONFIRMED


def drop_oauth(client, user_id: str) -> None:
    """Delete the oauth nonce. The connection and the activities stay."""
    owner = _plain(user_id, 80, required=True, code="user")
    _delete(client, TABLE_OAUTH, [("user_id", owner)])


def release_connection(client, user_id: str) -> None:
    """Delete the oauth nonce and the sealed tokens. Activities stay.

    A pending webhook fetch goes too, so a disconnect does not call the hub.
    """
    owner = _plain(user_id, 80, required=True, code="user")
    _delete(client, TABLE_OAUTH, [("user_id", owner)])
    _delete(client, TABLE_CONNECTIONS, [("user_id", owner)])
    _delete_if_present(client, TABLE_WEBHOOK_PENDING, [("user_id", owner)])


def disconnect(client, user_id: str) -> None:
    """Delete the oauth nonce, the sealed tokens, and the stored activities.

    Backfill progress goes with the activities when that table is present.
    A database that has not run 045 yet still disconnects.
    """
    owner = _plain(user_id, 80, required=True, code="user")
    _delete(client, TABLE_OAUTH, [("user_id", owner)])
    _delete(client, TABLE_CONNECTIONS, [("user_id", owner)])
    _delete(client, TABLE_ACTIVITIES, [("user_id", owner)])
    _delete_if_present(client, TABLE_BACKFILL, [("user_id", owner)])
    _delete_if_present(client, TABLE_WEBHOOK_PENDING, [("user_id", owner)])
    _delete_if_present(client, TABLE_WEBHOOK_EVENTS, [("user_id", owner)])


def get_backfill(client, user_id: str) -> dict | None:
    """Cursor, mode, and last poll time. Tokens are not copied."""
    owner = _plain(user_id, 80, required=True, code="user")
    rows = _read(client, TABLE_BACKFILL, [("user_id", owner)])
    if not rows:
        return None
    row = rows[0]
    mode = row.get("mode")
    if mode not in _BACKFILL_MODES:
        mode = "recent"
    return {
        "user_id": owner,
        "cursor_day": _day_out(row.get("cursor_day")),
        "mode": mode,
        "last_polled_at": _stamp_out(row.get("last_polled_at")),
    }


def put_backfill(client, user_id: str, fields: dict) -> None:
    """Store backfill progress. Unknown, token, and score keys are refused."""
    _refuse_score(fields)
    _refuse_token_keys(fields)
    owner = _plain(user_id, 80, required=True, code="user")
    if not isinstance(fields, dict):
        raise IntervalsStoreError("io")
    if any(key not in ("cursor_day", "mode", "last_polled_at") for key in fields):
        raise IntervalsStoreError("io")
    mode = fields.get("mode", "recent")
    if mode not in _BACKFILL_MODES:
        raise IntervalsStoreError("io")
    _write(
        client,
        TABLE_BACKFILL,
        {
            "user_id": owner,
            "cursor_day": _day_in(fields.get("cursor_day")),
            "mode": mode,
            "last_polled_at": _stamp_in(fields.get("last_polled_at")),
            "updated_at": _now(),
        },
    )


_BUDGET_MAX = 2_147_483_647


def get_budget(client) -> dict:
    """The shared daily call count. No athlete id and no token."""
    rows = _read(client, TABLE_BUDGET, [("id", BUDGET_ID)])
    if not rows:
        return {"id": BUDGET_ID, "calls": 0, "backfill_calls": 0, "calls_day": ""}
    row = rows[0]
    calls = row.get("calls")
    if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0:
        calls = 0
    if calls > _BUDGET_MAX:
        calls = _BUDGET_MAX
    backfill_calls = row.get("backfill_calls", 0)
    if isinstance(backfill_calls, bool) or not isinstance(backfill_calls, int) or backfill_calls < 0:
        backfill_calls = 0
    if backfill_calls > _BUDGET_MAX:
        backfill_calls = _BUDGET_MAX
    return {
        "id": BUDGET_ID,
        "calls": calls,
        "backfill_calls": backfill_calls,
        "calls_day": _day_out(row.get("calls_day")),
    }


def put_budget(client, *, calls: int, calls_day: str, backfill_calls: int | None = None) -> None:
    """Store the shared daily call count. The row is not an athlete."""
    if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0 or calls > _BUDGET_MAX:
        raise IntervalsStoreError("io")
    day = _day_in(calls_day)
    kept = 0
    if backfill_calls is None:
        current = get_budget(client)
        if current.get("calls_day") == (calls_day or ""):
            found = current.get("backfill_calls", 0)
            if isinstance(found, int) and not isinstance(found, bool) and found > 0:
                kept = found
    else:
        if (
            isinstance(backfill_calls, bool)
            or not isinstance(backfill_calls, int)
            or backfill_calls < 0
            or backfill_calls > _BUDGET_MAX
        ):
            raise IntervalsStoreError("io")
        kept = backfill_calls
    _write(
        client,
        TABLE_BUDGET,
        {
            "id": BUDGET_ID,
            "calls": calls,
            "backfill_calls": kept,
            "calls_day": day,
            "updated_at": _now(),
        },
    )


def webhook_event_seen(client, event_key: str) -> bool:
    """True when this event key is already stored. The row is not returned."""
    key = _plain(event_key, 200, required=True, code="io")
    rows = _read(client, TABLE_WEBHOOK_EVENTS, [("event_key", key)])
    return bool(rows)


def put_webhook_event(client, fields: dict) -> None:
    """Store one webhook event key. Unknown, token, and score keys are refused."""
    _refuse_score(fields)
    _refuse_token_keys(fields)
    if not isinstance(fields, dict):
        raise IntervalsStoreError("io")
    if any(key not in ("event_key", "event_type", "athlete_id", "activity_id", "user_id") for key in fields):
        raise IntervalsStoreError("io")
    event_type = fields.get("event_type")
    if event_type not in _WEBHOOK_TYPES:
        raise IntervalsStoreError("io")
    _write(
        client,
        TABLE_WEBHOOK_EVENTS,
        {
            "event_key": _plain(fields.get("event_key"), 200, required=True, code="io"),
            "event_type": event_type,
            "athlete_id": _plain(fields.get("athlete_id"), 80, required=True, code="athlete"),
            "activity_id": _plain(fields.get("activity_id"), 80, required=True, code="activity"),
            "user_id": _plain(fields.get("user_id"), 80, required=True, code="user"),
        },
    )


def put_webhook_pending(client, fields: dict) -> None:
    """Store one deferred fetch. Unknown, token, and score keys are refused."""
    _refuse_score(fields)
    _refuse_token_keys(fields)
    if not isinstance(fields, dict):
        raise IntervalsStoreError("io")
    if any(key not in ("user_id", "athlete_id", "activity_id", "uploaded_at") for key in fields):
        raise IntervalsStoreError("io")
    _write(
        client,
        TABLE_WEBHOOK_PENDING,
        {
            "user_id": _plain(fields.get("user_id"), 80, required=True, code="user"),
            "athlete_id": _plain(fields.get("athlete_id"), 80, required=True, code="athlete"),
            "activity_id": _plain(fields.get("activity_id"), 80, required=True, code="activity"),
            "uploaded_at": _stamp_in(fields.get("uploaded_at")),
        },
    )


def list_webhook_pending(client, user_id: str) -> list:
    """Deferred fetches for one account. Tokens are not copied. Order is activity_id."""
    owner = _plain(user_id, 80, required=True, code="user")
    rows = _read(client, TABLE_WEBHOOK_PENDING, [("user_id", owner)])
    shown = []
    for row in rows:
        _refuse_score(row)
        shown.append(
            {
                "user_id": owner,
                "athlete_id": _public_text(row.get("athlete_id"), 80),
                "activity_id": _public_text(row.get("activity_id"), 80),
                "uploaded_at": _stamp_out(row.get("uploaded_at")),
            }
        )
    shown.sort(key=lambda item: str(item.get("activity_id") or ""))
    return shown


def drop_webhook_pending(client, user_id: str, activity_id: str) -> None:
    """Delete one deferred fetch. The stored activity stays."""
    owner = _plain(user_id, 80, required=True, code="user")
    ident = _plain(activity_id, 80, required=True, code="activity")
    _delete(client, TABLE_WEBHOOK_PENDING, [("user_id", owner), ("activity_id", ident)])


def list_connected(client) -> list:
    """Connected accounts: user id and athlete id. Tokens are not copied."""
    rows = _read(client, TABLE_CONNECTIONS, [])
    found = []
    for row in rows:
        if row.get("status") != "connected" or row.get("scope") != INTERVALS_SCOPE:
            continue
        access = row.get("access_token")
        if not isinstance(access, str) or not access.startswith("f2."):
            continue
        owner = _public_text(row.get("user_id"), 80)
        athlete = _public_text(row.get("athlete_id"), 80)
        if not owner or not athlete:
            continue
        found.append({"user_id": owner, "athlete_id": athlete})
    found.sort(key=lambda item: item["user_id"])
    return found


def _disconnected() -> dict:
    return {
        "connected": False,
        "athlete_id": "",
        "scope": "",
        "status": "disconnected",
    }


def _activity_row(owner: str, row: object) -> dict:
    _refuse_score(row)
    _refuse_token_keys(row)
    if not isinstance(row, dict):
        raise IntervalsStoreError("activity")
    unknown = [key for key in row if key not in _ACTIVITY_KEYS]
    if unknown:
        raise IntervalsStoreError("activity")
    activity_id = _plain(row.get("activity_id"), 80, required=True, code="activity")
    name = _plain(row.get("name"), 80, required=False, code="activity")
    sport = _plain(row.get("sport_type"), 40, required=False, code="activity")
    start_local = _plain(row.get("start_local"), 40, required=False, code="activity")
    confirmed = row.get("confirmed", False)
    if not isinstance(confirmed, bool):
        raise IntervalsStoreError("activity")
    reason = row.get("reason_code", REASON_HUB if not confirmed else REASON_CONFIRMED)
    if reason not in REASON_CODES:
        raise IntervalsStoreError("activity")
    if confirmed and reason != REASON_CONFIRMED:
        raise IntervalsStoreError("activity")
    if not confirmed and reason == REASON_CONFIRMED:
        raise IntervalsStoreError("activity")
    ontology = row.get("ontology_version", "")
    if ontology is None:
        ontology = ""
    if not isinstance(ontology, str) or ontology not in ("", *ONTOLOGY_VERSIONS):
        raise IntervalsStoreError("activity")
    if confirmed and ontology not in ONTOLOGY_VERSIONS:
        raise IntervalsStoreError("activity")
    stored = {
        "user_id": owner,
        "activity_id": activity_id,
        "name": name,
        "sport_type": sport,
        "start_local": start_local,
        "distance_m": _measure(row.get("distance_m"), whole=False),
        "moving_seconds": _measure(row.get("moving_seconds"), whole=True),
        "elapsed_seconds": _measure(row.get("elapsed_seconds"), whole=True),
        "confirmed": confirmed,
        "reason_code": reason,
        "ontology_version": ontology,
        "source": SOURCE,
    }
    if "splits" in row:
        stored["splits"] = _stored_splits(row.get("splits"))
    stored["started_at"] = _plain(row.get("started_at", ""), 40, required=False, code="activity")
    stored["device_name"] = _plain(row.get("device_name", ""), 80, required=False, code="activity")
    stored["hub_source"] = _plain(row.get("hub_source", ""), 40, required=False, code="activity")
    stub = row.get("strava_stub", False)
    if not isinstance(stub, bool):
        raise IntervalsStoreError("activity")
    stored["strava_stub"] = stub
    stored["classification"] = _stored_classification(row.get("classification"))
    stored["reference"] = _stored_reference(row.get("reference"))
    stored["average_hr"] = _stored_bpm(row.get("average_hr"))
    stored["max_hr"] = _stored_bpm(row.get("max_hr"))
    stored["hr_stream_status"] = _stored_stream_status(row.get("hr_stream_status"))
    return stored


_STREAM_STATUS = frozenset({"stored", "not_opted_in", "unavailable", "no_hr", "budget"})


def _stored_stream_status(value: object) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or value not in _STREAM_STATUS:
        raise IntervalsStoreError("activity")
    return value


def _stored_bpm(value: object) -> int | None:
    """A stored summary heart rate, or null. Zero and out-of-range values stay null."""
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise IntervalsStoreError("activity")
    if value != value:
        return None
    bpm = int(round(float(value)))
    if bpm < _HR_MIN or bpm > _HR_MAX:
        return None
    return bpm


def _public_bpm(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value:
        return None
    bpm = int(round(float(value)))
    if bpm < _HR_MIN or bpm > _HR_MAX:
        return None
    return bpm


def _measure(value: object, *, whole: bool) -> int | float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise IntervalsStoreError("activity")
    if whole and not isinstance(value, int):
        raise IntervalsStoreError("activity")
    if value != value or value <= 0:
        raise IntervalsStoreError("activity")
    return value


def _stored_classification(value: object) -> dict | None:
    """The stored classification object, or null. Extra keys and scores are refused."""
    if value is None:
        return None
    if not isinstance(value, dict) or any(key not in _CLASSIFY_KEYS for key in value):
        raise IntervalsStoreError("activity")
    family = value.get("family")
    if not isinstance(family, str) or family not in _FAMILIES:
        raise IntervalsStoreError("activity")
    codes = _reason_list(value.get("reason_codes"))
    confidence = value.get("confidence", "")
    if confidence is None:
        confidence = ""
    if not isinstance(confidence, str) or len(confidence) > 40:
        raise IntervalsStoreError("activity")
    ontology = value.get("ontology_version", "")
    if ontology is None:
        ontology = ""
    if not isinstance(ontology, str) or ontology not in ("", *ONTOLOGY_VERSIONS):
        raise IntervalsStoreError("activity")
    stored = {
        "family": family,
        "reason_codes": codes,
        "confidence": confidence,
        "ontology_version": ontology,
    }
    if "read_confirmed" in value:
        flag = value.get("read_confirmed")
        if not isinstance(flag, bool):
            raise IntervalsStoreError("activity")
        stored["read_confirmed"] = flag
    return stored


def _stored_reference(value: object) -> dict | None:
    """The stored reference 800, or null. Extra keys are refused."""
    if value is None:
        return None
    if not isinstance(value, dict) or any(key not in _REFERENCE_KEYS for key in value):
        raise IntervalsStoreError("activity")
    stored: dict = {}
    if "seconds" in value and value.get("seconds") is not None:
        seconds = value.get("seconds")
        if isinstance(seconds, Decimal):
            seconds = float(seconds)
        stored["seconds"] = _measure(seconds, whole=False)
    if "reason_codes" in value:
        stored["reason_codes"] = _reason_list(value.get("reason_codes"))
    ontology = value.get("ontology_version", "")
    if ontology is None:
        ontology = ""
    if ontology != "":
        if not isinstance(ontology, str) or ontology not in ONTOLOGY_VERSIONS:
            raise IntervalsStoreError("activity")
        stored["ontology_version"] = ontology
    elif "ontology_version" in value:
        stored["ontology_version"] = ""
    return stored


def _reason_list(value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 40:
        raise IntervalsStoreError("activity")
    codes = []
    for item in value:
        codes.append(_plain(item, 80, required=True, code="activity"))
    return codes


def _public_classification(value: object) -> dict | None:
    if not isinstance(value, dict):
        return None
    family = value.get("family")
    if not isinstance(family, str) or family not in _FAMILIES:
        return None
    shown = {
        "family": family,
        "reason_codes": [code for code in (value.get("reason_codes") or []) if isinstance(code, str)],
        "confidence": value.get("confidence") if isinstance(value.get("confidence"), str) else "",
        "ontology_version": value.get("ontology_version") if isinstance(value.get("ontology_version"), str) else "",
        "read_confirmed": value.get("read_confirmed") is True,
    }
    return shown


def _public_reference(value: object) -> dict | None:
    if not isinstance(value, dict):
        return None
    shown = {}
    seconds = value.get("seconds")
    if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and seconds > 0:
        shown["seconds"] = seconds
    codes = value.get("reason_codes")
    if isinstance(codes, list):
        shown["reason_codes"] = [code for code in codes if isinstance(code, str)]
    version = value.get("ontology_version")
    if isinstance(version, str):
        shown["ontology_version"] = version
    return shown or None


def _stored_splits(value: object) -> list | None:
    """A split list, or null when the row is totals only. Extra keys are refused."""
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > 40:
        raise IntervalsStoreError("activity")
    cleaned = []
    for step in value:
        if not isinstance(step, dict) or any(key not in _SPLIT_KEYS for key in step):
            raise IntervalsStoreError("activity")
        item = {}
        if "role" in step:
            item["role"] = _plain(step.get("role"), 40, required=True, code="activity")
        if "distance_m" in step and step.get("distance_m") is not None:
            item["distance_m"] = _measure(step.get("distance_m"), whole=False)
        if "seconds" in step and step.get("seconds") is not None:
            item["seconds"] = _measure(step.get("seconds"), whole=False)
        if "trigger" in step and step.get("trigger") is not None:
            item["trigger"] = _lap_index(step.get("trigger"))
        if "wkt_step" in step and step.get("wkt_step") is not None:
            item["wkt_step"] = _lap_index(step.get("wkt_step"))
        if not item:
            raise IntervalsStoreError("activity")
        cleaned.append(item)
    return cleaned


def _lap_index(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 65535:
        raise IntervalsStoreError("activity")
    return value


def _public_splits(value: object) -> list | None:
    """The stored split list, or null. A dirty value is left off the read."""
    if not isinstance(value, list):
        return None
    shown = []
    for step in value:
        if not isinstance(step, dict) or any(key not in _SPLIT_KEYS for key in step):
            return None
        item = {}
        for key in _SPLIT_KEYS:
            if key in step:
                item[key] = step[key]
        shown.append(item)
    return shown


def _day_in(value: object) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or _DAY.fullmatch(value) is None:
        raise IntervalsStoreError("io")
    return value


def _day_out(value: object) -> str:
    if hasattr(value, "isoformat") and not isinstance(value, str):
        text = value.isoformat()[:10]
        return text if _DAY.fullmatch(text) else ""
    if isinstance(value, str) and _DAY.fullmatch(value[:10] if len(value) >= 10 else value):
        return value[:10]
    return ""


def _stamp_in(value: object) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or _STAMP.fullmatch(value) is None:
        raise IntervalsStoreError("io")
    return value


def _stamp_out(value: object) -> str:
    if isinstance(value, str) and _STAMP.fullmatch(value):
        return value
    return ""


def _delete_if_present(client, table: str, filters: list[tuple[str, str]]) -> None:
    """Delete when the table can be read. A missing table leaves the other deletes."""
    try:
        _read(client, table, filters)
    except IntervalsStoreError:
        return
    _delete(client, table, filters)


def _refuse_score(value: object) -> None:
    if isinstance(value, dict):
        for key in value:
            if key in _SCORE_KEYS:
                raise IntervalsStoreError("score")
        for item in value.values():
            _refuse_score(item)
        return
    if isinstance(value, list):
        for item in value:
            _refuse_score(item)


def _refuse_token_keys(value: object) -> None:
    if isinstance(value, dict):
        for key in value:
            if key in _TOKEN_KEYS:
                raise IntervalsStoreError("token")
        for item in value.values():
            _refuse_token_keys(item)
        return
    if isinstance(value, list):
        for item in value:
            _refuse_token_keys(item)


def _refuse_equal(text: str, secrets: tuple, code: str) -> None:
    for secret in secrets:
        if isinstance(secret, str) and secret and secret == text:
            raise IntervalsStoreError(code)


def _plain(value: object, limit: int, *, required: bool, code: str) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise IntervalsStoreError(code)
    text = value.strip()
    if required and not text:
        raise IntervalsStoreError(code)
    if len(text) > limit:
        raise IntervalsStoreError(code)
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise IntervalsStoreError(code)
    if text.startswith("f2."):
        raise IntervalsStoreError(code)
    return text


def _public_text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > limit or text.startswith("f2."):
        return ""
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        return ""
    return text


def _box(key: str):
    from cryptography.fernet import Fernet

    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write(client, table: str, row: dict) -> None:
    try:
        client.table(table).upsert(row).execute()
    except IntervalsStoreError:
        raise
    except Exception:
        raise IntervalsStoreError("io") from None


def _write_activity(client, row: dict) -> None:
    """Store one activity. Missing HR columns save the run without heart rate."""
    try:
        client.table(TABLE_ACTIVITIES).upsert(row).execute()
        return
    except IntervalsStoreError:
        raise
    except Exception as exc:
        if not _missing_hr_columns(exc) or not any(key in row for key in _HR_STORE_KEYS):
            raise IntervalsStoreError("io") from None
    reduced = dict(row)
    for key in _HR_STORE_KEYS:
        reduced.pop(key, None)
    try:
        setattr(client, "rio_hr_columns_missing", True)
    except Exception:
        pass
    try:
        client.table(TABLE_ACTIVITIES).upsert(reduced).execute()
    except IntervalsStoreError:
        raise
    except Exception:
        raise IntervalsStoreError("io") from None


def _missing_hr_columns(exc: BaseException) -> bool:
    text = str(exc).lower()
    named = any(key in text for key in _HR_STORE_KEYS)
    missing = (
        "column" in text
        or "schema" in text
        or "pgrst204" in text
        or "could not find" in text
        or "does not exist" in text
    )
    return named and missing


def _read(client, table: str, filters: list[tuple[str, str]]) -> list:
    try:
        query = client.table(table).select("*")
        for key, value in filters:
            query = query.eq(key, value)
        response = query.execute()
    except IntervalsStoreError:
        raise
    except Exception:
        raise IntervalsStoreError("io") from None
    data = getattr(response, "data", None)
    if data is None and isinstance(response, dict):
        data = response.get("data")
    if data is None:
        return []
    if not isinstance(data, list):
        raise IntervalsStoreError("io")
    rows = []
    for row in data:
        if not isinstance(row, dict):
            raise IntervalsStoreError("io")
        rows.append(row)
    return rows


def _delete(client, table: str, filters: list[tuple[str, str]]) -> None:
    try:
        query = client.table(table).delete()
        for key, value in filters:
            query = query.eq(key, value)
        query.execute()
    except IntervalsStoreError:
        raise
    except Exception:
        raise IntervalsStoreError("io") from None
