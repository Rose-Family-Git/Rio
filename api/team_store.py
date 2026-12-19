# team_store.py — membership, consent, and coach exercise and event writes.

"""Create a team, issue one invite, join, read mine, change share, leave,
or remove an athlete. Place, change, and remove exercises and events.

Hosted calls use the signed-in Supabase key, so row level security applies.
The service role is not used. Admin sets profiles.role to coach by hand
with the service role, outside this module. Signup leaves the role athlete.

Migration 023 stores membership. Migration 024 stores the write tables.
Migration 034 adds patch, delete, decline, team-wide place, and notices.
Migration 041 stores one fixed in-app sentence for each coach-mode trigger.
An invite keeps the sha256 of an 8-character code, not the code. Join
requires adult confirmation and consent version teams/v1. Plan stays on
while the athlete is a member. Each share change writes one
team_consent_log row per toggle, the same write the membership trigger
performs. Each exercise or event write stores a coach_edit_log row. The
in-memory directory keeps those rows on api_teams.

A pending main race does not move the stored goal or the taper dates.
The athlete's accept is the write that moves them. Decline leaves the
goal where it is. These functions do not rebuild the season and do not
write a mark. A coach-picked workout locks that day. Rio sets the pace.
Unlock puts rio's session back. The mark stays what the athlete logged.
"""

from __future__ import annotations

import copy
import hashlib
import re
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from api.errors import ApiError
from api.identity import Principal
from api.insight_flow import reject_score
from engines.ledger import ONTOLOGY_VERSION, Ledger
from engines.pace import workout_times
from engines.prescribe import allowed_workouts, load_menu
from engines.season import LOCK_REASON, day_is_done, target_outcome, templates_for_phase_day
from ui.cloud_store import CloudAuthError, MemoryDirectory

CONSENT_VERSION = "teams/v1"
ATTEMPT_LIMIT = 5
_HOUR = timedelta(hours=1)
_INVITE_DAYS = 14
_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BANNED = ("score", "probability", "readiness", "readiness_score")
_SCOPES = ("plan", "results", "health")
DEFAULT_SHARE = {"plan": True, "results": True, "health": False}

REASON_ADULT = "team_adult_required"
REASON_ADULT_CONFIRMED = "team_adult_confirmed"
REASON_CONSENT = "team_consent_required"
REASON_PLAN = "team_plan_required"
REASON_ALREADY = "team_already_member"
REASON_LIMITED = "team_join_limited"
REASON_REJECTED = "team_join_rejected"
REASON_EXPIRED = "team_join_expired"
REASON_JOINED = "team_member_joined"
REASON_CREATED = "team_created"
REASON_INVITE = "team_invite_issued"
REASON_SHARE = "team_share_set"
REASON_SHARE_SAME = "team_share_unchanged"
REASON_LEFT = "team_member_left"
REASON_REMOVED = "team_member_removed"
REASON_ROLE = "team_role_required"
REASON_MISSING = "team_not_found"
REASON_MINE = "teams_mine"
REASON_EXERCISE = "coach_exercise_placed"
REASON_EXERCISE_UPDATED = "coach_exercise_updated"
REASON_EXERCISE_REMOVED = "coach_exercise_removed"
REASON_EXERCISE_LOGGED = "coach_exercise_logged"
REASON_EXERCISE_EXISTS = "coach_exercise_exists"
REASON_CANNOT_COMPLETE = "coach_cannot_complete"
REASON_TEMPLATE = "coach_template_refused"
REASON_PLAN_REQUIRED = "coach_plan_required"
REASON_DATE = "coach_date_required"
REASON_EVENT = "coach_event_placed"
REASON_EVENT_UPDATED = "coach_event_updated"
REASON_EVENT_CANCELLED = "coach_event_cancelled"
REASON_MAIN_PROPOSED = "coach_main_race_proposed"
REASON_MAIN_ACCEPTED = "coach_main_race_accepted"
REASON_MAIN_DECLINED = "coach_main_race_declined"
REASON_MAIN_PENDING = "coach_main_race_pending"
REASON_MAIN_CLOSED = "coach_main_race_closed"
REASON_NOTIFIED = "coach_athlete_notified"
REASON_KIND = "coach_event_kind"
REASON_NAME = "coach_event_name"
REASON_CLEARED = "coach_future_cleared"
REASON_LOCK = LOCK_REASON
REASON_UNLOCK = "coach_session_unlocked"
REASON_NOT_ALLOWED = "workout_not_allowed"
REASON_DONE = "day_done"
REASON_ALLOWED = "workout_allowed"
NOTICE_TEXT = {
    "coach_exercise_assigned": "Your coach assigned an exercise.",
    "coach_exercise_changed": "Your coach changed an exercise.",
    "coach_athlete_notified": "Your coach updated a race or an event.",
    "coach_session_picked": "Your coach picked a workout.",
    "coach_session_unlocked": "Your coach unlocked a day.",
    "coach_proposal_opened": "Your coach proposed a main race.",
    "coach_hard_day_missed": "An athlete missed a hard day.",
    "coach_note_added": "An athlete added a note.",
    "coach_proposal_accepted": "An athlete accepted a main race.",
    "coach_proposal_declined": "An athlete declined a main race.",
    "coach_member_left": "An athlete left the team.",
}
_TO_ATHLETE = frozenset(
    {
        "coach_exercise_assigned",
        "coach_exercise_changed",
        "coach_session_picked",
        "coach_session_unlocked",
        "coach_proposal_opened",
    }
)
_TO_COACH = frozenset(
    {
        "coach_hard_day_missed",
        "coach_note_added",
        "coach_proposal_accepted",
        "coach_proposal_declined",
        "coach_member_left",
    }
)
_PHASE_CODE = re.compile(r"^phase_([1-8])$")
_MENU = Path(__file__).resolve().parent.parent / "rio" / "templates" / "800m"
_EXERCISE_ID = re.compile(r"^[a-z0-9_]+$")
_RACE_TEMPLATE = "rr_800_r0_x1"


def _stamp(moment: datetime | None = None) -> str:
    current = moment or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc).replace(microsecond=0)
    return current.isoformat().replace("+00:00", "Z")


def _moment(value: object) -> datetime | None:
    if isinstance(value, datetime):
        current = value
    elif isinstance(value, str) and value.strip():
        try:
            current = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _share_copy(share: object) -> dict:
    raw = share if isinstance(share, dict) else {}
    return {key: raw.get(key) is True for key in _SCOPES}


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


def _require_hosted(principal: Principal) -> str:
    token = principal.token
    if principal.kind != "hosted" or not isinstance(token, str) or not token:
        raise ApiError(403, "Only a coach can do that.", reason_code=REASON_ROLE)
    return token


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _hosted(directory) -> bool:
    return (
        directory is not None
        and not isinstance(directory, MemoryDirectory)
        and hasattr(directory, "_user_client")
    )


def _missing_table(exc: BaseException) -> bool:
    code = str(getattr(exc, "code", "") or "")
    if code in {"42P01", "PGRST205", "42883"}:
        return True
    text = " ".join(
        [
            str(exc),
            str(getattr(exc, "message", "") or ""),
            str(getattr(exc, "details", "") or ""),
        ]
    ).lower()
    if "team" not in text and "023" not in text:
        return False
    return (
        "does not exist" in text
        or "schema cache" in text
        or "could not find" in text
        or "undefined function" in text
    )


def _store_error(exc: BaseException, *, writing: bool) -> ApiError:
    text = str(exc).lower()
    if "not allowed" in text:
        return ApiError(403, "Only a coach can do that.", reason_code=REASON_ROLE)
    if _missing_table(exc):
        message = "Teams could not be saved. Run migration 023." if writing else "Teams could not be loaded. Run migration 023."
        return ApiError(503, message)
    message = "Teams could not be saved. Run migration 023." if writing else "Teams could not be loaded. Run migration 023."
    return ApiError(503, message)


def _client(directory, token: str):
    try:
        client = directory._user_client(token)
        user_id = directory._token_user(client, token)
    except CloudAuthError:
        raise
    except Exception as exc:
        raise _store_error(exc, writing=False) from exc
    if not isinstance(user_id, str) or not user_id:
        raise ApiError(401, "Sign in again.")
    return client, user_id


def _user_id(principal: Principal, directory, token: str) -> str:
    if _hosted(directory):
        _client_unused, user_id = _client(directory, token)
        return user_id
    try:
        return directory.user_id(token)
    except CloudAuthError as exc:
        raise ApiError(401, "Sign in again.") from exc


def _blank_bag() -> dict:
    return {
        "teams": [],
        "members": [],
        "invites": [],
        "consent": [],
        "attempts": [],
        "exercises": [],
        "logs": [],
        "events": [],
        "notices": [],
        "edits": [],
        "locks": [],
    }


def _bag(directory) -> dict:
    found = getattr(directory, "api_teams", None)
    if not isinstance(found, dict):
        found = _blank_bag()
        directory.api_teams = found
    for key, value in _blank_bag().items():
        if not isinstance(found.get(key), list):
            found[key] = value
    return found


def _select(client, table: str, columns: str, filters: list[tuple[str, str]]) -> list:
    try:
        query = client.table(table).select(columns)
        for key, value in filters:
            query = query.eq(key, value)
        return _rows(query.execute())
    except CloudAuthError:
        raise
    except Exception as exc:
        raise _store_error(exc, writing=False) from exc


def _insert(client, table: str, payload: dict) -> list:
    try:
        return _rows(client.table(table).insert(payload).execute())
    except CloudAuthError:
        raise
    except Exception as exc:
        raise _store_error(exc, writing=True) from exc


def _update(client, table: str, payload: dict, filters: list[tuple[str, str]]) -> list:
    try:
        query = client.table(table).update(payload)
        for key, value in filters:
            query = query.eq(key, value)
        return _rows(query.execute())
    except CloudAuthError:
        raise
    except Exception as exc:
        raise _store_error(exc, writing=True) from exc


def _rpc(client, name: str, args: dict):
    try:
        return client.rpc(name, args).execute()
    except CloudAuthError:
        raise
    except Exception as exc:
        raise _store_error(exc, writing=True) from exc


def _rpc_value(result) -> object:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return data[0] if data else None
    return data


def _code_hash(code: object) -> str | None:
    if not isinstance(code, str) or len(code) != 8:
        return None
    if any(char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789" for char in code):
        return None
    return hashlib.sha256(code.encode()).hexdigest()


def _new_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))


