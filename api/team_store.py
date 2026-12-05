# team_store.py — team membership and consent. The user token is the only key.

"""Create a team, issue one invite, join, read mine, change share, leave,
or remove an athlete.

Hosted calls use the signed-in Supabase key, so row level security applies.
The service role is not used. Chase sets profiles.role to coach by hand,
outside this module. Signup leaves the role athlete.

Migration 023 stores the rows. An invite keeps the sha256 of an 8-character
code, not the code. Join requires adult confirmation and consent version
teams/v1. Plan stays on while the athlete is a member. Each share change
writes one team_consent_log row per toggle, the same write the membership
trigger performs. The in-memory directory keeps those rows on api_teams.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from api.errors import ApiError
from api.identity import Principal
from api.insight_flow import reject_score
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
REASON_PROPOSAL = "main_race_missing"
REASON_ACCEPTED = "coach_main_race_accepted"

_CHANGE_TEXT = {
    "coach_main_race_proposed": "Proposed a main-race change.",
    "coach_main_race_accepted": "Accepted a main-race change.",
    "coach_exercise_placed": "Placed an exercise.",
    "coach_exercise_logged": "Logged an exercise.",
    "coach_event_placed": "Placed a race or an event.",
    "coach_session_locked": "Locked a session.",
    "coach_future_cleared": "Cleared a later change.",
    "team_member_removed": "Removed you from the team.",
}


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
    return {"teams": [], "members": [], "invites": [], "consent": [], "attempts": []}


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
) -> dict:
    return {
        "teams": teams,
        "membership": membership,
        "proposals": proposals or [],
        "changes": changes or [],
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
    return _mine_body(teams, membership, _memory_proposals(bag, user_id), _memory_changes(bag, user_id))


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


def accept_main_race(principal: Principal, directory, event_id: str) -> dict:
    """The athlete's yes on a pending main race. The season plan stays as stored."""
    token = _require_hosted(principal)
    user_id = _user_id(principal, directory, token)
    ident = event_id.strip() if isinstance(event_id, str) else ""
    if not ident or len(ident) > 80:
        raise ApiError(404, "That proposal is not pending.", reason_code=REASON_PROPOSAL)
    if _hosted(directory):
        client, _owner = _client(directory, token)
        try:
            _rpc(client, "coach_accept_main_race", {"p_event_id": ident})
        except Exception as exc:
            raise ApiError(404, "That proposal is not pending.", reason_code=REASON_PROPOSAL) from exc
    else:
        bag = _bag(directory) if isinstance(getattr(directory, "api_teams", None), dict) else None
        found = None
        if isinstance(bag, dict):
            for row in bag.get("events") or []:
                if (
                    isinstance(row, dict)
                    and row.get("id") == ident
                    and row.get("athlete_id") == user_id
                    and row.get("status") == "pending"
                    and row.get("is_main") is True
                ):
                    found = row
                    break
        if found is None:
            raise ApiError(404, "That proposal is not pending.", reason_code=REASON_PROPOSAL)
        found["status"] = "accepted"
        found["reason_code"] = REASON_ACCEPTED
    body = mine(principal, directory)
    body["reason_code"] = REASON_ACCEPTED
    return body
