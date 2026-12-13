# strava_flow.py — connect, callback, and sync. Tokens stay on the server.

"""The OAuth nonce is stored on the server and checked on the way back.

RIO_STRAVA_REDIRECT_URI is the callback this process puts in the authorize
URL. When it is unset, RIO_CALLBACK_BASE_URL plus /strava/callback is used,
so cutover only changes that base and the redirect registered at Strava.
When both are unset, the URL is the Streamlit callback (RIO_APP_URL + "/").

Strava HTTP is injected. Tests pass a stand-in. The default is ui.strava.
"""

from __future__ import annotations

import secrets
import time
from datetime import date, datetime, timezone

from api.errors import ApiError
from services.season_commit import apply_activity_marks, manual_rep_times
from ui.activities import NOT_CONNECTED_NOTICE
from ui.cloud_config import read_setting
from ui.result import goal_seconds
from ui.strava import (
    CLIENT_ID,
    RateGate,
    StravaError,
    StravaLimited,
    authorize_url,
    configured,
    deauthorize_quietly,
    exchange_code,
    http_get,
    http_post,
    import_training,
    make_state,
    match_runs,
    redirect_uri,
    state_matches,
    stored_strava,
    to_stored_activity,
)
from ui.garmin_attribution import keep_garmin_fields
from ui.strava_store import MemoryStrava

# Ten minutes. A callback after that has to start connect again.
OAUTH_SECONDS = 10 * 60
# Recent auto-sync waits this long before calling Strava again (N40).
RECENT_COOLDOWN_SECONDS = 5 * 60
# Reason code when a recent sync is skipped inside the cooldown.
COOLDOWN_REASON = "activity_strava_cooldown"
# The in-memory store's gate. It is not a Supabase service role key.
_MEMORY_KEY = "memory-service"
REDIRECT_ENV = "RIO_STRAVA_REDIRECT_URI"
# The public site. The callback path stays /strava/callback, so cutover is this base.
CALLBACK_BASE_ENV = "RIO_CALLBACK_BASE_URL"


def redirect_for_api() -> str:
    """The redirect this process sends to Strava.

    A full value in RIO_STRAVA_REDIRECT_URI wins. Otherwise a base in
    RIO_CALLBACK_BASE_URL becomes {base}/strava/callback. When both are unset,
    the Streamlit root stays, which is what redirect_uri() already returns.
    """
    custom = read_setting(REDIRECT_ENV).strip()
    if custom:
        return custom
    base = read_setting(CALLBACK_BASE_ENV).strip().rstrip("/")
    if base:
        return f"{base}/strava/callback"
    return redirect_uri()


def _memory(app) -> MemoryStrava:
    store = getattr(app.state, "memory_strava", None)
    if not isinstance(store, MemoryStrava):
        store = MemoryStrava()
        app.state.memory_strava = store
    return store


def _memory_key(app) -> str:
    found = getattr(app.state, "strava_service_key", None)
    if isinstance(found, str) and found:
        return found
    return _MEMORY_KEY


def _gate(app) -> RateGate:
    found = getattr(app.state, "strava_gate", None)
    if not isinstance(found, RateGate):
        found = RateGate()
        app.state.strava_gate = found
    return found


def _post_get(app):
    post = getattr(app.state, "strava_post", None) or http_post
    get = getattr(app.state, "strava_get", None) or http_get
    return post, get


class MemoryNonce:
    """One outstanding connect per athlete, on this process."""

    def __init__(self, app) -> None:
        self.app = app

    def _bag(self) -> dict:
        bag = getattr(self.app.state, "oauth_nonces", None)
        if not isinstance(bag, dict):
            bag = {}
            self.app.state.oauth_nonces = bag
        return bag

    def put(self, user_id: str, nonce: str, state: str, redirect: str, expires: int) -> None:
        self._bag()[user_id] = {
            "nonce": nonce,
            "state": state,
            "redirect": redirect,
            "expires": expires,
        }

    def peek(self, user_id: str) -> dict | None:
        row = self._bag().get(user_id)
        if not isinstance(row, dict):
            return None
        expires = row.get("expires")
        if not isinstance(expires, int) or expires < int(time.time()):
            self._bag().pop(user_id, None)
            return None
        return row

    def take(self, user_id: str) -> None:
        self._bag().pop(user_id, None)


