# activity_merge.py — merge stored runs and rio manual runs onto the season list.

"""Source-neutral merge. Stored activity rows stay readable until a later drop.

A rio manual run keeps source rio. An already-stored imported run keeps
source strava. This module does not sync, connect, or write tokens.
"""

from __future__ import annotations

from services.season_commit import apply_activity_marks, manual_rep_times
from ui.activity_match import match_runs
from ui.garmin_attribution import keep_garmin_fields
from ui.result import goal_seconds
from ui.stored_runs import MemoryStoredRuns, stored_strava, to_stored_activity

_MEMORY_KEY = "memory-service"


def _memory(app) -> MemoryStoredRuns:
    store = getattr(app.state, "memory_strava", None)
    if not isinstance(store, MemoryStoredRuns):
        store = MemoryStoredRuns()
        app.state.memory_strava = store
    return store


def _memory_key(app) -> str:
    found = getattr(app.state, "strava_service_key", None)
    if isinstance(found, str) and found:
        return found
    return _MEMORY_KEY


def stored_backend(app, principal):
    """Stored-row reader, and the key that may read hosted rows.

    A hosted Supabase directory uses the service role. Anything else uses
    the process memory stand-in. Tests never build a Supabase client here.
    Tokens are not read.
    """
    from ui.cloud_store import SupabaseDirectory

    directory = getattr(app.state, "directory", None)
    if (
        isinstance(directory, SupabaseDirectory)
        and principal.kind == "hosted"
        and isinstance(principal.token, str)
        and principal.token
        and directory.service_key
    ):
        from ui.stored_runs import HostedStoredRuns

        store = HostedStoredRuns(
            directory.url,
            directory.anon_key,
            directory.service_key,
            principal.token,
        )
        return store, directory.service_key
    return _memory(app), _memory_key(app)


def streams_for(app, principal) -> dict:
    """Stored heart-rate samples for this athlete. A missing table is an empty set."""
    try:
        store, _key = stored_backend(app, principal)
        if hasattr(store, "get_streams"):
            found = store.get_streams(principal.user_id)
            return found if isinstance(found, dict) else {}
    except Exception:
        return {}
    return {}


def _by_id(rows: object) -> tuple[list[str], dict[str, dict]]:
    order: list[str] = []
    found: dict[str, dict] = {}
    if not isinstance(rows, list):
        return order, found
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        ident = str(row["id"])
        if ident not in found:
            order.append(ident)
        found[ident] = row
    return order, found


def merge_sources(existing: object, incoming: list) -> list:
    """One row per id. The incoming row replaces that id and keeps its source.

    A rio manual run and a Strava import share this merge. Neither source
    rewrites the other's id.
    """
    order, found = _by_id(existing)
    for row in incoming or []:
        if not isinstance(row, dict):
            continue
        ident = str(row.get("id") or "")
        if not ident:
            continue
        if ident not in found:
            order.append(ident)
        found[ident] = row
    return [found[ident] for ident in order]


def merge_strava(existing: object, runs: list) -> list:
    """Imported runs replace the same id. Older runs, including a manual run, stay."""
    prepared = []
    for run in runs:
        if not isinstance(run, dict):
            continue
        activity = to_stored_activity(run)
        if activity.get("id"):
            prepared.append(activity)
    return merge_sources(existing, prepared)


def drop_strava(existing: object) -> list:
    rows = existing if isinstance(existing, list) else []
    return [row for row in rows if not stored_strava(row)]


def _stored_runs(app, principal) -> list[dict]:
    store, key = stored_backend(app, principal)
    try:
        rows = store.get_activities(principal.user_id, key)
    except Exception:
        return []
    found = []
    for row in rows or []:
        if isinstance(row, dict) and row.get("id"):
            found.append(to_stored_activity(row))
    return found


