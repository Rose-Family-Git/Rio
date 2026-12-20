# hr_ingest.py — store opt-in HR streams from Intervals, FIT, and TCX.

"""Fetch or parse a stream only when hr_data_consent.streams_opt_in is true.

A missing run_hr_samples table, a 403, a spent budget, or a parse miss
never fails the sync or the upload. Summary average and max HR stay.
"""

from __future__ import annotations

from datetime import datetime, timezone

from api.hr_consent import STREAM_DAYS, cutoff, opted_in
from api.identity import Principal
from engines.hr_stream import (
    ENCODING,
    fit_cadence_spm,
    intervals_streams,
    normalize_record,
    pack_samples,
    unpack_samples,
    zone_payload,
)
from ui.cloud_store import MemoryDirectory, SupabaseDirectory

STATUS_STORED = "stored"
STATUS_NOT = "not_opted_in"
STATUS_UNAVAILABLE = "unavailable"
STATUS_NO_HR = "no_hr"
STATUS_BUDGET = "budget"
STREAM_TYPES = "time,heartrate,cadence,velocity_smooth,altitude"
FALLBACK = "No detailed heart rate for this run."


def ingest_intervals_run(
    *,
    store,
    user_id: str,
    activity: dict,
    directory=None,
    hub=None,
    principal: Principal | None = None,
) -> str:
    """One /streams call for an opted-in run with HR. Never raises into the sync."""
    try:
        return _ingest_intervals(store, user_id, activity, directory, hub, principal)
    except Exception:
        _write_status(store, user_id, _ident(activity), STATUS_UNAVAILABLE)
        return STATUS_UNAVAILABLE


def ingest_upload_records(
    *,
    store,
    user_id: str,
    rows: list,
    records: dict,
    directory=None,
    principal: Principal | None = None,
) -> None:
    """Store FIT/TCX records for opted-in uploads. Never raises into the upload."""
    try:
        _ingest_uploads(store, user_id, rows, records, directory, principal)
    except Exception:
        return


def streams_from_rows(rows: list) -> dict:
    """Unpack stored rows into the parse_hr_stream shape, keyed by activity id."""
    found: dict = {}
    limit = cutoff()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        started = _started(row.get("started_at"))
        if started is None or started < limit:
            continue
        unpacked = unpack_samples(row.get("samples"))
        if unpacked is None:
            continue
        payload = zone_payload({**unpacked, "cadence_unit": row.get("cadence_unit")})
        if payload is None:
            continue
        ident = str(row.get("activity_id") or "")
        if not ident:
            continue
        found[ident] = payload
        if not ident.startswith("intervals-"):
            found["intervals-" + ident] = payload
        elif ident.startswith("intervals-"):
            found[ident[len("intervals-") :]] = payload
    return found


def opted_for(principal: Principal | None, directory, store, user_id: str) -> bool:
    if principal is not None and directory is not None:
        try:
            return opted_in(principal, directory)
        except Exception:
            return False
    return _opted_store(directory, store, user_id)