class HostedNonce:
    """The strava_oauth row. The service role is the only writer."""

    def __init__(self, directory) -> None:
        self.directory = directory

    def _table(self):
        client = self.directory._client(self.directory.service_key)
        return client.table("strava_oauth")

    def put(self, user_id: str, nonce: str, state: str, redirect: str, expires: int) -> None:
        when = datetime.fromtimestamp(expires, timezone.utc).isoformat()
        try:
            self._table().upsert(
                {
                    "user_id": user_id,
                    "nonce": nonce,
                    "state": state,
                    "redirect_uri": redirect,
                    "expires_at": when,
                },
                on_conflict="user_id",
            ).execute()
        except Exception as exc:
            raise ApiError(503, "Strava sign-in could not be saved. Run migration 010.") from exc

    def peek(self, user_id: str) -> dict | None:
        try:
            found = self._table().select("nonce,state,redirect_uri,expires_at").eq("user_id", user_id).limit(1).execute()
        except Exception as exc:
            raise ApiError(503, "Strava sign-in could not be saved. Run migration 010.") from exc
        rows = getattr(found, "data", None) or []
        if not rows or not isinstance(rows[0], dict):
            return None
        row = rows[0]
        expires = _expires_epoch(row.get("expires_at"))
        if expires is None or expires < int(time.time()):
            self.take(user_id)
            return None
        return {
            "nonce": row.get("nonce") or "",
            "state": row.get("state") or "",
            "redirect": row.get("redirect_uri") or "",
            "expires": expires,
        }

    def take(self, user_id: str) -> None:
        try:
            self._table().delete().eq("user_id", user_id).execute()
        except Exception:
            return


def _expires_epoch(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value:
        text = value.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp())
    return None


def streams_for(app, principal) -> dict:
    """Stored heart-rate samples for this athlete. A missing table is an empty set."""
    try:
        store, _key, _nonce = _backend(app, principal)
        if hasattr(store, "get_streams"):
            found = store.get_streams(principal.user_id)
            return found if isinstance(found, dict) else {}
    except Exception:
        return {}
    return {}


