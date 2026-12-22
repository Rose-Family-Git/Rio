# hr_consent.py — separate opt-in for detailed heart-rate data, delete, and 90-day cleanup.

"""Streams and resting-HR history stay off until the runner opts in.
run_hr_samples (057) and resting_hr_log (059) may be absent. Cleanup
skips a missing table and deletes those rows once the tables exist.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from api.errors import ApiError
from api.heart_rate_store import load_profile
from api.identity import Principal
from ui.accounts import last_key, read_record, write_record
from ui.cloud_store import CloudAuthError, MemoryDirectory, SupabaseDirectory

CONSENT_RECORD = "rio.api.hr_consent.v1"
OPT_IN_VERSION = "2026-12-v1"
STREAM_DAYS = 90
SAMPLES_RECORD = "rio.api.run_hr_samples.v1"
RESTING_RECORD = "rio.api.resting_hr_log.v1"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime | None = None) -> str:
    stamp = moment or _now()
    return stamp.replace(microsecond=0).isoformat()


def _blank() -> dict:
    return {
        "streams_opt_in": False,
        "opt_in_at": None,
        "opt_in_version": None,
        "updated_at": None,
    }


def _copy(raw: dict) -> dict:
    opted = raw.get("streams_opt_in") is True
    return {
        "streams_opt_in": opted,
        "opt_in_at": raw.get("opt_in_at") if opted else raw.get("opt_in_at"),
        "opt_in_version": raw.get("opt_in_version") if opted else raw.get("opt_in_version"),
        "updated_at": raw.get("updated_at"),
    }


def _hosted(directory) -> bool:
    if isinstance(directory, SupabaseDirectory):
        return True
    return getattr(directory, "rio_hosted_tables", False) is True


def _memory_bag(directory, name: str) -> dict:
    bag = getattr(directory, name, None)
    if not isinstance(bag, dict):
        bag = {}
        setattr(directory, name, bag)
    return bag


def _memory_state(directory, user_id: str) -> dict:
    bag = _memory_bag(directory, "api_hr_consent")
    found = bag.get(user_id)
    if not isinstance(found, dict):
        found = _blank()
        bag[user_id] = found
    return _copy(found)


def _save_memory(directory, user_id: str, state: dict) -> None:
    _memory_bag(directory, "api_hr_consent")[user_id] = _copy(state)


def _local_json(principal: Principal, key: str, fallback):
    raw = read_record(principal.accounts_path, principal.email, principal.seal, key)
    if not isinstance(raw, str) or not raw.strip():
        return fallback
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return fallback
    return parsed


def _save_local_json(principal: Principal, key: str, value) -> None:
    body = json.dumps(value, separators=(",", ":"), sort_keys=True)
    previous = last_key(principal.accounts_path, principal.email, principal.seal)
    write_record(principal.accounts_path, principal.email, principal.seal, key, body)
    if isinstance(previous, str) and previous and previous != key:
        kept = read_record(principal.accounts_path, principal.email, principal.seal, previous)
        if isinstance(kept, str) and kept:
            write_record(principal.accounts_path, principal.email, principal.seal, previous, kept)


def _local_state(principal: Principal) -> dict:
    parsed = _local_json(principal, CONSENT_RECORD, _blank())
    if not isinstance(parsed, dict):
        return _blank()
    return _copy(parsed)


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _missing_table(exc: Exception) -> bool:
    text = str(exc).lower()
    return "does not exist" in text or "could not find" in text or "schema cache" in text or "pgrst" in text


def _hosted_state(directory, token: str, user_id: str) -> dict:
    try:
        client = directory._user_client(token)
        rows = _rows(
            client.table("hr_data_consent")
            .select("streams_opt_in,opt_in_at,opt_in_version,updated_at")
            .eq("user_id", user_id)
            .execute()
        )
    except CloudAuthError:
        raise
    except Exception as exc:
        raise ApiError(503, "Heart-rate consent could not be loaded. Run migration 055.") from exc
    if not rows:
        return _blank()
    return _copy(rows[0])


def _save_hosted(directory, token: str, user_id: str, state: dict) -> None:
    try:
        client = directory._user_client(token)
        client.table("hr_data_consent").upsert({"user_id": user_id, **_copy(state)}, on_conflict="user_id").execute()
    except CloudAuthError:
        raise
    except Exception as exc:
        raise ApiError(503, "Heart-rate consent could not be saved. Run migration 055.") from exc


def _read(principal: Principal, directory) -> dict:
    if principal.kind == "local":
        return _local_state(principal)
    if isinstance(directory, MemoryDirectory):
        return _memory_state(directory, principal.user_id)
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        return _hosted_state(directory, principal.token, principal.user_id)
    if directory is not None:
        return _memory_state(directory, principal.user_id)
    return _blank()


def _write(principal: Principal, directory, state: dict) -> None:
    stored = _copy(state)
    stored["updated_at"] = _iso()
    if principal.kind == "local":
        _save_local_json(principal, CONSENT_RECORD, stored)
        return
    if isinstance(directory, MemoryDirectory):
        _save_memory(directory, principal.user_id, stored)
        return
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        _save_hosted(directory, principal.token, principal.user_id, stored)
        return
    if directory is not None:
        _save_memory(directory, principal.user_id, stored)
        return
    raise ApiError(503, "Heart-rate consent could not be saved. Run migration 055.")


def opted_in(principal: Principal, directory) -> bool:
    return _read(principal, directory).get("streams_opt_in") is True


def cutoff() -> datetime:
    return _now() - timedelta(days=STREAM_DAYS)


def _parse_started(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def _fresh(row: dict) -> bool:
    started = _parse_started(row.get("started_at"))
    if started is None:
        return False
    return started >= cutoff()


def _memory_samples(directory, user_id: str) -> list:
    bag = _memory_bag(directory, "api_run_hr_samples")
    rows = bag.get(user_id)
    return [dict(row) for row in rows] if isinstance(rows, list) else []


def _save_memory_samples(directory, user_id: str, rows: list) -> None:
    _memory_bag(directory, "api_run_hr_samples")[user_id] = [dict(row) for row in rows]


def _memory_resting(directory, user_id: str) -> list:
    bag = _memory_bag(directory, "api_resting_hr_log")
    rows = bag.get(user_id)
    return [dict(row) for row in rows] if isinstance(rows, list) else []


def _save_memory_resting(directory, user_id: str, rows: list) -> None:
    _memory_bag(directory, "api_resting_hr_log")[user_id] = [dict(row) for row in rows]


def cleanup_runner_streams(principal: Principal, directory) -> None:
    """Drop this runner's stream rows older than 90 days. A missing table is a no-op."""
    if principal.kind == "local":
        rows = _local_json(principal, SAMPLES_RECORD, [])
        kept = [row for row in rows if isinstance(row, dict) and _fresh(row)] if isinstance(rows, list) else []
        _save_local_json(principal, SAMPLES_RECORD, kept)
        return
    if isinstance(directory, MemoryDirectory):
        kept = [row for row in _memory_samples(directory, principal.user_id) if _fresh(row)]
        _save_memory_samples(directory, principal.user_id, kept)
        return
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        try:
            client = directory._user_client(principal.token)
            client.table("run_hr_samples").delete().eq("user_id", principal.user_id).lt(
                "started_at", cutoff().isoformat()
            ).execute()
        except CloudAuthError as exc:
            raise ApiError(401, str(exc)) from exc
        except Exception as exc:
            if _missing_table(exc):
                return
            raise ApiError(503, "Heart-rate details could not be cleaned.") from exc


