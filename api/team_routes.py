# team_routes.py — membership and consent. Closed when the teams flag is off.

"""The cookie is the session. The store uses that account's user token.

A closed flag, or an allowlist that leaves this account out, is a missing
path. Responses send Cache-Control: no-store from the app middleware.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError
from api.flags import feature_teams_enabled, teams_access
from api.insight_flow import reject_score
from api.routes import _principal
from api.team_store import (
    accept_main_race,
    create_team,
    issue_invite,
    join_team,
    leave_team,
    mine,
    patch_share,
    remove_athlete,
)

router = APIRouter(prefix="/teams", tags=["teams"])


class CreateBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    adult: bool | None = None


class JoinBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    code: str = ""
    adult: bool | None = None
    consent_version: str = ""
    share: dict | None = None


class ShareBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    plan: bool | None = None
    results: bool | None = None
    health: bool | None = None


def _incoming(body: BaseModel) -> dict:
    payload = body.model_dump(exclude_unset=True)
    extra = body.model_extra or {}
    payload.update(extra)
    reject_score(payload)
    return payload


def _open(request: Request):
    """Missing when the pilot flag is off or this account is off the list."""
    if not feature_teams_enabled():
        raise ApiError(404, "Not Found")
    who = _principal(request)
    allowed, _reason = teams_access(who.email, who.user_id)
    if not allowed:
        raise ApiError(404, "Not Found")
    return who


@router.post("")
def post_team(body: CreateBody, request: Request) -> dict:
    who = _open(request)
    return create_team(who, request.app.state.directory, _incoming(body))


@router.post("/join")
def post_join(body: JoinBody, request: Request) -> dict:
    who = _open(request)
    return join_team(who, request.app.state.directory, _incoming(body))


@router.get("/mine")
def get_mine(request: Request) -> dict:
    who = _open(request)
    return mine(who, request.app.state.directory)


@router.patch("/mine/share")
def patch_mine_share(body: ShareBody, request: Request) -> dict:
    who = _open(request)
    return patch_share(who, request.app.state.directory, _incoming(body))


@router.post("/mine/leave")
def post_leave(request: Request) -> dict:
    who = _open(request)
    return leave_team(who, request.app.state.directory)


@router.post("/proposals/{event_id}/accept")
def post_accept(event_id: str, request: Request) -> dict:
    who = _open(request)
    return accept_main_race(who, request.app.state.directory, event_id)


@router.post("/{team_id}/invites")
def post_invite(team_id: str, request: Request) -> dict:
    who = _open(request)
    return issue_invite(who, request.app.state.directory, team_id)


@router.post("/{team_id}/athletes/{athlete_id}/remove")
def post_remove(team_id: str, athlete_id: str, request: Request) -> dict:
    who = _open(request)
    return remove_athlete(who, request.app.state.directory, team_id, athlete_id)
