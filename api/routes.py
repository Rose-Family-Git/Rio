# routes.py — thin HTTP handlers. The season work is in season_service.

"""Sign-in, the current athlete, and the season routes.

Strava, insights, and the screen reads live in their own routers.
A result is saved before any insight task is scheduled.
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Request, Response
from pydantic import BaseModel, ConfigDict

from api.concurrency import require_digest
from api.errors import ApiError
from api.identity import (
    clear_session_cookie,
    principal_from_cookie,
    set_session_cookie,
    set_theme_cookie,
    sign_in_hosted,
    sign_in_local,
    sign_out,
)
from api.prefs import athlete_payload
from api.season_service import (
    apply_main_race,
    apply_smaller_race,
    clear_current,
    apply_race_adjust_keep,
    apply_race_adjustment,
    commit_done,
    commit_stored_race_time,
    commit_text,
    delete_past,
    fix_race_date,
    generate,
    ignore_mark,
    list_seasons,
    open_season,
    remember_note,
    season_payload,
    tick_race_checklist,
    viewer,
)
from ui.accounts import AccountError
from ui.cloud_store import SIGNIN_UNAVAILABLE, CloudAuthError

auth_router = APIRouter(prefix="/auth", tags=["auth"])
season_router = APIRouter(prefix="/seasons", tags=["seasons"])
health_router = APIRouter(tags=["health"])


class SignInBody(BaseModel):
    email: str
    password: str


class GenerateBody(BaseModel):
    current_time: str
    start_date: str
    goal_time: str
    goal_date: str
    usual_long_m: int | None = None
    weekly_km: float | None = None


class ResultBody(BaseModel):
    date: str
    text: str = ""
    slots: list | None = None
    intervals: str | None = None
    note: dict | None = None
    auto_laps_undo: bool | None = None


class WatchlessBody(BaseModel):
    date: str
    outcome: str = ""
    time: str = ""
    note: dict | None = None
    missed: bool = False
    auto_laps_undo: bool | None = None


class EaseBody(BaseModel):
    """The day the athlete tapped. The next same-family session is the one that eases."""

    date: str


class AdjustBody(BaseModel):
    """Too hard, move, skip, or undo. Extra keys are checked for a score."""

    model_config = ConfigDict(extra="allow")
    date: str | None = None


class NoteBody(BaseModel):
    date: str
    note: dict
    viewed: bool = False


class DeleteBody(BaseModel):
    current_time: str
    start_date: str
    goal_time: str
    goal_date: str
    confirm: bool = False


class ConfirmBody(BaseModel):
    confirm: bool = False


class RaceDateBody(BaseModel):
    """Fix my race date. A different goal_time is refused and the race stays."""

    goal_time: str | None = None


class MainRaceBody(BaseModel):
    """A new goal date for the 800. Extra keys are checked for a score."""

    model_config = ConfigDict(extra="allow")
    goal_date: str | None = None


class RaceTimeBody(BaseModel):
    """One 800 race time. A shorter race is not a personal best."""

    model_config = ConfigDict(extra="allow")
    date: str | None = None
    time: str | None = None


class RaceAdjustBody(BaseModel):
    """A race result, or Keep my plan. Extra keys are checked for a score."""

    model_config = ConfigDict(extra="allow")
    date: str | None = None
    time: str | None = None
    keep: str | bool | None = None


class IgnoreWeekBody(BaseModel):
    """Leave one stored mark out of the replay. `choice` is not a field."""

    model_config = ConfigDict(extra="forbid")
    week: int


class RaceChecklistBody(BaseModel):
    """One tick, or the goal race's start time. Extra keys are ignored by the rule."""

    model_config = ConfigDict(extra="allow")
    id: str | None = None
    ticked: bool | None = None
    start_time: str | None = None


class RaceBody(BaseModel):
    """One smaller race: the day, the distance in meters, and an optional name."""

    model_config = ConfigDict(extra="allow")
    date: str | None = None
    meters: int | None = None
    name: str | None = None