def read_streams(principal: Principal, directory) -> list:
    """Return this runner's streams from the last 90 days. Expired rows are unused."""
    try:
        cleanup_runner_streams(principal, directory)
        if not opted_in(principal, directory):
            return []
        if principal.kind == "local":
            rows = _local_json(principal, SAMPLES_RECORD, [])
            return [row for row in rows if isinstance(row, dict) and _fresh(row)] if isinstance(rows, list) else []
        if isinstance(directory, MemoryDirectory):
            return [row for row in _memory_samples(directory, principal.user_id) if _fresh(row)]
        if _hosted(directory) and isinstance(principal.token, str) and principal.token:
            try:
                client = directory._user_client(principal.token)
                rows = _rows(
                    client.table("run_hr_samples")
                    .select("activity_id,source,started_at,sample_count,encoding,cadence_unit,samples,created_at")
                    .eq("user_id", principal.user_id)
                    .gte("started_at", cutoff().isoformat())
                    .execute()
                )
                return rows
            except CloudAuthError as exc:
                raise ApiError(401, str(exc)) from exc
            except Exception as exc:
                if _missing_table(exc):
                    return []
                raise ApiError(503, "Heart-rate details could not be loaded.") from exc
        return []
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc


def write_stream(principal: Principal, directory, row: dict) -> None:
    """Store one stream only while opted in. Expired rows for this runner are dropped first."""
    cleanup_runner_streams(principal, directory)
    if not opted_in(principal, directory):
        raise ApiError(403, "Detailed heart-rate data is off.")
    stored = dict(row)
    stored["user_id"] = principal.user_id
    if principal.kind == "local":
        rows = _local_json(principal, SAMPLES_RECORD, [])
        kept = [item for item in rows if isinstance(item, dict) and item.get("activity_id") != stored.get("activity_id")] if isinstance(rows, list) else []
        kept.append(stored)
        _save_local_json(principal, SAMPLES_RECORD, [item for item in kept if _fresh(item)])
        return
    if isinstance(directory, MemoryDirectory):
        kept = [item for item in _memory_samples(directory, principal.user_id) if item.get("activity_id") != stored.get("activity_id")]
        kept.append(stored)
        _save_memory_samples(directory, principal.user_id, [item for item in kept if _fresh(item)])
        return
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        try:
            client = directory._user_client(principal.token)
            client.table("run_hr_samples").upsert(stored, on_conflict="user_id,activity_id").execute()
        except Exception as exc:
            if _missing_table(exc):
                return
            raise ApiError(503, "Heart-rate details could not be saved.") from exc


