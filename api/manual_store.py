# manual_store.py — rio-owned manual runs. Delete and re-log; no edit in place.

"""Hosted accounts use the signed-in key (RLS). Local uses a sealed record. Memory keeps a bag."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime

from api.errors import ApiError
from api.identity import Principal
from engines.ledger import ONTOLOGY_VERSION
from ui.accounts import AccountError, last_key, read_record, write_record
from ui.cloud_store import CloudAuthError, MemoryDirectory

MANUAL_RECORD = "rio.api.manual.v1"
REASON_CODE = "activity_manual_run"
SOURCE, SPORT = "rio", "Run"
WRITE_LIMIT, MAX_REPS = 20, 32
MAX_DISTANCE_M, MAX_ELAPSED_S = 200_000, 24 * 60 * 60
_SELECT = (
    "activity_id,name,sport_type,start_local,distance_m,moving_seconds,elapsed_seconds,"
    "pace_s_per_km,average_hr,max_hr,laps,template_id,matched,source,reason_code,ontology_version"
)


def _iso_day(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) and len(value) >= 10:
        try:
            date.fromisoformat(value[:10])
            return value[:10]
        except ValueError:
            return ""
    return ""


def _int(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value == int(value):
        return int(value)
    return int(value) if isinstance(value, str) and value.isdigit() else None


def _float(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _laps(value: object) -> list[dict]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_REPS:
        raise ApiError(400, "Enter rep times as a list of at most 32 seconds.")
    found = []
    for item in value:
        seconds = _int(item.get("elapsed_seconds") if isinstance(item, dict) else item)
        if isinstance(item, dict) and seconds is None:
            seconds = _int(item.get("seconds"))
        if seconds is None or seconds <= 0 or seconds > MAX_ELAPSED_S:
            raise ApiError(400, "Enter each rep time in seconds.")
        found.append({"elapsed_seconds": seconds})
    return found


def _row(raw: dict) -> dict | None:
    day = _iso_day(raw.get("date") or raw.get("start_local"))
    activity_id = raw.get("activity_id") or raw.get("id")
    distance, elapsed = _float(raw.get("distance_m")), _int(raw.get("elapsed_seconds"))
    if not day or not isinstance(activity_id, str) or not activity_id.strip():
        return None
    if distance is None or distance <= 0 or elapsed is None or elapsed <= 0:
        return None
    heart = _int(raw.get("average_hr"))
    if heart is not None and not (30 <= heart <= 230):
        heart = None
    version = raw.get("ontology_version")
    version = version.strip() if isinstance(version, str) and version.strip() else ONTOLOGY_VERSION
    laps = [
        {"elapsed_seconds": seconds}
        for item in (raw.get("laps") if isinstance(raw.get("laps"), list) else [])[:MAX_REPS]
        if isinstance(item, dict)
        for seconds in [_int(item.get("elapsed_seconds"))]
        if seconds is not None and seconds > 0
    ]
    pace = _float(raw.get("pace_s_per_km")) or round(elapsed / (distance / 1000.0), 3)
    return {
        "id": activity_id.strip(),
        "date": day,
        "name": "Run",
        "sport_type": SPORT,
        "start_local": str(raw.get("start_local") or day),
        "distance_m": distance,
        "moving_seconds": _int(raw.get("moving_seconds")) or elapsed,
        "elapsed_seconds": elapsed,
        "pace_s_per_km": pace,
        "average_hr": heart,
        "max_hr": _int(raw.get("max_hr")),
        "laps": laps,
        "template_id": str(raw.get("template_id") or ""),
        "matched": raw.get("matched") is True,
        "source": SOURCE,
        "reason_code": REASON_CODE,
        "ontology_version": version,
    }


def _rows(raw_rows: list) -> list[dict]:
    found, seen = [], set()
    for raw in raw_rows:
        row = _row(raw) if isinstance(raw, dict) else None
        if row is None or row["id"] in seen:
            continue
        seen.add(row["id"])
        found.append(row)
    found.sort(key=lambda item: (item["date"], item["id"]))
    return found


def _hosted(directory) -> bool:
    return directory is not None and not isinstance(directory, MemoryDirectory) and hasattr(directory, "_user_client")


def _data(result) -> list:
    data = getattr(result, "data", None)
    return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []


def _bag(directory) -> dict:
    bag = getattr(directory, "api_manual", None)
    if not isinstance(bag, dict):
        bag = {}
        setattr(directory, "api_manual", bag)
    return bag


def _memory(directory, token: str) -> list[dict]:
    user_id = directory.user_id(token)
    found = _bag(directory).get(user_id)
    if not isinstance(found, dict):
        found = {"activities": []}
        _bag(directory)[user_id] = found
    return _rows(found.get("activities") or [])


def _local(principal: Principal) -> list[dict]:
    raw = read_record(principal.accounts_path, principal.email, principal.seal, MANUAL_RECORD)
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return _rows(parsed.get("activities") or []) if isinstance(parsed, dict) else []


def _save_local(principal: Principal, rows: list[dict]) -> None:
    body = json.dumps({"activities": rows}, separators=(",", ":"), sort_keys=True)
    previous = last_key(principal.accounts_path, principal.email, principal.seal)
    write_record(principal.accounts_path, principal.email, principal.seal, MANUAL_RECORD, body)
    if isinstance(previous, str) and previous and previous != MANUAL_RECORD:
        kept = read_record(principal.accounts_path, principal.email, principal.seal, previous)
        if isinstance(kept, str) and kept:
            write_record(principal.accounts_path, principal.email, principal.seal, previous, kept)


def _cloud(directory, token: str) -> list[dict]:
    try:
        client = directory._user_client(token)
        user_id = directory._token_user(client, token)
        return _rows(_data(client.table("manual_activities").select(_SELECT).eq("user_id", user_id).execute()))
    except CloudAuthError:
        raise
    except Exception as exc:
        raise ApiError(503, "Manual runs could not be loaded. Run migration 021.") from exc


def _cloud_write(directory, token: str, row: dict | None, activity_id: str) -> None:
    try:
        client = directory._user_client(token)
        user_id = directory._token_user(client, token)
        table = client.table("manual_activities")
        if row is None:
            table.delete().eq("user_id", user_id).eq("activity_id", activity_id).execute()
            return
        table.insert(
            {
                "user_id": user_id,
                "activity_id": row["id"],
                "name": row["name"],
                "sport_type": row["sport_type"],
                "start_local": row["start_local"],
                "distance_m": row["distance_m"],
                "moving_seconds": row.get("moving_seconds"),
                "elapsed_seconds": row["elapsed_seconds"],
                "pace_s_per_km": row.get("pace_s_per_km"),
                "average_hr": row.get("average_hr"),
                "max_hr": row.get("max_hr"),
                "laps": row.get("laps") or [],
                "template_id": row.get("template_id") or "",
                "matched": row.get("matched") is True,
                "source": SOURCE,
                "reason_code": REASON_CODE,
                "ontology_version": row["ontology_version"],
            }
        ).execute()
    except CloudAuthError:
        raise
    except Exception as exc:
        raise ApiError(503, "Manual runs could not be saved. Run migration 021.") from exc


def load_rows(principal: Principal, directory) -> list[dict]:
    try:
        if principal.kind == "local":
            return _local(principal)
        if not isinstance(principal.token, str) or not principal.token:
            raise ApiError(401, "Sign in again.")
        return _cloud(directory, principal.token) if _hosted(directory) else _memory(directory, principal.token)
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(400, str(exc)) from exc
    except ApiError:
        raise


def validate_new(
    *,
    day: object,
    distance_m: object,
    elapsed_seconds: object,
    average_hr: object = None,
    rep_times: object = None,
    sport_type: object = None,
    ontology_version: object = None,
) -> dict:
    if sport_type is not None and str(sport_type).strip() and str(sport_type).strip() != SPORT:
        raise ApiError(400, "Only a run can be logged by hand.")
    iso = _iso_day(day)
    if not iso:
        raise ApiError(400, "Enter the run date as YYYY-MM-DD.")
    distance, elapsed = _float(distance_m), _int(elapsed_seconds)
    if distance is None or distance <= 0 or distance > MAX_DISTANCE_M:
        raise ApiError(400, "Enter the distance in meters.")
    if elapsed is None or elapsed <= 0 or elapsed > MAX_ELAPSED_S:
        raise ApiError(400, "Enter the elapsed time in seconds.")
    heart = None
    if average_hr is not None:
        heart = _int(average_hr)
        if heart is None or not (30 <= heart <= 230):
            raise ApiError(400, "Enter an average heart rate between 30 and 230.")
    version = ontology_version if isinstance(ontology_version, str) and ontology_version.strip() else ONTOLOGY_VERSION
    return {
        "id": f"rio-{uuid.uuid4().hex}",
        "date": iso,
        "name": "Run",
        "sport_type": SPORT,
        "start_local": iso,
        "distance_m": distance,
        "moving_seconds": elapsed,
        "elapsed_seconds": elapsed,
        "pace_s_per_km": round(elapsed / (distance / 1000.0), 3),
        "average_hr": heart,
        "max_hr": None,
        "laps": _laps(rep_times),
        "template_id": "",
        "matched": False,
        "source": SOURCE,
        "reason_code": REASON_CODE,
        "ontology_version": version.strip(),
    }


def _persist(principal: Principal, directory, rows: list[dict], changed: dict | None, activity_id: str) -> list[dict]:
    try:
        if principal.kind == "local":
            _save_local(principal, rows)
            return rows
        if not isinstance(principal.token, str) or not principal.token:
            raise ApiError(401, "Sign in again.")
        if _hosted(directory):
            _cloud_write(directory, principal.token, changed, activity_id)
            return _cloud(directory, principal.token)
        _bag(directory)[directory.user_id(principal.token)] = {"activities": [dict(row) for row in rows]}
        return rows
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(400, str(exc)) from exc


def create_run(principal: Principal, directory, fields: dict) -> list[dict]:
    row = validate_new(**fields)
    rows = load_rows(principal, directory)
    if sum(1 for item in rows if item.get("date") == row["date"]) >= WRITE_LIMIT:
        raise ApiError(429, "You have logged enough runs for that day.")
    return _persist(principal, directory, _rows([*rows, row]), row, row["id"])


def delete_run(principal: Principal, directory, activity_id: str) -> list[dict]:
    if not isinstance(activity_id, str) or not activity_id.strip():
        raise ApiError(400, "Say which run to delete.")
    ident = activity_id.strip()
    rows = load_rows(principal, directory)
    if not any(row["id"] == ident for row in rows):
        raise ApiError(404, "That run is not here.")
    return _persist(principal, directory, [row for row in rows if row["id"] != ident], None, ident)