def _backend(app, principal):
    """Token store, the key that may read tokens, and the nonce store.

    A hosted Supabase directory uses the service role. Anything else uses
    the process memory stand-in. Tests never build a Supabase client here.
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
        from ui.strava_store import SupabaseStrava

        store = SupabaseStrava(
            directory.url,
            directory.anon_key,
            directory.service_key,
            principal.token,
        )
        return store, directory.service_key, HostedNonce(directory)
    return _memory(app), _memory_key(app), MemoryNonce(app)


def _token(store, user_id: str, service_key: str) -> dict | None:
    try:
        found = store.get_token(user_id, service_key)
    except Exception:
        return None
    if isinstance(found, dict) and found.get("access_token"):
        return found
    return None


def _public_status(token: dict | None) -> dict:
    connected = isinstance(token, dict)
    return {
        "configured": configured(),
        "connected": connected,
        "athlete_name": str(token.get("athlete_name") or "") if connected else "",
        "last_sync_at": token.get("last_sync_at") if connected else None,
        "redirect_uri": redirect_for_api() if configured() else "",
    }


def status(app, principal) -> dict:
    store, key, _nonce = _backend(app, principal)
    token = _token(store, principal.user_id, key) if configured() else None
    body = _public_status(token)
    if body["connected"]:
        try:
            rows = store.get_activities(principal.user_id, key)
        except Exception:
            rows = None
        if isinstance(rows, list):
            body["count"] = len(rows)
    return body


def connect(app, principal) -> dict:
    """Mint a nonce, store it, and return the authorize URL. Not the nonce."""
    if not configured():
        raise ApiError(503, "Strava is not set up on this server yet.")
    store, key, nonces = _backend(app, principal)
    if _token(store, principal.user_id, key) is not None:
        raise ApiError(409, "Strava is already connected.")
    nonce = secrets.token_urlsafe(18)
    state = make_state(principal.user_id, nonce)
    redirect = redirect_for_api()
    expires = int(time.time()) + OAUTH_SECONDS
    nonces.put(principal.user_id, nonce, state, redirect, expires)
    url = authorize_url(read_setting(CLIENT_ID), redirect, state)
    return {"url": url, "redirect_uri": redirect}


def finish_callback(app, principal, code: object, state: object) -> dict:
    """Exchange the code only when the stored nonce matches this athlete."""
    if not isinstance(code, str) or not code.strip() or len(code) > 512 or any(ch.isspace() for ch in code):
        raise ApiError(400, "Strava could not be connected.")
    if not isinstance(state, str) or not state.startswith("strava:"):
        raise ApiError(400, "Strava could not be connected.")
    if not configured():
        raise ApiError(503, "Strava is not set up on this server yet.")
    store, key, nonces = _backend(app, principal)
    saved = nonces.peek(principal.user_id)
    nonce = saved.get("nonce") if isinstance(saved, dict) else ""
    if not isinstance(nonce, str) or not nonce:
        raise ApiError(400, "Strava could not be connected.")
    if not state_matches(state, principal.user_id, nonce):
        raise ApiError(400, "Strava could not be connected.")
    redirect = saved.get("redirect") if isinstance(saved, dict) else ""
    if redirect and redirect != redirect_for_api():
        raise ApiError(400, "Strava could not be connected.")
    nonces.take(principal.user_id)
    post, _get = _post_get(app)
    try:
        token = exchange_code(code.strip(), post)
    except StravaError as exc:
        raise ApiError(400, str(exc)) from exc
    try:
        store.put_token(principal.user_id, token, key)
    except Exception as exc:
        raise ApiError(400, "Strava could not be saved.") from exc
    return {"connected": True, "athlete_name": str(token.get("athlete_name") or "")}


def disconnect(app, principal) -> dict:
    """Revoke the token, then delete this athlete's token and imported runs."""
    store, key, nonces = _backend(app, principal)
    token = _token(store, principal.user_id, key)
    access = token.get("access_token") if isinstance(token, dict) else None
    post, _get = _post_get(app)
    deauthorize_quietly(access, post)
    try:
        store.delete_user(principal.user_id, key)
    except Exception as exc:
        raise ApiError(400, "Strava could not be disconnected.") from exc
    nonces.take(principal.user_id)
    return {"connected": False}


def revoke_connection(app, principal) -> None:
    """Deauthorize before the account rows are deleted. A failure does not stop that delete."""
    try:
        store, key, _nonce = _backend(app, principal)
        token = _token(store, principal.user_id, key)
        access = token.get("access_token") if isinstance(token, dict) else None
        post, _get = _post_get(app)
        deauthorize_quietly(access, post)
    except Exception:
        return


def purge_connection(app, principal) -> None:
    """Delete this athlete's Strava token, imported runs, and connect nonce.

    Account deletion still removes the profile when this step fails. The
    token is read by revoke_connection first, so this must run after that.
    """
    try:
        store, key, nonces = _backend(app, principal)
        store.delete_user(principal.user_id, key)
        nonces.take(principal.user_id)
    except Exception:
        return


def _season_start(sessions: object) -> int | None:
    from datetime import date as date_cls

    days = []
    if not isinstance(sessions, list):
        return None
    for session in sessions:
        if not isinstance(session, dict):
            continue
        text = session.get("date")
        if not isinstance(text, str):
            continue
        try:
            days.append(date_cls.fromisoformat(text))
        except ValueError:
            continue
    if not days:
        return None
    start = min(days)
    return int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())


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
    store, key, _nonce = _backend(app, principal)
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


