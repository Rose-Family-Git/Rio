# screens.py — the reads and settings writes the current pages already do.

"""Home, Plan, Activity, Library, Profile, and Settings.

These call the same helpers the Streamlit pages call. They do not
rebuild a season and they do not call the model. Easy pace is not
passed into sequence() or adapt().
"""

from __future__ import annotations

from datetime import date, timedelta

from api.errors import ApiError
from api.identity import Principal
from api.prefs import account_prefs, athlete_payload
from engines.season import copy_ignored_weeks
from engines.pace import (
    PACE_MILE,
    PaceLog,
    pace_unit,
    project_800,
    race_splits,
    rep_time_text,
    today_800,
    workout_recipe,
    workout_times,
)
from ui.accounts import AccountError, normalize_name, read_local, write_easy_pace, write_local
from ui.activities import with_matched_distances
from ui.activity_board import build_cards, group_weeks, heart_points, week_summary, weekly_meters
from ui.activity_data import all_activities, session_rows
from ui.calendar import month_title, month_weeks, opening_month, plan_months
from ui.cloud_store import CloudAuthError
from ui.dashboard import current_week, dashboard_view, session_facts
from ui.settings import display_training, format_date
from ui.workout_text import WORKOUT_TEXT
from ui.insights import (
    FIX_RACE_LABEL,
    fix_collapse_detail,
    fix_race_and_collapse_detail,
    fix_race_detail,
    no_plan_copy,
    notes_for_session,
    phase_story,
    repaired_date_notice,
    session_purpose,
    taper_copy,
)
from ui.library import filter_workouts, focus_card, library_rows
from ui.no_watch import next_open_workout
from ui.profile import profile_fields, profile_key, shown_goal
from ui.progress import progress_weeks
from ui.settings import TIME_ZONES

_SCREEN = ("date_format", "start_date", "confirm_adapt", "show_ids", "compact", "preferred", "theme")


def _labeled_activities(rows: object) -> object:
    from ui.garmin_attribution import present_activities

    return present_activities(rows)


