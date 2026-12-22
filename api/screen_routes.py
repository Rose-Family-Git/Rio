# screen_routes.py — Home, Plan, Activity, Library, Profile, Settings, Session.

"""Reads for the pages step 3 will draw, and the settings those pages save.

None of these call the model. Settings does not rebuild the season.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from api.errors import ApiError
from api.prefs import athlete_payload, distance_units, prefs_payload
from api.identity import set_theme_cookie
from api.routes import _principal, _resolved
from api.goals import read_override, write_override
from api.screens import (
    activity_view,
    apply_settings,
    home_view,
    connection_notice,
    library_focus_view,
    library_view,
    plan_view,
    profile_view,
    session_view,
)
from api.season_service import open_named, open_season, parse_inputs
from api.activity_merge import attach_activities, streams_for
from api.optional_reads import log_compute_failure, optional_read

router = APIRouter(tags=["screens"])


class GoalBody(BaseModel):
    goal_time: str


class SettingsBody(BaseModel):
    pace_units: str | None = None
    timezone: str | None = None
    no_watch: bool | None = None
    easy_pace: str | None = None
    easy_pace_unit: str | None = None
    display_name: str | None = None
    preferred: str | None = None
    intro_seen: bool | None = None
    strava_prompt_seen: bool | None = None
    date_format: str | None = None
    start_date: str | None = None
    confirm_adapt: bool | None = None
    show_ids: bool | None = None
    compact: bool | None = None
    theme: str | None = None
    weekly_email: bool | None = None
    usual_long_m: int | None = None


def _preview(request: Request):
    """The TEST season when the page asked for it. None on a normal read."""
    if request.query_params.get("preview") != "test":
        return None
    from api.admin_routes import preview_season

    found = preview_season(request)
    if found is None:
        raise ApiError(404, "Load the test season first.")
    return found


def _stamp(body: dict, runs: int) -> dict:
    body["preview"] = {
        "active": True,
        "banner": "TEST Athlete · read only. This login is not changed.",
        "runs": runs,
        "status": f"TEST season · {runs} runs",
    }
    return body


def _open(request: Request, who, today):
    try:
        season = open_season(who, request.app.state.directory, today)
    except ApiError as exc:
        if exc.status == 404:
            return None
        raise
    attach_activities(request.app, who, season)
    return season


@router.get("/home")
def home(request: Request, just_generated: bool = False) -> dict:
    who, resolved = _resolved(request)
    preview = _preview(request)
    if preview is not None:
        season, runs = preview
        body = home_view(
            replace(who, display_name="TEST Athlete"),
            request.app.state.directory,
            resolved["today"],
            season,
        connected=False,
        strava={"connected": False, "configured": False, "athlete_name": "", "last_sync_at": None},
        just_generated=False,
        streams=streams_for(request.app, who),
    )
        from ui.accounts import hey

        body["hello"] = hey("TEST Athlete")
        body["strava_offer"] = False
        athlete = body.get("athlete")
        if isinstance(athlete, dict):
            athlete["display_name"] = "TEST Athlete"
            prefs = athlete.get("prefs")
            if isinstance(prefs, dict):
                athlete["prefs"] = {**prefs, "preferred": ""}
        return _stamp(body, runs)
    season = _open(request, who, resolved["today"])
    streams = streams_for(request.app, who)
    body = home_view(
        who,
        request.app.state.directory,
        resolved["today"],
        season,
        connected=False,
        strava={"connected": False, "configured": False, "athlete_name": "", "last_sync_at": None},
        just_generated=just_generated is True,
        streams=streams,
    )
    if season is not None:
        from api.heart_rate_store import training_profile

        heart = training_profile(who, request.app.state.directory)
        zones = _zone_weeks(season, streams, heart)
        notes = zones.pop("_notes", None) if isinstance(zones, dict) else None
        if zones:
            body["zone_weeks"] = zones
        if notes:
            body["zone_week_notes"] = notes
        _attach_hr_hint(
            body,
            season,
            streams,
            heart,
            resolved["today"],
            resting_rows=_resting_rows(request, who),
        )
    return body


def _named_season(who, directory, today, current_time, start_date, goal_time, goal_date):
    """A stored season named by the four inputs. A partial link stays the current one."""
    if not all(isinstance(value, str) and value.strip() for value in (current_time, start_date, goal_time, goal_date)):
        return None
    try:
        inputs = parse_inputs(
            {
                "current_time": current_time,
                "start_date": start_date,
                "goal_time": goal_time,
                "goal_date": goal_date,
            }
        )
    except ApiError:
        return None
    return open_named(who, directory, today, inputs)


@router.get("/plan")
def plan(
    request: Request,
    month: str | None = None,
    current_time: str | None = None,
    start_date: str | None = None,
    goal_time: str | None = None,
    goal_date: str | None = None,
) -> dict:
    who, resolved = _resolved(request)
    preview = _preview(request)
    if preview is not None:
        season, runs = preview
        body = plan_view(season, resolved["today"], prefs_payload(resolved), month, heart=None)
        return _stamp(body, runs)
    named = _named_season(
        who,
        request.app.state.directory,
        resolved["today"],
        current_time,
        start_date,
        goal_time,
        goal_date,
    )
    season = named if named is not None else open_season(who, request.app.state.directory, resolved["today"])
    attach_activities(request.app, who, season)
    from api.heart_rate_store import training_profile
    from engines.activity_source import counting_rows, stamp_reason, strava_left_out
    from engines.pace_learn import ranges_for_activities

    heart = training_profile(who, request.app.state.directory)
    learned = None
    streams = streams_for(request.app, who)
    if heart is not None:
        learned = ranges_for_activities(
            counting_rows(season.activities),
            {},
            heart.get("zones"),
            resolved.get("easy_pace_unit") or "mi",
        )
    from api.bike_store import load_rows

    bike_rows = optional_read(
        "bike_rows",
        lambda: load_rows(who, request.app.state.directory),
        [],
    )
    if not isinstance(bike_rows, list):
        bike_rows = []
    body = plan_view(
        season,
        resolved["today"],
        prefs_payload(resolved),
        month,
        heart=heart,
        learned=learned,
        bikes=bike_rows,
    )
    zones = _zone_weeks(season, streams, heart)
    notes = zones.pop("_notes", None) if isinstance(zones, dict) else None
    zones = _add_bike_zones(zones, who, request.app.state.directory, season)
    if zones:
        body["zone_weeks"] = zones
    if notes:
        body["zone_week_notes"] = notes
    _attach_hr_hint(
        body,
        season,
        streams,
        heart,
        resolved["today"],
        resting_rows=_resting_rows(request, who),
    )
    activities = season.activities if isinstance(getattr(season, "activities", None), list) else []
    return stamp_reason(body, strava_left_out(activities) or strava_left_out(bike_rows))


def _resting_rows(request: Request, who) -> list:
    def _load() -> list:
        from api.hr_consent import read_resting

        rows = read_resting(who, request.app.state.directory)
        return rows if isinstance(rows, list) else []

    found = optional_read("resting_hr", _load, [])
    return found if isinstance(found, list) else []


def _attach_hr_hint(
    body: dict,
    season,
    streams,
    heart,
    today,
    *,
    session_kind: str | None = None,
    focus_day: str | None = None,
    resting_rows: list | None = None,
) -> None:
    """One calm hint. Interval and track sessions stay on pace, with no hint."""
    try:
        from datetime import date as date_cls

        from engines.activity_source import counts_toward_number
        from engines.hr_hints import display_hint, kind_from_template, summarize_stream, zone2_high
        from ui.activities import activity_day

        if session_kind == "interval":
            zones = body.get("zones") if isinstance(body, dict) else None
            if isinstance(zones, dict) and zones.get("warning"):
                quiet = dict(zones)
                quiet["warning"] = ""
                body["zones"] = quiet
            return
        if isinstance(today, date_cls):
            on = today
        elif isinstance(today, str) and len(today) >= 10:
            on = date_cls.fromisoformat(today[:10])
        else:
            return
        ceiling = zone2_high(heart.get("zones")) if isinstance(heart, dict) else None
        templates: dict[str, str] = {}
        plan = season.plan if isinstance(getattr(season, "plan", None), dict) else {}
        sessions = plan.get("sessions") if isinstance(plan, dict) else None
        if isinstance(sessions, list):
            for session in sessions:
                if isinstance(session, dict) and session.get("date"):
                    templates[str(session["date"])] = str(session.get("template_id") or "")
        runs = []
        activities = season.activities if isinstance(getattr(season, "activities", None), list) else []
        stream_map = streams if isinstance(streams, dict) else {}
        for activity in activities:
            if not isinstance(activity, dict) or not counts_toward_number(activity):
                continue
            day_text = activity_day(activity)
            if not day_text:
                continue
            kind = kind_from_template(templates.get(day_text, ""))
            if kind not in {"easy", "long"}:
                continue
            ident = str(activity.get("id") or "")
            sample = stream_map.get(ident)
            if sample is None and ident.startswith("intervals-"):
                sample = stream_map.get(ident[len("intervals-") :])
            if not isinstance(sample, dict):
                continue
            distance = activity.get("distance_m")
            if distance is None:
                distance = activity.get("distance")
            summary = summarize_stream(
                sample,
                kind=kind,
                zone_high=ceiling,
                distance_m=distance,
                day=day_text,
            )
            if summary:
                runs.append(summary)
        hint = display_hint(
            runs,
            today=on,
            resting_rows=resting_rows,
            session_kind=session_kind,
            focus_day=focus_day,
        )
        if hint:
            body["hr_hint"] = hint
    except Exception:
        log_compute_failure("hr_hint")
        return


def _zone_weeks(season, streams: dict, heart: dict | None) -> dict:
    """Seconds in each zone for a plan week. Empty when no stream exists."""
    if not isinstance(heart, dict) or not heart.get("zones") or not streams:
        return {}
    plan = season.plan if isinstance(getattr(season, "plan", None), dict) else {}
    try:
        start = date.fromisoformat(str(plan.get("start_date")))
    except ValueError:
        return {}
    length = plan.get("season_length_weeks")
    from ui.activities import activity_day
    from engines.zone_time import season_week, sum_zone_reports, zone_report

    from engines.activity_source import counts_toward_number

    grouped: dict[int, list] = {}
    hidden: dict[int, list] = {}
    lower: dict[int, bool] = {}
    activities = season.activities if isinstance(getattr(season, "activities", None), list) else []
    for activity in activities:
        if not isinstance(activity, dict) or not counts_toward_number(activity):
            continue
        day_text = activity_day(activity)
        ident = activity.get("id")
        if not day_text or ident is None:
            continue
        stream = streams.get(str(ident))
        if not isinstance(stream, dict):
            continue
        try:
            day = date.fromisoformat(day_text)
        except ValueError:
            continue
        week = season_week(start, day, length)
        if week is None:
            continue
        parsed = _quality_stream(stream, activity)
        if not isinstance(parsed, dict):
            continue
        if parsed.get("hide"):
            hidden.setdefault(week, []).append(parsed)
            continue
        report = zone_report(parsed, heart.get("zones"), None)
        if report:
            grouped.setdefault(week, []).append(report)
            if parsed.get("tiz_confidence"):
                lower.setdefault(week, True)
    found = {}
    notes = {}
    for week, reports in grouped.items():
        combined = sum_zone_reports(reports)
        if combined:
            found[str(week)] = combined["zones"]
            if lower.get(week):
                notes[str(week)] = "Lower confidence"
    for week, rows in hidden.items():
        key = str(week)
        if key in found:
            continue
        message = ""
        for row in rows:
            text = row.get("message")
            if text == "Heart rate looked unreliable for part of this run.":
                message = text
                break
            if isinstance(text, str) and text and not message:
                message = text
        if message:
            notes[key] = message
    if notes:
        found["_notes"] = notes
    return found


def _add_bike_zones(found: dict, who, directory, season) -> dict:
    """Bike time in each zone joins the week's run zones. Run distance is unchanged."""
    from api.bike_store import load_rows

    rows = optional_read("bike_zones", lambda: load_rows(who, directory), None)
    if not isinstance(rows, list):
        return found
    plan = season.plan if isinstance(getattr(season, "plan", None), dict) else {}
    try:
        start = date.fromisoformat(str(plan.get("start_date")))
    except ValueError:
        return found
    length = plan.get("season_length_weeks")
    from engines.zone_time import season_week, sum_zone_reports

    from engines.activity_source import counts_toward_number

    grouped: dict[int, list] = {}
    for row in rows:
        if not counts_toward_number(row):
            continue
        zones = row.get("zones")
        if not isinstance(zones, list) or len(zones) != 5:
            continue
        try:
            day = date.fromisoformat(row["date"])
        except (TypeError, ValueError):
            continue
        week = season_week(start, day, length)
        if week is None:
            continue
        grouped.setdefault(week, []).append(
            {"zones": [{"zone": index + 1, "name": "", "seconds": zones[index]} for index in range(5)]}
        )
    for week, reports in grouped.items():
        key = str(week)
        existing = found.get(key)
        pile = list(reports)
        if isinstance(existing, list):
            pile.insert(0, {"zones": existing})
        combined = sum_zone_reports(pile)
        if combined:
            found[key] = combined["zones"]
    return found