def _delete_samples(principal: Principal, directory, *, source: str | None = None) -> None:
    if principal.kind == "local":
        if source is None:
            _save_local_json(principal, SAMPLES_RECORD, [])
            return
        rows = _local_json(principal, SAMPLES_RECORD, [])
        kept = [row for row in rows if isinstance(row, dict) and row.get("source") != source] if isinstance(rows, list) else []
        _save_local_json(principal, SAMPLES_RECORD, kept)
        return
    if isinstance(directory, MemoryDirectory):
        if source is None:
            _save_memory_samples(directory, principal.user_id, [])
            return
        kept = [row for row in _memory_samples(directory, principal.user_id) if row.get("source") != source]
        _save_memory_samples(directory, principal.user_id, kept)
        return
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        try:
            client = directory._user_client(principal.token)
            query = client.table("run_hr_samples").delete().eq("user_id", principal.user_id)
            if source:
                query = query.eq("source", source)
            query.execute()
        except Exception as exc:
            if _missing_table(exc):
                return
            raise ApiError(503, "Heart-rate details could not be deleted.") from exc


def _delete_resting(principal: Principal, directory) -> None:
    if principal.kind == "local":
        _save_local_json(principal, RESTING_RECORD, [])
        return
    if isinstance(directory, MemoryDirectory):
        _save_memory_resting(directory, principal.user_id, [])
        return
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        try:
            client = directory._user_client(principal.token)
            client.table("resting_hr_log").delete().eq("user_id", principal.user_id).execute()
        except Exception as exc:
            if _missing_table(exc):
                return
            raise ApiError(503, "Heart-rate details could not be deleted.") from exc


def delete_hr_data(principal: Principal, directory) -> dict:
    """Drop streams and resting history, and turn the opt-in off. Zones stay."""
    _delete_samples(principal, directory)
    _delete_resting(principal, directory)
    state = _read(principal, directory)
    state["streams_opt_in"] = False
    state["opt_in_at"] = None
    state["opt_in_version"] = None
    _write(principal, directory, state)
    return consent_payload(principal, directory)


def delete_intervals_streams(principal: Principal, directory) -> None:
    _delete_samples(principal, directory, source="intervals")


def set_opt_in(principal: Principal, directory, opted: bool) -> dict:
    if opted:
        state = _read(principal, directory)
        state["streams_opt_in"] = True
        state["opt_in_at"] = _iso()
        state["opt_in_version"] = OPT_IN_VERSION
        _write(principal, directory, state)
        cleanup_runner_streams(principal, directory)
        return consent_payload(principal, directory)
    return delete_hr_data(principal, directory)