def _meters(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number <= 0:
        return None
    return number


def _owned_manual(row: dict) -> bool:
    if row.get("source") == "rio":
        return True
    ident = row.get("id")
    return isinstance(ident, str) and ident.startswith("rio-")


def _load_manual(principal, directory) -> list | None:
    """Rio runs, or None when the store could not be read. An empty log is []."""
    from api.errors import ApiError
    from api.manual_store import load_rows
    from ui.accounts import AccountError
    from ui.cloud_store import CloudAuthError

    try:
        rows = load_rows(principal, directory)
    except (ApiError, AccountError, CloudAuthError):
        return None
    return rows if isinstance(rows, list) else []


def _without_stale_manual(existing: object, live: list) -> list:
    """Drop a rio row the runner deleted. Strava rows stay for disconnect to remove."""
    ids = set()
    for row in live:
        if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"]:
            ids.add(row["id"])
    kept = []
    for row in existing or []:
        if isinstance(row, dict) and _owned_manual(row) and str(row.get("id") or "") not in ids:
            continue
        kept.append(row)
    return kept


def manual_activity_rows(rows: list, sessions: object) -> list:
    """Activity-list shape for rio-owned runs, matched to the planned date.

    Source stays rio. Reason code activity_manual_run. WORK meters are the
    distance the runner entered. Rep times are the laps the runner typed.
    """
    prepared = []
    for run in rows or []:
        if not isinstance(run, dict):
            continue
        ident = run.get("id")
        day = run.get("date")
        if not isinstance(ident, str) or not ident.strip() or not isinstance(day, str) or not day:
            continue
        distance = _meters(run.get("distance_m"))
        if distance is None:
            distance = _meters(run.get("distance"))
        heart = run.get("average_hr")
        if heart is None:
            heart = run.get("heart_rate")
        moving = run.get("moving_seconds")
        if moving is None:
            moving = run.get("elapsed_seconds")
        row = {
            "id": ident.strip(),
            "date": day,
            "name": run.get("name") or "Run",
            "matched": False,
            "work_m": distance,
            "distance": distance,
            "start": str(run.get("start_local") or run.get("start") or ""),
            "reps": manual_rep_times(run),
            "source": "rio",
            "reason_codes": ["activity_manual_run"],
            "template_id": "",
            "elapsed_seconds": run.get("elapsed_seconds"),
            "moving_seconds": moving,
        }
        if isinstance(heart, (int, float)) and not isinstance(heart, bool):
            row["heart_rate"] = heart
        version = run.get("ontology_version")
        if isinstance(version, str) and version.strip():
            row["ontology_version"] = version.strip()
        prepared.append(row)
    return match_runs(prepared, sessions)


def attach_activities(app, principal, season) -> None:
    """The season list. Stored Strava runs and rio manual runs merge by id.

    The same id keeps one row. A manual run keeps source rio. A Strava run
    keeps source strava. Disconnect drops only the Strava rows.
    """
    sessions = season.plan.get("sessions") if isinstance(getattr(season, "plan", None), dict) else []
    manual = _load_manual(principal, getattr(app.state, "directory", None))
    existing = season.activities
    if manual is not None:
        existing = _without_stale_manual(existing, manual)
    order, found = _by_id(existing)
    for row in _stored_runs(app, principal):
        ident = str(row.get("id") or "")
        if not ident:
            continue
        row = keep_garmin_fields(found.get(ident), row)
        if ident not in found:
            order.append(ident)
        found[ident] = row
    if manual is not None:
        for row in manual_activity_rows(manual, sessions):
            ident = str(row.get("id") or "")
            if not ident:
                continue
            if ident not in found:
                order.append(ident)
            found[ident] = row
    season.activities = [found[ident] for ident in order]


def commit_manual_marks(app, principal, directory, today) -> None:
    """Match the open season's rio runs and mark a quality week that has reps.

    The run is already stored. No open season means there is nothing to mark.
    """
    from api.errors import ApiError
    from api.season_service import open_season

    try:
        season = open_season(principal, directory, today)
    except ApiError as exc:
        if getattr(exc, "status", None) == 404:
            return
        raise
    attach_activities(app, principal, season)
    before = season.actuals
    outcome = _apply(season, season.activities)
    if _keep(season, outcome) or season.actuals is not before:
        _save_season(principal, directory, season)


def _apply(season, activities: list):
    from api.screens import _pace_logs

    return apply_activity_marks(
        season.plan,
        activities,
        season.actuals,
        goal_seconds(season.inputs[2]),
        season.bases,
        season.marks,
        current=season.inputs[0],
        goal_mark=season.inputs[2],
        logs=_pace_logs(season),
    )


def _keep(season, outcome) -> bool:
    """Store a mark when one was applied. An unconfirmed fill is stored either way.

    True only when the plan changed. A fill alone leaves committed false.
    """
    if not outcome.applied:
        _remember_unconfirmed(season, outcome)
    if outcome.notice or not outcome.applied or outcome.plan is None or outcome.marks is None:
        return False
    season.plan = outcome.plan
    season.marks = {int(week): mark for week, mark in outcome.marks.items()}
    if isinstance(outcome.actuals, dict):
        season.actuals = outcome.actuals
    return True


def _remember_unconfirmed(season, outcome) -> None:
    """Keep Strava-filled rows that are waiting on Confirm. The plan stays."""
    rows = getattr(outcome, "actuals", None)
    if not isinstance(rows, dict):
        return
    if not any(isinstance(row, dict) and row.get("unconfirmed") is True for row in rows.values()):
        return
    season.actuals = rows


def _save_season(principal, directory, season) -> None:
    from api.season_service import _refresh_digest, _save

    previous = season.digest
    _refresh_digest(season)
    _save(principal, directory, season, previous)