@router.get("/library")
def library(request: Request, q: str = "", family: str = "", phase: int | None = None) -> dict:
    who = _principal(request)
    return library_view(q, family, phase, distance_units(who, request.app.state.directory))


@router.get("/library/{template_id}")
def library_focus(request: Request, template_id: str) -> dict:
    who = _principal(request)
    return library_focus_view(template_id, distance_units(who, request.app.state.directory))


@router.get("/activities")
def activities(request: Request) -> dict:
    who, resolved = _resolved(request)
    preview = _preview(request)
    if preview is not None:
        season, runs = preview
        body = activity_view(
            season,
            resolved["today"],
            resolved["prefs"],
            resolved["easy_pace"],
            resolved["easy_pace_unit"],
        )
        body["notice"] = None
        return _stamp(body, runs)
    season = open_season(who, request.app.state.directory, resolved["today"])
    season.activities, notice = connection_notice(
        False,
        season.activities,
    )
    attach_activities(request.app, who, season)
    held = season.activities
    try:
        from api.activity_dedupe import present_activities

        season.activities = present_activities(request.app, who.user_id, held)
        body = activity_view(
            season,
            resolved["today"],
            resolved["prefs"],
            resolved["easy_pace"],
            resolved["easy_pace_unit"],
        )
    finally:
        season.activities = held
    body["notice"] = notice
    return body


