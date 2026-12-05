# team_routes.py — athlete join, share, leave, and the coach's next read.

"""Closed gates are a missing path. A signed-in athlete joins with an
8-character code and the 18+ check. Toggles write consent rows.
Leaving is visible on the coach's next request.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from api.errors import ApiError
from api.flags import REASON_TEAMS_FLAG_OFF, teams_access
from api.insight_flow import reject_score
from api.routes import _resolved
from api.team_rules import REASON_SHARE_INVALID, json_object
from api.team_store import (
    coach_read,
    decide_proposal,
    issue_invite,
    join_team,
    leave_team,
    load_home,
    propose_main_race,
    set_share,
)

router = APIRouter(prefix="/teams", tags=["teams"])


def _open(request: Request):
    settings = request.app.state.settings
    if not settings.feature_teams:
        raise ApiError(404, "Not found.", reason_code=REASON_TEAMS_FLAG_OFF)
    who, _resolved_view = _resolved(request)
    allowed, reason = teams_access(
        who.email,
        who.user_id,
        enabled=True,
        users=settings.feature_teams_users,
    )
    if not allowed:
        raise ApiError(404, "Not found.", reason_code=reason)
    return who


async def _body(request: Request) -> dict:
    try:
        found = await request.json()
    except Exception as exc:
        raise ApiError(400, "That team update could not be read.", reason_code=REASON_SHARE_INVALID) from exc
    payload = json_object(found)
    reject_score(payload)
    return payload


@router.get("/me")
def team_home(request: Request) -> dict:
    who = _open(request)
    return load_home(request.app, who, request.app.state.directory)


@router.post("/join")
async def team_join(request: Request) -> dict:
    who = _open(request)
    return join_team(request.app, who, request.app.state.directory, await _body(request))


@router.patch("/me")
async def team_share(request: Request) -> dict:
    who = _open(request)
    return set_share(request.app, who, request.app.state.directory, await _body(request))


@router.post("/leave")
async def team_leave(request: Request) -> dict:
    who = _open(request)
    return leave_team(request.app, who, request.app.state.directory, await _body(request))


@router.post("/invites")
async def team_invite(request: Request) -> dict:
    who = _open(request)
    return issue_invite(request.app, who, request.app.state.directory, await _body(request))


@router.post("/proposals")
async def team_propose(request: Request) -> dict:
    who = _open(request)
    return propose_main_race(request.app, who, request.app.state.directory, await _body(request))


@router.post("/proposals/{proposal_id}/accept")
async def team_accept(proposal_id: str, request: Request) -> dict:
    who = _open(request)
    return decide_proposal(request.app, who, request.app.state.directory, proposal_id, True, await _body(request))


@router.post("/proposals/{proposal_id}/decline")
async def team_decline(proposal_id: str, request: Request) -> dict:
    who = _open(request)
    return decide_proposal(request.app, who, request.app.state.directory, proposal_id, False, await _body(request))


@router.get("/athletes/{athlete_id}")
def team_athlete(athlete_id: str, request: Request) -> dict:
    who = _open(request)
    return coach_read(request.app, who, request.app.state.directory, athlete_id)
