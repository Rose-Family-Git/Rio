# admin_routes.py — accounts, the test season, and the startup photos.

"""Admin is the RIO_ADMIN_EMAIL login. Everyone else is refused.

The test season is a separate athlete. Loading it does not write this login's
plan. The hero file is the same JSON the Streamlit editor writes.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.account_flow import service_key_for
from api.errors import ApiError
from api.insight_flow import reject_score
from api.routes import _principal
from ui.access import viewer_is_admin
from ui.accounts import account_rows, normalize_email
from ui.cloud_store import CloudAuthError, MemoryDirectory
from ui.hero_config import load_rotation, save_rotation
from ui.sample_season import TestSeasonError, delete_test_season, load_test_season, read_test_bundle

router = APIRouter(prefix="/admin", tags=["admin"])


class ConfirmBody(BaseModel):
    confirm: bool = False


class HeroBody(BaseModel):
    photos: list


class RoleBody(BaseModel):
    """email and role. Extra keys are checked, including a score key."""

    model_config = ConfigDict(extra="allow")

    email: str = ""
    role: str = ""


REASON_ROLE_SET = "coach_role_set"
REASON_ROLE_REMOVED = "coach_role_removed"
REASON_ROLE_UNCHANGED = "coach_role_unchanged"
REASON_ROLE_REFUSED = "coach_role_refused"
REASON_MEMBERSHIP = "admin_membership_read"
_ROLE_KEYS = ("email", "role")
_MEMBER_STATUS = ("active", "left", "removed")


def _admin(request: Request):
    who = _principal(request)
    if not viewer_is_admin(who.email):
        raise ApiError(403, "That page is for the admin account.")
    return who


def _tools(request: Request, who):
    directory = request.app.state.directory
    if isinstance(directory, MemoryDirectory):
        strava = request.app.state.memory_strava
    else:
        from ui.strava_store import current_strava_store

        strava = current_strava_store()
    return directory, strava, service_key_for(directory), who.user_id, who.email


def _hero_path(request: Request):
    return getattr(request.app.state, "hero_path", None)


@router.get("/accounts")
def accounts(request: Request) -> dict:
    who = _admin(request)
    directory = request.app.state.directory
    if directory is not None:
        try:
            rows = directory.list_users(service_key_for(directory))
        except CloudAuthError as exc:
            raise ApiError(400, str(exc)) from exc
        if rows is None:
            return {"available": False, "accounts": []}
        cleaned = [
            {
                "email": row.get("email") or "",
                "display_name": row.get("display_name") or "",
                "role": row.get("role") or "athlete",
            }
            for row in rows
            if isinstance(row, dict)
        ]
        return {"available": True, "accounts": cleaned}
    rows = account_rows(request.app.state.accounts_path)
    return {
        "available": True,
        "accounts": [
            {"email": row["email"], "display_name": row["name"], "role": "athlete"}
            for row in rows
        ],
    }


@router.post("/test-season")
def load_season(request: Request) -> dict:
    who = _admin(request)
    directory, strava, key, caller_id, caller_email = _tools(request, who)
    try:
        loaded = load_test_season(
            directory,
            strava,
            key,
            caller_id=caller_id,
            caller_email=caller_email,
        )
    except TestSeasonError as exc:
        raise ApiError(400, str(exc)) from exc
    return {
        "loaded": True,
        "created": loaded.get("created") is True,
        "runs": loaded.get("runs") or 0,
        "name": "TEST Athlete",
    }


@router.get("/test-season")
def read_season(request: Request) -> dict:
    who = _admin(request)
    directory, strava, key, _caller_id, _caller_email = _tools(request, who)
    bundle = read_test_bundle(directory, strava, key)
    if not isinstance(bundle, dict):
        return {"loaded": False}
    inputs = bundle.get("inputs")
    shown = list(inputs) if isinstance(inputs, (list, tuple)) else []
    runs = bundle.get("runs")
    return {
        "loaded": True,
        "name": bundle.get("name") or "TEST Athlete",
        "inputs": shown,
        "runs": len(runs) if isinstance(runs, list) else 0,
        "plan": bundle.get("plan") if isinstance(bundle.get("plan"), dict) else {},
    }


@router.delete("/test-season")
def remove_season(body: ConfirmBody, request: Request) -> dict:
    if body.confirm is not True:
        raise ApiError(400, "Confirm the delete first.")
    who = _admin(request)
    directory, strava, key, caller_id, caller_email = _tools(request, who)
    try:
        removed = delete_test_season(
            directory,
            strava,
            key,
            caller_id=caller_id,
            caller_email=caller_email,
        )
    except TestSeasonError as exc:
        raise ApiError(400, str(exc)) from exc
    if removed:
        return {"deleted": True, "message": "TEST Athlete was removed."}
    return {"deleted": False, "message": "TEST Athlete is already gone."}


@router.get("/hero")
def hero(request: Request) -> dict:
    _admin(request)
    photos = load_rotation(_hero_path(request))
    return {
        "photos": [
            {
                "id": row["id"],
                "file": row["file"],
                "credit": row["credit"],
                "source": row["source"],
                "enabled": row["enabled"] is True,
            }
            for row in photos
        ]
    }


def preview_season(request: Request):
    """The TEST athlete as a season the screens can draw.

    None when that athlete has no plan. A non-admin is 403. This does not
    read or write the caller's season.
    """
    who = _admin(request)
    directory, strava, key, _caller_id, _caller_email = _tools(request, who)
    bundle = read_test_bundle(directory, strava, key)
    if not isinstance(bundle, dict) or not isinstance(bundle.get("plan"), dict):
        return None
    raw = bundle.get("inputs")
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    inputs = tuple(str(item) for item in raw)
    activities = bundle.get("activities") if isinstance(bundle.get("activities"), list) else []
    runs = bundle.get("runs") if isinstance(bundle.get("runs"), list) else []
    from api.season_service import OpenSeason
    from ui.cloud_session import season_digest

    season = OpenSeason(
        inputs=inputs,
        plan=bundle["plan"],
        marks={},
        actuals={},
        activities=activities,
        bases={},
        notes={},
        base_source="preview",
        digest=season_digest(inputs, bundle["plan"], {}, {}),
        display_name="TEST Athlete",
    )
    return season, len(runs)


@router.put("/hero")
def save_hero(body: HeroBody, request: Request) -> dict:
    _admin(request)
    try:
        stored = save_rotation(body.photos, _hero_path(request))
    except (ValueError, OSError) as exc:
        raise ApiError(400, str(exc)) from exc
    return {
        "saved": True,
        "photos": [
            {
                "id": row["id"],
                "file": row["file"],
                "credit": row["credit"],
                "source": row["source"],
                "enabled": row["enabled"] is True,
            }
            for row in stored
        ],
    }


def _role_payload(body: RoleBody) -> dict:
    payload = body.model_dump(exclude_unset=True)
    extra = body.model_extra or {}
    payload.update(extra)
    reject_score(payload)
    return payload


def _share(value: object) -> dict:
    raw = value if isinstance(value, dict) else {}
    return {
        "plan": raw.get("plan") is True,
        "results": raw.get("results") is True,
        "health": raw.get("health") is True,
    }


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _memory_memberships(directory) -> list:
    bag = getattr(directory, "api_teams", None)
    if not isinstance(bag, dict):
        return []
    teams = bag.get("teams") if isinstance(bag.get("teams"), list) else []
    members = bag.get("members") if isinstance(bag.get("members"), list) else []
    coach_of = {}
    for team in teams:
        if isinstance(team, dict) and team.get("id"):
            coach_of[team.get("id")] = _text(team.get("coach_id"))
    users = getattr(directory, "users", None)
    rows = []
    for member in members:
        if not isinstance(member, dict):
            continue
        status = member.get("status")
        if status not in _MEMBER_STATUS:
            continue
        athlete_id = _text(member.get("athlete_id"))
        coach_id = coach_of.get(member.get("team_id"), "")
        athlete = users.get(athlete_id) if isinstance(users, dict) else None
        coach = users.get(coach_id) if isinstance(users, dict) else None
        rows.append(
            {
                "team_id": _text(member.get("team_id")),
                "coach_name": _text(coach.get("display_name")) if isinstance(coach, dict) else "",
                "coach_email": _text(coach.get("email")) if isinstance(coach, dict) else "",
                "athlete_name": _text(athlete.get("display_name")) if isinstance(athlete, dict) else "",
                "athlete_email": _text(athlete.get("email")) if isinstance(athlete, dict) else "",
                "status": status,
                "share": _share(member.get("share")),
            }
        )
    rows.sort(key=lambda row: (row["coach_email"], row["athlete_email"], row["team_id"], row["status"]))
    return rows


def _hosted_memberships(directory, service_key: str) -> list:
    client = directory._client(service_key)
    teams = _rows(client.table("teams").select("id,coach_id").execute())
    members = _rows(client.table("team_members").select("team_id,athlete_id,status,share").execute())
    profiles = _rows(client.table("profiles").select("id,email,display_name").execute())
    by_id = {row.get("id"): row for row in profiles if row.get("id")}
    coach_of = {row.get("id"): row.get("coach_id") for row in teams if row.get("id")}
    rows = []
    for member in members:
        status = member.get("status")
        if status not in _MEMBER_STATUS:
            continue
        coach = by_id.get(coach_of.get(member.get("team_id")))
        athlete = by_id.get(member.get("athlete_id"))
        rows.append(
            {
                "team_id": _text(member.get("team_id")),
                "coach_name": _text(coach.get("display_name")) if isinstance(coach, dict) else "",
                "coach_email": _text(coach.get("email")) if isinstance(coach, dict) else "",
                "athlete_name": _text(athlete.get("display_name")) if isinstance(athlete, dict) else "",
                "athlete_email": _text(athlete.get("email")) if isinstance(athlete, dict) else "",
                "status": status,
                "share": _share(member.get("share")),
            }
        )
    rows.sort(key=lambda row: (row["coach_email"], row["athlete_email"], row["team_id"], row["status"]))
    return rows


@router.post("/role")
def set_coach_role(body: RoleBody, request: Request) -> dict:
    """Set or remove the coach role. Admin is not a value this route writes."""
    _admin(request)
    payload = _role_payload(body)
    if any(key not in _ROLE_KEYS for key in payload):
        raise ApiError(400, "Send an email and a role.", reason_code=REASON_ROLE_REFUSED)
    cleaned = normalize_email(payload.get("email"))
    target = payload.get("role")
    if cleaned is None:
        raise ApiError(400, "Enter an email address.", reason_code=REASON_ROLE_REFUSED)
    if target not in ("coach", "athlete"):
        raise ApiError(400, "Set coach or athlete.", reason_code=REASON_ROLE_REFUSED)
    directory = request.app.state.directory
    key = service_key_for(directory)
    if directory is None or not key or not callable(getattr(directory, "set_role", None)):
        raise ApiError(400, "Roles are set on the hosted account.", reason_code=REASON_ROLE_REFUSED)
    try:
        listed = directory.list_users(key)
    except CloudAuthError as exc:
        raise ApiError(400, "The account list isn't available on this server yet.", reason_code=REASON_ROLE_REFUSED) from exc
    if not isinstance(listed, list):
        raise ApiError(400, "The account list isn't available on this server yet.", reason_code=REASON_ROLE_REFUSED)
    found = None
    for row in listed:
        if isinstance(row, dict) and normalize_email(row.get("email")) == cleaned:
            found = row
            break
    if found is None:
        raise ApiError(400, "That account is not here.", reason_code=REASON_ROLE_REFUSED)
    current = found.get("role") or "athlete"
    if current not in ("athlete", "coach"):
        raise ApiError(400, "That account's role is not changed here.", reason_code=REASON_ROLE_REFUSED)
    stored_email = _text(found.get("email")) or cleaned
    if current == target:
        return {"email": stored_email, "role": current, "reason_code": REASON_ROLE_UNCHANGED}
    try:
        directory.set_role(found.get("id"), target, key)
    except CloudAuthError as exc:
        raise ApiError(400, "This role could not be saved.", reason_code=REASON_ROLE_REFUSED) from exc
    reason = REASON_ROLE_SET if target == "coach" else REASON_ROLE_REMOVED
    return {"email": stored_email, "role": target, "reason_code": reason}


@router.get("/membership")
def membership(request: Request) -> dict:
    """Team links for the admin. This route does not write a membership."""
    _admin(request)
    directory = request.app.state.directory
    key = service_key_for(directory)
    if directory is None or not key:
        return {"available": False, "memberships": [], "reason_code": REASON_MEMBERSHIP}
    if isinstance(directory, MemoryDirectory):
        return {
            "available": True,
            "memberships": _memory_memberships(directory),
            "reason_code": REASON_MEMBERSHIP,
        }
    try:
        rows = _hosted_memberships(directory, key)
    except CloudAuthError:
        return {"available": False, "memberships": [], "reason_code": REASON_MEMBERSHIP}
    except Exception:
        return {"available": False, "memberships": [], "reason_code": REASON_MEMBERSHIP}
    return {"available": True, "memberships": rows, "reason_code": REASON_MEMBERSHIP}