def _profile(request: Request, who, resolved, season) -> dict:
    key = ""
    if season is not None:
        from ui.profile import profile_key

        key = profile_key(season.inputs)
    override = read_override(who, request.app.state.directory, key) if key else None
    return profile_view(season, resolved, override)


@router.get("/profile")
def profile(request: Request) -> dict:
    who, resolved = _resolved(request)
    season = _open(request, who, resolved["today"])
    return _profile(request, who, resolved, season)


@router.put("/profile/goal")
def put_goal(body: GoalBody, request: Request) -> dict:
    """Save the Profile goal. The season digest does not change."""
    who, resolved = _resolved(request)
    season = _open(request, who, resolved["today"])
    if season is None:
        raise ApiError(404, "No current season.")
    from ui.profile import profile_key

    before = season.digest
    write_override(who, request.app.state.directory, profile_key(season.inputs), body.goal_time)
    again = open_season(who, request.app.state.directory, resolved["today"])
    if again.digest != before:
        raise ApiError(400, "The season was changed.")
    return _profile(request, who, resolved, again)


def _attach_hr_fallback(found: dict, match: object, heart: dict | None) -> None:
    """Calm line when a matched run has no stored stream. No-monitor runners see nothing."""
    if not isinstance(found, dict):
        return
    if isinstance(heart, dict) and heart.get("no_monitor") is True:
        return
    if not isinstance(match, dict):
        return
    zones = found.get("zones")
    if isinstance(zones, dict) and zones.get("zones"):
        return
    quality_line = isinstance(found.get("hr_fallback"), str) and bool(found.get("hr_fallback"))
    if not quality_line:
        from api.hr_ingest import FALLBACK

        found["hr_fallback"] = FALLBACK
    average = match.get("average_hr")
    maximum = match.get("max_hr")
    if isinstance(average, int) and not isinstance(average, bool):
        found["average_hr"] = average
    if isinstance(maximum, int) and not isinstance(maximum, bool):
        found["max_hr"] = maximum