def _team_id_ok(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip().lower()
    try:
        parsed = uuid.UUID(text)
    except ValueError:
        return ""
    if str(parsed) != text:
        return ""
    return text


def _athlete_id_ok(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > 128:
        return ""
    if any(char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-" for char in text):
        return ""
    return text


def _scope_patch(raw: object) -> dict | None:
    """Booleans for the scopes the body sent. None when share was omitted."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ApiError(400, "Share is plan, results, and health.")
    cleaned: dict = {}
    for key, value in raw.items():
        if key not in _SCOPES or not isinstance(value, bool):
            raise ApiError(400, "Share is plan, results, and health.")
        cleaned[key] = value
    return cleaned


def _within_hour(stamp: object, now: datetime) -> bool:
    moment = _moment(stamp)
    if moment is None:
        return False
    return moment > now - _HOUR


def _log(bag: dict, team_id: str, user_id: str, actor_id: str, reason: str, share: dict | None) -> None:
    bag["consent"].append(
        {
            "id": str(uuid.uuid4()),
            "team_id": team_id,
            "user_id": user_id,
            "actor_id": actor_id,
            "reason_code": reason,
            "share": None if share is None else _share_copy(share),
            "created_at": _stamp(),
        }
    )


def _attempt(bag: dict, user_id: str, outcome: str, reason: str, team_id: str | None) -> None:
    bag["attempts"].append(
        {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "team_id": team_id,
            "outcome": outcome,
            "reason_code": reason,
            "created_at": _stamp(),
        }
    )


def _display_name(directory, user_id: str) -> str:
    users = getattr(directory, "users", None)
    if not isinstance(users, dict):
        return ""
    user = users.get(user_id)
    if not isinstance(user, dict):
        return ""
    name = user.get("display_name")
    return name if isinstance(name, str) else ""


def _coach_teams(bag: dict, user_id: str) -> list:
    return [row for row in bag["teams"] if row.get("coach_id") == user_id]


def _active_members(bag: dict, user_id: str) -> list:
    return [
        row
        for row in bag["members"]
        if row.get("athlete_id") == user_id and row.get("status") == "active"
    ]


def _pair(bag: dict, team_id: str, athlete_id: str) -> dict | None:
    for row in bag["members"]:
        if row.get("team_id") == team_id and row.get("athlete_id") == athlete_id:
            return row
    return None


def _memory_attempts(directory, user_id: str, now: datetime) -> list:
    if not isinstance(getattr(directory, "api_teams", None), dict):
        return []
    return [
        row
        for row in _bag(directory)["attempts"]
        if row.get("user_id") == user_id and _within_hour(row.get("created_at"), now)
    ]


def _hosted_attempts(directory, token: str, user_id: str, now: datetime) -> list:
    client, _owner = _client(directory, token)
    rows = _select(client, "team_join_attempts", "created_at,reason_code,team_id", [("user_id", user_id)])
    return [row for row in rows if _within_hour(row.get("created_at"), now)]


def _attempt_rows(directory, token: str, user_id: str, now: datetime) -> list:
    if _hosted(directory):
        return _hosted_attempts(directory, token, user_id, now)
    return _memory_attempts(directory, user_id, now)


def _memory_active(directory, user_id: str) -> list:
    if not isinstance(getattr(directory, "api_teams", None), dict):
        return []
    return _active_members(_bag(directory), user_id)


def _hosted_active(directory, token: str, user_id: str) -> list:
    client, _owner = _client(directory, token)
    rows = _select(
        client,
        "team_members",
        "team_id,athlete_id,share,status",
        [("athlete_id", user_id), ("status", "active")],
    )
    return [row for row in rows if row.get("status") == "active"]


def _active(directory, token: str, user_id: str) -> list:
    if _hosted(directory):
        return _hosted_active(directory, token, user_id)
    return _memory_active(directory, user_id)


def _require_coach(principal: Principal) -> None:
    if principal.role != "coach":
        raise ApiError(403, "Only a coach can do that.", reason_code=REASON_ROLE)


def _require_adult(adult: object) -> None:
    if adult is not True:
        raise ApiError(422, "Confirm you are 18 or older.", reason_code=REASON_ADULT)


def _mine_body(
    teams: list,
    membership: dict | None,
    proposals: list | None = None,
    changes: list | None = None,
    notices: list | None = None,
) -> dict:
    return {
        "teams": teams,
        "membership": membership,
        "proposals": proposals or [],
        "changes": changes or [],
        "notices": notices or [],
        "reason_code": REASON_MINE,
    }


def _membership_body(row: dict, coach_id: str, coach_name: str = "") -> dict:
    return {
        "team_id": row.get("team_id") or "",
        "status": "active",
        "share": _share_copy(row.get("share")),
        "coach_id": coach_id,
        "coach_name": coach_name or "your coach",
    }


def _member_body(row: dict, name: str) -> dict:
    return {
        "athlete_id": row.get("athlete_id") or "",
        "display_name": name,
        "status": "active",
        "share": _share_copy(row.get("share")),
    }


_CHANGE_TEXT = {
    "coach_main_race_proposed": "Proposed a main-race change.",
    "coach_main_race_accepted": "Accepted a main-race change.",
    "coach_main_race_declined": "Declined a main-race change.",
    "coach_exercise_placed": "Placed an exercise.",
    "coach_exercise_updated": "Updated an exercise.",
    "coach_exercise_removed": "Removed an exercise.",
    "coach_exercise_logged": "Logged an exercise.",
    "coach_event_placed": "Placed a race or an event.",
    "coach_event_updated": "Updated a race or an event.",
    "coach_event_cancelled": "Cancelled a race or an event.",
    "coach_session_locked": "Locked a session.",
    "coach_session_unlocked": "Restored rio's session.",
    "coach_future_cleared": "Cleared a later change.",
    "coach_athlete_notified": "Sent a note about a race or an event.",
    "team_member_removed": "Removed you from the team.",
}


def _proposal_from(row: dict) -> dict | None:
    if row.get("is_main") is not True or row.get("status") != "pending":
        return None
    name = row.get("name") if isinstance(row.get("name"), str) else ""
    day = str(row.get("event_on") or "")[:10]
    summary = f"Main race {name} on {day}." if name and day else "Main-race change."
    return {
        "id": str(row.get("id") or ""),
        "kind": "main_race",
        "status": "pending",
        "summary": summary,
        "reason_code": "coach_main_race_proposed",
    }


def _change_from(row: dict) -> dict | None:
    reason = row.get("reason_code")
    summary = _CHANGE_TEXT.get(reason) if isinstance(reason, str) else None
    if not summary:
        return None
    return {
        "id": str(row.get("id") or ""),
        "at": str(row.get("created_at") or ""),
        "reason_code": reason,
        "summary": summary,
    }


def _memory_proposals(bag: dict, user_id: str) -> list:
    found = []
    for row in bag.get("events") or []:
        if not isinstance(row, dict) or row.get("athlete_id") != user_id:
            continue
        item = _proposal_from(row)
        if item and item["id"]:
            found.append(item)
    return found


def _memory_changes(bag: dict, user_id: str) -> list:
    found = []
    for row in bag.get("edits") or []:
        if not isinstance(row, dict) or row.get("athlete_id") != user_id:
            continue
        item = _change_from(row)
        if item and item["id"]:
            found.append(item)
    return found


def _quiet_rows(client, table: str, columns: str, filters: list[tuple[str, str]]) -> list:
    try:
        return _select(client, table, columns, filters)
    except Exception:
        return []


def _hosted_proposals(client, user_id: str) -> list:
    rows = _quiet_rows(
        client,
        "team_events",
        "id,name,event_on,status,is_main,reason_code",
        [("athlete_id", user_id)],
    )
    found = []
    for row in rows:
        item = _proposal_from(row)
        if item and item["id"]:
            found.append(item)
    return found


def _hosted_changes(client, user_id: str) -> list:
    rows = _quiet_rows(
        client,
        "coach_edit_log",
        "id,reason_code,created_at",
        [("athlete_id", user_id)],
    )
    found = []
    for row in rows:
        item = _change_from(row)
        if item and item["id"]:
            found.append(item)
    return found


def _coach_label(client) -> str:
    try:
        data = _rpc_value(_rpc(client, "athlete_coach_name", {}))
    except Exception:
        return "your coach"
    if isinstance(data, str) and data.strip():
        return data.strip()
    return "your coach"


def mine(principal: Principal, directory) -> dict:
    """Teams this coach owns, and this athlete's active membership."""
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    if _hosted(directory):
        return _mine_hosted(directory, token, user_id, principal.role == "coach")
    return _mine_memory(directory, user_id, principal.role == "coach")


def _mine_memory(directory, user_id: str, is_coach: bool) -> dict:
    if not isinstance(getattr(directory, "api_teams", None), dict):
        return _mine_body([], None)
    bag = _bag(directory)
    teams = []
    if is_coach:
        for team in _coach_teams(bag, user_id):
            members = []
            for row in bag["members"]:
                if row.get("team_id") != team.get("id") or row.get("status") != "active":
                    continue
                members.append(_member_body(row, _display_name(directory, str(row.get("athlete_id") or ""))))
            teams.append({"team_id": team.get("id") or "", "members": members})
    membership = None
    active = _active_members(bag, user_id)
    if active:
        row = active[0]
        coach_id = ""
        for team in bag["teams"]:
            if team.get("id") == row.get("team_id"):
                coach_id = str(team.get("coach_id") or "")
                break
        membership = _membership_body(row, coach_id, _display_name(directory, coach_id))
    return _mine_body(
        teams,
        membership,
        _memory_proposals(bag, user_id),
        _memory_changes(bag, user_id),
        _memory_notices(bag, user_id),
    )


def _mine_hosted(directory, token: str, user_id: str, is_coach: bool) -> dict:
    client, _owner = _client(directory, token)
    team_rows = _select(client, "teams", "id,coach_id", [])
    member_rows = _select(client, "team_members", "team_id,athlete_id,share,status", [])
    teams = []
    if is_coach:
        for team in team_rows:
            if team.get("coach_id") != user_id or not team.get("id"):
                continue
            members = []
            for row in member_rows:
                if row.get("team_id") != team.get("id") or row.get("status") != "active":
                    continue
                name = _hosted_name(client, str(row.get("athlete_id") or ""))
                members.append(_member_body(row, name))
            teams.append({"team_id": team.get("id"), "members": members})
    membership = None
    for row in member_rows:
        if row.get("athlete_id") == user_id and row.get("status") == "active":
            coach_id = ""
            for team in team_rows:
                if team.get("id") == row.get("team_id"):
                    coach_id = str(team.get("coach_id") or "")
                    break
            membership = _membership_body(row, coach_id, _coach_label(client))
            break
    return _mine_body(
        teams,
        membership,
        _hosted_proposals(client, user_id),
        _hosted_changes(client, user_id),
        _hosted_notices(client, user_id),
    )


def _hosted_name(client, athlete_id: str) -> str:
    if not athlete_id:
        return ""
    try:
        result = _rpc(client, "coach_read_member", {"p_athlete_id": athlete_id})
    except ApiError:
        return ""
    data = _rpc_value(result)
    if isinstance(data, dict):
        name = data.get("display_name")
        return name if isinstance(name, str) else ""
    return ""


def create_team(principal: Principal, directory, payload: dict) -> dict:
    """A coach who confirms they are 18 opens one team. The role is not written."""
    _refuse(payload)
    _require_adult(payload.get("adult"))
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    if _hosted(directory):
        return _create_hosted(directory, token, user_id)
    return _create_memory(directory, user_id)


def _create_memory(directory, user_id: str) -> dict:
    bag = _bag(directory)
    team_id = str(uuid.uuid4())
    bag["teams"].append(
        {
            "id": team_id,
            "coach_id": user_id,
            "coach_adult_confirmed_at": _stamp(),
            "created_at": _stamp(),
        }
    )
    return {"team_id": team_id, "reason_code": REASON_CREATED}


def _create_hosted(directory, token: str, user_id: str) -> dict:
    client, _owner = _client(directory, token)
    rows = _insert(
        client,
        "teams",
        {"coach_id": user_id, "coach_adult_confirmed_at": _stamp()},
    )
    if not rows or not rows[0].get("id"):
        raise ApiError(503, "Teams could not be saved. Run migration 023.")
    return {"team_id": str(rows[0]["id"]), "reason_code": REASON_CREATED}


def issue_invite(principal: Principal, directory, team_id: str) -> dict:
    """One live code. The previous live code is consumed. Only the hash is stored."""
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    if not ident:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        return _invite_hosted(directory, token, ident)
    return _invite_memory(directory, user_id, ident)


def _invite_memory(directory, user_id: str, team_id: str) -> dict:
    bag = _bag(directory)
    owned = [team for team in _coach_teams(bag, user_id) if team.get("id") == team_id]
    if not owned or not owned[0].get("coach_adult_confirmed_at"):
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    code = ""
    digest = ""
    for _ in range(5):
        code = _new_code()
        digest = _code_hash(code) or ""
        if digest and all(row.get("code_hash") != digest for row in bag["invites"]):
            break
    else:
        raise ApiError(503, "Teams could not be saved. Run migration 023.")
    created = _now()
    stamp = _stamp(created)
    expires = _stamp(created + timedelta(days=_INVITE_DAYS))
    for row in bag["invites"]:
        if row.get("team_id") == team_id and row.get("consumed_at") is None:
            row["consumed_at"] = stamp
    bag["invites"].append(
        {
            "id": str(uuid.uuid4()),
            "team_id": team_id,
            "code_hash": digest,
            "created_by": user_id,
            "created_at": stamp,
            "expires_at": expires,
            "consumed_at": None,
        }
    )
    _log(bag, team_id, user_id, user_id, REASON_INVITE, None)
    return {"team_id": team_id, "code": code, "expires_at": expires, "reason_code": REASON_INVITE}


def _invite_hosted(directory, token: str, team_id: str) -> dict:
    client, _owner = _client(directory, token)
    last_error: Exception | None = None
    for _ in range(5):
        code = _new_code()
        try:
            result = client.rpc("issue_team_invite", {"p_team_id": team_id, "p_code": code}).execute()
        except CloudAuthError:
            raise
        except Exception as exc:
            text = str(exc).lower()
            if "not available" in text:
                last_error = exc
                continue
            raise _store_error(exc, writing=True) from exc
        expires = _rpc_value(result)
        if not isinstance(expires, str) or not expires:
            expires = _stamp(_now() + timedelta(days=_INVITE_DAYS))
        return {"team_id": team_id, "code": code, "expires_at": expires, "reason_code": REASON_INVITE}
    raise ApiError(503, "Teams could not be saved. Run migration 023.") from last_error


def join_team(principal: Principal, directory, payload: dict) -> dict:
    """Join with the current consent version. A failed adult check writes nothing."""
    _refuse(payload)
    token = _require_hosted(principal)
    _require_adult(payload.get("adult"))
    if payload.get("consent_version") != CONSENT_VERSION:
        raise ApiError(422, "Send the current consent version.", reason_code=REASON_CONSENT)
    share = _scope_patch(payload.get("share"))
    if isinstance(share, dict) and share.get("plan") is False:
        raise ApiError(422, "Plan stays on while you are on a team.", reason_code=REASON_PLAN)
    user_id = _user_id(principal, directory, token)
    if _active(directory, token, user_id):
        raise ApiError(409, "You are already on a team.", reason_code=REASON_ALREADY)
    now = _now()
    if len(_attempt_rows(directory, token, user_id, now)) >= ATTEMPT_LIMIT:
        raise ApiError(429, "Try again in an hour.", reason_code=REASON_LIMITED)
    if _hosted(directory):
        return _join_hosted(directory, token, user_id, payload.get("code"), share)
    return _join_memory(directory, user_id, payload.get("code"), share, now)


def _join_memory(directory, user_id: str, code: object, share: dict | None, now: datetime) -> dict:
    bag = _bag(directory)
    digest = _code_hash(code)
    found = None
    if digest:
        for row in bag["invites"]:
            if row.get("code_hash") == digest:
                found = row
                break
    if digest is None or found is None or found.get("consumed_at"):
        _attempt(bag, user_id, "rejected", REASON_REJECTED, None if found is None else found.get("team_id"))
        raise ApiError(400, "That code does not match.", reason_code=REASON_REJECTED)
    expires = _moment(found.get("expires_at"))
    if expires is None or expires <= now:
        _attempt(bag, user_id, "expired", REASON_EXPIRED, found.get("team_id"))
        raise ApiError(410, "That code has expired.", reason_code=REASON_EXPIRED)
    team = next((row for row in bag["teams"] if row.get("id") == found.get("team_id")), None)
    if team is None or team.get("coach_id") == user_id:
        _attempt(bag, user_id, "rejected", REASON_REJECTED, found.get("team_id"))
        raise ApiError(400, "That code does not match.", reason_code=REASON_REJECTED)
    team_id = str(found.get("team_id"))
    current = _place_member(bag, team_id, user_id)
    _attempt(bag, user_id, "accepted", "team_join_accepted", team_id)
    stored = _apply_share_memory(bag, current, share, user_id)
    return {"team_id": team_id, "status": "active", "share": stored, "reason_code": REASON_JOINED}


def _place_member(bag: dict, team_id: str, user_id: str) -> dict:
    stamp = _stamp()
    row = _pair(bag, team_id, user_id)
    if row is None:
        row = {
            "team_id": team_id,
            "athlete_id": user_id,
            "share": _share_copy(DEFAULT_SHARE),
            "adult_confirmed_at": stamp,
            "status": "active",
            "joined_at": stamp,
            "removed_at": None,
            "updated_at": stamp,
        }
        bag["members"].append(row)
        _log(bag, team_id, user_id, user_id, REASON_ADULT_CONFIRMED, row["share"])
        _log(bag, team_id, user_id, user_id, REASON_JOINED, row["share"])
        return row
    was = row.get("status")
    row["status"] = "active"
    row["removed_at"] = None
    row["updated_at"] = stamp
    if was != "active":
        _log(bag, team_id, user_id, user_id, REASON_ADULT_CONFIRMED, row.get("share"))
        _log(bag, team_id, user_id, user_id, REASON_JOINED, row.get("share"))
    return row


def _apply_share_memory(bag: dict, row: dict, patch: dict | None, actor_id: str) -> dict:
    current = _share_copy(row.get("share"))
    if not patch:
        return current
    changed = _changed_keys(current, patch)
    latest = dict(current)
    for key in changed:
        latest[key] = patch[key]
        stored = _share_copy(latest)
        row["share"] = stored
        row["updated_at"] = _stamp()
        _log(bag, str(row.get("team_id") or ""), str(row.get("athlete_id") or ""), actor_id, REASON_SHARE, stored)
        latest = stored
    return _share_copy(row.get("share"))


def _changed_keys(current: dict, patch: dict) -> list[str]:
    if patch.get("plan") is False:
        raise ApiError(422, "Plan stays on while you are on a team.", reason_code=REASON_PLAN)
    changed = []
    for key in _SCOPES:
        if key in patch and patch[key] is not current.get(key):
            changed.append(key)
    return changed


def _join_hosted(directory, token: str, user_id: str, code: object, share: dict | None) -> dict:
    client, _owner = _client(directory, token)
    result = _rpc(client, "join_team", {"p_code": code if isinstance(code, str) else "", "p_adult": True})
    team_id = _rpc_value(result)
    if team_id in (None, "", "null"):
        _raise_join_result(client, user_id)
    ident = str(team_id)
    stored = _share_copy(DEFAULT_SHARE)
    if share:
        stored = _apply_share_hosted(client, ident, user_id, stored, share)
    return {"team_id": ident, "status": "active", "share": stored, "reason_code": REASON_JOINED}


def _raise_join_result(client, user_id: str) -> None:
    rows = _select(client, "team_join_attempts", "created_at,reason_code", [("user_id", user_id)])
    rows.sort(key=lambda row: str(row.get("created_at") or ""))
    reason = rows[-1].get("reason_code") if rows else ""
    if reason == REASON_EXPIRED:
        raise ApiError(410, "That code has expired.", reason_code=REASON_EXPIRED)
    if reason == REASON_ADULT:
        raise ApiError(422, "Confirm you are 18 or older.", reason_code=REASON_ADULT)
    raise ApiError(400, "That code does not match.", reason_code=REASON_REJECTED)


def _apply_share_hosted(client, team_id: str, user_id: str, current: dict, patch: dict) -> dict:
    changed = _changed_keys(current, patch)
    latest = dict(current)
    for key in changed:
        latest[key] = patch[key]
        stored = _share_copy(latest)
        updated = _update(
            client,
            "team_members",
            {"share": stored},
            [("team_id", team_id), ("athlete_id", user_id), ("status", "active")],
        )
        if not updated:
            raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
        latest = stored
    return latest


def patch_share(principal: Principal, directory, payload: dict) -> dict:
    """Each toggle that changes writes one consent row. Plan stays on."""
    _refuse(payload)
    token = _require_hosted(principal)
    patch = _fields_patch(payload)
    user_id = _user_id(principal, directory, token)
    if _hosted(directory):
        return _patch_hosted(directory, token, user_id, patch)
    return _patch_memory(directory, user_id, patch)


def _fields_patch(payload: dict) -> dict:
    patch = {}
    for key in _SCOPES:
        if key not in payload:
            continue
        value = payload.get(key)
        if not isinstance(value, bool):
            raise ApiError(400, "Share is plan, results, and health.")
        patch[key] = value
    for key in payload:
        if key in _SCOPES or key in _BANNED:
            continue
        raise ApiError(400, "Share is plan, results, and health.")
    return patch


def _patch_memory(directory, user_id: str, patch: dict) -> dict:
    bag = _bag(directory) if isinstance(getattr(directory, "api_teams", None), dict) else None
    active = [] if bag is None else _active_members(bag, user_id)
    if bag is None or not active:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    row = active[0]
    before = _share_copy(row.get("share"))
    changed = _changed_keys(before, patch)
    if not changed:
        return {
            "team_id": row.get("team_id") or "",
            "share": before,
            "reason_code": REASON_SHARE_SAME,
        }
    stored = _apply_share_memory(bag, row, patch, user_id)
    return {"team_id": row.get("team_id") or "", "share": stored, "reason_code": REASON_SHARE}


def _patch_hosted(directory, token: str, user_id: str, patch: dict) -> dict:
    client, _owner = _client(directory, token)
    rows = _hosted_active(directory, token, user_id)
    if not rows:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    row = rows[0]
    team_id = str(row.get("team_id") or "")
    current = _share_copy(row.get("share"))
    changed = _changed_keys(current, patch)
    if not changed:
        return {"team_id": team_id, "share": current, "reason_code": REASON_SHARE_SAME}
    stored = _apply_share_hosted(client, team_id, user_id, current, patch)
    return {"team_id": team_id, "share": stored, "reason_code": REASON_SHARE}


def leave_team(principal: Principal, directory) -> dict:
    """The athlete drops the link. The account and the plan stay."""
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    if _hosted(directory):
        return _leave_hosted(directory, token, user_id)
    return _leave_memory(directory, user_id)


def _leave_memory(directory, user_id: str) -> dict:
    if not isinstance(getattr(directory, "api_teams", None), dict):
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    bag = _bag(directory)
    active = _active_members(bag, user_id)
    if not active:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    row = active[0]
    row["status"] = "left"
    row["removed_at"] = _stamp()
    row["updated_at"] = _stamp()
    _log(bag, str(row.get("team_id") or ""), user_id, user_id, REASON_LEFT, None)
    _clear_future(bag, str(row.get("team_id") or ""), user_id, user_id)
    _tell_coach(directory, user_id, "coach_member_left", user_id)
    return {"team_id": row.get("team_id") or "", "status": "left", "reason_code": REASON_LEFT}


def _leave_hosted(directory, token: str, user_id: str) -> dict:
    client, _owner = _client(directory, token)
    rows = _update(
        client,
        "team_members",
        {"status": "left"},
        [("athlete_id", user_id), ("status", "active")],
    )
    if not rows:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    _tell_coach(directory, user_id, "coach_member_left", user_id, client=client)
    return {"team_id": str(rows[0].get("team_id") or ""), "status": "left", "reason_code": REASON_LEFT}


def remove_athlete(principal: Principal, directory, team_id: str, athlete_id: str) -> dict:
    """The coach drops the link. The account, the plan, and Strava rows stay."""
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    athlete = _athlete_id_ok(athlete_id)
    if not ident or not athlete:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        return _remove_hosted(directory, token, user_id, ident, athlete)
    return _remove_memory(directory, user_id, ident, athlete)


def _remove_memory(directory, user_id: str, team_id: str, athlete_id: str) -> dict:
    if not isinstance(getattr(directory, "api_teams", None), dict):
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    bag = _bag(directory)
    owned = [team for team in _coach_teams(bag, user_id) if team.get("id") == team_id]
    if not owned:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    row = _pair(bag, team_id, athlete_id)
    if row is None or row.get("status") != "active":
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    row["status"] = "removed"
    row["removed_at"] = _stamp()
    row["updated_at"] = _stamp()
    _log(bag, team_id, athlete_id, user_id, REASON_REMOVED, None)
    _clear_future(bag, team_id, athlete_id, user_id)
    return {
        "team_id": team_id,
        "athlete_id": athlete_id,
        "status": "removed",
        "reason_code": REASON_REMOVED,
    }


def _remove_hosted(directory, token: str, user_id: str, team_id: str, athlete_id: str) -> dict:
    client, _owner = _client(directory, token)
    owned = _select(client, "teams", "id,coach_id", [("id", team_id), ("coach_id", user_id)])
    if not owned:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    rows = _update(
        client,
        "team_members",
        {"status": "removed"},
        [("team_id", team_id), ("athlete_id", athlete_id), ("status", "active")],
    )
    if not rows:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    return {
        "team_id": team_id,
        "athlete_id": athlete_id,
        "status": "removed",
        "reason_code": REASON_REMOVED,
    }


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _text_day(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return value
    return ""


def _menu() -> frozenset[str]:
    if not _MENU.is_dir():
        return frozenset()
    return frozenset(path.stem for path in _MENU.glob("*.yml"))


def _day(value: object) -> str:
    if not isinstance(value, str) or len(value) != 10:
        raise ApiError(422, "Use a calendar date.", reason_code=REASON_DATE)
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ApiError(422, "Use a calendar date.", reason_code=REASON_DATE) from None
    if parsed.isoformat() != value:
        raise ApiError(422, "Use a calendar date.", reason_code=REASON_DATE)
    return value


def _exercise_ok(value: object) -> str:
    if not isinstance(value, str) or _EXERCISE_ID.fullmatch(value) is None or value not in _menu():
        raise ApiError(422, "That exercise is not on the menu.", reason_code=REASON_TEMPLATE)
    return value


def _event_name(value: object) -> str:
    if not isinstance(value, str):
        raise ApiError(422, "Name the race or event.", reason_code=REASON_NAME)
    text = value.strip()
    if not text or len(text) > 80 or any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise ApiError(422, "Name the race or event.", reason_code=REASON_NAME)
    return text


def _kind_and_main(payload: dict) -> tuple[str, bool]:
    kind = payload.get("kind")
    if kind not in ("race", "event"):
        raise ApiError(422, "Send a race or an event.", reason_code=REASON_KIND)
    main = payload.get("main")
    if main is None and "is_main" in payload:
        main = payload.get("is_main")
    if main is None:
        main = False
    if not isinstance(main, bool) or (main and kind != "race"):
        raise ApiError(422, "Send a race or an event.", reason_code=REASON_KIND)
    return kind, main


def _write_error(exc: BaseException) -> ApiError:
    text = " ".join(
        [
            str(exc),
            str(getattr(exc, "message", "") or ""),
            str(getattr(exc, "details", "") or ""),
        ]
    ).lower()
    if "day is done" in text:
        return ApiError(409, "That day is already done.", reason_code=REASON_DONE)
    if "workout is not allowed" in text:
        return ApiError(422, "That workout is not on the list for that day.", reason_code=REASON_NOT_ALLOWED)
    if "template is not on the menu" in text:
        return ApiError(422, "That exercise is not on the menu.", reason_code=REASON_TEMPLATE)
    if "no plan" in text:
        return ApiError(422, "That athlete has no plan.", reason_code=REASON_PLAN_REQUIRED)
    if "main race is already pending" in text:
        return ApiError(409, "A main race is already pending.", reason_code=REASON_MAIN_PENDING)
    if "exercise is already placed" in text:
        return ApiError(409, "That exercise is already on that day.", reason_code=REASON_EXERCISE_EXISTS)
    if "main race is accepted" in text:
        return ApiError(409, "That main race is already accepted.", reason_code=REASON_MAIN_CLOSED)
    if "not allowed" in text:
        return ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    if "coach_apply_session" in text and (
        "does not exist" in text or "could not find" in text or "schema cache" in text
    ):
        return ApiError(503, "Coach writes could not be saved. Run migration 040.")
    for name in (
        "coach_place_exercises",
        "coach_update_exercise",
        "coach_delete_exercise",
        "coach_update_event",
        "coach_cancel_event",
        "coach_decline_main_race",
        "team_notices",
    ):
        if name in text and ("does not exist" in text or "could not find" in text or "schema cache" in text):
            return ApiError(503, "Coach writes could not be saved. Run migration 034.")
    return _store_error(exc, writing=True)


def _rpc_write(client, name: str, args: dict):
    try:
        return client.rpc(name, args).execute()
    except CloudAuthError:
        raise
    except Exception as exc:
        raise _write_error(exc) from exc


def _id_list(value: object) -> list[str]:
    if isinstance(value, list):
        found = []
        for item in value:
            ident = _team_id_ok(item if isinstance(item, str) else "")
            if ident:
                found.append(ident)
        return found
    if isinstance(value, str):
        ident = _team_id_ok(value)
        return [ident] if ident else []
    return []


def _edit(bag, team_id, athlete_id, actor_id, table, row_id, action, before, after, reason) -> None:
    bag["edits"].append(
        {
            "id": str(uuid.uuid4()),
            "team_id": team_id,
            "athlete_id": athlete_id,
            "actor_id": actor_id,
            "table_name": table,
            "row_id": row_id,
            "action": action,
            "before_row": None if before is None else copy.deepcopy(before),
            "after_row": None if after is None else copy.deepcopy(after),
            "reason_code": reason,
            "created_at": _stamp(),
        }
    )


def _notice(bag, team_id, athlete_id, event_id) -> None:
    bag["notices"].append(
        {
            "id": str(uuid.uuid4()),
            "team_id": team_id,
            "athlete_id": athlete_id,
            "recipient_id": athlete_id,
            "event_id": event_id,
            "reason_code": REASON_NOTIFIED,
            "body": NOTICE_TEXT[REASON_NOTIFIED],
            "created_at": _stamp(),
        }
    )


def _public_notice(row: dict) -> dict | None:
    reason = row.get("reason_code")
    if not isinstance(reason, str) or reason not in NOTICE_TEXT:
        return None
    body = row.get("body")
    if not isinstance(body, str):
        body = NOTICE_TEXT[reason]
    if body != NOTICE_TEXT[reason]:
        return None
    ident = str(row.get("id") or "")
    if not ident:
        return None
    return {
        "id": ident,
        "at": str(row.get("created_at") or ""),
        "reason_code": reason,
        "body": body,
    }


def _memory_notices(bag: dict, user_id: str) -> list:
    found = []
    for row in bag.get("notices") or []:
        if not isinstance(row, dict):
            continue
        recipient = row.get("recipient_id") or row.get("athlete_id")
        if recipient != user_id:
            continue
        item = _public_notice(row)
        if item:
            found.append(item)
    return found


def _hosted_notices(client, user_id: str) -> list:
    rows = _quiet_rows(
        client,
        "team_notices",
        "id,reason_code,body,created_at,recipient_id",
        [("recipient_id", user_id)],
    )
    found = []
    for row in rows:
        if str(row.get("recipient_id") or "") != user_id:
            continue
        item = _public_notice(row)
        if item:
            found.append(item)
    return found


def _notice_link(bag: dict, athlete_id: str, status: str) -> tuple[str, str] | None:
    found = []
    for row in bag.get("members") or []:
        if not isinstance(row, dict):
            continue
        if row.get("athlete_id") != athlete_id or row.get("status") != status:
            continue
        team_id = str(row.get("team_id") or "")
        coach_id = ""
        for team in bag.get("teams") or []:
            if isinstance(team, dict) and team.get("id") == team_id:
                coach_id = str(team.get("coach_id") or "")
                break
        if not team_id or not coach_id or coach_id == athlete_id:
            continue
        found.append(
            {
                "team_id": team_id,
                "coach_id": coach_id,
                "joined_at": str(row.get("joined_at") or ""),
                "removed_at": str(row.get("removed_at") or row.get("updated_at") or ""),
            }
        )
    if not found:
        return None
    if status == "left":
        found.sort(key=lambda item: item["removed_at"], reverse=True)
    else:
        found.sort(key=lambda item: item["joined_at"], reverse=True)
    return found[0]["team_id"], found[0]["coach_id"]


def _store_notice(bag: dict, team_id: str, athlete_id: str, recipient_id: str, reason: str) -> None:
    bag["notices"].append(
        {
            "id": str(uuid.uuid4()),
            "team_id": team_id,
            "athlete_id": athlete_id,
            "recipient_id": recipient_id,
            "event_id": None,
            "reason_code": reason,
            "body": NOTICE_TEXT[reason],
            "created_at": _stamp(),
        }
    )


def _remember_notice_memory(directory, athlete_id: str, reason: str, caller_id: str, caller_role: str) -> None:
    if not isinstance(getattr(directory, "api_teams", None), dict):
        return
    bag = _bag(directory)
    if reason in _TO_COACH:
        if caller_id != athlete_id:
            return
        status = "left" if reason == "coach_member_left" else "active"
        link = _notice_link(bag, athlete_id, status)
        if link is None:
            return
        team_id, coach_id = link
        _store_notice(bag, team_id, athlete_id, coach_id, reason)
        return
    if reason not in _TO_ATHLETE or caller_role != "coach" or caller_id == athlete_id:
        return
    link = _notice_link(bag, athlete_id, "active")
    if link is None or link[1] != caller_id:
        return
    _store_notice(bag, link[0], athlete_id, athlete_id, reason)


def _remember_notice_hosted(client, athlete_id: str, reason: str) -> None:
    try:
        _rpc_write(client, "team_notice_send", {"p_athlete_id": athlete_id, "p_reason": reason})
    except ApiError:
        return


def _tell_athlete(directory, athlete_id: str, reason: str, caller_id: str, caller_role: str, client=None) -> None:
    """One note for the athlete. The sentence comes from the reason."""
    if reason not in _TO_ATHLETE or not athlete_id:
        return
    try:
        if client is not None and _hosted(directory):
            _remember_notice_hosted(client, athlete_id, reason)
            return
        _remember_notice_memory(directory, athlete_id, reason, caller_id, caller_role)
    except (ApiError, CloudAuthError):
        return


def _tell_coach(directory, athlete_id: str, reason: str, caller_id: str, client=None) -> None:
    """One note for the coach. The sentence comes from the reason."""
    if reason not in _TO_COACH or not athlete_id:
        return
    try:
        if client is not None and _hosted(directory):
            _remember_notice_hosted(client, athlete_id, reason)
            return
        _remember_notice_memory(directory, athlete_id, reason, caller_id, "athlete")
    except (ApiError, CloudAuthError):
        return


def remember_notice(principal: Principal, directory, reason: str) -> None:
    """The athlete's own trigger. No team means no note, and the save still stands."""
    _tell_coach(directory, principal.user_id, reason, principal.user_id, client=_notice_client(principal, directory))


def _notice_client(principal: Principal, directory):
    if not _hosted(directory) or not isinstance(principal.token, str) or not principal.token:
        return None
    try:
        client, _owner = _client(directory, principal.token)
    except (ApiError, CloudAuthError):
        return None
    return client


def _clear_future(bag, team_id, athlete_id, actor_id) -> None:
    """Drop later assignments when the link ends. Today and earlier stay."""
    today = _today()
    future = {
        row.get("id")
        for row in bag.get("exercises") or []
        if row.get("team_id") == team_id
        and row.get("athlete_id") == athlete_id
        and str(row.get("placed_on") or "") > today
    }
    kept_logs = []
    for row in bag.get("logs") or []:
        if row.get("assignment_id") in future:
            _edit(
                bag,
                str(row.get("team_id") or team_id),
                athlete_id,
                actor_id,
                "coach_exercise_logs",
                row.get("id"),
                "delete",
                row,
                None,
                REASON_CLEARED,
            )
            continue
        kept_logs.append(row)
    bag["logs"] = kept_logs
    kept_exercises = []
    for row in bag.get("exercises") or []:
        if row.get("id") in future:
            _edit(
                bag,
                team_id,
                athlete_id,
                actor_id,
                "coach_exercises",
                row.get("id"),
                "delete",
                row,
                None,
                REASON_CLEARED,
            )
            continue
        kept_exercises.append(row)
    bag["exercises"] = kept_exercises
    kept_events = []
    for row in bag.get("events") or []:
        if (
            row.get("team_id") == team_id
            and row.get("athlete_id") == athlete_id
            and str(row.get("event_on") or "") > today
        ):
            _edit(
                bag,
                team_id,
                athlete_id,
                actor_id,
                "team_events",
                row.get("id"),
                "delete",
                row,
                None,
                REASON_CLEARED,
            )
            continue
        kept_events.append(row)
    bag["events"] = kept_events
    kept_locks = []
    for row in bag.get("locks") or []:
        if (
            row.get("team_id") == team_id
            and row.get("athlete_id") == athlete_id
            and str(row.get("locked_on") or "") > today
        ):
            _edit(
                bag,
                team_id,
                athlete_id,
                actor_id,
                "coach_session_locks",
                row.get("id"),
                "delete",
                row,
                None,
                REASON_CLEARED,
            )
            continue
        kept_locks.append(row)
    bag["locks"] = kept_locks


def _owned_team(bag, coach_id, team_id) -> dict | None:
    for team in bag["teams"]:
        if team.get("id") == team_id and team.get("coach_id") == coach_id and team.get("coach_adult_confirmed_at"):
            return team
    return None


def _linked(bag, coach_id, team_id, athlete_id) -> dict | None:
    if not athlete_id or athlete_id == coach_id or _owned_team(bag, coach_id, team_id) is None:
        return None
    row = _pair(bag, team_id, athlete_id)
    if row is None or row.get("status") != "active" or not row.get("adult_confirmed_at"):
        return None
    return row


def _roster(bag, coach_id, team_id) -> list:
    if _owned_team(bag, coach_id, team_id) is None:
        return []
    found = []
    for row in bag["members"]:
        if row.get("team_id") != team_id or row.get("status") != "active" or not row.get("adult_confirmed_at"):
            continue
        athlete_id = row.get("athlete_id")
        if not athlete_id or athlete_id == coach_id:
            continue
        found.append(row)
    return found


def _memory_plan(directory, athlete_id: str) -> dict | None:
    plans = getattr(directory, "plans", None)
    if not isinstance(plans, dict):
        return None
    rows = plans.get(athlete_id)
    if not isinstance(rows, list) or not rows or not isinstance(rows[-1], dict):
        return None
    return rows[-1]


def _ontology_of(row: dict | None) -> str | None:
    if not isinstance(row, dict):
        return None
    plan = row.get("plan")
    if not isinstance(plan, dict):
        return None
    version = plan.get("ontology_version")
    if not isinstance(version, str) or version != version.strip() or not 1 <= len(version) <= 40:
        return None
    return version


def _require_version(directory, athlete_id: str) -> str:
    version = _ontology_of(_memory_plan(directory, athlete_id))
    if version is None:
        raise ApiError(422, "That athlete has no plan.", reason_code=REASON_PLAN_REQUIRED)
    return version


def _goal_date(directory, athlete_id: str) -> str:
    row = _memory_plan(directory, athlete_id)
    if row is None:
        return ""
    goal = row.get("goal_date")
    return goal if isinstance(goal, str) else ""


def _taper_session(session: object) -> bool:
    if not isinstance(session, dict):
        return False
    if session.get("template_id") == _RACE_TEMPLATE:
        return True
    codes = session.get("reason_codes")
    return isinstance(codes, list) and "taper_volume" in codes


def shift_goal(plan_row: dict, new_goal: str) -> dict:
    """Move the stored goal, the taper dates, and the race by the same gap.

    Other sessions, the goal time, marks, and actuals stay. This does not
    rebuild the season.
    """
    updated = copy.deepcopy(plan_row)
    old = updated.get("goal_date")
    updated["goal_date"] = new_goal
    plan = updated.get("plan")
    if isinstance(plan, dict) and isinstance(plan.get("goal_date"), str):
        plan["goal_date"] = new_goal
    if not isinstance(old, str):
        return updated
    try:
        delta = date.fromisoformat(new_goal) - date.fromisoformat(old)
    except ValueError:
        return updated
    if delta.days == 0 or not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        return updated
    for session in plan["sessions"]:
        if not _taper_session(session):
            continue
        raw = session.get("date")
        if not isinstance(raw, str):
            continue
        try:
            session["date"] = (date.fromisoformat(raw) + delta).isoformat()
        except ValueError:
            continue
    return updated


def _commit_goal(directory, athlete_id: str, new_goal: str) -> str:
    plans = getattr(directory, "plans", None)
    if not isinstance(plans, dict):
        return ""
    rows = plans.get(athlete_id)
    if not isinstance(rows, list) or not rows or not isinstance(rows[-1], dict):
        return ""
    updated = shift_goal(rows[-1], new_goal)
    rows[-1] = updated
    goals = getattr(directory, "goals", None)
    if isinstance(goals, dict) and isinstance(goals.get(athlete_id), dict):
        goals[athlete_id]["goal_date"] = str(updated.get("goal_date") or new_goal)
    return str(updated.get("goal_date") or "")


def _exercise_public(row: dict) -> dict:
    return {
        "id": str(row.get("id") or ""),
        "team_id": str(row.get("team_id") or ""),
        "athlete_id": str(row.get("athlete_id") or ""),
        "placed_on": _text_day(row.get("placed_on")),
        "exercise_id": str(row.get("exercise_id") or ""),
        "reason_code": str(row.get("reason_code") or ""),
        "ontology_version": str(row.get("ontology_version") or ""),
    }


def _event_public(row: dict, *, notified: bool) -> dict:
    return {
        "id": str(row.get("id") or ""),
        "team_id": str(row.get("team_id") or ""),
        "athlete_id": str(row.get("athlete_id") or ""),
        "event_on": _text_day(row.get("event_on")),
        "kind": str(row.get("kind") or ""),
        "name": str(row.get("name") or ""),
        "is_main": row.get("is_main") is True,
        "status": str(row.get("status") or ""),
        "reason_code": str(row.get("reason_code") or ""),
        "ontology_version": str(row.get("ontology_version") or ""),
        "notified": notified,
    }


def _find(rows: list, row_id: str) -> dict | None:
    for row in rows:
        if row.get("id") == row_id:
            return row
    return None


def _exercise_taken(bag, athlete_id, day, exercise_id, skip_id) -> bool:
    for row in bag["exercises"]:
        if row.get("id") == skip_id:
            continue
        if (
            row.get("athlete_id") == athlete_id
            and row.get("placed_on") == day
            and row.get("exercise_id") == exercise_id
        ):
            return True
    return False


def _pending_main(bag, team_id, athlete_id) -> dict | None:
    for row in bag["events"]:
        if (
            row.get("team_id") == team_id
            and row.get("athlete_id") == athlete_id
            and row.get("is_main") is True
            and row.get("status") == "pending"
        ):
            return row
    return None


def _place_exercise_row(bag, team_id, coach_id, athlete_id, day, exercise_id, version) -> tuple[dict, bool]:
    for row in bag["exercises"]:
        if (
            row.get("athlete_id") == athlete_id
            and row.get("placed_on") == day
            and row.get("exercise_id") == exercise_id
        ):
            return row, False
    row = {
        "id": str(uuid.uuid4()),
        "team_id": team_id,
        "athlete_id": athlete_id,
        "coach_id": coach_id,
        "placed_on": day,
        "exercise_id": exercise_id,
        "reason_code": REASON_EXERCISE,
        "ontology_version": version,
        "created_at": _stamp(),
        "updated_at": _stamp(),
    }
    bag["exercises"].append(row)
    _edit(bag, team_id, athlete_id, coach_id, "coach_exercises", row["id"], "insert", None, row, REASON_EXERCISE)
    return row, True


def _targets(bag, coach_id, team_id, athlete: str | None) -> list:
    if athlete is None:
        rows = _roster(bag, coach_id, team_id)
    else:
        row = _linked(bag, coach_id, team_id, athlete)
        rows = [] if row is None else [row]
    if not rows:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    return rows


def _require_athlete_caller(principal: Principal) -> None:
    if principal.role == "coach":
        raise ApiError(403, "Only the athlete can do that.", reason_code=REASON_ROLE)


def place_exercises(principal: Principal, directory, team_id: str, payload: dict) -> dict:
    """Place one exercise. A null athlete_id places it for every active member."""
    _refuse(payload)
    _require_coach(principal)
    if payload.get("complete") is True:
        raise ApiError(403, "The athlete logs that exercise.", reason_code=REASON_CANNOT_COMPLETE)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    if not ident:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    day = _day(payload.get("placed_on"))
    exercise_id = _exercise_ok(payload.get("exercise_id"))
    raw = payload.get("athlete_id") if "athlete_id" in payload else None
    athlete = None
    if raw is not None:
        athlete = _athlete_id_ok(raw)
        if not athlete:
            raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        return _place_exercises_hosted(directory, token, ident, athlete, day, exercise_id)
    return _place_exercises_memory(directory, user_id, ident, athlete, day, exercise_id)


def _place_exercises_memory(directory, coach_id, team_id, athlete, day, exercise_id) -> dict:
    bag = _bag(directory)
    targets = _targets(bag, coach_id, team_id, athlete)
    versions = {row["athlete_id"]: _require_version(directory, row["athlete_id"]) for row in targets}
    placed = []
    for row in targets:
        stored, created = _place_exercise_row(
            bag, team_id, coach_id, row["athlete_id"], day, exercise_id, versions[row["athlete_id"]]
        )
        placed.append(stored)
        if created:
            _tell_athlete(directory, row["athlete_id"], "coach_exercise_assigned", coach_id, "coach")
    return {"exercises": [_exercise_public(row) for row in placed], "reason_code": REASON_EXERCISE}


def _place_exercises_hosted(directory, token, team_id, athlete, day, exercise_id) -> dict:
    client, _owner = _client(directory, token)
    result = _rpc_write(
        client,
        "coach_place_exercises",
        {
            "p_team_id": team_id,
            "p_athlete_id": athlete,
            "p_on": day,
            "p_exercise_id": exercise_id,
        },
    )
    exercises = []
    for ident in _id_list(_rpc_value(result)):
        rows = _select(
            client,
            "coach_exercises",
            "id,team_id,athlete_id,placed_on,exercise_id,reason_code,ontology_version",
            [("id", ident)],
        )
        if rows:
            exercises.append(_exercise_public(rows[0]))
    if not exercises:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    for row in exercises:
        _tell_athlete(directory, str(row.get("athlete_id") or ""), "coach_exercise_assigned", "", "coach", client=client)
    return {"exercises": exercises, "reason_code": REASON_EXERCISE}


def update_exercise(principal: Principal, directory, team_id: str, assignment_id: str, payload: dict) -> dict:
    _refuse(payload)
    _require_coach(principal)
    if payload.get("complete") is True:
        raise ApiError(403, "The athlete logs that exercise.", reason_code=REASON_CANNOT_COMPLETE)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    assignment = _team_id_ok(assignment_id)
    if not ident or not assignment:
        raise ApiError(404, "That exercise is not here.", reason_code=REASON_MISSING)
    if "placed_on" not in payload and "exercise_id" not in payload:
        raise ApiError(422, "Use a calendar date.", reason_code=REASON_DATE)
    if _hosted(directory):
        return _update_exercise_hosted(directory, token, ident, assignment, payload)
    return _update_exercise_memory(directory, user_id, ident, assignment, payload)


def _update_exercise_memory(directory, coach_id, team_id, assignment, payload) -> dict:
    bag = _bag(directory)
    row = _find(bag["exercises"], assignment)
    if row is None or row.get("team_id") != team_id or _linked(bag, coach_id, team_id, str(row.get("athlete_id") or "")) is None:
        raise ApiError(404, "That exercise is not here.", reason_code=REASON_MISSING)
    day = _day(payload.get("placed_on")) if "placed_on" in payload else str(row.get("placed_on") or "")
    exercise_id = _exercise_ok(payload.get("exercise_id")) if "exercise_id" in payload else str(row.get("exercise_id") or "")
    if day == row.get("placed_on") and exercise_id == row.get("exercise_id"):
        return {"exercise": _exercise_public(row), "reason_code": REASON_EXERCISE_UPDATED}
    if _exercise_taken(bag, row.get("athlete_id"), day, exercise_id, assignment):
        raise ApiError(409, "That exercise is already on that day.", reason_code=REASON_EXERCISE_EXISTS)
    before = copy.deepcopy(row)
    row["placed_on"] = day
    row["exercise_id"] = exercise_id
    row["coach_id"] = coach_id
    row["updated_at"] = _stamp()
    _edit(
        bag,
        team_id,
        str(row.get("athlete_id") or ""),
        coach_id,
        "coach_exercises",
        assignment,
        "update",
        before,
        row,
        REASON_EXERCISE_UPDATED,
    )
    _tell_athlete(directory, str(row.get("athlete_id") or ""), "coach_exercise_changed", coach_id, "coach")
    return {"exercise": _exercise_public(row), "reason_code": REASON_EXERCISE_UPDATED}


def _update_exercise_hosted(directory, token, team_id, assignment, payload) -> dict:
    client, _owner = _client(directory, token)
    current = _select(
        client,
        "coach_exercises",
        "id,team_id,athlete_id,placed_on,exercise_id,reason_code,ontology_version",
        [("id", assignment)],
    )
    if not current or str(current[0].get("team_id") or "") != team_id:
        raise ApiError(404, "That exercise is not here.", reason_code=REASON_MISSING)
    row = current[0]
    day = _day(payload.get("placed_on")) if "placed_on" in payload else _text_day(row.get("placed_on"))
    exercise_id = _exercise_ok(payload.get("exercise_id")) if "exercise_id" in payload else str(row.get("exercise_id") or "")
    changed = day != _text_day(row.get("placed_on")) or exercise_id != str(row.get("exercise_id") or "")
    _rpc_write(
        client,
        "coach_update_exercise",
        {"p_id": assignment, "p_on": day, "p_exercise_id": exercise_id},
    )
    if changed:
        _tell_athlete(
            directory,
            str(row.get("athlete_id") or ""),
            "coach_exercise_changed",
            "",
            "coach",
            client=client,
        )
    fresh = _select(
        client,
        "coach_exercises",
        "id,team_id,athlete_id,placed_on,exercise_id,reason_code,ontology_version",
        [("id", assignment)],
    )
    stored = fresh[0] if fresh else row
    return {"exercise": _exercise_public(stored), "reason_code": REASON_EXERCISE_UPDATED}


def delete_exercise(principal: Principal, directory, team_id: str, assignment_id: str) -> dict:
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    assignment = _team_id_ok(assignment_id)
    if not ident or not assignment:
        raise ApiError(404, "That exercise is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        client, _owner = _client(directory, token)
        rows = _select(client, "coach_exercises", "id,team_id", [("id", assignment)])
        if not rows or str(rows[0].get("team_id") or "") != ident:
            raise ApiError(404, "That exercise is not here.", reason_code=REASON_MISSING)
        _rpc_write(client, "coach_delete_exercise", {"p_id": assignment})
        return {"id": assignment, "reason_code": REASON_EXERCISE_REMOVED}
    return _delete_exercise_memory(directory, user_id, ident, assignment)


def _delete_exercise_memory(directory, coach_id, team_id, assignment) -> dict:
    bag = _bag(directory)
    row = _find(bag["exercises"], assignment)
    if row is None or row.get("team_id") != team_id or _linked(bag, coach_id, team_id, str(row.get("athlete_id") or "")) is None:
        raise ApiError(404, "That exercise is not here.", reason_code=REASON_MISSING)
    athlete_id = str(row.get("athlete_id") or "")
    kept_logs = []
    for log in bag["logs"]:
        if log.get("assignment_id") != assignment:
            kept_logs.append(log)
            continue
        _edit(
            bag,
            team_id,
            athlete_id,
            coach_id,
            "coach_exercise_logs",
            log.get("id"),
            "delete",
            log,
            None,
            REASON_EXERCISE_REMOVED,
        )
    bag["logs"] = kept_logs
    bag["exercises"] = [item for item in bag["exercises"] if item.get("id") != assignment]
    _edit(bag, team_id, athlete_id, coach_id, "coach_exercises", assignment, "delete", row, None, REASON_EXERCISE_REMOVED)
    return {"id": assignment, "reason_code": REASON_EXERCISE_REMOVED}


def complete_exercise(principal: Principal, directory, assignment_id: str, payload: dict) -> dict:
    """The athlete logs the exercise. A coach call writes nothing."""
    _refuse(payload)
    if principal.role == "coach":
        raise ApiError(403, "The athlete logs that exercise.", reason_code=REASON_CANNOT_COMPLETE)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    assignment = _team_id_ok(assignment_id)
    if not assignment:
        raise ApiError(404, "That exercise is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        client, _owner = _client(directory, token)
        result = _rpc_write(client, "coach_log_exercise", {"p_assignment_id": assignment})
        return {
            "id": str(_rpc_value(result) or ""),
            "assignment_id": assignment,
            "reason_code": REASON_EXERCISE_LOGGED,
        }
    return _complete_memory(directory, user_id, assignment)


def _complete_memory(directory, athlete_id, assignment) -> dict:
    bag = _bag(directory)
    row = _find(bag["exercises"], assignment)
    if row is None or row.get("athlete_id") != athlete_id:
        raise ApiError(404, "That exercise is not here.", reason_code=REASON_MISSING)
    for log in bag["logs"]:
        if log.get("assignment_id") == assignment:
            return {
                "id": str(log.get("id") or ""),
                "assignment_id": assignment,
                "reason_code": REASON_EXERCISE_LOGGED,
            }
    log = {
        "id": str(uuid.uuid4()),
        "assignment_id": assignment,
        "team_id": row.get("team_id") or "",
        "athlete_id": athlete_id,
        "logged_on": row.get("placed_on") or "",
        "reason_code": REASON_EXERCISE_LOGGED,
        "created_at": _stamp(),
    }
    bag["logs"].append(log)
    _edit(
        bag,
        str(row.get("team_id") or ""),
        athlete_id,
        athlete_id,
        "coach_exercise_logs",
        log["id"],
        "insert",
        None,
        log,
        REASON_EXERCISE_LOGGED,
    )
    return {"id": log["id"], "assignment_id": assignment, "reason_code": REASON_EXERCISE_LOGGED}


def place_event(principal: Principal, directory, team_id: str, payload: dict) -> dict:
    """Place a race or an event. A main race stays pending and does not move the taper."""
    _refuse(payload)
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    athlete = _athlete_id_ok(payload.get("athlete_id"))
    if not ident or not athlete:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    day = _day(payload.get("event_on"))
    kind, main = _kind_and_main(payload)
    name = _event_name(payload.get("name"))
    if _hosted(directory):
        return _place_event_hosted(directory, token, athlete, day, kind, name, main)
    return _place_event_memory(directory, user_id, ident, athlete, day, kind, name, main)


def _place_event_memory(directory, coach_id, team_id, athlete, day, kind, name, main) -> dict:
    bag = _bag(directory)
    if _linked(bag, coach_id, team_id, athlete) is None:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    version = _require_version(directory, athlete)
    if main and _pending_main(bag, team_id, athlete) is not None:
        raise ApiError(409, "A main race is already pending.", reason_code=REASON_MAIN_PENDING)
    reason = REASON_MAIN_PROPOSED if main else REASON_EVENT
    row = {
        "id": str(uuid.uuid4()),
        "team_id": team_id,
        "athlete_id": athlete,
        "coach_id": coach_id,
        "event_on": day,
        "kind": kind,
        "name": name,
        "is_main": main,
        "status": "pending" if main else "placed",
        "reason_code": reason,
        "ontology_version": version,
        "created_at": _stamp(),
        "updated_at": _stamp(),
    }
    bag["events"].append(row)
    _edit(bag, team_id, athlete, coach_id, "team_events", row["id"], "insert", None, row, reason)
    if main:
        _tell_athlete(directory, athlete, "coach_proposal_opened", coach_id, "coach")
    else:
        _notice(bag, team_id, athlete, row["id"])
    return {"event": _event_public(row, notified=not main), "reason_code": reason}


def _place_event_hosted(directory, token, athlete, day, kind, name, main) -> dict:
    client, _owner = _client(directory, token)
    result = _rpc_write(
        client,
        "coach_place_event",
        {
            "p_athlete_id": athlete,
            "p_on": day,
            "p_kind": kind,
            "p_name": name,
            "p_main": main,
        },
    )
    ident = _team_id_ok(str(_rpc_value(result) or ""))
    rows = _select(
        client,
        "team_events",
        "id,team_id,athlete_id,event_on,kind,name,is_main,status,reason_code,ontology_version",
        [("id", ident)],
    ) if ident else []
    reason = REASON_MAIN_PROPOSED if main else REASON_EVENT
    if not rows:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    if main:
        _tell_athlete(directory, athlete, "coach_proposal_opened", "", "coach", client=client)
    return {"event": _event_public(rows[0], notified=not main), "reason_code": reason}


def update_event(principal: Principal, directory, team_id: str, event_id: str, payload: dict) -> dict:
    _refuse(payload)
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    event = _team_id_ok(event_id)
    if not ident or not event:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if "event_on" not in payload and "name" not in payload:
        raise ApiError(422, "Use a calendar date.", reason_code=REASON_DATE)
    if _hosted(directory):
        return _update_event_hosted(directory, token, ident, event, payload)
    return _update_event_memory(directory, user_id, ident, event, payload)


def _update_event_memory(directory, coach_id, team_id, event_id, payload) -> dict:
    bag = _bag(directory)
    row = _find(bag["events"], event_id)
    if row is None or row.get("team_id") != team_id or _linked(bag, coach_id, team_id, str(row.get("athlete_id") or "")) is None:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if row.get("is_main") is True and row.get("status") == "accepted":
        raise ApiError(409, "That main race is already accepted.", reason_code=REASON_MAIN_CLOSED)
    day = _day(payload.get("event_on")) if "event_on" in payload else str(row.get("event_on") or "")
    name = _event_name(payload.get("name")) if "name" in payload else str(row.get("name") or "")
    if day == row.get("event_on") and name == row.get("name"):
        return {"event": _event_public(row, notified=False), "reason_code": REASON_EVENT_UPDATED}
    before = copy.deepcopy(row)
    row["event_on"] = day
    row["name"] = name
    row["coach_id"] = coach_id
    row["updated_at"] = _stamp()
    _edit(
        bag,
        team_id,
        str(row.get("athlete_id") or ""),
        coach_id,
        "team_events",
        event_id,
        "update",
        before,
        row,
        REASON_EVENT_UPDATED,
    )
    notified = row.get("is_main") is not True
    if notified:
        _notice(bag, team_id, str(row.get("athlete_id") or ""), event_id)
    return {"event": _event_public(row, notified=notified), "reason_code": REASON_EVENT_UPDATED}


def _update_event_hosted(directory, token, team_id, event_id, payload) -> dict:
    client, _owner = _client(directory, token)
    current = _select(
        client,
        "team_events",
        "id,team_id,athlete_id,event_on,kind,name,is_main,status,reason_code,ontology_version",
        [("id", event_id)],
    )
    if not current or str(current[0].get("team_id") or "") != team_id:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    row = current[0]
    day = _day(payload.get("event_on")) if "event_on" in payload else _text_day(row.get("event_on"))
    name = _event_name(payload.get("name")) if "name" in payload else str(row.get("name") or "")
    changed = day != _text_day(row.get("event_on")) or name != str(row.get("name") or "")
    _rpc_write(client, "coach_update_event", {"p_id": event_id, "p_on": day, "p_name": name})
    fresh = _select(
        client,
        "team_events",
        "id,team_id,athlete_id,event_on,kind,name,is_main,status,reason_code,ontology_version",
        [("id", event_id)],
    )
    stored = fresh[0] if fresh else row
    return {
        "event": _event_public(stored, notified=changed and stored.get("is_main") is not True),
        "reason_code": REASON_EVENT_UPDATED,
    }


def cancel_event(principal: Principal, directory, team_id: str, event_id: str) -> dict:
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    event = _team_id_ok(event_id)
    if not ident or not event:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        client, _owner = _client(directory, token)
        rows = _select(client, "team_events", "id,team_id", [("id", event)])
        if not rows or str(rows[0].get("team_id") or "") != ident:
            raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
        _rpc_write(client, "coach_cancel_event", {"p_id": event})
        return {"id": event, "status": "cancelled", "reason_code": REASON_EVENT_CANCELLED}
    return _cancel_event_memory(directory, user_id, ident, event)


def _cancel_event_memory(directory, coach_id, team_id, event_id) -> dict:
    bag = _bag(directory)
    row = _find(bag["events"], event_id)
    if row is None or row.get("team_id") != team_id or _linked(bag, coach_id, team_id, str(row.get("athlete_id") or "")) is None:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if row.get("is_main") is True and row.get("status") == "accepted":
        raise ApiError(409, "That main race is already accepted.", reason_code=REASON_MAIN_CLOSED)
    athlete_id = str(row.get("athlete_id") or "")
    if row.get("is_main") is not True:
        _notice(bag, team_id, athlete_id, event_id)
    bag["events"] = [item for item in bag["events"] if item.get("id") != event_id]
    _edit(bag, team_id, athlete_id, coach_id, "team_events", event_id, "delete", row, None, REASON_EVENT_CANCELLED)
    return {"id": event_id, "status": "cancelled", "reason_code": REASON_EVENT_CANCELLED}


def _member_active(bag, team_id, athlete_id) -> bool:
    row = _pair(bag, team_id, athlete_id)
    return row is not None and row.get("status") == "active"


def _newest_plan(rows: list) -> dict | None:
    dated = [row for row in rows if isinstance(row, dict)]
    if not dated:
        return None

    def _key(row: dict) -> tuple:
        stamp = row.get("updated_at")
        return (
            0 if isinstance(stamp, str) and stamp else 1,
            "" if not isinstance(stamp, str) else stamp,
            str(row.get("id") or ""),
        )

    return sorted(dated, key=_key)[-1]


def _hosted_goal(directory, token, athlete_id: str) -> str:
    client, _owner = _client(directory, token)
    rows = _select(client, "plans", "id,goal_date,updated_at", [("user_id", athlete_id)])
    row = _newest_plan(rows)
    if row is None:
        return ""
    goal = row.get("goal_date")
    return goal if isinstance(goal, str) else ""


def _commit_goal_hosted(directory, token, athlete_id: str, new_goal: str) -> str:
    if not new_goal:
        return _hosted_goal(directory, token, athlete_id)
    client, _owner = _client(directory, token)
    rows = _select(client, "plans", "id,goal_date,plan,updated_at", [("user_id", athlete_id)])
    row = _newest_plan(rows)
    if row is None or not row.get("id"):
        return ""
    updated = shift_goal(row, new_goal)
    _update(
        client,
        "plans",
        {"goal_date": updated.get("goal_date") or new_goal, "plan": updated.get("plan") or {}},
        [("id", str(row.get("id")))],
    )
    try:
        _update(client, "goals", {"goal_date": updated.get("goal_date") or new_goal}, [("user_id", athlete_id)])
    except ApiError:
        pass
    return str(updated.get("goal_date") or new_goal)


def accept_main_race(principal: Principal, directory, event_id: str, payload: dict) -> dict:
    """The athlete accepts. The stored goal and taper dates move on this call."""
    _refuse(payload)
    _require_athlete_caller(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(event_id)
    if not ident:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        return _accept_hosted(directory, token, user_id, ident)
    return _accept_memory(directory, user_id, ident)


def _accept_memory(directory, athlete_id, event_id) -> dict:
    bag = _bag(directory)
    row = _find(bag["events"], event_id)
    if row is None or row.get("athlete_id") != athlete_id or row.get("is_main") is not True:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if not _member_active(bag, str(row.get("team_id") or ""), athlete_id):
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if row.get("status") == "accepted":
        return {
            "id": event_id,
            "status": "accepted",
            "reason_code": REASON_MAIN_ACCEPTED,
            "goal_date": _goal_date(directory, athlete_id),
        }
    if row.get("status") != "pending":
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    before = copy.deepcopy(row)
    row["status"] = "accepted"
    row["reason_code"] = REASON_MAIN_ACCEPTED
    row["updated_at"] = _stamp()
    _edit(
        bag,
        str(row.get("team_id") or ""),
        athlete_id,
        athlete_id,
        "team_events",
        event_id,
        "update",
        before,
        row,
        REASON_MAIN_ACCEPTED,
    )
    goal = _commit_goal(directory, athlete_id, str(row.get("event_on") or ""))
    _tell_coach(directory, athlete_id, "coach_proposal_accepted", athlete_id)
    return {"id": event_id, "status": "accepted", "reason_code": REASON_MAIN_ACCEPTED, "goal_date": goal}


def _accept_hosted(directory, token, athlete_id, event_id) -> dict:
    client, _owner = _client(directory, token)
    rows = _select(
        client,
        "team_events",
        "id,athlete_id,event_on,is_main,status",
        [("id", event_id)],
    )
    if not rows or str(rows[0].get("athlete_id") or "") != athlete_id or rows[0].get("is_main") is not True:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    row = rows[0]
    if str(row.get("status") or "") == "accepted":
        return {
            "id": event_id,
            "status": "accepted",
            "reason_code": REASON_MAIN_ACCEPTED,
            "goal_date": _hosted_goal(directory, token, athlete_id),
        }
    if str(row.get("status") or "") != "pending":
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    _rpc_write(client, "coach_accept_main_race", {"p_event_id": event_id})
    goal = _commit_goal_hosted(directory, token, athlete_id, _text_day(row.get("event_on")))
    _tell_coach(directory, athlete_id, "coach_proposal_accepted", athlete_id, client=client)
    return {"id": event_id, "status": "accepted", "reason_code": REASON_MAIN_ACCEPTED, "goal_date": goal}


def decline_main_race(principal: Principal, directory, event_id: str, payload: dict) -> dict:
    """The athlete declines. The stored goal stays."""
    _refuse(payload)
    _require_athlete_caller(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(event_id)
    if not ident:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        goal = _hosted_goal(directory, token, user_id)
        client, _owner = _client(directory, token)
        _rpc_write(client, "coach_decline_main_race", {"p_event_id": ident})
        _tell_coach(directory, user_id, "coach_proposal_declined", user_id, client=client)
        return {"id": ident, "status": "declined", "reason_code": REASON_MAIN_DECLINED, "goal_date": goal}
    return _decline_memory(directory, user_id, ident)


def _decline_memory(directory, athlete_id, event_id) -> dict:
    bag = _bag(directory)
    row = _find(bag["events"], event_id)
    if row is None or row.get("athlete_id") != athlete_id or row.get("is_main") is not True:
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if not _member_active(bag, str(row.get("team_id") or ""), athlete_id):
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    if row.get("status") == "accepted":
        raise ApiError(409, "That main race is already accepted.", reason_code=REASON_MAIN_CLOSED)
    if row.get("status") != "pending":
        raise ApiError(404, "That event is not here.", reason_code=REASON_MISSING)
    goal = _goal_date(directory, athlete_id)
    bag["events"] = [item for item in bag["events"] if item.get("id") != event_id]
    _edit(
        bag,
        str(row.get("team_id") or ""),
        athlete_id,
        athlete_id,
        "team_events",
        event_id,
        "delete",
        row,
        None,
        REASON_MAIN_DECLINED,
    )
    _tell_coach(directory, athlete_id, "coach_proposal_declined", athlete_id)
    return {"id": event_id, "status": "declined", "reason_code": REASON_MAIN_DECLINED, "goal_date": goal}


def allowed_for_day(principal: Principal, directory, team_id: str, athlete_id: str, day: str) -> dict:
    """Workouts prescribe would allow for this athlete's phase and day."""
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    athlete = _athlete_id_ok(athlete_id)
    text = _day(day)
    if not ident or not athlete:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        return _allowed_hosted(directory, token, ident, athlete, text)
    return _allowed_memory(directory, user_id, ident, athlete, text)


def pick_session(
    principal: Principal,
    directory,
    team_id: str,
    athlete_id: str,
    day: str,
    payload: dict,
) -> dict:
    """Lock one day to a workout on the allowed list. Rio sets the pace."""
    _refuse(payload)
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    athlete = _athlete_id_ok(athlete_id)
    text = _day(day)
    if not ident or not athlete:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    template_id = payload.get("template_id")
    if not isinstance(template_id, str) or not template_id.strip():
        raise ApiError(422, "That workout is not on the list for that day.", reason_code=REASON_NOT_ALLOWED)
    template_id = template_id.strip()
    if _hosted(directory):
        return _pick_hosted(directory, token, ident, athlete, text, template_id)
    return _pick_memory(directory, user_id, ident, athlete, text, template_id)


def unlock_session(principal: Principal, directory, team_id: str, athlete_id: str, day: str) -> dict:
    """Drop the lock and put rio's session back. The mark stays."""
    _require_coach(principal)
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = _team_id_ok(team_id)
    athlete = _athlete_id_ok(athlete_id)
    text = _day(day)
    if not ident or not athlete:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    if _hosted(directory):
        return _unlock_hosted(directory, token, ident, athlete, text)
    return _unlock_memory(directory, user_id, ident, athlete, text)


def _plan_row(directory, athlete_id: str) -> dict:
    row = _memory_plan(directory, athlete_id)
    if row is None or not isinstance(row.get("plan"), dict):
        raise ApiError(422, "That athlete has no plan.", reason_code=REASON_PLAN_REQUIRED)
    return row


def _season(row: dict) -> dict:
    plan = row.get("plan")
    if not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        raise ApiError(422, "That athlete has no plan.", reason_code=REASON_PLAN_REQUIRED)
    return plan


def _session_on(plan: dict, day: str) -> dict:
    for session in plan.get("sessions") or []:
        if isinstance(session, dict) and session.get("date") == day:
            return session
    raise ApiError(404, "That day is not in this plan.", reason_code=REASON_MISSING)


def _phase_of(session: dict) -> int | None:
    for code in session.get("reason_codes") or []:
        match = _PHASE_CODE.fullmatch(str(code))
        if match:
            return int(match.group(1))
    return None


def _actual_on(row: dict, day: str) -> dict | None:
    actuals = row.get("actuals")
    if not isinstance(actuals, dict):
        return None
    found = actuals.get(day)
    return found if isinstance(found, dict) else None


def _ledger_before(plan: dict, on: date) -> Ledger:
    """Recent planned sessions, so prescribe's absolute rules see them."""
    book = Ledger()
    menu = {item["id"]: item for item in load_menu()}
    window = timedelta(days=7)
    for session in plan.get("sessions") or []:
        if not isinstance(session, dict):
            continue
        text = session.get("date")
        if not isinstance(text, str):
            continue
        try:
            day = date.fromisoformat(text)
        except ValueError:
            continue
        if not (on - window <= day < on):
            continue
        template = menu.get(session.get("template_id"))
        if not isinstance(template, dict):
            continue
        book.record(
            {
                "family": template["family"],
                "reason_codes": ["closed_menu_only"],
                "date": day,
                "source": "plan",
                "ontology_version": ONTOLOGY_VERSION,
            }
        )
    return book


def _allowed_view(plan: dict, session: dict, day: str) -> dict:
    phase = _phase_of(session)
    empty = {"template_ids": [], "reason_codes": [REASON_ALLOWED]}
    if phase is None:
        return empty
    try:
        on = date.fromisoformat(day)
    except ValueError:
        return empty
    candidates = templates_for_phase_day(
        phase,
        str(session.get("day_of_week") or ""),
        race=session.get("template_id") == "rr_800_r0_x1",
    )
    listed = allowed_workouts(on, candidates, _ledger_before(plan, on))
    ids = listed.get("template_ids")
    codes = listed.get("reason_codes")
    return {
        "template_ids": [item for item in ids if isinstance(item, str)] if isinstance(ids, list) else [],
        "reason_codes": [item for item in codes if isinstance(item, str)] if isinstance(codes, list) else [REASON_ALLOWED],
    }


def _allowed_ids(plan: dict, session: dict, day: str) -> list[str]:
    return _allowed_view(plan, session, day)["template_ids"]


def _require_open_day(row: dict, session: dict, day: str) -> None:
    if day_is_done(_actual_on(row, day), session.get("template_id")):
        raise ApiError(409, "That day is already done.", reason_code=REASON_DONE)


def _outcome_for(row: dict, template_id: str) -> str:
    goal = row.get("goal_time")
    if not isinstance(goal, str) or not goal.strip():
        goal = ""
    try:
        return target_outcome(template_id, goal.strip())
    except (ValueError, KeyError, TypeError) as exc:
        raise ApiError(422, "That workout is not on the list for that day.", reason_code=REASON_NOT_ALLOWED) from exc


def _plain(value):
    """Numbers a JSON response can carry. A pace dict stays a dict."""
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items() if key not in _BANNED}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    try:
        from decimal import Decimal

        if isinstance(value, Decimal):
            return float(value)
    except Exception:
        return None
    return str(value)


def _paces_for(row: dict, plan: dict, template_id: str, day: str) -> dict | None:
    start = plan.get("start_date")
    goal_day = plan.get("goal_date") or row.get("goal_date")
    current = row.get("current_time")
    goal = row.get("goal_time")
    if not isinstance(start, str) or not isinstance(goal_day, str):
        return None
    if not isinstance(current, str) or not isinstance(goal, str):
        return None
    try:
        from ui.season_efforts import pace_kwargs_for

        clock = workout_times(
            template_id,
            current_mark=current,
            goal_mark=goal,
            start=date.fromisoformat(start),
            goal_date=date.fromisoformat(goal_day),
            on=date.fromisoformat(day),
            **pace_kwargs_for(
                start_mark=current,
                goal_mark=goal,
                start=start,
                goal_date=goal_day,
                on=day,
                actuals=row.get("actuals"),
                activities=row.get("activities"),
            ),
        )
    except (TypeError, ValueError):
        return None
    if not isinstance(clock, dict):
        return None
    plain = _plain(clock)
    return plain if isinstance(plain, dict) else None


def _lock_body(day: str, template_id: str, outcome: str, version: str, paces: dict | None, *, locked: bool, reason: str) -> dict:
    body = {
        "date": day,
        "template_id": template_id,
        "locked": locked,
        "reason_code": reason,
        "target_outcome": outcome,
        "ontology_version": version,
    }
    if paces:
        body["paces"] = paces
    return body


def _linked_or_missing(bag, coach_id, team_id, athlete_id):
    if _linked(bag, coach_id, team_id, athlete_id) is None:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)


def _allowed_memory(directory, coach_id, team_id, athlete_id, day) -> dict:
    bag = _bag(directory)
    _linked_or_missing(bag, coach_id, team_id, athlete_id)
    row = _plan_row(directory, athlete_id)
    plan = _season(row)
    session = _session_on(plan, day)
    version = _ontology_of(row) or ""
    listed = _allowed_view(plan, session, day)
    return {
        "date": day,
        "phase": _phase_of(session),
        "workouts": listed["template_ids"],
        "reason_code": REASON_ALLOWED,
        "reason_codes": listed["reason_codes"],
        "ontology_version": version,
    }


def _pick_memory(directory, coach_id, team_id, athlete_id, day, template_id) -> dict:
    bag = _bag(directory)
    _linked_or_missing(bag, coach_id, team_id, athlete_id)
    row = _plan_row(directory, athlete_id)
    plan = _season(row)
    session = _session_on(plan, day)
    _require_open_day(row, session, day)
    allowed = _allowed_ids(plan, session, day)
    if template_id not in allowed:
        raise ApiError(422, "That workout is not on the list for that day.", reason_code=REASON_NOT_ALLOWED)
    version = _require_version(directory, athlete_id)
    outcome = _outcome_for(row, template_id)
    _remember_rio(plan, session, day)
    codes = list(session.get("reason_codes") or [])
    if REASON_LOCK not in codes:
        codes.append(REASON_LOCK)
    session["template_id"] = template_id
    session["reason_codes"] = codes
    session["target_outcome"] = outcome
    _place_lock(bag, team_id, coach_id, athlete_id, day, template_id, version)
    _tell_athlete(directory, athlete_id, "coach_session_picked", coach_id, "coach")
    return _lock_body(
        day,
        template_id,
        outcome,
        version,
        _paces_for(row, plan, template_id, day),
        locked=True,
        reason=REASON_LOCK,
    )


def _unlock_memory(directory, coach_id, team_id, athlete_id, day) -> dict:
    bag = _bag(directory)
    _linked_or_missing(bag, coach_id, team_id, athlete_id)
    row = _plan_row(directory, athlete_id)
    plan = _season(row)
    session = _session_on(plan, day)
    picks = plan.get("rio_picks")
    saved = picks.get(day) if isinstance(picks, dict) else None
    if not isinstance(saved, dict) or not isinstance(saved.get("template_id"), str):
        raise ApiError(404, "That day is not locked.", reason_code=REASON_MISSING)
    template_id = saved["template_id"]
    codes = saved.get("reason_codes")
    outcome = saved.get("target_outcome")
    session["template_id"] = template_id
    session["reason_codes"] = list(codes) if isinstance(codes, list) else []
    if isinstance(outcome, str):
        session["target_outcome"] = outcome
    del picks[day]
    if not picks:
        plan.pop("rio_picks", None)
    _drop_lock(bag, team_id, coach_id, athlete_id, day)
    version = _ontology_of(row) or ""
    _tell_athlete(directory, athlete_id, "coach_session_unlocked", coach_id, "coach")
    return _lock_body(
        day,
        template_id,
        session.get("target_outcome") if isinstance(session.get("target_outcome"), str) else "",
        version,
        _paces_for(row, plan, template_id, day),
        locked=False,
        reason=REASON_UNLOCK,
    )


def _remember_rio(plan: dict, session: dict, day: str) -> None:
    """Keep rio's session the first time this day is locked."""
    picks = plan.get("rio_picks")
    if not isinstance(picks, dict):
        picks = {}
        plan["rio_picks"] = picks
    if day in picks:
        return
    picks[day] = {
        "template_id": session.get("template_id"),
        "reason_codes": list(session.get("reason_codes") or []),
        "target_outcome": session.get("target_outcome"),
    }


def _place_lock(bag, team_id, coach_id, athlete_id, day, template_id, version) -> dict:
    for row in bag["locks"]:
        if row.get("athlete_id") == athlete_id and row.get("locked_on") == day:
            if row.get("template_id") == template_id and row.get("ontology_version") == version:
                return row
            before = copy.deepcopy(row)
            row["template_id"] = template_id
            row["ontology_version"] = version
            row["coach_id"] = coach_id
            row["team_id"] = team_id
            row["updated_at"] = _stamp()
            _edit(
                bag,
                team_id,
                athlete_id,
                coach_id,
                "coach_session_locks",
                row.get("id"),
                "update",
                before,
                row,
                REASON_LOCK,
            )
            return row
    row = {
        "id": str(uuid.uuid4()),
        "team_id": team_id,
        "athlete_id": athlete_id,
        "coach_id": coach_id,
        "locked_on": day,
        "template_id": template_id,
        "reason_code": REASON_LOCK,
        "ontology_version": version,
        "created_at": _stamp(),
        "updated_at": _stamp(),
    }
    bag["locks"].append(row)
    _edit(bag, team_id, athlete_id, coach_id, "coach_session_locks", row["id"], "insert", None, row, REASON_LOCK)
    return row


def _drop_lock(bag, team_id, coach_id, athlete_id, day) -> None:
    kept = []
    for row in bag["locks"]:
        if row.get("athlete_id") == athlete_id and row.get("locked_on") == day:
            _edit(
                bag,
                team_id,
                athlete_id,
                coach_id,
                "coach_session_locks",
                row.get("id"),
                "delete",
                row,
                None,
                REASON_UNLOCK,
            )
            continue
        kept.append(row)
    bag["locks"] = kept


def _allowed_hosted(directory, token, team_id, athlete_id, day) -> dict:
    client, user_id = _client(directory, token)
    _hosted_link(client, team_id, user_id, athlete_id)
    row, plan, session = _hosted_session(client, athlete_id, day)
    version = _ontology_of(row) or ""
    listed = _allowed_view(plan, session, day)
    return {
        "date": day,
        "phase": _phase_of(session),
        "workouts": listed["template_ids"],
        "reason_code": REASON_ALLOWED,
        "reason_codes": listed["reason_codes"],
        "ontology_version": version,
    }


def _pick_hosted(directory, token, team_id, athlete_id, day, template_id) -> dict:
    client, user_id = _client(directory, token)
    _hosted_link(client, team_id, user_id, athlete_id)
    row, plan, session = _hosted_session(client, athlete_id, day)
    _require_open_day(row, session, day)
    if template_id not in _allowed_ids(plan, session, day):
        raise ApiError(422, "That workout is not on the list for that day.", reason_code=REASON_NOT_ALLOWED)
    version = _ontology_of(row) or ""
    result = _rpc_write(
        client,
        "coach_apply_session",
        {
            "p_athlete_id": athlete_id,
            "p_on": day,
            "p_template_id": template_id,
            "p_unlock": False,
        },
    )
    data = _rpc_value(result)
    outcome = data.get("target_outcome") if isinstance(data, dict) else ""
    if not isinstance(outcome, str) or not outcome.startswith("Hit:"):
        outcome = _outcome_for(row, template_id)
    _tell_athlete(directory, athlete_id, "coach_session_picked", user_id, "coach", client=client)
    return _lock_body(
        day,
        template_id,
        outcome,
        version,
        _paces_for(row, plan, template_id, day),
        locked=True,
        reason=REASON_LOCK,
    )


def _unlock_hosted(directory, token, team_id, athlete_id, day) -> dict:
    client, user_id = _client(directory, token)
    _hosted_link(client, team_id, user_id, athlete_id)
    result = _rpc_write(
        client,
        "coach_apply_session",
        {
            "p_athlete_id": athlete_id,
            "p_on": day,
            "p_template_id": "",
            "p_unlock": True,
        },
    )
    data = _rpc_value(result)
    if not isinstance(data, dict) or not isinstance(data.get("template_id"), str):
        raise ApiError(404, "That day is not locked.", reason_code=REASON_MISSING)
    template_id = data["template_id"]
    outcome = data.get("target_outcome") if isinstance(data.get("target_outcome"), str) else ""
    version = data.get("ontology_version") if isinstance(data.get("ontology_version"), str) else ""
    _tell_athlete(directory, athlete_id, "coach_session_unlocked", user_id, "coach", client=client)
    return _lock_body(day, template_id, outcome, version, None, locked=False, reason=REASON_UNLOCK)


def _hosted_link(client, team_id, coach_id, athlete_id) -> None:
    owned = _select(client, "teams", "id,coach_id", [("id", team_id), ("coach_id", coach_id)])
    if not owned:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)
    members = _select(
        client,
        "team_members",
        "athlete_id,status",
        [("team_id", team_id), ("athlete_id", athlete_id), ("status", "active")],
    )
    if not members or athlete_id == coach_id:
        raise ApiError(404, "That team is not here.", reason_code=REASON_MISSING)


def _hosted_session(client, athlete_id, day):
    """The newest plan the coach can read, and the session on `day`.

    coach_read_plan is the read that stays inside the share. The plan row
    the write updates is the same sessions. Marks are not in that read.
    """
    data = _rpc_value(_rpc(client, "coach_read_plan", {"p_athlete_id": athlete_id}))
    blocks = data if isinstance(data, list) else []
    if isinstance(data, dict) and isinstance(data.get("sessions"), list):
        blocks = [data]
    plan = None
    session = None
    version = ""
    for block in blocks:
        if not isinstance(block, dict):
            continue
        if isinstance(block.get("ontology_version"), str):
            version = block["ontology_version"]
        for item in block.get("sessions") or []:
            if isinstance(item, dict) and str(item.get("date") or "")[:10] == day:
                plan = {
                    "ontology_version": version,
                    "start_date": block.get("start_date"),
                    "goal_date": block.get("goal_date"),
                    "sessions": block.get("sessions"),
                }
                session = {
                    "date": day,
                    "day_of_week": item.get("weekday") or item.get("day_of_week"),
                    "template_id": item.get("template_id"),
                    "reason_codes": list(item.get("reason_codes") or []),
                    "target_outcome": item.get("target_outcome") or "",
                }
    if plan is None or session is None:
        raise ApiError(404, "That day is not in this plan.", reason_code=REASON_MISSING)
    row = {"plan": plan, "ontology_version": version, "actuals": {}, "goal_time": "", "current_time": ""}
    try:
        results = _rpc_value(_rpc(client, "coach_read_results", {"p_athlete_id": athlete_id}))
    except ApiError:
        results = None
    if isinstance(results, dict) and isinstance(results.get("typed_results"), list):
        actuals = {}
        for item in results["typed_results"]:
            if isinstance(item, dict) and str(item.get("date") or "")[:10] == day:
                actuals[day] = item
        row["actuals"] = actuals
    return row, plan, session
