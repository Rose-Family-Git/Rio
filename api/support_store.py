# support_store.py — support-session logs. The exercise text stays in the app.

"""One table, scoped to the signed-in athlete.

Hosted accounts use the signed-in Supabase key, so row level security applies.
The service role is not used. Local accounts use a sealed record that is not
a plan key, and the plan key is written back so it stays last. The in-memory
directory keeps a bag per user id.

A missing support_sessions table reads as no sessions. A save still needs the table.

Today is the date the caller already resolved in the Settings time zone.
A support log does not move the pace anchor, spend the ceiling, or start the hold.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone

from api.errors import ApiError
from api.identity import Principal
from api.insight_flow import reject_score
from engines.ledger import SUPPORT_REASON
from engines.pace_config import ONTOLOGY_VERSION as PACE_VERSION
from ui.accounts import AccountError, last_key, read_record, write_record
from ui.cloud_store import CloudAuthError, MemoryDirectory

# Not a plan key. Past seasons and the plan list leave it alone.
SUPPORT_RECORD = "rio.api.support.v1"

_ID = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BANNED = ("score", "probability", "readiness", "readiness_score")
_MAX_EXERCISES = 24
_MAX_SETS = 30
_MAX_REPS = 200
_MAX_SECONDS = 3600
_MAX_LOAD = 1000


def _blank() -> dict:
    return {"sessions": []}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _json(value: object):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None
    return value


def _iso_day(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) and _DAY.fullmatch(value):
        try:
            date.fromisoformat(value)
        except ValueError:
            return ""
        return value
    return ""


def _id(value: object) -> str:
    if isinstance(value, str) and _ID.fullmatch(value):
        return value
    return ""


def _whole(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _load(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and value != value:
        return None
    if value < 0 or value > _MAX_LOAD:
        return None
    if isinstance(value, float) and value == int(value):
        return int(value)
    return value


def _banned(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _BANNED):
            return True
        return any(_banned(item) for item in value.values())
    if isinstance(value, list):
        return any(_banned(item) for item in value)
    return False


def _refuse(payload: dict) -> None:
    reject_score(payload)
    if _banned(payload):
        raise ApiError(400, "A plan with a score is rejected.")


def _exercise(raw: object) -> dict:
    if not isinstance(raw, dict):
        raise ApiError(400, "Each exercise needs sets, reps or seconds, and load.")
    ident = _id(raw.get("id"))
    if not ident:
        raise ApiError(400, "Name each exercise with lowercase letters, digits, and hyphens.")
    sets = _whole(raw.get("sets"))
    if sets is None or sets < 1 or sets > _MAX_SETS:
        raise ApiError(400, "Enter the sets for each exercise.")
    has_reps = "reps" in raw and raw.get("reps") is not None
    has_seconds = "seconds" in raw and raw.get("seconds") is not None
    if has_reps == has_seconds:
        raise ApiError(400, "Enter reps or seconds for each exercise, not both.")
    logged: dict = {"id": ident, "sets": sets}
    if has_reps:
        reps = _whole(raw.get("reps"))
        if reps is None or reps < 1 or reps > _MAX_REPS:
            raise ApiError(400, "Enter the reps for each exercise.")
        logged["reps"] = reps
    else:
        seconds = _whole(raw.get("seconds"))
        if seconds is None or seconds < 1 or seconds > _MAX_SECONDS:
            raise ApiError(400, "Enter the seconds for each exercise.")
        logged["seconds"] = seconds
    load = _load(raw.get("load"))
    if load is None or "load" not in raw:
        raise ApiError(400, "Enter the load for each exercise.")
    logged["load"] = load
    return logged


def _item_id(raw: object) -> str:
    if isinstance(raw, str):
        return _id(raw)
    if isinstance(raw, dict):
        return _id(raw.get("id"))
    return ""


def _log(items: object, result: object) -> tuple[list, dict]:
    if not isinstance(items, list) or not isinstance(result, list):
        raise ApiError(400, "List the exercises and the log.")
    if not items or len(items) > _MAX_EXERCISES or len(items) != len(result):
        raise ApiError(400, "Log every exercise in the list.")
    stored_items = []
    exercises = []
    seen: set[str] = set()
    for item, raw in zip(items, result):
        ident = _item_id(item)
        logged = _exercise(raw)
        if not ident or ident != logged["id"]:
            raise ApiError(400, "The log has to match the exercise list.")
        if ident in seen:
            raise ApiError(400, "Each exercise is logged once.")
        seen.add(ident)
        stored_items.append({"id": ident})
        exercises.append(logged)
    return stored_items, {
        "ontology_version": PACE_VERSION,
        "reason_code": SUPPORT_REASON,
        "exercises": exercises,
    }


def _exercises(value: object) -> list:
    parsed = _json(value)
    rows = parsed.get("exercises") if isinstance(parsed, dict) else parsed
    if not isinstance(rows, list):
        return []
    found = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        try:
            found.append(_exercise(raw))
        except ApiError:
            continue
    return found


def _items(value: object) -> list:
    parsed = _json(value)
    if not isinstance(parsed, list):
        return []
    found = []
    for raw in parsed:
        ident = _item_id(raw)
        if ident:
            found.append({"id": ident})
    return found


def _created(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value
    return ""


def _public_row(row: dict) -> dict | None:
    day = _iso_day(row.get("day") or row.get("done_on"))
    part = _id(row.get("part"))
    items = _items(row.get("items"))
    exercises = _exercises(row.get("result"))
    if not day or not part or not exercises:
        return None
    if not items:
        items = [{"id": exercise["id"]} for exercise in exercises]
    session = {
        "day": day,
        "part": part,
        "items": items,
        "result": exercises,
        "reason_code": SUPPORT_REASON,
        "ontology_version": PACE_VERSION,
    }
    created = _created(row.get("created_at"))
    if created:
        session["created_at"] = created
    return session


def _public(today: date, rows: list, only: str | None) -> dict:
    sessions = []
    seen: set[tuple[str, str]] = set()
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        session = _public_row(raw)
        if session is None:
            continue
        key = (session["day"], session["part"])
        if key in seen:
            continue
        if only is not None and session["day"] != only:
            continue
        seen.add(key)
        sessions.append(session)
    sessions.sort(key=lambda row: (row["day"], row["part"]))
    return {"today": today.isoformat(), "sessions": sessions}


def _memory_bag(directory) -> dict:
    bag = getattr(directory, "api_support", None)
    if not isinstance(bag, dict):
        bag = {}
        setattr(directory, "api_support", bag)
    return bag


def _memory_state(directory, token: str) -> dict:
    user_id = directory.user_id(token)
    bag = _memory_bag(directory)
    found = bag.get(user_id)
    if not isinstance(found, dict):
        found = _blank()
        bag[user_id] = found
    return found


def _save_memory(directory, token: str, state: dict) -> None:
    copied = json.loads(json.dumps({"sessions": list(state.get("sessions") or [])}))
    _memory_bag(directory)[directory.user_id(token)] = copied


def _local_state(principal: Principal) -> dict:
    raw = read_record(principal.accounts_path, principal.email, principal.seal, SUPPORT_RECORD)
    if not isinstance(raw, str) or not raw.strip():
        return _blank()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return _blank()
    if not isinstance(parsed, dict):
        return _blank()
    return parsed


def _save_local(principal: Principal, state: dict) -> None:
    body = json.dumps({"sessions": list(state.get("sessions") or [])}, separators=(",", ":"), sort_keys=True)
    previous = last_key(principal.accounts_path, principal.email, principal.seal)
    write_record(principal.accounts_path, principal.email, principal.seal, SUPPORT_RECORD, body)
    if isinstance(previous, str) and previous and previous != SUPPORT_RECORD:
        kept = read_record(principal.accounts_path, principal.email, principal.seal, previous)
        if isinstance(kept, str) and kept:
            write_record(principal.accounts_path, principal.email, principal.seal, previous, kept)


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    return []


def _hosted(directory) -> bool:
    return directory is not None and not isinstance(directory, MemoryDirectory) and hasattr(directory, "_user_client")


def _missing_table(exc: BaseException) -> bool:
    code = str(getattr(exc, "code", "") or "")
    if code in {"42P01", "PGRST205"}:
        return True
    parts = [str(exc), str(getattr(exc, "message", "") or ""), str(getattr(exc, "details", "") or "")]
    cause = getattr(exc, "__cause__", None)
    if cause is not None:
        parts.append(str(cause))
    text = " ".join(parts).lower()
    if "support_sessions" not in text:
        return False
    return "does not exist" in text or "schema cache" in text or "could not find the table" in text


def _hosted_rows(directory, token: str) -> list:
    try:
        client = directory._user_client(token)
        user_id = directory._token_user(client, token)
        return _rows(
            client.table("support_sessions")
            .select("day,part,items,result,created_at")
            .eq("user_id", user_id)
            .execute()
        )
    except CloudAuthError:
        raise
    except Exception as exc:
        if _missing_table(exc):
            return []
        raise ApiError(503, "Support sessions could not be loaded. Run migration 027.") from exc


def _save_hosted(directory, token: str, row: dict) -> None:
    try:
        client = directory._user_client(token)
        user_id = directory._token_user(client, token)
        client.table("support_sessions").upsert(
            {
                "user_id": user_id,
                "day": row["day"],
                "part": row["part"],
                "items": row["items"],
                "result": row["result"],
            },
            on_conflict="user_id,day,part",
        ).execute()
    except CloudAuthError:
        raise
    except Exception as exc:
        raise ApiError(503, "Support sessions could not be saved. Run migration 027.") from exc


def _read_rows(principal: Principal, directory) -> list:
    if principal.kind == "local":
        return list(_local_state(principal).get("sessions") or [])
    if not isinstance(principal.token, str) or not principal.token:
        raise ApiError(401, "Sign in again.")
    if _hosted(directory):
        return _hosted_rows(directory, principal.token)
    return list(_memory_state(directory, principal.token).get("sessions") or [])


def load_state(principal: Principal, directory, today: date, day: str | None = None) -> dict:
    only = _filter_day(day)
    try:
        return _public(today, _read_rows(principal, directory), only)
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(400, str(exc)) from exc


def _filter_day(day: str | None) -> str | None:
    if day is None or day == "":
        return None
    found = _iso_day(day)
    if not found:
        raise ApiError(400, "Enter the day as YYYY-MM-DD.")
    return found


def _replace(state: dict, row: dict) -> None:
    kept = []
    created = row["created_at"]
    for existing in state.get("sessions") or []:
        if not isinstance(existing, dict):
            continue
        if existing.get("day") == row["day"] and existing.get("part") == row["part"]:
            previous = _created(existing.get("created_at"))
            if previous:
                created = previous
            continue
        kept.append(existing)
    stored = dict(row)
    stored["created_at"] = created
    kept.append(stored)
    state["sessions"] = kept


def _mutate(principal: Principal, directory, today: date, change) -> dict:
    try:
        if principal.kind == "local":
            state = _local_state(principal)
            change(state)
            _save_local(principal, state)
            return _public(today, state.get("sessions") or [], None)
        if not isinstance(principal.token, str) or not principal.token:
            raise ApiError(401, "Sign in again.")
        if _hosted(directory):
            change(None)
            return load_state(principal, directory, today)
        state = _memory_state(directory, principal.token)
        change(state)
        _save_memory(directory, principal.token, state)
        return _public(today, state.get("sessions") or [], None)
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(400, str(exc)) from exc


def save_session(principal: Principal, directory, today: date, payload: dict) -> dict:
    """Replace one day and part. The log is sets, reps or seconds, and load per exercise."""
    if not isinstance(payload, dict):
        raise ApiError(400, "Say which support session to log.")
    _refuse(payload)
    day = payload.get("day")
    if day is None or day == "":
        iso = today.isoformat()
    else:
        iso = _iso_day(day)
        if not iso:
            raise ApiError(400, "Enter the day as YYYY-MM-DD.")
    part = _id(payload.get("part"))
    if not part:
        raise ApiError(400, "Name the part with lowercase letters, digits, and hyphens.")
    items, result = _log(payload.get("items"), payload.get("result"))
    row = {
        "day": iso,
        "part": part,
        "items": items,
        "result": result,
        "created_at": _now(),
    }

    def change(state):
        if state is None:
            _save_hosted(directory, principal.token, row)
            return
        _replace(state, row)

    return _mutate(principal, directory, today, change)