def attach_zone_reasons(report: dict | None, codes: tuple[str, ...] | list[str]) -> dict | None:
    """Copy zone-withholding reason codes onto a time-in-zone report.

    A report with no codes is returned as it was. The codes name the rule
    that left this workout without a target zone.
    """
    if not isinstance(report, dict) or not codes:
        return report
    stamped = dict(report)
    stamped["reason_codes"] = [str(code) for code in codes if str(code).strip()]
    return stamped


def _zone_breakdown(request: Request, who, found: dict, heart: dict | None, match: object = None) -> dict | None:
    """Time in zone for the run matched to this day. No stream means no breakdown.

    The target zone is the workout's heart-rate zone. Aerobic power has
    none, so the report does not treat Zone 3 as its target.
    """
    if not heart:
        return None
    if heart.get("no_monitor") is True:
        return None
    activity_id = found.get("activity_id")
    if not isinstance(activity_id, str) or not activity_id:
        return None
    session = found.get("session") if isinstance(found.get("session"), dict) else {}
    from engines.heart_targets import zone_assignment
    from engines.zone_time import zone_report

    zone, codes = zone_assignment(str(session.get("template_id") or ""))
    streams = streams_for(request.app, who)
    sample = streams.get(activity_id) if isinstance(streams, dict) else None
    context = dict(match) if isinstance(match, dict) else {}
    context["session"] = found.get("session") if isinstance(found.get("session"), dict) else {}
    parsed = _quality_stream(sample, context)
    if not isinstance(parsed, dict):
        return None
    if parsed.get("hide"):
        message = parsed.get("message")
        if isinstance(message, str) and message:
            found["hr_fallback"] = message
        return None
    report = attach_zone_reasons(zone_report(parsed, heart.get("zones"), zone), codes)
    if isinstance(report, dict) and parsed.get("tiz_confidence"):
        report = dict(report)
        report["confidence"] = parsed["tiz_confidence"]
        found["hr_fallback"] = parsed["tiz_confidence"]
    return report