def json_ready(value):
    """Dates become YYYY-MM-DD. Everything else is left as the helper returned it."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    return value


def _phase(rows: list) -> int | None:
    for session in rows:
        if not isinstance(session, dict):
            continue
        for code in session.get("reason_codes") or []:
            text = str(code)
            if len(text) == 7 and text.startswith("phase_") and text[6] in "12345678":
                return int(text[6])
    return None


def next_session_day(plan_or_sessions, today: date) -> str | None:
    """The next planned date, or the latest one when nothing is left.

    Today is the athlete's date. Dates compare as YYYY-MM-DD.
    """
    sessions = plan_or_sessions
    if isinstance(plan_or_sessions, dict):
        sessions = plan_or_sessions.get("sessions")
    if not isinstance(sessions, list) or not isinstance(today, date):
        return None
    days = []
    for session in sessions:
        if not isinstance(session, dict):
            continue
        day = session.get("date")
        if isinstance(day, str) and day.strip():
            days.append(day.strip())
    if not days:
        return None
    days.sort()
    today_text = today.isoformat()
    for day in days:
        if day >= today_text:
            return day
    return days[-1]


def _plan_session(sessions: list, card: dict) -> dict:
    """The stored row behind a home summary.

    The summary keeps the day and the template id. Purpose reads the
    reason codes on the stored row, including the long-run code.
    """
    text = card.get("date")
    if isinstance(text, str):
        for session in sessions:
            if isinstance(session, dict) and session.get("date") == text:
                return session
    return card


def _upcoming(sessions: list, today: date, count: int = 3) -> list[dict]:
    rows = []
    for session in sessions:
        if not isinstance(session, dict):
            continue
        text = session.get("date")
        if not isinstance(text, str):
            continue
        try:
            day = date.fromisoformat(text)
        except ValueError:
            continue
        if day >= today:
            rows.append(session)
    rows.sort(key=lambda session: str(session.get("date")))
    return rows[:count]


_WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def _positive(values: object) -> list[float]:
    if not isinstance(values, (list, tuple)):
        return []
    found = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        number = float(value)
        if number > 0:
            found.append(number)
    return found


def _pace_logs(season, easy_pace: str = "", easy_unit: str = "mi") -> list[PaceLog]:
    """Logged times already stored. The average of a rep workout is one log.

    The stored target is the average the page showed that day. Grading uses
    that same number. A later day does not change it.
    """
    actuals = season.actuals if isinstance(season.actuals, dict) else {}
    activities = season.activities if isinstance(season.activities, list) else []
    from engines.activity_source import counts_toward_number

    by_day: dict[str, dict] = {}
    for row in activities:
        if isinstance(row, dict) and isinstance(row.get("date"), str) and row["date"] not in by_day:
            by_day[row["date"]] = row
    sessions = season.plan.get("sessions") if isinstance(season.plan, dict) else []
    if not isinstance(sessions, list):
        return []
    pending: list[tuple[date, str, float]] = []
    for session in sessions:
        if not isinstance(session, dict):
            continue
        text = session.get("date")
        template = str(session.get("template_id") or "").strip()
        if not isinstance(text, str) or not template:
            continue
        try:
            day = date.fromisoformat(text)
        except ValueError:
            continue
        numbers: list[float] = []
        saved = actuals.get(text)
        if (
            isinstance(saved, dict)
            and saved.get("unconfirmed") is not True
            and saved.get("template_id") == template
        ):
            numbers = _positive(saved.get("numbers")) or _positive(saved.get("slots"))
        if not numbers:
            match = by_day.get(text)
            if isinstance(match, dict) and counts_toward_number(match):
                numbers = _positive(match.get("reps"))
        if not numbers:
            continue
        pending.append((day, template, sum(numbers) / len(numbers)))
    pending.sort(key=lambda item: item[0])
    logs: list[PaceLog] = []
    for day, template, average in pending:
        target = _shown_log_target(season, template, day, logs, easy_pace, easy_unit)
        if target is None:
            logs.append(PaceLog(day, average, template))
        else:
            logs.append(PaceLog(day, average, template, target))
    return logs


def _season_pace(season, on: date) -> dict:
    """Proven 800 and anchor for this season date. Empty when progress cannot read."""
    from ui.season_efforts import pace_kwargs_for

    try:
        inputs = season.inputs
        return pace_kwargs_for(
            start_mark=inputs[0],
            goal_mark=inputs[2],
            start=inputs[1],
            goal_date=inputs[3],
            on=on,
            actuals=getattr(season, "actuals", None),
            activities=getattr(season, "activities", None),
        )
    except (TypeError, ValueError, IndexError, AttributeError):
        return {}


def _shown_log_target(season, template: str, day: date, logs: list[PaceLog], easy_pace: str, easy_unit: str):
    """The rep target workout_times showed, or None when the page showed none."""
    from engines.pace import shown_rep_target

    try:
        inputs = season.inputs
        found = workout_times(
            template,
            current_mark=inputs[0],
            goal_mark=inputs[2],
            start=date.fromisoformat(inputs[1]),
            goal_date=date.fromisoformat(inputs[3]),
            on=day,
            logs=logs,
            easy_pace=easy_pace or None,
            easy_unit=easy_unit or "mi",
            **_season_pace(season, day),
        )
    except (ValueError, TypeError, IndexError, AttributeError):
        return None
    return shown_rep_target(found)


_RACE_BANNED = ("score", "probability", "readiness", "readiness_score")


def _tenth(value: object) -> str:
    from decimal import Decimal

    if isinstance(value, Decimal):
        return f"{value:.1f}"
    return str(value)


def _public_splits(raw: dict) -> dict:
    """The race_splits row as JSON. Seconds stay tenths. Scores stay off."""
    body = {
        "split_meters": [int(item) for item in raw["split_meters"]],
        "seconds": [_tenth(item) for item in raw["seconds"]],
        "clocks": [str(item) for item in raw["clocks"]],
        "line": str(raw["line"]),
        "go_out_seconds": _tenth(raw["go_out_seconds"]),
        "close_seconds": _tenth(raw["close_seconds"]),
        "call": str(raw["call"]),
        "basis_seconds": _tenth(raw["basis_seconds"]),
        "race_meters": int(raw["race_meters"]),
        "reason_codes": [str(code) for code in raw["reason_codes"]],
        "ontology_version": str(raw["ontology_version"]),
    }
    for key in _RACE_BANNED:
        if key in body:
            raise ValueError(f"{key} is not a race field")
    return body


def _sessions_of(season) -> list:
    plan = getattr(season, "plan", None)
    if not isinstance(plan, dict) and isinstance(season, dict):
        plan = season.get("plan")
    sessions = plan.get("sessions") if isinstance(plan, dict) else None
    return sessions if isinstance(sessions, list) else []


def _session_on(season, on: date) -> dict | None:
    text = on.isoformat()
    for session in _sessions_of(season):
        if isinstance(session, dict) and str(session.get("date") or "") == text:
            return session
    return None


def _race_fields(season, session: dict, as_of: date) -> dict:
    """Goal splits and today's-800 splits. Empty unless this session is the race.

    `race` multiplies the season goal. `race_today` multiplies today's 800
    on `as_of`. A named 800 is the goal rule, so both rows carry
    `pace_race_split_goal`. The field name says which 800 was split.
    A smaller race has no goal, so both rows use today's 800.
    """
    from engines.bike import day_kind

    if day_kind(session) != "race" or not isinstance(as_of, date):
        return {}
    inputs = getattr(season, "inputs", None)
    if not isinstance(inputs, (tuple, list)) or len(inputs) < 4:
        return {}
    codes = session.get("reason_codes") if isinstance(session.get("reason_codes"), list) else []
    if "smaller_race" in codes:
        from engines.season import smaller_race_meters

        meters = smaller_race_meters(session.get("template_id"))
        if meters is None:
            return {}
        smaller = race_splits(
            None,
            meters=meters,
            current_mark=inputs[0],
            season_goal=inputs[2],
            start=date.fromisoformat(str(inputs[1])),
            goal_date=date.fromisoformat(str(inputs[3])),
            on=as_of,
        )
        public = _public_splits(smaller)
        return {"race": public, "race_today": public}
    scheduled = today_800(
        inputs[0],
        inputs[2],
        date.fromisoformat(str(inputs[1])),
        date.fromisoformat(str(inputs[3])),
        as_of,
    )
    clock = rep_time_text(scheduled)
    if not clock:
        return {}
    return {
        "race": _public_splits(race_splits(inputs[2])),
        "race_today": _public_splits(race_splits(clock)),
    }


def race_day_fields(season, on: date) -> dict:
    """`race` and `race_today` when `on` is a race day. Any other day is empty."""
    if not isinstance(on, date):
        return {}
    session = _session_on(season, on)
    if session is None:
        return {}
    return _race_fields(season, session, on)


def _pace_status(season, today: date, easy_pace: str, easy_unit: str, logs: list[PaceLog]) -> str:
    if not logs:
        return "No runs yet"
    try:
        found = project_800(
            current_mark=season.inputs[0],
            goal_mark=season.inputs[2],
            start=date.fromisoformat(season.inputs[1]),
            goal_date=date.fromisoformat(season.inputs[3]),
            on=today,
            logs=logs,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
        )
    except ValueError:
        return "Not enough data"
    text = str(found.get("status") or "on track")
    return text[:1].upper() + text[1:]


def _present_session(
    session: dict,
    season,
    *,
    units: str,
    date_format: str,
    easy_pace: str,
    easy_unit: str,
    logs: list[PaceLog],
    heart: dict | None = None,
    learned: dict | None = None,
    as_of: date | None = None,
) -> dict:
    """The card copy, the facts, the clock line, and one purpose tag.

    Purpose is build, recover, or sharpen. The stored plan is not changed.
    A race day also carries `race` and `race_today`. Other days omit both.
    """
    shown = dict(session)
    template = str(session.get("template_id") or "").strip()
    raw = WORKOUT_TEXT.get(template, template)
    label = display_training(raw, units) if raw else "—"
    if not label:
        label = "—"
    codes = session.get("reason_codes")
    if isinstance(codes, list) and "smaller_race" in codes:
        from engines.season import smaller_race_meters

        meters = smaller_race_meters(template)
        if meters is not None:
            label = f"{meters} m race"
    facts = session_facts(template, raw or "")
    recipe = workout_recipe(template)
    continuous = bool(recipe and recipe.get("continuous"))
    distance = str(facts.get("distance") or "—")
    if continuous:
        converted = display_training(distance, units)
        distance = converted or distance
    pace = str(facts.get("pace") or "—")
    rest = str(facts.get("rest") or "—")
    if rest == "—":
        rest = "No rest"
    if continuous:
        pace = easy_pace_phrase_or_ask(easy_pace, easy_unit)
    shown["label"] = label
    shown["facts"] = {
        "distance": distance,
        "pace": pace,
        "rest": rest,
        "reps": str(facts.get("reps") or "—"),
    }
    day_text = str(session.get("date") or "")
    try:
        day = date.fromisoformat(day_text)
    except ValueError:
        day = None
    shown["shown_date"] = format_date(day_text, date_format) if day_text else "—"
    prescription = None
    found = None
    if day is not None and template:
        try:
            found = workout_times(
                template,
                current_mark=season.inputs[0],
                goal_mark=season.inputs[2],
                start=date.fromisoformat(season.inputs[1]),
                goal_date=date.fromisoformat(season.inputs[3]),
                on=day,
                logs=logs,
                easy_pace=easy_pace,
                easy_unit=easy_unit,
                ease=session.get("reason_codes"),
                **_season_pace(season, day),
            )
        except ValueError:
            found = None
        if isinstance(found, dict):
            line = str(found.get("line") or "").strip()
            if found.get("easy_unset") or (continuous and not line):
                line = "Set your easy pace before this run."
            elif continuous and line and not line.lower().startswith("run at "):
                line = f"Run at {line}"
            if line:
                prescription = {
                    "line": line,
                    "tolerance": "" if continuous else str(found.get("tolerance") or ""),
                    "block": "" if continuous else str(found.get("block") or ""),
                }
            overlay = _heart_overlay(template, found, heart, easy_unit, learned)
            if overlay is not None and prescription is not None:
                prescription = {
                    "line": overlay.pop("line"),
                    "tolerance": "",
                    "block": "" if continuous else str(found.get("block") or ""),
                    "heart": overlay,
                }
                if isinstance(shown.get("facts"), dict):
                    shown["facts"] = dict(shown["facts"])
                    shown["facts"]["pace"] = overlay["pace_line"]
            elif overlay is not None:
                prescription = {
                    "line": overlay.pop("line"),
                    "tolerance": "",
                    "block": "",
                    "heart": overlay,
                }
    shown["prescription"] = prescription
    purpose, reason = session_purpose(session)
    shown["purpose"] = purpose
    shown["purpose_reason"] = reason
    times = found if isinstance(found, dict) else None
    notes = notes_for_session(
        session,
        current_mark=str(season.inputs[0]),
        goal=str(season.inputs[2]),
        start=season.inputs[1],
        race_date=str(season.inputs[3]),
        on=day,
        easy_pace=easy_pace,
        easy_unit=easy_unit,
        times=times,
        progress_basis=True,
    )
    shown["why_today"] = notes["why_today"]
    shown["pace_why"] = notes["pace_why"]
    from engines.season import moving_week

    mover = moving_week(getattr(season, "plan", None), session.get("week_number"))
    if mover is not None:
        shown["moved_by_week"] = mover
    basis = as_of if isinstance(as_of, date) else day
    if isinstance(basis, date):
        shown.update(_race_fields(season, session, basis))
    from engines.heart_targets import zone_assignment

    _zone, codes = zone_assignment(template)
    if codes:
        shown["heart_zone_reasons"] = list(codes)
    from ui.week_review import rep_seconds

    if isinstance(found, dict) and found.get("easy_unset") is not True:
        shown["_rep_seconds"] = rep_seconds(found)
    else:
        shown["_rep_seconds"] = []
    return shown


def _heart_overlay(
    template: str,
    times: dict | None,
    heart: dict | None,
    unit: str,
    learned: dict | None = None,
) -> dict | None:
    if not heart:
        return None
    from engines.heart_targets import heart_overlay

    return heart_overlay(template, times, heart, unit, learned)


def _drop_speed_block(card: dict) -> dict:
    """Speed days keep the rep line. Streamlit leaves the block clock off those cards."""
    recipe = workout_recipe(card.get("template_id"))
    prescription = card.get("prescription")
    if not (recipe and recipe.get("speed") and isinstance(prescription, dict) and prescription.get("block")):
        return card
    shown = dict(card)
    clock = dict(prescription)
    clock["block"] = ""
    shown["prescription"] = clock
    return shown


def easy_pace_phrase_or_ask(easy_pace: str, easy_unit: str) -> str:
    from engines.pace import easy_pace_phrase

    phrase = easy_pace_phrase(easy_pace, easy_unit) if easy_pace else ""
    return phrase or "Set your easy pace"


def _blank_day(day: date, date_format: str) -> dict:
    empty = {"template_id": "", "reason_codes": []}
    purpose, reason = session_purpose(empty)
    notes = notes_for_session(empty)
    return {
        "date": day.isoformat(),
        "shown_date": format_date(day, date_format),
        "day_of_week": _WEEKDAYS[day.weekday()],
        "template_id": "",
        "label": "—",
        "facts": None,
        "prescription": None,
        "purpose": purpose,
        "purpose_reason": reason,
        "why_today": notes["why_today"],
        "pace_why": notes["pace_why"],
    }


def _next_days(
    sessions: list,
    today: date,
    season,
    *,
    units: str,
    date_format: str,
    easy_pace: str,
    easy_unit: str,
    logs: list[PaceLog],
    heart: dict | None = None,
    learned: dict | None = None,
) -> list[dict]:
    """The three calendar days after today. A rest day still takes a card."""
    by_date: dict[date, dict] = {}
    for session in sessions:
        if not isinstance(session, dict):
            continue
        text = session.get("date")
        if not isinstance(text, str):
            continue
        try:
            day = date.fromisoformat(text)
        except ValueError:
            continue
        if day <= today or day in by_date:
            continue
        by_date[day] = session
    rows = []
    for offset in range(1, 4):
        day = today + timedelta(days=offset)
        found = by_date.get(day)
        if found is None:
            rows.append(_blank_day(day, date_format))
            continue
        ready = json_ready(found)
        if isinstance(ready, dict):
            rows.append(
                _drop_speed_block(
                    _present_session(
                        ready,
                        season,
                        units=units,
                        date_format=date_format,
                        easy_pace=easy_pace,
                        easy_unit=easy_unit,
                        logs=logs,
                        heart=heart,
                        learned=learned,
                        as_of=today,
                    )
                )
            )
    return rows


def _race_date_payload(season, today: date) -> dict:
    """The Home notice, the taper line, and the Fix my race date button."""
    empty = {
        "notice": None,
        "taper": None,
        "fix": False,
        "fix_label": "",
        "fix_detail": "",
    }
    if season is None or not isinstance(getattr(season, "plan", None), dict):
        return empty
    from api.season_service import needs_collapse_fix, needs_race_fix

    goal = season.inputs[3]
    notice = repaired_date_notice(
        race_date=goal,
        repaired_on=season.plan.get("race_repaired_on"),
        today=today,
    )
    race = needs_race_fix(season)
    collapse = needs_collapse_fix(season)
    fix = race or collapse
    if race and collapse:
        detail = fix_race_and_collapse_detail()
    elif collapse:
        detail = fix_collapse_detail()
    elif race:
        detail = fix_race_detail()
    else:
        detail = ""
    return {
        "notice": notice,
        "taper": taper_copy(goal) if notice else None,
        "fix": fix,
        "fix_label": FIX_RACE_LABEL if fix else "",
        "fix_detail": detail,
    }


def home_view(
    principal,
    directory,
    today: date,
    season,
    *,
    connected: bool,
    strava: dict,
    just_generated: bool,
    streams: dict | None = None,
    heart: dict | None = None,
) -> dict:
    from ui.accounts import home_greeting

    prefs = account_prefs(principal, directory)
    # The greeting is the username, then the nickname. The account name is not shown.
    # A blank pair is Welcome back. The plan line is drawn by the Home page.
    from api.username_flow import greeting_name

    named, handle = greeting_name(principal, directory, prefs.get("preferred"))
    del just_generated
    body = {
        "today": today.isoformat(),
        "athlete": athlete_payload(principal, prefs),
        "hello": home_greeting(named),
        "strava": strava,
        "strava_offer": False,
        "season": None,
        "copy": no_plan_copy(),
        "next_session": None,
        "broken": False,
        "race_date": _race_date_payload(None, today),
        "race_week": None,
    }
    athlete = body.get("athlete")
    if isinstance(athlete, dict):
        athlete["username"] = handle
    if season is None:
        return body
    sessions = season.plan.get("sessions") if isinstance(season.plan, dict) else []
    if not isinstance(sessions, list):
        sessions = []
    start_text = season.plan.get("start_date") if isinstance(season.plan, dict) else None
    length = season.plan.get("season_length_weeks") if isinstance(season.plan, dict) else None
    try:
        start = date.fromisoformat(str(start_text))
        goal = date.fromisoformat(season.inputs[3])
    except ValueError:
        body["broken"] = True
        body["copy"] = ""
        return body
    if isinstance(length, bool) or not isinstance(length, int) or length <= 0:
        body["broken"] = True
        body["copy"] = ""
        return body
    view = dashboard_view(
        start=start,
        goal=goal,
        length=length,
        sessions=sessions,
        marks=season.marks,
        today=today,
    )
    week = current_week(start=start, length=length, today=today)
    rows = [
        session
        for session in sessions
        if isinstance(session, dict) and week is not None and session.get("week_number") == week
    ]
    phase = _phase(rows)
    thin = not season.actuals
    story = None
    if phase is not None and isinstance(week, int):
        story = phase_story(phase=phase, week=week, sessions=sessions, thin=thin)
    shown = view.get("next")
    if prefs["prefs"].get("no_watch") is True:
        shown = next_open_workout(sessions, today, season.actuals)
    units = str(prefs["prefs"].get("units") or "miles")
    date_format = str(prefs["prefs"].get("date_format") or "iso")
    easy_pace = str(prefs.get("easy_pace") or "")
    easy_unit = str(prefs.get("easy_pace_unit") or "mi")
    from api.heart_rate_store import training_profile
    from engines.heart_targets import training_logs

    if heart is None:
        heart = training_profile(principal, directory)
    from engines.activity_source import counting_rows, stamp_reason, strava_left_out
    from engines.pace_learn import ranges_for_activities

    learned = (
        ranges_for_activities(
            counting_rows(season.activities),
            {},
            heart.get("zones") if heart else [],
            easy_unit,
        )
        if heart
        else None
    )
    logs = training_logs(_pace_logs(season, easy_pace, easy_unit), heart)
    ready_next = json_ready(shown)
    if isinstance(ready_next, dict):
        ready_next = _drop_speed_block(
            _present_session(
                _plan_session(sessions, ready_next),
                season,
                units=units,
                date_format=date_format,
                easy_pace=easy_pace,
                easy_unit=easy_unit,
                logs=logs,
                heart=heart,
                learned=learned,
                as_of=today,
            )
        )
    upcoming = []
    for item in json_ready(_upcoming(sessions, today)):
        if isinstance(item, dict):
            upcoming.append(
                _drop_speed_block(
                    _present_session(
                        item,
                        season,
                        units=units,
                        date_format=date_format,
                        easy_pace=easy_pace,
                        easy_unit=easy_unit,
                        logs=logs,
                        heart=heart,
                        learned=learned,
                        as_of=today,
                    )
                )
            )
    notes = []
    for day, item in season.notes.items():
        if isinstance(item, dict) and item.get("viewed") is not True and isinstance(item.get("note"), dict):
            notes.append({"date": day, "note": item["note"], "viewed": False})
    body["copy"] = ""
    body["season"] = {
        "inputs": {
            "current_time": season.inputs[0],
            "start_date": season.inputs[1],
            "goal_time": season.inputs[2],
            "goal_date": season.inputs[3],
        },
        "digest": season.digest,
        "view": json_ready(view),
        "phase": story,
        "pace_status": _pace_status(season, today, easy_pace, easy_unit, logs),
        "next": ready_next,
        "upcoming": upcoming,
        "next_days": _next_days(
            sessions,
            today,
            season,
            units=units,
            date_format=date_format,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
            logs=logs,
            heart=heart,
            learned=learned,
        ),
        "notes": notes,
        "activities": json_ready(_labeled_activities(season.activities)),
        "logging": "done" if prefs["prefs"].get("no_watch") is True else "times",
        "next_session": next_session_day(sessions, today),
        "undo": _undo_flag(season.plan, today),
    }
    body["season"].update(race_day_fields(season, today))
    stamp_reason(body, strava_left_out(season.activities if isinstance(season.activities, list) else []))
    body["next_session"] = body["season"]["next_session"]
    day = body["season"]["next"].get("date") if isinstance(body["season"].get("next"), dict) else None
    actuals = season.actuals if isinstance(season.actuals, dict) else {}
    actual = actuals.get(day) if isinstance(day, str) else None
    template = body["season"]["next"].get("template_id") if isinstance(body["season"].get("next"), dict) else None
    if (
        isinstance(actual, dict)
        and actual.get("unconfirmed") is not True
        and actual.get("template_id") == template
        and isinstance(body["season"].get("next"), dict)
    ):
        body["season"]["next"]["actual"] = actual
    from ui.race_week import race_week_view

    body["race_week"] = race_week_view(
        today,
        goal,
        season.plan.get("race_checklist") if isinstance(season.plan, dict) else None,
        date_format=date_format,
    )
    body["race_date"] = _race_date_payload(season, today)
    return body


def plan_view(
    season,
    today: date,
    prefs: dict,
    month: str | None,
    heart: dict | None = None,
    learned: dict | None = None,
    bikes: list | None = None,
) -> dict:
    sessions = season.plan.get("sessions") if isinstance(season.plan, dict) else []
    if not isinstance(sessions, list):
        sessions = []
    try:
        start = date.fromisoformat(str(season.plan.get("start_date")))
        goal = date.fromisoformat(season.inputs[3])
    except ValueError:
        raise ApiError(400, "This season has no dates.")
    length = season.plan.get("season_length_weeks")
    if isinstance(length, bool) or not isinstance(length, int) or length <= 0:
        raise ApiError(400, "This season has no weeks.")
    from engines.season import season_length_weeks

    expected = season_length_weeks(start, goal)
    length = max(length, expected)
    months = plan_months(sessions)
    chosen = opening_month(months, today)
    if month is not None:
        # Omitted month is the month that contains today. A present value must be YYYY-MM.
        if (
            not isinstance(month, str)
            or len(month) != 7
            or month[4] != "-"
            or not month[:4].isdigit()
            or not month[5:7].isdigit()
        ):
            raise ApiError(400, "The month is not YYYY-MM.")
        try:
            chosen = date(int(month[:4]), int(month[5:7]), 1)
        except ValueError:
            raise ApiError(400, "The month is not YYYY-MM.") from None
    weeks = month_weeks(chosen.year, chosen.month, sessions, today)
    activities = season.activities if isinstance(season.activities, list) else []
    # Matched WORK meters only. A day with no match stays at 0.
    # Template meters are not used.
    progress = progress_weeks(
        start=start,
        goal=goal,
        length=length,
        sessions=sessions,
        marks=season.marks,
        today=today,
        distances=with_matched_distances({}, activities),
    )
    units = str(prefs.get("units") or "miles")
    date_format = str(prefs.get("date_format") or "iso")
    easy_pace = str(prefs.get("easy_pace") or "")
    easy_unit = str(prefs.get("easy_pace_unit") or "mi")
    from engines.heart_targets import training_logs

    logs = training_logs(_pace_logs(season, easy_pace, easy_unit), heart)
    presented = []
    targets: dict[str, list] = {}
    for session in sessions:
        if not isinstance(session, dict):
            continue
        ready = _present_session(
            session,
            season,
            units=units,
            date_format=date_format,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
            logs=logs,
            heart=heart,
            learned=learned,
            as_of=today,
        )
        for key in ("probability", "readiness", "readiness_score", "score", "grade"):
            ready.pop(key, None)
        seconds = ready.pop("_rep_seconds", None)
        day_key = ready.get("date")
        if isinstance(day_key, str) and isinstance(seconds, list):
            targets[day_key] = seconds
        raw_target = session.get("target_outcome")
        target = display_training(raw_target, units) if isinstance(raw_target, str) else ""
        ready["target"] = target or "—"
        template = str(session.get("template_id") or "")
        # Speed days show the rep line. Streamlit leaves the block clock off those cards.
        prescription = ready.get("prescription")
        if isinstance(prescription, dict) and template.startswith(("spd_", "mv_")):
            prescription = dict(prescription)
            prescription["block"] = ""
            ready["prescription"] = prescription
        presented.append(ready)
    from ui.week_review import reviews_by_week

    reviewed = reviews_by_week(
        length=length,
        sessions=sessions,
        actuals=season.actuals if isinstance(season.actuals, dict) else {},
        activities=activities,
        bikes=bikes if isinstance(bikes, list) else [],
        targets=targets,
        today=today,
        start=start,
    )
    for review in reviewed.values():
        for key in ("probability", "readiness", "readiness_score", "score", "grade"):
            review.pop(key, None)
    return {
        "inputs": {
            "current_time": season.inputs[0],
            "start_date": season.inputs[1],
            "goal_time": season.inputs[2],
            "goal_date": season.inputs[3],
        },
        "digest": season.digest,
        "marks": {str(week): mark for week, mark in sorted(season.marks.items())},
        "prefs": prefs,
        "months": [item.isoformat() for item in months],
        "month": f"{chosen.year:04d}-{chosen.month:02d}",
        "month_title": month_title(chosen),
        "calendar": json_ready(weeks),
        "weeks": json_ready(progress),
        "sessions": json_ready(presented),
        "ignored_weeks": copy_ignored_weeks(season.plan if isinstance(season.plan, dict) else {}),
        "actuals": season.actuals if isinstance(season.actuals, dict) else {},
        "pace_status": _pace_status(season, today, easy_pace, easy_unit, logs),
        "week_reviews": reviewed,
    }


def connection_notice(connected: bool, stored: object) -> tuple[list, str | None]:
    """Stored runs. Strava is not a connect option, so no connect notice is added."""
    del connected
    rows = stored if isinstance(stored, list) else []
    return rows, None


_LIBRARY_ROWS: list[dict] | None = None


def library_view(query: str, family: str, phase: int | None, units: str = "miles") -> dict:
    """The frozen menu, in the distance words this athlete already uses.

    Search still matches the stored name, and also the name on screen after
    miles or kilometers are applied. The family list stays the full menu,
    sorted by the capacity label Streamlit shows. This does not call explain.
    The parsed menu stays in memory. A request does not read the recipe files again.
    """
    global _LIBRARY_ROWS
    from engines.prescribe import load_menu

    try:
        if _LIBRARY_ROWS is None:
            _LIBRARY_ROWS = library_rows(load_menu())
    except ValueError as exc:
        raise ApiError(500, str(exc)) from exc
    rows = _LIBRARY_ROWS or []
    opened = filter_workouts(rows, query="", family=family, phase=phase)
    needle = " ".join(str(query or "").casefold().split())
    visible = []
    for row in opened:
        if not isinstance(row, dict):
            continue
        if needle and needle not in _library_haystack(row, units):
            continue
        item = dict(row)
        shown = display_training(str(item.get("description") or ""), units)
        if shown:
            item["description"] = shown
        visible.append(item)
    families: list[str] = []
    labels: dict[str, str] = {}
    for row in rows:
        name = str(row.get("family") or "")
        if name and name not in families:
            families.append(name)
        if name:
            labels[name] = str(row.get("capacity") or name)
    families.sort(
        key=lambda name: next(
            (str(item.get("capacity") or name) for item in rows if item.get("family") == name),
            name,
        )
    )
    return {
        "count": len(visible),
        "workouts": visible,
        "families": [{"id": name, "label": labels.get(name, name)} for name in families],
    }


def _library_haystack(row: dict, units: str) -> str:
    stored = str(row.get("description") or "")
    shown = display_training(stored, units)
    parts = (
        stored,
        shown,
        str(row.get("id") or ""),
        str(row.get("capacity") or ""),
    )
    return " ".join(parts).casefold()


def library_focus_view(template_id: str, units: str = "miles") -> dict:
    try:
        card = focus_card(template_id, units=units)
    except ValueError as exc:
        raise ApiError(500, str(exc)) from exc
    if card is None:
        raise ApiError(404, "That workout is not on the menu.")
    return card


def _figure_heart(points: list) -> str:
    """The last matched point, which is the oldest row. Streamlit uses points[-1]."""
    if not points:
        return "—"
    number = points[-1].get("bpm") if isinstance(points[-1], dict) else None
    if isinstance(number, bool) or not isinstance(number, (int, float)):
        return "—"
    text = str(int(number)) if float(number).is_integer() else f"{float(number):.1f}"
    return f"{text} bpm"


def _activity_figures(rows: list, start: date, length: int, prefs: dict) -> dict:
    """Completed work and the heart figure above the charts. Display only."""
    from engines.pace import format_span
    from ui.activity_data import heart_rate_points, weekly_completed_meters

    completed = weekly_completed_meters(rows, start=start, length=length) if rows else []
    total = sum(completed) if completed else 0
    unit = "km" if prefs.get("units") == "km" else "mi"
    return {
        "distance": format_span(total, unit),
        "heart": _figure_heart(heart_rate_points(rows) if rows else []),
    }


def activity_view(season, today: date, prefs: dict, easy_pace: str, easy_unit: str) -> dict:
    sessions = season.plan.get("sessions") if isinstance(season.plan, dict) else []
    if not isinstance(sessions, list):
        sessions = []
    try:
        start = date.fromisoformat(str(season.plan.get("start_date")))
        goal_day = date.fromisoformat(season.inputs[3])
    except ValueError:
        raise ApiError(400, "This season has no dates.")
    length = season.plan.get("season_length_weeks")
    if isinstance(length, bool) or not isinstance(length, int):
        length = 0
    unit = pace_unit(prefs.get("pace_units") or PACE_MILE)
    date_format = prefs.get("date_format") or "iso"
    raw_activities = season.activities if isinstance(season.activities, list) else []
    activities = [
        row
        for row in raw_activities
        if not (isinstance(row, dict) and row.get("hidden") is True)
    ]
    cards = build_cards(
        [],
        activities,
        sessions,
        current=season.inputs[0],
        goal=season.inputs[2],
        start=start,
        goal_day=goal_day,
        unit=unit,
        date_format=date_format,
        easy_pace=easy_pace or None,
        easy_unit=easy_unit or None,
        actuals=season.actuals,
    )
    summary = week_summary(cards, today, unit)
    groups = group_weeks(cards, today)
    matched = session_rows(activities, sessions, date_format=date_format)
    from engines.activity_source import stamp_reason, strava_left_out

    body = {
        "rows": matched,
        "all": all_activities(activities, date_format=date_format),
        "cards": json_ready(cards),
        "groups": json_ready(groups),
        "summary": json_ready(summary),
        "weekly_meters": weekly_meters(cards, start, length),
        "heart": heart_points(cards),
        "logged": logged_activities(activities, str(prefs.get("units") or "miles")),
        "figures": _activity_figures(matched, start, length, prefs),
        "length": length if length > 0 else 0,
        "start_date": start.isoformat(),
        "goal_date": goal_day.isoformat(),
    }
    return stamp_reason(body, strava_left_out(raw_activities))


def profile_view(season, resolved: dict, override: str | None = None) -> dict:
    prefs = resolved["prefs"]
    easy = {
        "easy_pace": resolved["easy_pace"],
        "easy_pace_unit": resolved["easy_pace_unit"],
        "easy_pace_phrase": resolved["easy_pace_phrase"],
        "usual_long_m": resolved.get("usual_long_m"),
        "usual_long_note": resolved.get("usual_long_note") or "",
        "usual_long_locked": season is not None,
    }
    if season is None:
        return {
            "ready": False,
            "fields": [],
            "profile_key": "",
            "goal_time": "",
            "goal_override": None,
            "shown_goal": "",
            **easy,
            "prefs": prefs,
        }
    key = profile_key(season.inputs)
    shown = shown_goal(season.inputs[2], override)
    fields = profile_fields(season.inputs[0], season.inputs[1], shown, season.inputs[3])
    return {
        "ready": True,
        "fields": [{"label": label, "value": value} for label, value in fields],
        "profile_key": key,
        "goal_time": season.inputs[2],
        "goal_override": override,
        "shown_goal": shown,
        "inputs": {
            "current_time": season.inputs[0],
            "start_date": season.inputs[1],
            "goal_time": season.inputs[2],
            "goal_date": season.inputs[3],
        },
        **easy,
        "prefs": prefs,
    }


_REASON_PLAIN = {
    "phase_1": "Phase 1",
    "phase_2": "Phase 2",
    "phase_3": "Phase 3",
    "phase_4": "Phase 4",
    "phase_5": "Phase 5",
    "phase_6": "Phase 6",
    "phase_7": "Phase 7",
    "phase_8": "Phase 8",
    "phase_primary": "Primary work for this phase",
    "phase_secondary": "Secondary work for this phase",
    "weekly_aerobic_long_run": "The weekly long run",
    "priority_speed_endurance": "Speed endurance is a priority",
    "priority_aerobic_power": "Aerobic power is a priority",
    "priority_anaerobic_capacity": "Anaerobic capacity is a priority",
    "capacity_weight": "Picked because it trains this phase's main focus.",
    "ten_percent_hold": "Held so the week does not rise more than 10%",
    "ten_percent_easier_template": "An easier session, so the week stays within 10%",
    "weekly_distance_cap": "Total weekly distance held so the week does not rise more than 10%",
    "week_1_current_volume": "Week 1 starts from your current weekly distance",
    "extra_easy_day": "An extra easy day",
    "extra_easy_week": "An easy week",
    "harder_template": "A harder session",
    "moved_back_one_week": "Moved back one week",
    "mark_ignored": "This week's mark is ignored",
    "moved_back_one_phase": "Moved back one phase",
    "skipped_ahead_one_week": "Skipped ahead one week",
    "advanced_one_phase": "Advanced one phase",
    "phase_8_freshness": "The taper stays fresh",
    "phase_8_no_hard_se_or_an": "No hard speed endurance or anaerobic work",
    "taper_volume": "Taper volume is cut. Easy days and a short weekend run stay.",
}


def _plain_reason(code: object) -> str:
    text = str(code).strip()
    if not text:
        return ""
    known = _REASON_PLAIN.get(text)
    if known:
        return known
    if len(text) == 7 and text.startswith("phase_") and text[6].isdigit():
        return f"Phase {text[6]}"
    return text.replace("_", " ")


def _reason_lines(codes: object) -> list[str]:
    lines = []
    for code in codes or []:
        words = _plain_reason(code)
        if words:
            lines.append(words)
    return lines


def _structure_text(template_id: str, units: str) -> str:
    key = template_id.strip()
    menu_text = ""
    if key:
        try:
            from engines.prescribe import load_menu

            for row in load_menu():
                if isinstance(row, dict) and str(row.get("id") or "").strip() == key:
                    menu_text = str(row.get("default_structure") or "").strip()
                    break
        except ValueError:
            menu_text = ""
    text = menu_text or WORKOUT_TEXT.get(key, key)
    shown = display_training(text, units) if isinstance(text, str) and text else ""
    return shown or "—"


def _result_summary(saved: object) -> str:
    if not isinstance(saved, dict):
        return ""
    parts = []
    for number in saved.get("numbers") or []:
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            continue
        if isinstance(number, float) and number.is_integer():
            parts.append(str(int(number)))
        else:
            parts.append(str(number))
    text = ", ".join(parts)
    mark = saved.get("mark")
    if text and mark in ("on_track", "not_hitting", "smashing"):
        return f"{text} · {mark}"
    return ""


def _seed_slots(saved: object, count: int) -> list:
    from services.season_commit import stored_slot

    slots: list = [None] * count
    if not isinstance(saved, dict):
        return slots
    stored = saved.get("slots")
    if isinstance(stored, list):
        for index in range(min(count, len(stored))):
            slots[index] = stored_slot(stored[index])
        return slots
    numbers = saved.get("numbers")
    if not isinstance(numbers, list):
        return slots
    filled = [stored_slot(number) for number in numbers]
    filled = [slot for slot in filled if slot is not None]
    for index, slot in enumerate(filled[:count]):
        slots[index] = slot
    return slots


def _match_block(match: object, units: str) -> dict | None:
    from ui.activities import meters_text
    from ui.last_session import heart_rate_text
    from ui.result import filled_times
    from ui.settings import display_distance

    if not isinstance(match, dict):
        return None
    reps = filled_times(match.get("reps") or [])
    volume = meters_text(match.get("work_m"))
    shown = display_distance(volume, units) if volume else ""
    heart = ""
    bpm = match.get("heart_rate")
    if bpm is None:
        bpm = match.get("average_hr")
    if bpm is not None:
        heart = heart_rate_text({"average_heartrate": bpm}) or ""
    if not reps and not shown and not heart:
        return None
    return {"reps": reps, "work": shown, "heart_rate": heart}


def logged_activities(activities: object, units: str) -> list[dict]:
    """One card per stored activity. An extra has matched false and no result form."""
    from ui.activities import meters_text
    from ui.garmin_attribution import GARMIN_ATTRIBUTED, garmin_attribution
    from ui.last_session import heart_rate_text
    from ui.result import filled_times
    from ui.settings import display_distance

    rows = []
    for row in activities or []:
        if not isinstance(row, dict):
            continue
        ident = row.get("id")
        if not isinstance(ident, str) or not ident.strip():
            continue
        volume = meters_text(row.get("work_m"))
        shown = display_distance(volume, units) if volume else ""
        heart = ""
        bpm = row.get("heart_rate")
        if bpm is None:
            bpm = row.get("average_hr")
        if bpm is not None:
            heart = heart_rate_text({"average_heartrate": bpm}) or ""
        name = row.get("name")
        title = name.strip() if isinstance(name, str) and name.strip() else "Activity"
        logged = {
            "id": ident.strip(),
            "date": str(row.get("date") or ""),
            "name": title,
            "matched": row.get("matched") is True,
            "reps": filled_times(row.get("reps") or []),
            "volume": shown,
            "heart_rate": heart,
        }
        label = garmin_attribution(row)
        if label:
            logged["attribution"] = label
            logged["attribution_reason"] = GARMIN_ATTRIBUTED
        rows.append(logged)
    return rows


def _seconds_placeholder(value: object) -> str:
    """The seconds a rep box shows as its target. Blank when it is not a time."""
    from decimal import Decimal

    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, bool) or not isinstance(value, (int, float)):
        return ""
    else:
        number = Decimal(str(value))
    if not number.is_finite() or number <= 0:
        return ""
    return f"{number:.1f}"


def _rep_targets(clock: object, count: int) -> list[str]:
    """One placeholder per box, in seconds, from the prescribed rep times."""
    if count <= 0 or not isinstance(clock, dict):
        return []
    reps = clock.get("reps")
    if not isinstance(reps, list):
        return []
    found: list[str] = []
    for row in reps:
        if not isinstance(row, dict):
            continue
        text = _seconds_placeholder(row.get("seconds"))
        if text:
            found.append(text)
    if len(found) >= count:
        return found[:count]
    if len(found) == 1:
        return found * count
    return found


def _season_window(season) -> tuple[date, date] | None:
    try:
        start = date.fromisoformat(str(season.inputs[1]))
        goal = date.fromisoformat(str(season.inputs[3]))
    except (AttributeError, IndexError, TypeError, ValueError):
        return None
    if goal < start:
        return None
    return start, goal


def _rest_payload(season, day: str, date_format: str) -> dict | None:
    """A day inside the season with no workout. Outside the season stays missing."""
    window = _season_window(season)
    if window is None:
        return None
    try:
        on = date.fromisoformat(day)
    except ValueError:
        return None
    start, goal = window
    if on < start or on > goal:
        return None
    empty = {"template_id": "", "reason_codes": [], "date": day}
    notes = notes_for_session(
        empty,
        current_mark=str(season.inputs[0]),
        goal=str(season.inputs[2]),
        start=season.inputs[1],
        race_date=str(season.inputs[3]),
        on=on,
    )
    return {
        "date": day,
        "rest": True,
        "session": {
            "date": day,
            "day_of_week": _WEEKDAYS[on.weekday()],
            "template_id": "",
            "reason_codes": [],
        },
        "why_today": notes["why_today"],
        "pace_why": notes["pace_why"],
        "actual": None,
        "quality": False,
        "note": None,
        "viewed": None,
        "digest": season.digest,
        "label": "Rest day",
        "structure": "",
        "target": "",
        "reasons": [],
        "shown_date": format_date(day, date_format),
        "prescription": None,
        "logging": "times",
        "confirm_adapt": False,
        "show_id": False,
        "boxes": 0,
        "seed": [],
        "seed_from_strava": False,
        "summary": "",
        "match": None,
        "heart_rate": "",
        "targets": [],
    }


def _undo_flag(plan: object, today: object) -> bool:
    from api.season_service import undo_ready

    return undo_ready(plan, today)


def session_view(
    season,
    day: str,
    resolved: dict | None = None,
    heart: dict | None = None,
    learned: dict | None = None,
) -> dict | None:
    """One planned day, with the words and the clock the session page shows.

    Easy and long runs use the saved easy pace. Quality families keep the
    fractions workout_times already applied. The prep notes are not stored.
    A day inside the season with no workout is a rest day. A day outside
    the season is missing.
    """
    from engines.pace import average_rep_text, effort_pace, pace_unit, workout_recipe, workout_times
    from services.season_commit import quality_day
    from ui.activities import matched_on
    from ui.last_session import fit_slots
    from ui.result import result_box_count

    resolved = resolved or {}
    prefs = resolved.get("prefs") if isinstance(resolved.get("prefs"), dict) else {}
    units = str(prefs.get("units") or "miles")
    date_format = str(prefs.get("date_format") or "iso")
    sessions = season.plan.get("sessions") if isinstance(season.plan, dict) else []
    found = None
    if isinstance(sessions, list):
        for session in sessions:
            if isinstance(session, dict) and str(session.get("date") or "") == day:
                found = session
                break
    if not isinstance(found, dict) or not str(found.get("template_id") or "").strip():
        return _rest_payload(season, day, date_format)
    easy_pace = str(resolved.get("easy_pace") or "")
    easy_unit = str(resolved.get("easy_pace_unit") or "mi")
    from engines.heart_targets import training_logs

    logs = training_logs(_pace_logs(season, easy_pace, easy_unit), heart)
    as_of = resolved.get("today") if isinstance(resolved.get("today"), date) else None
    presented = _present_session(
        found,
        season,
        units=units,
        date_format=date_format,
        easy_pace=easy_pace,
        easy_unit=easy_unit,
        logs=logs,
        heart=heart,
        learned=learned,
        as_of=as_of,
    )
    template = str(found.get("template_id") or "")
    recipe = workout_recipe(template)
    continuous = bool(recipe and recipe.get("continuous"))
    activities = season.activities if isinstance(season.activities, list) else []
    match = matched_on(activities, day)
    block = _match_block(match, units)
    prescription = presented.get("prescription")
    clock = None
    if isinstance(prescription, dict):
        prescription = dict(prescription)
        if recipe and recipe.get("speed"):
            prescription["block"] = ""
        if continuous:
            prescription["average"] = ""
            actual_pace = effort_pace(match, pace_unit(prefs.get("pace_units") or "mi")) if isinstance(match, dict) else ""
            line = str(prescription.get("line") or "")
            if actual_pace and "Actual " not in line:
                prescription["line"] = f"{line} · Actual {actual_pace}"
        else:
            try:
                clock = workout_times(
                    template,
                    current_mark=season.inputs[0],
                    goal_mark=season.inputs[2],
                    start=date.fromisoformat(season.inputs[1]),
                    goal_date=date.fromisoformat(season.inputs[3]),
                    on=date.fromisoformat(day),
                    logs=logs,
                    easy_pace=easy_pace,
                    easy_unit=easy_unit,
                    ease=found.get("reason_codes"),
                    **_season_pace(season, date.fromisoformat(day)),
                )
            except ValueError:
                clock = None
            average = average_rep_text(clock.get("reps") if isinstance(clock, dict) else None)
            prescription["average"] = average
        presented["prescription"] = prescription
    stored = season.actuals.get(day) if isinstance(season.actuals, dict) else None
    actual = stored if isinstance(stored, dict) else None
    same = actual if isinstance(actual, dict) and actual.get("template_id") == found.get("template_id") else None
    pending_fill = isinstance(same, dict) and same.get("unconfirmed") is True
    shown = None if pending_fill else same
    item = season.notes.get(day)
    note = item.get("note") if isinstance(item, dict) else None
    viewed = item.get("viewed") is True if isinstance(item, dict) else None
    hard = quality_day(found)
    logging = "done" if prefs.get("no_watch") is True else "times"
    count = result_box_count(template) if hard and logging == "times" else 0
    seed = _seed_slots(same, count) if count else []
    seed_from_strava = pending_fill and any(slot is not None for slot in seed)
    if count and shown is None and isinstance(match, dict) and not any(slot is not None for slot in seed):
        fitted = fit_slots(match.get("reps"), count)
        if any(slot is not None for slot in fitted):
            from engines.activity_source import rio_record, strava_derived

            seed = fitted
            seed_from_strava = pending_fill or (strava_derived(match) and not rio_record(match))
    extra_hr = ""
    target = presented.get("target") if isinstance(presented.get("target"), str) else ""
    if not target:
        raw_target = found.get("target_outcome")
        target = display_training(raw_target, units) if isinstance(raw_target, str) else ""
    payload = {
        "date": day,
        "session": found,
        "actual": None if pending_fill else actual,
        "quality": hard,
        "note": note if isinstance(note, dict) else None,
        "viewed": viewed,
        "digest": season.digest,
        "label": presented.get("label") or "—",
        "purpose": presented.get("purpose") or "recover",
        "purpose_reason": presented.get("purpose_reason") or "purpose_recover_off",
        "why_today": presented.get("why_today"),
        "pace_why": presented.get("pace_why"),
        "structure": _structure_text(template, units),
        "target": target or "—",
        "reasons": _reason_lines(found.get("reason_codes") or []),
        "shown_date": presented.get("shown_date") or day,
        "facts": presented.get("facts"),
        "prescription": presented.get("prescription"),
        "logging": logging,
        "confirm_adapt": prefs.get("confirm_adapt") is True,
        "show_id": prefs.get("show_ids") is True,
        "boxes": count,
        "seed": seed,
        "seed_from_strava": seed_from_strava,
        "summary": _result_summary(shown),
        "match": block,
        "heart_rate": extra_hr,
        "activity_id": str(match.get("id") or "") if isinstance(match, dict) else "",
        "targets": _rep_targets(clock, count),
        "rest": False,
        "undo": _undo_flag(season.plan, as_of),
        "quick_check": _quick_check_state(season.plan, day),
    }
    if "race" in presented and "race_today" in presented:
        payload["race"] = presented["race"]
        payload["race_today"] = presented["race_today"]
    zone_reasons = presented.get("heart_zone_reasons")
    if isinstance(zone_reasons, list) and zone_reasons:
        payload["heart_zone_reasons"] = list(zone_reasons)
    return payload


def _quick_check_state(plan: object, day: str) -> dict | None:
    if not isinstance(plan, dict):
        return None
    stored = plan.get("quick_check")
    if not isinstance(stored, dict) or stored.get("date") != day:
        return None
    return {
        "date": stored.get("date"),
        "answer": stored.get("answer"),
        "template_id": stored.get("template_id"),
        "from_template": stored.get("from_template"),
        "reason_code": stored.get("reason_code"),
    }


def _reject_zone(zone: object) -> str:
    if not isinstance(zone, str) or zone not in TIME_ZONES:
        raise ApiError(400, "Choose a time zone from the list.")
    return zone


def _reject_pace(unit: object) -> str:
    if unit not in ("mi", "km"):
        raise ApiError(400, "Pace is per mile or per km.")
    return str(unit)


def usual_for_generate(principal: Principal, directory, payload: dict) -> int:
    """The week-1 rung, saving a usual long run when the request sent one."""
    from engines.season import long_run_start_meters

    from api.prefs import account_prefs

    current = account_prefs(principal, directory)
    if "usual_long_m" in payload:
        raw = payload.get("usual_long_m")
        meters = None if raw is None else _validated_usual(raw, _distance_units(current))
        _write_usual(principal, directory, meters)
    else:
        meters = current.get("usual_long_m")
    return long_run_start_meters(meters)


def _distance_units(resolved: dict) -> str:
    prefs = resolved.get("prefs") if isinstance(resolved.get("prefs"), dict) else {}
    return "km" if prefs.get("units") == "km" else "miles"


def _units_for(current: dict, patch: dict) -> str:
    """The unit on this save, or the one already stored."""
    pace = patch.get("pace_units")
    if pace == "km":
        return "km"
    if pace == "mi":
        return "miles"
    return _distance_units(current)


def _usual_bounds(units: str) -> tuple[int, int, str]:
    if units == "km":
        return 5000, 42000, "Enter a distance between 5 and 42 km."
    return round(3.2 * 1609.344), round(26 * 1609.344), "Enter a distance between 3.2 and 26 mi."


def _validated_usual(value: object, units: str) -> int:
    _low, _high, message = _usual_bounds(units)
    if isinstance(value, bool) or not isinstance(value, int) or value < _low or value > _high:
        raise ApiError(400, message)
    return value


def _prepare_usual(principal: Principal, directory, value: object, patch: dict) -> tuple[int | None, bool]:
    """(meters to store, whether it differs). A locked season refuses a change."""
    from api.prefs import account_prefs

    current = account_prefs(principal, directory)
    meters = None if value is None else _validated_usual(value, _units_for(current, patch))
    if meters == current.get("usual_long_m"):
        return meters, False
    if _season_is_active(principal, directory, current["today"]):
        raise ApiError(400, "Your usual long run applies when you start your next season.")
    return meters, True


def _season_is_active(principal: Principal, directory, today: date) -> bool:
    from api.season_service import open_season

    try:
        open_season(principal, directory, today)
    except ApiError as exc:
        if exc.status == 404:
            return False
        raise
    return True


def _write_usual(principal: Principal, directory, meters: int | None) -> None:
    if principal.kind == "local":
        path = principal.accounts_path
        local = read_local(path, principal.email) or {}
        settings = dict(local.get("settings") or {})
        if meters is None:
            settings.pop("usual_long_m", None)
        else:
            settings["usual_long_m"] = meters
        try:
            write_local(
                path,
                principal.email,
                principal.seal,
                local.get("name") or "",
                local.get("preferred") or "",
                local.get("timezone") or "",
                settings,
            )
        except AccountError as exc:
            raise ApiError(400, str(exc)) from exc
        return
    token = principal.token
    if not isinstance(token, str) or directory is None:
        raise ApiError(401, "Sign in again.")
    if hasattr(directory, "users"):
        user = directory.users.get(principal.user_id)
        if not isinstance(user, dict):
            raise ApiError(401, "Sign in again.")
        if meters is None:
            user.pop("usual_long_m", None)
        else:
            user["usual_long_m"] = meters
        return
    if hasattr(directory, "_auth_user_update"):
        try:
            directory._auth_user_update(token, {"usual_long_m": meters})
        except Exception as exc:
            raise ApiError(400, "That setting could not be saved.") from exc
        return
    raise ApiError(400, "That setting could not be saved.")


def apply_settings(principal: Principal, directory, patch: dict) -> dict:
    """Write the fields Settings and Profile already save. Unknown fields are ignored.

    A bad value is refused before any write. The plan is not touched.
    usual_long_m is refused while a season is still open.
    """
    usual_write: tuple[int | None, bool] | None = None
    if "usual_long_m" in patch:
        usual_write = _prepare_usual(principal, directory, patch.get("usual_long_m"), patch)
    known = (
        "pace_units",
        "timezone",
        "no_watch",
        "easy_pace",
        "easy_pace_unit",
        "display_name",
        "preferred",
        "intro_seen",
        "strava_prompt_seen",
        "date_format",
        "start_date",
        "confirm_adapt",
        "show_ids",
        "compact",
        "theme",
        "weekly_email",
    )
    sent = {key: patch[key] for key in known if key in patch and patch[key] is not None}
    # Older clients may still send the retired prompt flag. Accept and ignore it.
    sent.pop("strava_prompt_seen", None)
    if not sent and usual_write is None:
        if "strava_prompt_seen" in patch:
            return account_prefs(principal, directory)
        raise ApiError(400, "Nothing to save.")
    if not sent:
        if usual_write[1]:
            _write_usual(principal, directory, usual_write[0])
        return account_prefs(principal, directory)
    if "pace_units" in sent:
        _reject_pace(sent["pace_units"])
    if "timezone" in sent:
        _reject_zone(sent["timezone"])
    if "no_watch" in sent and not isinstance(sent["no_watch"], bool):
        raise ApiError(400, "Logging could not be saved.")
    if "intro_seen" in sent and not isinstance(sent["intro_seen"], bool):
        raise ApiError(400, "The intro guide could not be saved.")
    if "confirm_adapt" in sent and not isinstance(sent["confirm_adapt"], bool):
        raise ApiError(400, "That setting could not be saved.")
    if "show_ids" in sent and not isinstance(sent["show_ids"], bool):
        raise ApiError(400, "That setting could not be saved.")
    if "compact" in sent and not isinstance(sent["compact"], bool):
        raise ApiError(400, "That setting could not be saved.")
    if "display_name" in sent and normalize_name(sent["display_name"]) is None:
        raise ApiError(400, "Enter a name.")
    if "preferred" in sent and sent["preferred"] != "" and normalize_name(sent["preferred"]) is None:
        raise ApiError(400, "That nickname will not work.")
    if "date_format" in sent and sent["date_format"] not in ("iso", "short"):
        raise ApiError(400, "That setting could not be saved.")
    if "start_date" in sent and sent["start_date"] not in ("today", "sunday"):
        raise ApiError(400, "That setting could not be saved.")
    if "theme" in sent and sent["theme"] not in ("light", "dark", "system"):
        raise ApiError(400, "That setting could not be saved.")
    if "weekly_email" in sent and not isinstance(sent["weekly_email"], bool):
        raise ApiError(400, "That setting could not be saved.")
    easy = None
    if "easy_pace" in sent or "easy_pace_unit" in sent:
        if "easy_pace" not in sent or "easy_pace_unit" not in sent:
            raise ApiError(400, "Enter a pace like 7:25.")
        from ui.cloud_store import stored_easy_pair

        easy = stored_easy_pair(sent["easy_pace"], sent["easy_pace_unit"])
        if easy is None:
            raise ApiError(400, "Enter a pace like 7:25.")
    if usual_write is not None and usual_write[1]:
        _write_usual(principal, directory, usual_write[0])
    screen = {key: sent[key] for key in _SCREEN if key in sent}
    if principal.kind == "local":
        _write_local(principal, sent, easy)
    else:
        _write_hosted(principal, directory, sent, easy, screen)
    return account_prefs(principal, directory)


def _write_local(principal: Principal, sent: dict, easy) -> None:
    path = principal.accounts_path
    local = read_local(path, principal.email) or {}
    settings = dict(local.get("settings") or {})
    for key in (
        "pace_units",
        "no_watch",
        "date_format",
        "start_date",
        "confirm_adapt",
        "show_ids",
        "compact",
        "intro_seen",
        "theme",
        "weekly_email",
    ):
        if key in sent:
            settings[key] = sent[key]
    name = sent.get("display_name", local.get("name") or "")
    preferred = sent.get("preferred", local.get("preferred") or "")
    zone = sent.get("timezone", local.get("timezone") or "")
    try:
        saved = write_local(path, principal.email, principal.seal, name, preferred, zone, settings)
        if easy is not None:
            saved = write_easy_pace(path, principal.email, principal.seal, easy[0], easy[1])
    except AccountError as exc:
        raise ApiError(400, str(exc)) from exc
    if isinstance(saved, dict) and isinstance(saved.get("name"), str):
        principal.display_name = saved["name"]


def _write_hosted(principal: Principal, directory, sent: dict, easy, screen: dict) -> None:
    token = principal.token
    if not isinstance(token, str) or directory is None:
        raise ApiError(401, "Sign in again.")
    try:
        if "pace_units" in sent:
            directory.save_pace_units(token, sent["pace_units"])
        if "timezone" in sent:
            directory.save_timezone(token, sent["timezone"])
        if "no_watch" in sent:
            directory.save_no_watch(token, sent["no_watch"])
        if easy is not None:
            directory.save_easy_pace(token, easy[0], easy[1])
        if "intro_seen" in sent:
            directory.save_intro_seen(token, sent["intro_seen"])
        if "weekly_email" in sent:
            directory.save_weekly_email(token, sent["weekly_email"])
    except CloudAuthError as exc:
        raise ApiError(400, str(exc)) from exc
    if "display_name" in sent:
        name = normalize_name(sent["display_name"])
        if hasattr(directory, "users"):
            user = directory.users.get(principal.user_id)
            if isinstance(user, dict) and isinstance(name, str):
                user["display_name"] = name
                principal.display_name = name
        elif hasattr(directory, "_user_client"):
            try:
                client = directory._user_client(token)
                client.table("profiles").update({"display_name": name}).eq("id", principal.user_id).execute()
                principal.display_name = name or principal.display_name
            except Exception as exc:
                raise ApiError(400, "Enter a name.") from exc
    if screen or "preferred" in sent:
        stored = dict(screen)
        if "preferred" in sent:
            stored["preferred"] = normalize_name(sent["preferred"]) or ""
        if hasattr(directory, "users"):
            user = directory.users.get(principal.user_id)
            if isinstance(user, dict):
                user.update(stored)
        elif hasattr(directory, "_auth_user_update"):
            try:
                directory._auth_user_update(token, stored)
            except Exception as exc:
                raise ApiError(400, "That setting could not be saved.") from exc
