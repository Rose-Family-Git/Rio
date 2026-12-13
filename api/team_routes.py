# team_routes.py — membership, consent, coach reads, and coach writes.

"""The cookie is the session. The store uses that account's user token.

A closed flag, or an allowlist that leaves this account out, is a missing
path. Responses send Cache-Control: no-store from the app middleware.
Coach reads are the roster and one athlete. Strava stays off those payloads.
Coach writes place exercises and events. The athlete logs an exercise.
A coach can list the workouts prescribe allows for one day, lock that
day to one of them, or unlock it so rio's session returns.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.coach_view import athlete_detail, roster
from api.errors import ApiError
from api.flags import feature_teams_enabled, teams_access
from api.insight_flow import reject_score
from api.routes import _principal
from api.team_store import (
    accept_main_race,
    cancel_event,
    complete_exercise,
    create_team,
    decline_main_race,
    delete_exercise,
    issue_invite,
    join_team,
    leave_team,
    mine,
    patch_share,
    allowed_for_day,
    pick_session,
    place_event,
    place_exercises,
    remove_athlete,
    unlock_session,
    update_event,
    update_exercise,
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


class ExerciseBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    athlete_id: str | None = None
    placed_on: str = ""
    exercise_id: str = ""


class ExercisePatch(BaseModel):
    model_config = ConfigDict(extra="allow")

    placed_on: str | None = None
    exercise_id: str | None = None


class EventBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    athlete_id: str = ""
    event_on: str = ""
    kind: str = ""
    name: str = ""
    main: bool | None = None


class EventPatch(BaseModel):
    model_config = ConfigDict(extra="allow")

    event_on: str | None = None
    name: str | None = None


class SessionBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    template_id: str = ""


class WriteBody(BaseModel):
    model_config = ConfigDict(extra="allow")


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


@router.post("/mine/exercises/{assignment_id}/complete")
def post_complete(assignment_id: str, body: WriteBody, request: Request) -> dict:
    who = _open(request)
    return complete_exercise(who, request.app.state.directory, assignment_id, _incoming(body))


@router.post("/mine/events/{event_id}/accept")
def post_accept(event_id: str, body: WriteBody, request: Request) -> dict:
    who = _open(request)
    return accept_main_race(who, request.app.state.directory, event_id, _incoming(body))


@router.post("/mine/events/{event_id}/decline")
def post_decline(event_id: str, body: WriteBody, request: Request) -> dict:
    who = _open(request)
    return decline_main_race(who, request.app.state.directory, event_id, _incoming(body))


@router.post("/{team_id}/invites")
def post_invite(team_id: str, request: Request) -> dict:
    who = _open(request)
    return issue_invite(who, request.app.state.directory, team_id)


@router.post("/{team_id}/athletes/{athlete_id}/remove")
def post_remove(team_id: str, athlete_id: str, request: Request) -> dict:
    who = _open(request)
    return remove_athlete(who, request.app.state.directory, team_id, athlete_id)


@router.get("/{team_id}/roster")
def get_roster(team_id: str, request: Request) -> dict:
    who = _open(request)
    return roster(
        who,
        request.app.state.directory,
        team_id,
        today=date.today(),
        strava=getattr(request.app.state, "memory_strava", None),
    )


@router.get("/{team_id}/athletes/{athlete_id}")
def get_athlete(team_id: str, athlete_id: str, request: Request) -> dict:
    who = _open(request)
    return athlete_detail(
        who,
        request.app.state.directory,
        team_id,
        athlete_id,
        today=date.today(),
        strava=getattr(request.app.state, "memory_strava", None),
    )


@router.delete("/{team_id}/athletes/{athlete_id}")
def delete_athlete(team_id: str, athlete_id: str, request: Request) -> dict:
    who = _open(request)
    return remove_athlete(who, request.app.state.directory, team_id, athlete_id)


@router.post("/{team_id}/exercises")
def post_exercises(team_id: str, body: ExerciseBody, request: Request) -> dict:
    who = _open(request)
    return place_exercises(who, request.app.state.directory, team_id, _incoming(body))


@router.patch("/{team_id}/exercises/{assignment_id}")
def patch_exercise(team_id: str, assignment_id: str, body: ExercisePatch, request: Request) -> dict:
    who = _open(request)
    return update_exercise(who, request.app.state.directory, team_id, assignment_id, _incoming(body))


@router.delete("/{team_id}/exercises/{assignment_id}")
def delete_one_exercise(team_id: str, assignment_id: str, request: Request) -> dict:
    who = _open(request)
    return delete_exercise(who, request.app.state.directory, team_id, assignment_id)


@router.post("/{team_id}/events")
def post_event(team_id: str, body: EventBody, request: Request) -> dict:
    who = _open(request)
    return place_event(who, request.app.state.directory, team_id, _incoming(body))


@router.patch("/{team_id}/events/{event_id}")
def patch_event(team_id: str, event_id: str, body: EventPatch, request: Request) -> dict:
    who = _open(request)
    return update_event(who, request.app.state.directory, team_id, event_id, _incoming(body))


@router.delete("/{team_id}/events/{event_id}")
def delete_event(team_id: str, event_id: str, request: Request) -> dict:
    who = _open(request)
    return cancel_event(who, request.app.state.directory, team_id, event_id)


@router.get("/{team_id}/athletes/{athlete_id}/days/{day}/allowed-workouts")
def get_allowed_workouts(team_id: str, athlete_id: str, day: str, request: Request) -> dict:
    who = _open(request)
    return allowed_for_day(who, request.app.state.directory, team_id, athlete_id, day)


@router.post("/{team_id}/athletes/{athlete_id}/days/{day}/session")
def post_session(team_id: str, athlete_id: str, day: str, body: SessionBody, request: Request) -> dict:
    who = _open(request)
    return pick_session(who, request.app.state.directory, team_id, athlete_id, day, _incoming(body))


@router.delete("/{team_id}/athletes/{athlete_id}/days/{day}/session")
def delete_session(team_id: str, athlete_id: str, day: str, request: Request) -> dict:
    who = _open(request)
    return unlock_session(who, request.app.state.directory, team_id, athlete_id, day)