def _quality_stream(sample: object, context: object = None) -> dict | None:
    """Native-rate quality flags for one stored stream. A miss leaves the page up."""
    try:
        from engines.hr_quality import filtered_zone_stream
        from engines.pace import workout_recipe
        from engines.zone_time import parse_hr_stream

        family = None
        session_kind = None
        distance_m = None
        if isinstance(context, dict):
            session = context.get("session") if isinstance(context.get("session"), dict) else context
            template_id = ""
            if isinstance(session, dict):
                template_id = str(session.get("template_id") or "")
            if not template_id:
                template_id = str(context.get("template_id") or "")
            recipe = workout_recipe(template_id) if template_id else None
            if isinstance(recipe, dict):
                family = recipe.get("family")
                session_kind = "interval" if family in {"se", "spd", "an", "rr", "mv", "ap"} else family
            distance_m = context.get("work_m")
            if distance_m is None:
                distance_m = context.get("distance")
            if distance_m is None:
                distance_m = context.get("distance_m")
        filtered = filtered_zone_stream(
            sample,
            session_kind=session_kind,
            family=family,
            distance_m=distance_m,
        )
        if filtered is not None:
            return filtered
        if isinstance(sample, dict) and "heartrate" in sample:
            return parse_hr_stream(sample)
        return sample if isinstance(sample, dict) else None
    except Exception:
        log_compute_failure("quality_stream")
        try:
            from engines.zone_time import parse_hr_stream

            if isinstance(sample, dict) and "heartrate" in sample:
                return parse_hr_stream(sample)
        except Exception:
            log_compute_failure("quality_stream")
            return None
        return sample if isinstance(sample, dict) else None