def consent_payload(principal: Principal, directory) -> dict:
    cleanup_runner_streams(principal, directory)
    state = _read(principal, directory)
    no_monitor = False
    try:
        profile = load_profile(principal, directory)
        no_monitor = profile.get("no_monitor") is True
    except ApiError:
        no_monitor = False
    return {
        "streams_opt_in": state.get("streams_opt_in") is True,
        "opt_in_at": state.get("opt_in_at"),
        "opt_in_version": state.get("opt_in_version"),
        "no_monitor": no_monitor,
        "retention_days": STREAM_DAYS,
    }


def read_resting(principal: Principal, directory) -> list:
    """This runner's resting history. Empty when the opt-in is off or the table is missing."""
    try:
        if not opted_in(principal, directory):
            return []
        if principal.kind == "local":
            rows = _local_json(principal, RESTING_RECORD, [])
            return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
        if isinstance(directory, MemoryDirectory):
            return _memory_resting(directory, principal.user_id)
        if _hosted(directory) and isinstance(principal.token, str) and principal.token:
            try:
                client = directory._user_client(principal.token)
                return _rows(
                    client.table("resting_hr_log")
                    .select("day,resting_hr,source,created_at")
                    .eq("user_id", principal.user_id)
                    .order("day")
                    .execute()
                )
            except CloudAuthError as exc:
                raise ApiError(401, str(exc)) from exc
            except Exception as exc:
                if _missing_table(exc):
                    return []
                raise ApiError(503, "Heart-rate details could not be loaded.") from exc
        return []
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc


def save_resting(principal: Principal, directory, *, day: str, resting_hr: object) -> dict:
    """One resting value per day, and only while detailed heart-rate data is on.

    The Karvonen resting anchor is a different field and is left as stored.
    """
    from engines.hr_hints import resting_bpm

    on = _resting_day(day)
    if on is None:
        raise ApiError(400, "Enter a day like 2026-12-21.")
    if not opted_in(principal, directory):
        return {"saved": False, "history_written": False, "day": on, "resting_hr": None}
    bpm = resting_bpm(resting_hr)
    if bpm is None:
        raise ApiError(400, "Enter a resting heart rate between 30 and 100.")
    row = {"user_id": principal.user_id, "day": on, "resting_hr": bpm, "source": "manual", "created_at": _iso()}
    if principal.kind == "local":
        rows = _local_json(principal, RESTING_RECORD, [])
        kept = [item for item in rows if isinstance(item, dict) and str(item.get("day")) != on] if isinstance(rows, list) else []
        kept.append(row)
        _save_local_json(principal, RESTING_RECORD, kept)
        return {"saved": True, "history_written": True, "day": on, "resting_hr": bpm}
    if isinstance(directory, MemoryDirectory):
        kept = [item for item in _memory_resting(directory, principal.user_id) if str(item.get("day")) != on]
        kept.append(row)
        _save_memory_resting(directory, principal.user_id, kept)
        return {"saved": True, "history_written": True, "day": on, "resting_hr": bpm}
    if _hosted(directory) and isinstance(principal.token, str) and principal.token:
        try:
            client = directory._user_client(principal.token)
            stored = {"user_id": principal.user_id, "day": on, "resting_hr": bpm, "source": "manual"}
            client.table("resting_hr_log").upsert(stored, on_conflict="user_id,day").execute()
        except Exception as exc:
            if _missing_table(exc):
                return {"saved": False, "history_written": False, "day": on, "resting_hr": None}
            raise ApiError(503, "Heart-rate details could not be saved.") from exc
        return {"saved": True, "history_written": True, "day": on, "resting_hr": bpm}
    return {"saved": False, "history_written": False, "day": on, "resting_hr": None}


def _resting_day(value: object) -> str | None:
    if not isinstance(value, str) or len(value.strip()) < 10:
        return None
    text = value.strip()[:10]
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return None
    if text[4] != "-" or text[7] != "-":
        return None
    return text


def seed_stream_for_tests(directory, user_id: str, row: dict) -> None:
    """MemoryDirectory helper. Tests only. Fake rows."""
    if not isinstance(directory, MemoryDirectory):
        return
    rows = _memory_samples(directory, user_id)
    rows.append(dict(row))
    _save_memory_samples(directory, user_id, rows)


def seed_resting_for_tests(directory, user_id: str, row: dict) -> None:
    if not isinstance(directory, MemoryDirectory):
        return
    rows = _memory_resting(directory, user_id)
    rows.append(dict(row))
    _save_memory_resting(directory, user_id, rows)