def _ingest_intervals(store, user_id, activity, directory, hub, principal) -> str:
    ident = _ident(activity)
    if not ident:
        return STATUS_UNAVAILABLE
    if not _is_run(activity):
        return STATUS_NO_HR
    if not opted_for(principal, directory, store, user_id):
        _write_status(store, user_id, ident, STATUS_NOT)
        return STATUS_NOT
    if not _has_hr(activity):
        _write_status(store, user_id, ident, STATUS_NO_HR)
        return STATUS_NO_HR
    if hub is None:
        _write_status(store, user_id, ident, STATUS_UNAVAILABLE)
        return STATUS_UNAVAILABLE
    result = None
    try:
        result = hub.call(
            store,
            user_id,
            "GET",
            "/api/v1/activity/" + ident + "/streams.json",
            query={"types": STREAM_TYPES},
        )
    except Exception:
        result = None
    if isinstance(result, dict) and result.get("refused") is True:
        _write_status(store, user_id, ident, STATUS_BUDGET)
        return STATUS_BUDGET
    if not isinstance(result, dict) or result.get("ok") is not True:
        _write_status(store, user_id, ident, STATUS_UNAVAILABLE)
        return STATUS_UNAVAILABLE
    keyed = intervals_streams(result.get("body"))
    if keyed is None:
        _write_status(store, user_id, ident, STATUS_UNAVAILABLE)
        return STATUS_UNAVAILABLE
    record = normalize_record(
        source="intervals",
        activity_id=ident,
        start_time=activity.get("start_date_local") or activity.get("started_at"),
        times=keyed.get("time") or [],
        hr=keyed.get("heartrate") or [],
        cadence=keyed.get("cadence"),
        speed=keyed.get("velocity_smooth") or keyed.get("velocity"),
        altitude=keyed.get("altitude"),
        cadence_kind="intervals",
        avg_hr=activity.get("average_heartrate") or activity.get("average_hr"),
        max_hr=activity.get("max_heartrate") or activity.get("max_hr"),
    )
    if record is None or not _any_hr(record):
        _write_status(store, user_id, ident, STATUS_NO_HR)
        return STATUS_NO_HR
    if not _store_record(principal, directory, store, user_id, record, activity):
        _write_status(store, user_id, ident, STATUS_UNAVAILABLE)
        return STATUS_UNAVAILABLE
    _write_status(store, user_id, ident, STATUS_STORED)
    return STATUS_STORED