def _keep_rides(app, principal, directory, today, season, rides: list) -> None:
    """A Ride or VirtualRide on an easy day can fill that day's bike swap.

    A hand-logged ride stays. A third easy day in the week stays a run.
    A failure here does not undo the run import.
    """
    if not rides:
        return
    try:
        from api.bike_store import save_ride
        from api.heart_rate_store import training_profile
        from engines.bike import bike_zones, day_before_race, day_kind, minutes_from_seconds
        from engines.zone_time import zone_report

        heart = training_profile(principal, directory)
        zones = bike_zones(heart.get("zones")) if isinstance(heart, dict) else None
        sessions = season.plan.get("sessions") if isinstance(season.plan, dict) else []
        if not isinstance(sessions, list):
            sessions = []
        ordered = sorted(
            rides,
            key=lambda row: (str(row.get("date") or ""), str(row.get("start_local") or ""), str(row.get("id") or "")),
        )
        for ride in ordered:
            if not isinstance(ride, dict):
                continue
            day_text = str(ride.get("date") or "")[:10]
            session = next((item for item in sessions if isinstance(item, dict) and str(item.get("date") or "")[:10] == day_text), None)
            if day_kind(session) != "easy" or day_before_race(day_text, sessions):
                continue
            minutes = minutes_from_seconds(ride.get("moving_seconds"))
            if minutes is None:
                continue
            try:
                day = date.fromisoformat(day_text)
            except ValueError:
                continue
            counted = None
            stream = ride.get("hr_stream")
            if zones and isinstance(stream, dict):
                report = zone_report(stream, zones, None)
                if isinstance(report, dict) and isinstance(report.get("zones"), list):
                    counted = [0, 0, 0, 0, 0]
                    for row in report["zones"]:
                        if isinstance(row, dict) and isinstance(row.get("zone"), int) and 1 <= row["zone"] <= 5:
                            seconds = row.get("seconds")
                            if isinstance(seconds, int) and not isinstance(seconds, bool):
                                counted[row["zone"] - 1] = seconds
            distance = ride.get("distance_m")
            meters = int(distance) if isinstance(distance, (int, float)) and not isinstance(distance, bool) and distance >= 0 else None
            heart_rate = ride.get("average_hr")
            avg = int(heart_rate) if isinstance(heart_rate, int) and not isinstance(heart_rate, bool) else None
            save_ride(
                principal,
                directory,
                day,
                easy=True,
                before_race=False,
                minutes=minutes,
                distance_m=meters,
                avg_hr=avg,
                strava_id=str(ride.get("id") or ""),
                zones=counted,
            )
    except Exception:
        return


