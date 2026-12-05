# team_store.py — team membership for the signed-in athlete.

"""Memory and local accounts keep one bag per process. Hosted accounts use
migration 023: join_team, the share update, and the consent trigger.

A leave is stored when the athlete asks. The coach's next read sees it.
Heart rate, injuries, and recovery stay off until that one health flag is on.
The service role is not used. No Strava row is copied.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from api.errors import ApiError
from api.identity import Principal
from api.team_rules import (
    REASON_ADULT_CONFIRMED,
    REASON_ADULT_REQUIRED,
    REASON_ALREADY_MEMBER,
    REASON_COACH_REQUIRED,
    REASON_INVITE_INVALID,
    REASON_INVITE_ISSUED,
    REASON_INVITE_TAKEN,
    REASON_JOIN_ACCEPTED,
    REASON_JOIN_EXPIRED,
    REASON_JOIN_REJECTED,
    REASON_MAIN_RACE_ACCEPTED,
    REASON_MAIN_RACE_DECLINED,
    REASON_MAIN_RACE_MISSING,
    REASON_CONFIRM_REQUIRED,
    REASON_MAIN_RACE_PROPOSED,
    REASON_MEMBER_ACTIVE,
    REASON_MEMBER_JOINED,
    REASON_MEMBER_LEFT,
    REASON_MEMBER_MISSING,
    REASON_MEMBER_REMOVED,
    REASON_PROPOSAL_INVALID,
    REASON_SHARE_SET,
    REASON_SHARE_UNCHANGED,
    adult_confirmed,
    code_ok,
    confirmed,
    default_share,
    fail,
    invite_code,
    join_share,
    proposal_fields,
    proposal_summary,
    public_share,
    share_update,
    stored_share,
)
from ui.cloud_store import CloudAuthError, MemoryDirectory

# SQL allows these attempt reasons. team_already_member stays on the response.
_ATTEMPT_REASONS = {
    REASON_JOIN_ACCEPTED: "accepted",
    REASON_JOIN_REJECTED: "rejected",
    REASON_JOIN_EXPIRED: "expired",
    REASON_ADULT_REQUIRED: "rejected",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _empty() -> dict:
    return {
        "teams": {},
        "members": [],
        "invites": [],
        "consent": [],
        "attempts": [],
        "proposals": [],
        "changes": [],
    }


def _bag(app, directory) -> dict | None:
    if isinstance(directory, MemoryDirectory):
        found = getattr(directory, "api_teams", None)
        if not isinstance(found, dict):
            found = _empty()
            directory.api_teams = found
        return found
    if _hosted(directory):
        return None
    found = getattr(app.state, "teams_local", None)
    if not isinstance(found, dict):
        found = _empty()
        app.state.teams_local = found
    return found


def _hosted(directory) -> bool:
    return (
        directory is not None
        and not isinstance(directory, MemoryDirectory)
        and hasattr(directory, "_user_client")
    )


def _ident() -> str:
    return str(uuid.uuid4())


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _display(directory, principal: Principal, user_id: str) -> str:
    users = getattr(directory, "users", None) if directory is not None else None
    if isinstance(users, dict):
        user = users.get(user_id)
        if isinstance(user, dict):
            name = user.get("display_name")
            if isinstance(name, str) and name.strip():
                return name.strip()
    if principal.user_id == user_id:
        name = principal.display_name
        if isinstance(name, str) and name.strip():
            return name.strip()
    return ""


def _coach_name(directory, principal: Principal, coach_id: str) -> str:
    name = _display(directory, principal, coach_id)
    return name or "your coach"


def _active(bag: dict, athlete_id: str) -> dict | None:
    rows = [
        row
        for row in bag["members"]
        if row["athlete_id"] == athlete_id and row["status"] == "active"
    ]
    if not rows:
        return None
    rows.sort(key=lambda row: row["joined_at"])
    return rows[-1]


def _team(bag: dict, team_id: str) -> dict | None:
    found = bag["teams"].get(team_id)
    return found if isinstance(found, dict) else None


def _consent(bag: dict, team_id: str, user_id: str, actor_id: str, reason: str, share: dict | None) -> None:
    bag["consent"].append(
        {
            "id": _ident(),
            "team_id": team_id,
            "user_id": user_id,
            "actor_id": actor_id,
            "reason_code": reason,
            "share": None if share is None else stored_share(public_share(share)),
            "created_at": _iso(_now()),
        }
    )


def _attempt(bag: dict, user_id: str, team_id: str | None, reason: str) -> None:
    outcome = _ATTEMPT_REASONS.get(reason, "rejected")
    stored = reason if reason in _ATTEMPT_REASONS else REASON_JOIN_REJECTED
    bag["attempts"].append(
        {
            "id": _ident(),
            "user_id": user_id,
            "team_id": team_id,
            "outcome": outcome,
            "reason_code": stored,
            "created_at": _iso(_now()),
        }
    )


def _change(bag: dict, athlete_id: str, team_id: str, reason: str, summary: str) -> None:
    bag["changes"].append(
        {
            "id": _ident(),
            "athlete_id": athlete_id,
            "team_id": team_id,
            "at": _iso(_now()),
            "reason_code": reason,
            "summary": summary,
        }
    )


def _home(directory, principal: Principal, bag: dict, athlete_id: str, reason: str) -> dict:
    member = _active(bag, athlete_id)
    if member is None:
        return {"member": None, "proposals": [], "changes": [], "reason_code": reason}
    team = _team(bag, member["team_id"]) or {}
    coach_id = str(team.get("coach_id") or "")
    proposals = [
        {
            "id": row["id"],
            "kind": "main_race",
            "status": "pending",
            "summary": row["summary"],
            "reason_code": REASON_MAIN_RACE_PROPOSED,
        }
        for row in bag["proposals"]
        if row["athlete_id"] == athlete_id
        and row["team_id"] == member["team_id"]
        and row["status"] == "pending"
    ]
    changes = [
        {
            "id": row["id"],
            "at": row["at"],
            "reason_code": row["reason_code"],
            "summary": row["summary"],
        }
        for row in bag["changes"]
        if row["athlete_id"] == athlete_id and row["team_id"] == member["team_id"]
    ]
    return {
        "member": {
            "team_id": member["team_id"],
            "coach_name": _coach_name(directory, principal, coach_id),
            "status": "active",
            "share": public_share(member["share"]),
            "reason_code": reason if reason != REASON_MEMBER_LEFT else REASON_MEMBER_ACTIVE,
        },
        "proposals": proposals,
        "changes": changes,
        "reason_code": reason,
    }


def _find_invite(bag: dict, code: str) -> dict | None:
    digest = _hash(code)
    for row in bag["invites"]:
        if row["code_hash"] == digest:
            return row
    return None


def _join_memory(directory, principal: Principal, bag: dict, payload: dict) -> dict:
    user_id = principal.user_id
    code = invite_code(payload)
    if not code_ok(code):
        _attempt(bag, user_id, None, REASON_JOIN_REJECTED)
        fail(400, REASON_JOIN_REJECTED)
    invite = _find_invite(bag, code)
    if invite is None or invite.get("consumed_at"):
        _attempt(bag, user_id, None if invite is None else invite.get("team_id"), REASON_JOIN_REJECTED)
        fail(400, REASON_JOIN_REJECTED)
    expires = datetime.fromisoformat(str(invite["expires_at"]).replace("Z", "+00:00"))
    if expires <= _now():
        _attempt(bag, user_id, invite["team_id"], REASON_JOIN_EXPIRED)
        fail(400, REASON_JOIN_EXPIRED)
    team = _team(bag, invite["team_id"])
    if team is None or team.get("coach_id") == user_id:
        _attempt(bag, user_id, invite["team_id"], REASON_JOIN_REJECTED)
        fail(400, REASON_JOIN_REJECTED)
    if not adult_confirmed(payload):
        _attempt(bag, user_id, invite["team_id"], REASON_ADULT_REQUIRED)
        fail(400, REASON_ADULT_REQUIRED)
    share = join_share(payload)
    current = _active(bag, user_id)
    if current is not None and current["team_id"] != invite["team_id"]:
        fail(400, REASON_ALREADY_MEMBER)
    if current is not None and current["team_id"] == invite["team_id"]:
        _attempt(bag, user_id, invite["team_id"], REASON_JOIN_ACCEPTED)
        _apply_share(bag, current, user_id, share)
        return _home(directory, principal, bag, user_id, REASON_JOIN_ACCEPTED)
    moment = _iso(_now())
    existing = next(
        (row for row in bag["members"] if row["team_id"] == invite["team_id"] and row["athlete_id"] == user_id),
        None,
    )
    if existing is None:
        existing = {
            "team_id": invite["team_id"],
            "athlete_id": user_id,
            "share": stored_share(default_share()),
            "adult_confirmed_at": moment,
            "status": "active",
            "joined_at": moment,
            "removed_at": None,
        }
        bag["members"].append(existing)
    else:
        existing["status"] = "active"
        existing["removed_at"] = None
    _consent(bag, invite["team_id"], user_id, user_id, REASON_ADULT_CONFIRMED, existing["share"])
    _consent(bag, invite["team_id"], user_id, user_id, REASON_MEMBER_JOINED, existing["share"])
    _attempt(bag, user_id, invite["team_id"], REASON_JOIN_ACCEPTED)
    _apply_share(bag, existing, user_id, share)
    return _home(directory, principal, bag, user_id, REASON_JOIN_ACCEPTED)


def _apply_share(bag: dict, member: dict, user_id: str, share: dict) -> str:
    current = stored_share(public_share(member["share"]))
    wanted = stored_share(share)
    if current == wanted:
        member["share"] = wanted
        return REASON_SHARE_UNCHANGED
    member["share"] = wanted
    _consent(bag, member["team_id"], user_id, user_id, REASON_SHARE_SET, wanted)
    return REASON_SHARE_SET


def _set_share_memory(directory, principal: Principal, bag: dict, payload: dict) -> dict:
    member = _active(bag, principal.user_id)
    if member is None:
        fail(404, REASON_MEMBER_MISSING)
    current = public_share(member["share"])
    nxt = share_update(payload, current)
    reason = _apply_share(bag, member, principal.user_id, nxt)
    return _home(directory, principal, bag, principal.user_id, reason)


def _leave_memory(directory, principal: Principal, bag: dict, payload: dict) -> dict:
    if not confirmed(payload):
        fail(400, REASON_CONFIRM_REQUIRED)
    member = _active(bag, principal.user_id)
    if member is None:
        fail(404, REASON_MEMBER_MISSING)
    member["status"] = "left"
    member["removed_at"] = _iso(_now())
    _consent(bag, member["team_id"], principal.user_id, principal.user_id, REASON_MEMBER_LEFT, None)
    return _home(directory, principal, bag, principal.user_id, REASON_MEMBER_LEFT)


def _coach_team(bag: dict, coach_id: str) -> dict | None:
    rows = [row for row in bag["teams"].values() if row.get("coach_id") == coach_id]
    if not rows:
        return None
    rows.sort(key=lambda row: row["created_at"])
    return rows[0]


def _issue_memory(directory, principal: Principal, bag: dict, payload: dict) -> dict:
    if principal.role != "coach":
        fail(404, REASON_COACH_REQUIRED)
    if not adult_confirmed(payload):
        fail(400, REASON_ADULT_REQUIRED)
    code = invite_code(payload)
    if not code_ok(code):
        fail(400, REASON_INVITE_INVALID)
    digest = _hash(code)
    if any(row["code_hash"] == digest for row in bag["invites"]):
        fail(400, REASON_INVITE_TAKEN)
    team = _coach_team(bag, principal.user_id)
    moment = _now()
    if team is None:
        team = {
            "id": _ident(),
            "coach_id": principal.user_id,
            "coach_adult_confirmed_at": _iso(moment),
            "created_at": _iso(moment),
        }
        bag["teams"][team["id"]] = team
    for row in bag["invites"]:
        if row["team_id"] == team["id"] and not row.get("consumed_at"):
            row["consumed_at"] = _iso(moment)
    expires = moment + timedelta(days=14)
    bag["invites"].append(
        {
            "id": _ident(),
            "team_id": team["id"],
            "code_hash": digest,
            "created_by": principal.user_id,
            "created_at": _iso(moment),
            "expires_at": _iso(expires),
            "consumed_at": None,
        }
    )
    _consent(bag, team["id"], principal.user_id, principal.user_id, REASON_INVITE_ISSUED, None)
    return {"expires_at": _iso(expires), "reason_code": REASON_INVITE_ISSUED}


def _propose_memory(directory, principal: Principal, bag: dict, payload: dict) -> dict:
    if principal.role != "coach":
        fail(404, REASON_COACH_REQUIRED)
    team = _coach_team(bag, principal.user_id)
    if team is None:
        fail(404, REASON_MEMBER_MISSING)
    athlete_id = payload.get("athlete_id")
    if not isinstance(athlete_id, str) or not athlete_id.strip() or len(athlete_id) > 128:
        fail(400, REASON_PROPOSAL_INVALID)
    athlete_id = athlete_id.strip()
    member = _active(bag, athlete_id)
    if member is None or member["team_id"] != team["id"]:
        fail(404, REASON_MEMBER_MISSING)
    goal_time, goal_date = proposal_fields(payload)
    summary = proposal_summary(goal_time, goal_date)
    bag["proposals"].append(
        {
            "id": _ident(),
            "team_id": team["id"],
            "athlete_id": athlete_id,
            "kind": "main_race",
            "status": "pending",
            "summary": summary,
            "goal_time": goal_time,
            "goal_date": goal_date,
        }
    )
    _change(bag, athlete_id, team["id"], REASON_MAIN_RACE_PROPOSED, "Proposed a main-race change.")
    return {"reason_code": REASON_MAIN_RACE_PROPOSED, "summary": summary}


def _decide_memory(directory, principal: Principal, bag: dict, proposal_id: str, accept: bool, payload: dict) -> dict:
    if not confirmed(payload):
        fail(400, REASON_CONFIRM_REQUIRED)
    member = _active(bag, principal.user_id)
    if member is None:
        fail(404, REASON_MEMBER_MISSING)
    found = next((row for row in bag["proposals"] if row["id"] == proposal_id), None)
    if (
        found is None
        or found["athlete_id"] != principal.user_id
        or found["team_id"] != member["team_id"]
        or found["status"] != "pending"
    ):
        fail(404, REASON_MAIN_RACE_MISSING)
    reason = REASON_MAIN_RACE_ACCEPTED if accept else REASON_MAIN_RACE_DECLINED
    found["status"] = "accepted" if accept else "declined"
    return _home(directory, principal, bag, principal.user_id, reason)


def _coach_read_memory(directory, principal: Principal, bag: dict, athlete_id: str) -> dict:
    if principal.role != "coach":
        fail(404, REASON_COACH_REQUIRED)
    team = _coach_team(bag, principal.user_id)
    if team is None or not athlete_id:
        fail(404, REASON_MEMBER_MISSING)
    rows = [
        row
        for row in bag["members"]
        if row["athlete_id"] == athlete_id and row["team_id"] == team["id"]
    ]
    active = next((row for row in rows if row["status"] == "active"), None)
    if active is None:
        if rows:
            fail(404, REASON_MEMBER_LEFT)
        fail(404, REASON_MEMBER_MISSING)
    return {
        "display_name": _display(directory, principal, athlete_id) or "Athlete",
        "team_id": team["id"],
        "athlete_id": athlete_id,
        "status": "active",
        "share": public_share(active["share"]),
        "reason_code": REASON_MEMBER_ACTIVE,
    }


def load_home(app, principal: Principal, directory) -> dict:
    bag = _bag(app, directory)
    if bag is None:
        return _home_hosted(principal, directory, REASON_MEMBER_ACTIVE)
    return _home(directory, principal, bag, principal.user_id, REASON_MEMBER_ACTIVE)


def join_team(app, principal: Principal, directory, payload: dict) -> dict:
    bag = _bag(app, directory)
    if bag is None:
        return _join_hosted(principal, directory, payload)
    return _join_memory(directory, principal, bag, payload)


def set_share(app, principal: Principal, directory, payload: dict) -> dict:
    bag = _bag(app, directory)
    if bag is None:
        return _share_hosted(principal, directory, payload)
    return _set_share_memory(directory, principal, bag, payload)


def leave_team(app, principal: Principal, directory, payload: dict) -> dict:
    bag = _bag(app, directory)
    if bag is None:
        return _leave_hosted(principal, directory, payload)
    return _leave_memory(directory, principal, bag, payload)


def issue_invite(app, principal: Principal, directory, payload: dict) -> dict:
    bag = _bag(app, directory)
    if bag is None:
        return _issue_hosted(principal, directory, payload)
    return _issue_memory(directory, principal, bag, payload)


def propose_main_race(app, principal: Principal, directory, payload: dict) -> dict:
    bag = _bag(app, directory)
    if bag is None:
        fail(404, REASON_MAIN_RACE_MISSING)
    return _propose_memory(directory, principal, bag, payload)


def decide_proposal(app, principal: Principal, directory, proposal_id: str, accept: bool, payload: dict) -> dict:
    bag = _bag(app, directory)
    if bag is None:
        fail(404, REASON_MAIN_RACE_MISSING)
    return _decide_memory(directory, principal, bag, proposal_id, accept, payload)


def coach_read(app, principal: Principal, directory, athlete_id: str) -> dict:
    bag = _bag(app, directory)
    if bag is None:
        return _coach_hosted(principal, directory, athlete_id)
    return _coach_read_memory(directory, principal, bag, athlete_id)


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _user_client(directory, principal: Principal):
    token = principal.token
    if not isinstance(token, str) or not token:
        raise ApiError(401, "Sign in again.")
    try:
        client = directory._user_client(token)
        user_id = directory._token_user(client, token)
    except CloudAuthError as exc:
        raise ApiError(401, "Sign in again.") from exc
    return client, user_id


def _unavailable(exc: BaseException) -> bool:
    text = " ".join(
        [
            str(exc),
            str(getattr(exc, "message", "") or ""),
            str(getattr(exc, "details", "") or ""),
            str(getattr(exc, "code", "") or ""),
        ]
    ).lower()
    if "team_members" not in text and "join_team" not in text and "teams" not in text:
        return False
    return (
        "does not exist" in text
        or "schema cache" in text
        or "could not find" in text
        or "pgrst202" in text
        or "pgrst205" in text
        or "42p01" in text
    )


def _call(action):
    try:
        return action()
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, "Sign in again.") from exc
    except Exception as exc:
        if _unavailable(exc):
            raise ApiError(503, "Teams are not available yet. Run migration 023.") from exc
        raise ApiError(503, "The team could not be saved.") from exc


def _latest_attempt(client, user_id: str) -> str:
    result = (
        client.table("team_join_attempts")
        .select("reason_code")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    rows = _rows(result)
    if not rows:
        return REASON_JOIN_REJECTED
    reason = rows[0].get("reason_code")
    if reason in {REASON_JOIN_REJECTED, REASON_JOIN_EXPIRED, REASON_ADULT_REQUIRED}:
        return str(reason)
    return REASON_JOIN_REJECTED


def _member_rows(client, user_id: str) -> list:
    result = (
        client.table("team_members")
        .select("team_id,share,status,joined_at")
        .eq("athlete_id", user_id)
        .execute()
    )
    return _rows(result)


def _coach_label(client) -> str:
    try:
        result = client.rpc("athlete_coach_name").execute()
    except Exception as exc:
        text = str(exc).lower()
        if "athlete_coach_name" in text:
            return "your coach"
        raise
    data = getattr(result, "data", None)
    if isinstance(data, str) and data.strip():
        return data.strip()
    return "your coach"


def _home_from_rows(client, rows: list, reason: str) -> dict:
    active = [row for row in rows if row.get("status") == "active"]
    if not active:
        return {"member": None, "proposals": [], "changes": _hosted_changes(client, rows), "reason_code": reason}
    active.sort(key=lambda row: str(row.get("joined_at") or ""))
    member = active[-1]
    team_id = str(member.get("team_id") or "")
    return {
        "member": {
            "team_id": team_id,
            "coach_name": _coach_label(client),
            "status": "active",
            "share": public_share(member.get("share")),
            "reason_code": reason if reason != REASON_MEMBER_LEFT else REASON_MEMBER_ACTIVE,
        },
        "proposals": [],
        "changes": _hosted_changes(client, [member]),
        "reason_code": reason,
    }


def _hosted_changes(client, rows: list) -> list:
    """Coach removals already in the consent log. Proposals wait for a later table."""
    if not rows:
        return []
    team_id = str(rows[-1].get("team_id") or "")
    if not team_id:
        return []
    try:
        team = _rows(client.table("teams").select("coach_id").eq("id", team_id).limit(1).execute())
        log = _rows(
            client.table("team_consent_log")
            .select("id,reason_code,actor_id,created_at")
            .eq("team_id", team_id)
            .order("created_at")
            .execute()
        )
    except Exception:
        return []
    coach_id = str(team[0].get("coach_id") or "") if team else ""
    changes = []
    for row in log:
        if row.get("actor_id") != coach_id or row.get("reason_code") != REASON_MEMBER_REMOVED:
            continue
        changes.append(
            {
                "id": str(row.get("id") or ""),
                "at": str(row.get("created_at") or ""),
                "reason_code": REASON_MEMBER_REMOVED,
                "summary": "Removed you from the team.",
            }
        )
    return changes


def _home_hosted(principal: Principal, directory, reason: str) -> dict:
    def run():
        client, user_id = _user_client(directory, principal)
        return _home_from_rows(client, _member_rows(client, user_id), reason)

    return _call(run)


def _join_hosted(principal: Principal, directory, payload: dict) -> dict:
    def run():
        client, user_id = _user_client(directory, principal)
        rows = _member_rows(client, user_id)
        if any(row.get("status") == "active" for row in rows):
            fail(400, REASON_ALREADY_MEMBER)
        adult = adult_confirmed(payload)
        if not adult:
            client.rpc("join_team", {"p_code": invite_code(payload), "p_adult": False}).execute()
            fail(400, _latest_attempt(client, user_id))
        share = join_share(payload)
        result = client.rpc("join_team", {"p_code": invite_code(payload), "p_adult": True}).execute()
        team_id = getattr(result, "data", None)
        if not team_id:
            fail(400, _latest_attempt(client, user_id))
        wanted = stored_share(share)
        if wanted != stored_share(default_share()):
            client.table("team_members").update({"share": wanted}).eq("team_id", team_id).eq(
                "athlete_id", user_id
            ).execute()
        return _home_from_rows(client, _member_rows(client, user_id), REASON_JOIN_ACCEPTED)

    return _call(run)


def _share_hosted(principal: Principal, directory, payload: dict) -> dict:
    def run():
        client, user_id = _user_client(directory, principal)
        rows = [row for row in _member_rows(client, user_id) if row.get("status") == "active"]
        if not rows:
            fail(404, REASON_MEMBER_MISSING)
        rows.sort(key=lambda row: str(row.get("joined_at") or ""))
        member = rows[-1]
        nxt = share_update(payload, public_share(member.get("share")))
        wanted = stored_share(nxt)
        reason = REASON_SHARE_UNCHANGED
        if wanted != stored_share(public_share(member.get("share"))):
            client.table("team_members").update({"share": wanted}).eq("team_id", member["team_id"]).eq(
                "athlete_id", user_id
            ).execute()
            reason = REASON_SHARE_SET
        return _home_from_rows(client, _member_rows(client, user_id), reason)

    return _call(run)


def _leave_hosted(principal: Principal, directory, payload: dict) -> dict:
    if not confirmed(payload):
        fail(400, REASON_CONFIRM_REQUIRED)

    def run():
        client, user_id = _user_client(directory, principal)
        rows = [row for row in _member_rows(client, user_id) if row.get("status") == "active"]
        if not rows:
            fail(404, REASON_MEMBER_MISSING)
        client.table("team_members").update({"status": "left"}).eq("athlete_id", user_id).eq(
            "status", "active"
        ).execute()
        return _home_from_rows(client, _member_rows(client, user_id), REASON_MEMBER_LEFT)

    return _call(run)


def _issue_hosted(principal: Principal, directory, payload: dict) -> dict:
    if principal.role != "coach":
        fail(404, REASON_COACH_REQUIRED)
    if not adult_confirmed(payload):
        fail(400, REASON_ADULT_REQUIRED)
    code = invite_code(payload)
    if not code_ok(code):
        fail(400, REASON_INVITE_INVALID)

    def run():
        client, user_id = _user_client(directory, principal)
        existing = _rows(client.table("teams").select("id").eq("coach_id", user_id).limit(1).execute())
        if existing:
            team_id = existing[0]["id"]
        else:
            created = client.table("teams").insert(
                {"coach_id": user_id, "coach_adult_confirmed_at": _iso(_now())}
            ).execute()
            made = _rows(created)
            if not made:
                raise ApiError(503, "The team could not be saved.")
            team_id = made[0].get("id")
        try:
            result = client.rpc("issue_team_invite", {"p_team_id": team_id, "p_code": code}).execute()
        except Exception as exc:
            text = str(exc).lower()
            if "not available" in text or "23505" in text or "duplicate" in text:
                fail(400, REASON_INVITE_TAKEN)
            if "8 character" in text:
                fail(400, REASON_INVITE_INVALID)
            raise
        expires = getattr(result, "data", None)
        return {"expires_at": str(expires or ""), "reason_code": REASON_INVITE_ISSUED}

    return _call(run)


def _coach_hosted(principal: Principal, directory, athlete_id: str) -> dict:
    if principal.role != "coach":
        fail(404, REASON_COACH_REQUIRED)
    if not isinstance(athlete_id, str) or not athlete_id or len(athlete_id) > 128:
        fail(404, REASON_MEMBER_MISSING)

    def run():
        client, _user_id = _user_client(directory, principal)
        result = client.rpc("coach_read_member", {"p_athlete_id": athlete_id}).execute()
        data = getattr(result, "data", None)
        if isinstance(data, dict) and data.get("athlete_id"):
            rows = _rows(
                client.table("team_members")
                .select("share,status")
                .eq("athlete_id", athlete_id)
                .eq("status", "active")
                .limit(1)
                .execute()
            )
            share = public_share(rows[0].get("share") if rows else None)
            return {
                "display_name": str(data.get("display_name") or "Athlete"),
                "team_id": str(data.get("team_id") or ""),
                "athlete_id": str(data.get("athlete_id") or ""),
                "status": "active",
                "share": share,
                "reason_code": REASON_MEMBER_ACTIVE,
            }
        rows = _rows(
            client.table("team_members").select("status").eq("athlete_id", athlete_id).execute()
        )
        if rows:
            fail(404, REASON_MEMBER_LEFT)
        fail(404, REASON_MEMBER_MISSING)

    return _call(run)