def _ingest_uploads(store, user_id, rows, records, directory, principal) -> None:
    opted = opted_for(principal, directory, store, user_id)
    by_id = records if isinstance(records, dict) else {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        ident = str(row.get("activity_id") or row.get("id") or "")
        if ident.startswith("intervals-"):
            ident = ident[len("intervals-") :]
        if not ident:
            continue
        if not opted:
            _write_status(store, user_id, ident, STATUS_NOT)
            continue
        record = by_id.get(ident) or by_id.get(row.get("activity_id"))
        if not isinstance(record, dict):
            status = STATUS_NO_HR if row.get("average_hr") is None else STATUS_UNAVAILABLE
            _write_status(store, user_id, ident, status)
            continue
        if not _any_hr(record):
            _write_status(store, user_id, ident, STATUS_NO_HR)
            continue
        if _store_record(principal, directory, store, user_id, record, row):
            _write_status(store, user_id, ident, STATUS_STORED)
        else:
            _write_status(store, user_id, ident, STATUS_UNAVAILABLE)


def _store_record(principal, directory, store, user_id, record, activity) -> bool:
    try:
        packed = pack_samples(record)
    except ValueError:
        return False
    started = record.get("start_time") or activity.get("started_at") or activity.get("start_date_local") or ""
    row = {
        "user_id": user_id,
        "activity_id": record["activity_id"],
        "source": record["source"],
        "started_at": started if isinstance(started, str) and started else _now(),
        "sample_count": len(record.get("samples") or []),
        "encoding": ENCODING,
        "cadence_unit": record.get("cadence_unit") or "none",
        "samples": packed,
    }
    if principal is not None and directory is not None:
        try:
            from api.hr_consent import write_stream

            write_stream(principal, directory, row)
            return True
        except Exception:
            pass
    return _write_store_samples(directory, store, user_id, row)


def _write_store_samples(directory, store, user_id: str, row: dict) -> bool:
    packed = row.get("samples")
    stored = dict(row)
    if isinstance(directory, MemoryDirectory):
        bag = getattr(directory, "api_run_hr_samples", None)
        if not isinstance(bag, dict):
            bag = {}
            directory.api_run_hr_samples = bag
        rows = [item for item in bag.get(user_id, []) if isinstance(item, dict) and item.get("activity_id") != stored.get("activity_id")]
        rows.append(stored)
        bag[user_id] = rows
        return True
    client = store if store is not None else None
    if client is None and isinstance(directory, SupabaseDirectory):
        opener = getattr(directory, "_client", None)
        key = getattr(directory, "service_key", None)
        if callable(opener) and isinstance(key, str) and key.strip():
            try:
                client = opener(key.strip())
            except Exception:
                client = None
    if client is None:
        return False
    try:
        _cleanup_store(client, user_id)
        payload = dict(stored)
        if isinstance(packed, (bytes, bytearray)):
            payload["samples"] = bytes(packed)
        client.table("run_hr_samples").upsert(payload, on_conflict="user_id,activity_id").execute()
        return True
    except Exception as exc:
        text = str(exc).lower()
        if "does not exist" in text or "could not find" in text or "schema cache" in text or "pgrst" in text:
            return False
        return False


def _cleanup_store(client, user_id: str) -> None:
    try:
        client.table("run_hr_samples").delete().eq("user_id", user_id).lt("started_at", cutoff().isoformat()).execute()
    except Exception:
        return


def _opted_store(directory, store, user_id: str) -> bool:
    if isinstance(directory, MemoryDirectory):
        bag = getattr(directory, "api_hr_consent", None)
        found = bag.get(user_id) if isinstance(bag, dict) else None
        return isinstance(found, dict) and found.get("streams_opt_in") is True
    client = store
    if client is None:
        return False
    try:
        result = client.table("hr_data_consent").select("streams_opt_in").eq("user_id", user_id).execute()
    except Exception:
        return False
    data = getattr(result, "data", None)
    rows = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    for row in rows:
        if isinstance(row, dict) and row.get("streams_opt_in") is True:
            return True
    return False


def _write_status(store, user_id: str, activity_id: str, status: str) -> None:
    if store is None or not activity_id:
        return
    try:
        from ui.intervals_store import list_activities, put_activities

        rows = list_activities(store, user_id)
        current = next((row for row in rows if row.get("activity_id") == activity_id), None)
        if not isinstance(current, dict):
            return
        payload = {
            "activity_id": current.get("activity_id"),
            "name": current.get("name") or "Run",
            "sport_type": current.get("sport_type") or "Run",
            "start_local": current.get("start_local") or "",
            "confirmed": current.get("confirmed") is True,
            "reason_code": current.get("reason_code") or "activity_intervals_hub",
            "ontology_version": current.get("ontology_version") or "",
            "splits": current.get("splits"),
            "started_at": current.get("started_at") or "",
            "device_name": current.get("device_name") or "",
            "hub_source": current.get("hub_source") or "",
            "strava_stub": current.get("strava_stub") is True,
            "classification": current.get("classification"),
            "reference": current.get("reference"),
            "average_hr": current.get("average_hr"),
            "max_hr": current.get("max_hr"),
            "hr_stream_status": status,
        }
        for key in ("distance_m", "moving_seconds", "elapsed_seconds"):
            if current.get(key) is not None:
                payload[key] = current.get(key)
        put_activities(store, user_id, [payload])
    except Exception:
        return


def _has_hr(activity: dict) -> bool:
    if activity.get("has_heartrate") is True:
        return True
    types = activity.get("stream_types")
    if isinstance(types, list) and any(str(item).lower() in {"heartrate", "heart_rate", "hr"} for item in types):
        return True
    if isinstance(types, str) and "heartrate" in types.lower():
        return True
    for key in ("average_heartrate", "max_heartrate", "average_hr", "max_hr"):
        value = activity.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            return True
    if activity.get("has_heartrate") is False:
        return False
    return False


def _is_run(activity: dict) -> bool:
    sport = activity.get("type") or activity.get("sport_type") or "Run"
    if not isinstance(sport, str) or not sport.strip():
        return True
    return sport.strip().lower() in {"run", "running", "trailrun", "virtualrun"}


def _ident(activity: object) -> str:
    if not isinstance(activity, dict):
        return ""
    ident = activity.get("id") or activity.get("activity_id") or ""
    if not isinstance(ident, str):
        return ""
    text = ident.strip()
    if text.startswith("intervals-"):
        text = text[len("intervals-") :]
    return text


def _any_hr(record: dict) -> bool:
    for sample in record.get("samples") or []:
        if isinstance(sample, dict) and isinstance(sample.get("hr"), int) and sample["hr"] > 0:
            return True
    return False


def _started(value: object) -> datetime | None:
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


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# STREAM_DAYS is the HR-01 retention window. Imported so callers share it.
_ = STREAM_DAYS
_ = fit_cadence_spm