class MoveRaceBody(BaseModel):
    """The day a smaller race moves onto."""

    model_config = ConfigDict(extra="allow")
    date: str | None = None


def _refuse_score(payload: object) -> None:
    """Refuse a score, a probability, or a readiness value on these writes."""
    from api.insight_flow import reject_score

    reject_score(payload)
    if _has_score_key(payload):
        raise ApiError(400, "A plan with a score is rejected.")


def _has_score_key(value: object) -> bool:
    if isinstance(value, dict):
        if "score" in value:
            return True
        return any(_has_score_key(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_score_key(item) for item in value)
    return False


def _race_payload(body: BaseModel) -> dict:
    payload = body.model_dump(exclude_unset=True)
    extra = body.__pydantic_extra__
    if isinstance(extra, dict):
        payload.update(extra)
    return payload


def _race_response(request: Request, who, resolved: dict, saved: dict) -> dict:
    payload = _body(request, who, resolved, saved["season"], committed=saved["changed"])
    payload["reason_code"] = saved["reason_code"]
    if saved.get("race") is not None:
        payload["race"] = saved["race"]
    return payload


def _principal(request: Request):
    settings = request.app.state.settings
    raw = request.cookies.get(settings.cookie_name)
    who = principal_from_cookie(
        request.app,
        request.app.state.directory,
        request.app.state.accounts_path,
        raw,
    )
    if who is None:
        raise ApiError(401, "Sign in again.")
    return who


def _queue_insight(background: BackgroundTasks, request: Request, who, resolved, season, day: str, detail: str) -> dict:
    """Pending when a hard day can take a note. The plan is already saved."""
    from api.insight_flow import after_result

    skipped = {"status": "skipped", "date": day, "id": ""}
    session = next(
        (
            item
            for item in season.plan.get("sessions") or []
            if isinstance(item, dict) and str(item.get("date") or "") == day
        ),
        None,
    )
    actual = season.actuals.get(day) if isinstance(season.actuals, dict) else None
    mark = str(actual.get("mark") or "") if isinstance(actual, dict) else ""
    if not isinstance(session, dict) or not mark:
        return skipped
    return after_result(
        background,
        request.app,
        who,
        request.app.state.directory,
        resolved["today"],
        season,
        session,
        mark,
        detail,
    )


def _body(request: Request, who, resolved: dict, season, **kwargs) -> dict:
    from api.activity_merge import attach_activities

    attach_activities(request.app, who, season)
    return season_payload(season, resolved, **kwargs)


def _resolved(request: Request):
    who = _principal(request)
    try:
        resolved = viewer(who, request.app.state.directory)
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc
    return who, resolved


def _current(request: Request, who, today):
    """The open season, or None. A stale If-Match is refused before a write."""
    try:
        season = open_season(who, request.app.state.directory, today)
    except ApiError as exc:
        if exc.status != 404:
            raise
        season = None
    require_digest(request, None if season is None else season.digest)
    return season


@health_router.get("/health")
def health() -> dict:
    return {"ok": True}


@health_router.get("/health/auth")
def health_auth() -> dict:
    """Uptime only. The auth diagnostic is not public and does not call Supabase."""
    return {"ok": True}


@auth_router.post("/sign-in")
def sign_in(body: SignInBody, request: Request, response: Response) -> dict:
    directory = request.app.state.directory
    try:
        if directory is not None:
            sid, issued, session = sign_in_hosted(directory, body.email, body.password)
            kind = "hosted"
        else:
            sid, issued, session = sign_in_local(
                request.app,
                request.app.state.accounts_path,
                body.email,
                body.password,
            )
            kind = "local"
    except CloudAuthError as exc:
        status = 503 if str(exc) == SIGNIN_UNAVAILABLE else 401
        raise ApiError(status, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc
    set_session_cookie(response, request.app.state.settings, sid, issued)
    return {
        "email": session.get("email") or "",
        "display_name": session.get("display_name") or "",
        "kind": kind,
    }


@auth_router.post("/sign-out")
def log_out(request: Request, response: Response) -> dict:
    settings = request.app.state.settings
    sign_out(request.app, request.app.state.directory, request.cookies.get(settings.cookie_name))
    clear_session_cookie(response, settings)
    return {"ok": True}


@auth_router.get("/me")
def me(request: Request) -> dict:
    who, resolved = _resolved(request)
    payload = athlete_payload(who, resolved)
    # The next planned day is on Home. Opening the season here held every
    # page, including the sign-in button, on a full plan read.
    payload["next_session"] = None
    from api.intervals_config import configured as intervals_configured
    from api.legal import attach_status

    payload["intervals_configured"] = intervals_configured()
    return attach_status(payload, who, request.app.state.directory)


@auth_router.get("/session")
def session(request: Request, response: Response) -> dict:
    """The page probe. A missing session is 200, so a public page does not log a 401."""
    try:
        who, resolved = _resolved(request)
    except ApiError as exc:
        if exc.status == 401:
            return {"signed_in": False}
        raise
    payload = athlete_payload(who, resolved)
    payload["next_session"] = None
    payload["signed_in"] = True
    from api.intervals_config import configured as intervals_configured
    from api.legal import attach_status

    payload["intervals_configured"] = intervals_configured()

    attach_status(payload, who, request.app.state.directory)
    set_theme_cookie(response, payload)
    return payload


@season_router.get("/current")
def current_season(request: Request) -> dict:
    who, resolved = _resolved(request)
    season = open_season(who, request.app.state.directory, resolved["today"])
    return _body(request, who, resolved, season)


@season_router.get("/current/recap")
def current_recap(request: Request, phase: int | None = None) -> dict:
    """Block recap and season recap for the open season. This read does not write."""
    if phase is not None and (phase < 1 or phase > 8):
        raise ApiError(400, "That phase is not in this season.", reason_code="recap_phase_refused")
    who, resolved = _resolved(request)
    season = open_season(who, request.app.state.directory, resolved["today"], repair=False)
    from api.activity_merge import attach_activities

    attach_activities(request.app, who, season)
    bikes: list = []
    try:
        from api.bike_store import load_rows

        bikes = load_rows(who, request.app.state.directory)
    except ApiError:
        # A missing bike table is an empty set on this read, the same as Plan.
        bikes = []
    plan = season.plan if isinstance(season.plan, dict) else {}
    sessions = plan.get("sessions") if isinstance(plan.get("sessions"), list) else []
    from datetime import date as date_cls

    try:
        start = date_cls.fromisoformat(str(plan.get("start_date") or season.inputs[1]))
        goal = date_cls.fromisoformat(str(season.inputs[3]))
    except ValueError as exc:
        raise ApiError(400, "This season has no dates.") from exc
    length = plan.get("season_length_weeks")
    from ui.recap_block import recap_report
    from ui.week_review import race_dates_of

    return recap_report(
        sessions=sessions,
        actuals=season.actuals if isinstance(season.actuals, dict) else {},
        marks=season.marks if isinstance(season.marks, dict) else {},
        activities=season.activities if isinstance(season.activities, list) else [],
        bikes=bikes if isinstance(bikes, list) else [],
        today=resolved.get("today") if isinstance(resolved.get("today"), date_cls) else None,
        start=start,
        goal=goal,
        length=length if isinstance(length, int) and not isinstance(length, bool) else None,
        phase=phase,
        race_dates=race_dates_of(plan),
        current_time=season.inputs[0],
        goal_time=season.inputs[2],
    )


@season_router.post("")
def create_season(body: GenerateBody, request: Request) -> dict:
    who, resolved = _resolved(request)
    _current(request, who, resolved["today"])
    season = generate(
        who,
        request.app.state.directory,
        resolved["today"],
        body.model_dump(exclude_unset=True),
    )
    payload = _body(request, who, resolved, season, committed=True)
    payload["strava_offer"] = False
    return payload


@season_router.post("/current/results")
def post_result(body: ResultBody, request: Request, background: BackgroundTasks) -> dict:
    who, resolved = _resolved(request)
    _current(request, who, resolved["today"])
    season, changed, note_saved = commit_text(
        who,
        request.app.state.directory,
        resolved["today"],
        body.date,
        body.text,
        body.slots,
        body.intervals,
        body.note,
        body.auto_laps_undo,
    )
    payload = _body(request, who, resolved, season, committed=changed, note_saved=note_saved)
    if changed:
        payload["insight"] = _queue_insight(background, request, who, resolved, season, body.date, body.text)
    else:
        payload["insight"] = {"status": "skipped", "date": body.date, "id": ""}
    return payload


@season_router.post("/current/watchless")
def post_watchless(body: WatchlessBody, request: Request, background: BackgroundTasks) -> dict:
    who, resolved = _resolved(request)
    _current(request, who, resolved["today"])
    if body.missed:
        from api.season_service import commit_missed

        season, changed, note_saved = commit_missed(
            who,
            request.app.state.directory,
            resolved["today"],
            body.date,
        )
    else:
        season, changed, note_saved = commit_done(
            who,
            request.app.state.directory,
            resolved["today"],
            body.date,
            body.outcome,
            body.time,
            body.note,
            body.auto_laps_undo,
        )
    payload = _body(request, who, resolved, season, committed=changed, note_saved=note_saved)
    if changed:
        payload["insight"] = _queue_insight(background, request, who, resolved, season, body.date, body.time)
    else:
        payload["insight"] = {"status": "skipped", "date": body.date, "id": ""}
    return payload


@season_router.post("/current/ease")
def post_ease(body: EaseBody, request: Request) -> dict:
    """One tap eases the next same-family session within 21 days by one rung."""
    from api.season_service import apply_ease

    who, resolved = _resolved(request)
    season = _current(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    saved = apply_ease(who, request.app.state.directory, season, body.date)
    payload = _body(request, who, resolved, saved["season"], committed=saved["changed"])
    payload["reason_code"] = saved["reason_code"]
    return payload


def _adjust_day(body: AdjustBody) -> str:
    text = body.date.strip() if isinstance(body.date, str) else ""
    if not text:
        raise ApiError(400, "That day is not in this season.")
    return text


def _post_adjust(request: Request, body: AdjustBody, action: str) -> dict:
    """Too hard, move, skip, or undo. A score on the body is refused."""
    from api.season_service import apply_move, apply_skip, apply_too_hard, apply_undo

    _refuse_score(_race_payload(body))
    who, resolved = _resolved(request)
    season = _current(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    today = resolved["today"]
    directory = request.app.state.directory
    if action == "undo":
        saved = apply_undo(who, directory, season, today)
    else:
        day = _adjust_day(body)
        if action == "too-hard":
            saved = apply_too_hard(who, directory, season, today, day)
        elif action == "move":
            saved = apply_move(who, directory, season, today, day)
        else:
            saved = apply_skip(who, directory, season, today, day)
    payload = _body(request, who, resolved, saved["season"], committed=saved["changed"])
    payload["reason_code"] = saved["reason_code"]
    return payload


@season_router.post("/current/too-hard")
def post_too_hard(body: AdjustBody, request: Request) -> dict:
    """Too hard. The next same-family session steps one rung."""
    return _post_adjust(request, body, "too-hard")


@season_router.post("/current/move")
def post_move(body: AdjustBody, request: Request) -> dict:
    """Move a missed quality day once inside its week."""
    return _post_adjust(request, body, "move")


@season_router.post("/current/skip")
def post_skip(body: AdjustBody, request: Request) -> dict:
    """Skip the day. No mark is written."""
    return _post_adjust(request, body, "skip")


@season_router.post("/current/undo")
def post_undo(body: AdjustBody, request: Request) -> dict:
    """Same-day undo. A later day is refused."""
    return _post_adjust(request, body, "undo")


@season_router.post("/current/main-race")
def post_main_race(body: MainRaceBody, request: Request) -> dict:
    """Move the taper and the 800. A date inside the 15-day taper is refused."""
    who, resolved = _resolved(request)
    payload = _race_payload(body)
    _refuse_score(payload)
    season = _current(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    saved = apply_main_race(who, request.app.state.directory, season, resolved["today"], payload.get("goal_date"))
    body_out = _body(request, who, resolved, saved["season"], committed=saved["changed"])
    body_out["reason_code"] = saved["reason_code"]
    return body_out


@season_router.post("/current/race-time")
def post_race_time(body: RaceTimeBody, request: Request) -> dict:
    """Save an 800 race time. It feeds pace and does not mark the week."""
    who, resolved = _resolved(request)
    payload = _race_payload(body)
    _refuse_score(payload)
    season = _current(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    day = payload.get("date")
    if not isinstance(day, str):
        raise ApiError(400, "That day is not the 800.", reason_code="race_time_refused")
    saved = commit_stored_race_time(who, request.app.state.directory, season, day, payload.get("time"))
    body_out = _body(request, who, resolved, saved["season"], committed=True)
    body_out["reason_code"] = saved["reason_code"]
    body_out["reason_codes"] = saved["reason_codes"]
    body_out["pb"] = saved["pb"]
    return body_out


@season_router.post("/current/race-adjustment")
def post_race_adjustment(body: RaceAdjustBody, request: Request) -> dict:
    """Two non-taper weeks after a race, or Keep my plan the same day."""
    from ui.race_adjust import KEEP

    payload = _race_payload(body)
    _refuse_score(payload)
    if _has_score_key(payload) or _has_mark(payload):
        raise ApiError(400, "A plan with a score is rejected.", reason_code="race_adjust_refused")
    who, resolved = _resolved(request)
    season = _current(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    directory = request.app.state.directory
    today = resolved["today"]
    if payload.get("keep") in (True, KEEP):
        saved = apply_race_adjust_keep(who, directory, season, today)
    else:
        day = payload.get("date")
        if not isinstance(day, str) or not day.strip():
            raise ApiError(400, "That day is not a race.", reason_code="race_adjust_refused")
        saved = apply_race_adjustment(
            who,
            directory,
            season,
            today,
            day.strip(),
            payload.get("time"),
            payload.get("splits"),
        )
    body_out = _body(request, who, resolved, saved["season"], committed=saved["changed"])
    body_out["reason_code"] = saved["reason_code"]
    body_out["reason_codes"] = saved["reason_codes"]
    if saved.get("keep"):
        body_out["keep"] = saved["keep"]
    return body_out


def _has_mark(value: object) -> bool:
    if isinstance(value, dict):
        if "mark" in value:
            return True
        return any(_has_mark(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_mark(item) for item in value)
    return False


@season_router.post("/current/race-date")
def post_race_date(body: RaceDateBody, request: Request) -> dict:
    """Move a stored 800 onto the goal date. Past weeks stay when the season has a mark."""
    who, resolved = _resolved(request)
    try:
        season = open_season(who, request.app.state.directory, resolved["today"], repair=False)
    except ApiError as exc:
        if exc.status != 404:
            raise
        raise ApiError(404, "No current season.") from exc
    require_digest(request, season.digest)
    changed = fix_race_date(
        who,
        request.app.state.directory,
        season,
        resolved["today"],
        goal_time=body.goal_time,
    )
    return _body(request, who, resolved, season, committed=changed)


@season_router.post("/current/ignore")
def post_ignore(body: IgnoreWeekBody, request: Request) -> dict:
    """Replay the season without one stored mark. The mark itself stays stored."""
    who, resolved = _resolved(request)
    try:
        season = open_season(who, request.app.state.directory, resolved["today"], repair=False)
    except ApiError as exc:
        if exc.status != 404:
            raise
        raise ApiError(404, "No current season.") from exc
    require_digest(request, season.digest)
    changed = ignore_mark(
        who,
        request.app.state.directory,
        season,
        resolved["today"],
        body.week,
    )
    return _body(request, who, resolved, season, committed=changed)


@season_router.post("/current/race-checklist")
def post_race_checklist(body: RaceChecklistBody, request: Request) -> dict:
    """Tick one item on the goal-race list, or store the start time."""
    who, resolved = _resolved(request)
    _current(request, who, resolved["today"])
    payload = body.model_dump(exclude_unset=True)
    extra = body.__pydantic_extra__
    if isinstance(extra, dict):
        payload.update(extra)
    return tick_race_checklist(who, request.app.state.directory, resolved["today"], payload)


@season_router.post("/current/races")
def post_race(body: RaceBody, request: Request) -> dict:
    """Replace one day with a smaller race. The other days stay."""
    who, resolved = _resolved(request)
    season = _current(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    saved = apply_smaller_race(
        who,
        request.app.state.directory,
        season,
        "add",
        _race_payload(body),
    )
    return _race_response(request, who, resolved, saved)


@season_router.patch("/current/races/{race_id}")
def patch_race(race_id: str, body: MoveRaceBody, request: Request) -> dict:
    """Move one smaller race onto another day. The old day is restored."""
    who, resolved = _resolved(request)
    season = _current(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    saved = apply_smaller_race(
        who,
        request.app.state.directory,
        season,
        "move",
        _race_payload(body),
        race_id,
    )
    return _race_response(request, who, resolved, saved)


@season_router.delete("/current/races/{race_id}")
def delete_race_route(race_id: str, request: Request) -> dict:
    """Delete one smaller race and restore that day."""
    who, resolved = _resolved(request)
    season = _current(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    saved = apply_smaller_race(
        who,
        request.app.state.directory,
        season,
        "delete",
        {},
        race_id,
    )
    return _race_response(request, who, resolved, saved)


@season_router.post("/current/notes")
def post_note(body: NoteBody, request: Request) -> dict:
    who, resolved = _resolved(request)
    _current(request, who, resolved["today"])
    season = remember_note(
        who,
        request.app.state.directory,
        resolved["today"],
        body.date,
        body.note,
        body.viewed,
    )
    return _body(request, who, resolved, season, note_saved=True)


@season_router.post("/current/clear")
def clear_marks(body: ConfirmBody, request: Request) -> dict:
    who, resolved = _resolved(request)
    _current(request, who, resolved["today"])
    season = clear_current(who, request.app.state.directory, resolved["today"], body.confirm)
    return _body(request, who, resolved, season, committed=True)


@season_router.post("/reset")
def reset_plan(body: ConfirmBody, request: Request) -> dict:
    """Delete every stored season. The account stays. confirm must be true."""
    if body.confirm is not True:
        raise ApiError(400, "Confirm to reset the plan.")
    who, resolved = _resolved(request)
    _current(request, who, resolved["today"])
    from api.account_flow import reset_seasons_for

    reset_seasons_for(who, request.app.state.directory)
    return {"reset": True}


@season_router.get("/past")
def past_seasons(request: Request) -> dict:
    who, resolved = _resolved(request)
    date_format = resolved["prefs"]["date_format"]
    past, opened = list_seasons(who, request.app.state.directory, resolved["today"], date_format)
    return {
        "today": resolved["today"].isoformat(),
        "seasons": past,
        "open": opened,
    }


@season_router.delete("/past")
def remove_season(body: DeleteBody, request: Request) -> dict:
    who, resolved = _resolved(request)
    return delete_past(
        who,
        request.app.state.directory,
        resolved["today"],
        body.model_dump(),
        resolved["prefs"]["date_format"],
    )