@router.get("/sessions/{day}")
def one_session(day: str, request: Request) -> dict:
    who, resolved = _resolved(request)
    preview = _preview(request)
    if preview is not None:
        season, _runs = preview
    else:
        season = open_season(who, request.app.state.directory, resolved["today"])
        attach_activities(request.app, who, season)
    from api.heart_rate_store import training_profile

    heart = None if preview is not None else training_profile(who, request.app.state.directory)
    learned = None
    if heart is not None:
        from engines.activity_source import counting_rows
        from engines.pace_learn import ranges_for_activities

        learned = ranges_for_activities(
            counting_rows(season.activities),
            {},
            heart.get("zones"),
            resolved.get("easy_pace_unit") or "mi",
        )
    found = session_view(season, day, resolved, heart, learned)
    if found is not None and preview is None:
        from engines.activity_source import counts_toward_number, stamp_reason, strava_left_out

        activities = season.activities if isinstance(getattr(season, "activities", None), list) else []
        activity_id = found.get("activity_id")
        match = next(
            (
                row
                for row in activities
                if isinstance(row, dict) and str(row.get("id") or "") == activity_id
            ),
            None,
        )
        if isinstance(match, dict) and not counts_toward_number(match):
            found["zones"] = None
        else:
            found["zones"] = _zone_breakdown(request, who, found, heart, match)
        _attach_hr_fallback(found, match, heart)
        stamp_reason(found, strava_left_out(activities))
        _attach_device_laps(request, who, season, found, undo=_saved_undo(season, day))
        session = found.get("session") if isinstance(found.get("session"), dict) else {}
        from engines.hr_hints import kind_from_template

        _attach_hr_hint(
            found,
            season,
            streams_for(request.app, who),
            heart,
            resolved["today"],
            session_kind=kind_from_template(session.get("template_id")),
            focus_day=day,
        )
    if found is None:
        raise ApiError(404, "That day is not in this season.")
    return found


class AutoLapsBody(BaseModel):
    undo: bool = False


@router.post("/sessions/{day}/auto-laps")
def session_auto_laps(day: str, body: AutoLapsBody, request: Request) -> dict:
    """Undo restores the original laps and classifies them again."""
    who, resolved = _resolved(request)
    season = open_season(who, request.app.state.directory, resolved["today"])
    found = session_view(season, day, resolved)
    if found is None:
        raise ApiError(404, "That day is not in this season.")
    _attach_device_laps(request, who, season, found, undo=body.undo is True)
    _persist_device_read(request, who, found, undo=body.undo is True)
    return {
        "date": day,
        "device_laps": found.get("device_laps") or [],
        "auto_laps_merged": found.get("auto_laps_merged") is True,
        "auto_laps_undo": found.get("auto_laps_undo") is True,
        "classification": found.get("classification"),
        "read_classification": found.get("read_classification"),
        "original_laps": found.get("original_laps") or [],
    }


class LapsBody(BaseModel):
    splits: list = []


@router.post("/activities/{activity_id}/looks-right")
def activity_looks_right(activity_id: str, request: Request) -> dict:
    """Mark the stored classification read as confirmed. Logging stays open."""
    who, _resolved_view = _resolved(request)
    from api.intervals_flow import store_for
    from api.intervals_import import confirm_read
    from ui.intervals_store import IntervalsStoreError

    try:
        store = store_for(request.app)
        labeled = confirm_read(store, who.user_id, activity_id)
    except (ApiError, IntervalsStoreError):
        raise ApiError(503, "That read could not be saved.") from None
    if not isinstance(labeled, dict):
        raise ApiError(404, "That run has no stored read.")
    return {"ok": True, "classification": labeled}