def _last_sync_epoch(value: object) -> int | None:
    """Unix seconds from a stored last_sync_at, or None when missing."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value == int(value):
        return int(value)
    if isinstance(value, str) and value:
        if value.isdigit():
            return int(value)
        text = value.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp())
    return None


def recent_sync_due(last_sync_at: object, now: int | None = None) -> bool:
    """True when a recent Strava pull is allowed (no last sync, or cooldown elapsed)."""
    last = _last_sync_epoch(last_sync_at)
    if last is None:
        return True
    clock = int(time.time()) if now is None else int(now)
    return clock - last >= RECENT_COOLDOWN_SECONDS


def sync(app, principal, directory, today, season, scope: str) -> dict:
    """Recent is the last window. Full history ignores the previous sync time.

    A recent sync inside the five-minute cooldown does not call Strava
    (reason code activity_strava_cooldown). A failed import does not write
    last_sync_at. Marks use the stored quality base, so a week already
    adapted is not adapted again.
    """
    if scope not in ("recent", "all"):
        raise ApiError(400, "Choose a recent sync or the full history.")
    store, key, _nonce = _backend(app, principal)
    token = _token(store, principal.user_id, key) if configured() else None
    notice = None
    count = 0
    imported = False
    if token is not None:
        post, get = _post_get(app)
        now = int(time.time())
        if scope == "recent" and not recent_sync_due(token.get("last_sync_at"), now):
            return {
                "synced": False,
                "scope": scope,
                "count": 0,
                "notice": None,
                "committed": False,
                "reason_code": COOLDOWN_REASON,
            }
        last = token.get("last_sync_at") if scope == "recent" else None
        last_epoch = _last_sync_epoch(last) if scope == "recent" else None
        sessions = season.plan.get("sessions") if isinstance(season.plan, dict) else []
        try:
            fresh, runs, rides = import_training(
                token,
                now=now,
                last_sync=last_epoch,
                get=get,
                post=post,
                gate=_gate(app),
                season_start=_season_start(sessions),
            )
        except StravaLimited as exc:
            raise ApiError(429, str(exc)) from exc
        except StravaError as exc:
            notice = str(exc)
            runs = []
        else:
            runs = match_runs(runs, sessions)
            fresh["last_sync_at"] = now
            fresh["athlete_name"] = fresh.get("athlete_name") or token.get("athlete_name") or ""
            try:
                store.put_activities(principal.user_id, runs)
                if hasattr(store, "put_streams"):
                    try:
                        store.put_streams(principal.user_id, runs)
                    except Exception:
                        pass
                store.put_token(principal.user_id, fresh, key)
            except Exception:
                notice = "Strava could not be saved."
            else:
                season.activities = merge_strava(season.activities, runs)
                attach_activities(app, principal, season)
                _keep_rides(app, principal, directory, today, season, rides)
                count = len(runs)
                imported = True
    else:
        notice = NOT_CONNECTED_NOTICE
        imported = False
        if imported:
            count = len(season.activities)
    changed = False
    if imported:
        outcome = _apply(season, season.activities)
        if outcome.notice:
            notice = outcome.notice
        changed = _keep(season, outcome)
        _save_season(principal, directory, season)
    payload = {
        "synced": imported,
        "scope": scope,
        "count": count,
        "notice": notice,
        "committed": changed,
    }
    codes = getattr(outcome, "reason_codes", None) if imported else None
    if isinstance(codes, list) and codes:
        payload["reason_codes"] = list(codes)
    return payload


def forget_season_runs(principal, directory, today) -> None:
    """Drop imported runs from stored seasons. The token table delete already ran.

    Saving a local season makes it the last key. That key is put back so
    disconnect does not change which season opens.
    """
    from api.errors import ApiError as _ApiError
    from api.season_service import open_season

    original = _local_last_key(principal)
    try:
        _forget_local_copies(principal)
        try:
            season = open_season(principal, directory, today)
        except _ApiError:
            return
        season.activities = drop_strava(season.activities)
        _save_season(principal, directory, season)
    finally:
        _restore_local_last(principal, original)


def _local_file(principal):
    path = principal.accounts_path
    email = principal.email
    seal = principal.seal
    if principal.kind == "hosted" or path is None or not isinstance(email, str) or not isinstance(seal, str):
        return None
    return path, email, seal


def _local_last_key(principal):
    found = _local_file(principal)
    if found is None:
        return None
    from ui.accounts import last_key

    return last_key(*found)


def _restore_local_last(principal, original) -> None:
    found = _local_file(principal)
    if found is None or not isinstance(original, str) or not original:
        return
    from ui.accounts import last_key, read_record, write_record

    if last_key(*found) == original:
        return
    body = read_record(*found, original)
    if not isinstance(body, str) or not body:
        return
    try:
        write_record(*found, original, body)
    except Exception:
        return


def _forget_local_copies(principal) -> None:
    """Imported runs live on every local season, not only the one open today."""
    found = _local_file(principal)
    if found is None:
        return
    path, email, seal = found
    from services.season_store import LocalSeasonError, load_local_season, save_local_season
    from ui.accounts import record_keys
    from ui.past_seasons import KEY_PREFIX, inputs_from_key
    from ui.plan_store import storage_key

    keys = record_keys(path, email, seal, KEY_PREFIX)
    if not isinstance(keys, list):
        return
    for key in keys:
        inputs = inputs_from_key(key)
        if inputs is None:
            continue
        try:
            marks, actuals, activities = load_local_season(path, email, seal, storage_key(inputs))
        except LocalSeasonError:
            continue
        kept = drop_strava(activities)
        if kept == activities:
            continue
        try:
            save_local_season(path, email, seal, storage_key(inputs), marks, actuals, kept)
        except Exception:
            continue