@router.post("/sessions/{day}/laps")
def session_laps(day: str, body: LapsBody, request: Request) -> dict:
    """Save edited laps, then recompute and store the classification."""
    who, resolved = _resolved(request)
    season = open_season(who, request.app.state.directory, resolved["today"])
    found = session_view(season, day, resolved)
    if found is None:
        raise ApiError(404, "That day is not in this season.")
    from api.intervals_flow import store_for
    from api.intervals_import import save_day_laps
    from api.intervals_season import season_pair
    from ui.intervals_store import IntervalsStoreError

    try:
        store = store_for(request.app)
        _sessions, athlete = season_pair(
            request.app.state.directory,
            store,
            who.user_id,
            None,
        )
        view = save_day_laps(store, who.user_id, day, body.splits, athlete)
    except (ApiError, IntervalsStoreError):
        raise ApiError(503, "Those laps could not be saved.") from None
    if not isinstance(view, dict):
        raise ApiError(400, "Those laps could not be saved.")
    _attach_device_laps(request, who, season, found, undo=True)
    return {
        "date": day,
        "device_laps": found.get("device_laps") or view.get("device_laps") or [],
        "auto_laps_merged": found.get("auto_laps_merged") is True,
        "auto_laps_undo": True,
        "classification": view.get("classification") or found.get("classification"),
        "read_classification": view.get("stored_classification") or found.get("read_classification"),
        "original_laps": found.get("original_laps") or [],
    }


def _saved_undo(season, day: str) -> bool:
    actuals = season.actuals if isinstance(getattr(season, "actuals", None), dict) else {}
    saved = actuals.get(day)
    return isinstance(saved, dict) and saved.get("auto_laps_undo") is True


def _attach_device_laps(request: Request, who, season, found: dict, *, undo: bool) -> None:
    from api.intervals_flow import store_for
    from api.intervals_import import session_device_view, stored_read_for_day
    from api.intervals_season import season_pair

    def _load():
        store = store_for(request.app)
        _sessions, athlete = season_pair(
            request.app.state.directory,
            store,
            who.user_id,
            None,
        )
        day = str(found.get("date") or "")
        stored = stored_read_for_day(store, who.user_id, day)
        view = session_device_view(store, who.user_id, day, athlete, undo=undo)
        return stored, view

    loaded = optional_read("device_laps", _load, None)
    if not isinstance(loaded, tuple) or len(loaded) != 2:
        return
    stored, view = loaded
    if isinstance(stored, dict):
        found["read_classification"] = stored.get("classification")
        found["device_activity_id"] = stored.get("activity_id") or found.get("device_activity_id") or ""
    if not isinstance(view, dict):
        return
    found["device_laps"] = view.get("device_laps") or []
    found["auto_laps_merged"] = view.get("auto_laps_merged") is True
    found["auto_laps_undo"] = view.get("auto_laps_undo") is True
    found["classification"] = view.get("classification")
    found["original_laps"] = view.get("original_laps") or []
    found["device_activity_id"] = view.get("activity_id") or found.get("device_activity_id") or ""
    if isinstance(view.get("stored_classification"), dict):
        found["read_classification"] = view.get("stored_classification")


def _persist_device_read(request: Request, who, found: dict, *, undo: bool) -> None:
    from api.intervals_flow import store_for
    from api.intervals_import import persist_day_classification
    from api.intervals_season import season_pair

    def _load():
        store = store_for(request.app)
        _sessions, athlete = season_pair(
            request.app.state.directory,
            store,
            who.user_id,
            None,
        )
        return persist_day_classification(
            store,
            who.user_id,
            str(found.get("date") or ""),
            athlete,
            undo=undo,
        )

    view = optional_read("device_read_persist", _load, None)
    if isinstance(view, dict) and isinstance(view.get("stored_classification"), dict):
        found["read_classification"] = view.get("stored_classification")
        found["classification"] = view.get("classification") or found.get("classification")


@router.patch("/settings")
def patch_settings(body: SettingsBody, request: Request, response: Response) -> dict:
    who, _resolved_view = _resolved(request)
    # Fields the client left out stay None and are not written.
    sent = body.model_dump(exclude_unset=True)
    apply_settings(who, request.app.state.directory, sent)
    resolved = _resolved(request)[1]
    payload = athlete_payload(who, resolved)
    set_theme_cookie(response, payload)
    return payload
