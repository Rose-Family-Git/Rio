# pace_charts.py — pace and mark facts for one season. Display only.

"""The chart reads stored times and the marks the rules already stored.

RIO_PACE_CHARTS is off, rio_only, or all. Unset, blank, and anything else
are off, and off returns nothing. rio_only and all both keep a Strava-derived
number and an unconfirmed fill out of the chart. all is recognized and is
not the default. When the caller passes the season's four pace inputs, all
also lists the prescribed rep target already returned by workout_times.
Those targets are not a new pace rule.

A race day is skipped the way week_mark skips it: the 800, a smaller race,
and a coach race date. The same inputs always return the same chart.

No model. No write. No score, grade, percent, probability, or readiness.
"""

from __future__ import annotations

import math
import os
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from engines.activity_source import (
    REASON_STRAVA_EXCLUDED,
    rio_record,
    strava_activity,
    strava_derived,
    unconfirmed_result,
)
from engines.pace import PaceLog, shown_rep_target, workout_times
from services.season_commit import week_mark
from ui.no_watch import timed_mark
from ui.plan_store import MARKS
from ui.week_review import is_race_day, race_dates_of

ENV_PACE_CHARTS = "RIO_PACE_CHARTS"
MODE_OFF = "off"
MODE_RIO = "rio_only"
MODE_ALL = "all"
_ONTOLOGY = "rio/v0.3"


def pace_charts_mode(raw: object | None = None) -> str:
    """off, rio_only, or all. Unset and unknown values are off."""
    if raw is None:
        raw = os.environ.get(ENV_PACE_CHARTS, "")
    if not isinstance(raw, str):
        return MODE_OFF
    text = raw.strip().casefold()
    if text == MODE_RIO:
        return MODE_RIO
    if text == MODE_ALL:
        return MODE_ALL
    return MODE_OFF


def pace_charts(
    *,
    plan: object,
    actuals: object = None,
    activities: object = None,
    mode: str,
    inputs: object = None,
) -> dict | None:
    """Points, week marks, and, for all, prescribed targets.

    None when the flag is off. A Strava row and an unconfirmed fill are
    not read, so removing them leaves the points, the week marks, and the
    targets as they were. The response names activity_strava_excluded when
    one of those rows was left out.
    """
    if mode not in (MODE_RIO, MODE_ALL):
        return None
    stored = plan if isinstance(plan, dict) else {}
    saved = actuals if isinstance(actuals, dict) else {}
    rows = [row for row in activities if isinstance(row, dict)] if isinstance(activities, list) else []
    sessions = stored.get("sessions")
    if not isinstance(sessions, list):
        sessions = []
    dates = race_dates_of(stored)
    points = _points(sessions, saved, rows, dates)
    weeks = _weeks(stored, sessions, saved)
    body: dict = {
        "mode": mode,
        "ontology_version": _ontology(stored),
        "points": points,
        "weeks": weeks,
    }
    if mode == MODE_ALL:
        body["targets"] = _targets(sessions, dates, points, inputs, actuals=saved, activities=rows)
    if _left_out(saved, rows):
        body["reason_codes"] = [REASON_STRAVA_EXCLUDED]
    return body


def _counts(row: object) -> bool:
    """A rio record or a result the runner stored. Strava and a waiting fill do not."""
    if not isinstance(row, dict) or unconfirmed_result(row):
        return False
    if strava_derived(row) or strava_activity(row):
        return False
    if rio_record(row):
        return True
    source = row.get("source")
    return not isinstance(source, str) or not source.strip()


def _left_out(actuals: dict, activities: list) -> bool:
    if any(strava_derived(row) or strava_activity(row) for row in activities):
        return True
    return any(
        isinstance(row, dict) and (unconfirmed_result(row) or strava_derived(row) or strava_activity(row))
        for row in actuals.values()
    )


def _ontology(plan: dict) -> str:
    version = plan.get("ontology_version")
    if isinstance(version, str) and version.strip():
        return version.strip()
    return _ONTOLOGY


def _points(sessions: list, actuals: dict, activities: list, dates: set[str]) -> list[dict]:
    by_date: dict[str, list[dict]] = {}
    for activity in activities:
        if not _activity_counts(activity):
            continue
        day = activity.get("date")
        if isinstance(day, str) and day:
            by_date.setdefault(day, []).append(activity)
    found: list[dict] = []
    ordered = [session for session in sessions if isinstance(session, dict)]
    ordered.sort(key=lambda session: str(session.get("date") or ""))
    for session in ordered:
        if is_race_day(session, dates):
            continue
        day = session.get("date")
        if not isinstance(day, str) or not day:
            continue
        point = _session_point(session, actuals.get(day), by_date.get(day) or [])
        if point is not None:
            found.append(point)
    return found


def _session_point(session: dict, saved: object, activities: list[dict]) -> dict | None:
    template = session.get("template_id")
    if isinstance(saved, dict) and saved.get("template_id") == template and _counts(saved):
        return _point(session, saved)
    for activity in activities:
        if _activity_counts(activity):
            return _point(session, activity)
    return None


def _activity_counts(row: object) -> bool:
    """A rio-owned or confirmed run. A row with no source is not a run record."""
    return _counts(row) and rio_record(row)


def _point(session: dict, row: dict) -> dict | None:
    seconds = _seconds(row)
    if seconds is None:
        return None
    point: dict = {"date": session.get("date"), "seconds": seconds}
    week = session.get("week_number")
    if isinstance(week, int) and not isinstance(week, bool) and week >= 1:
        point["week"] = week
    template = session.get("template_id")
    if isinstance(template, str) and template.strip():
        point["template_id"] = template.strip()
    mark = timed_mark(row)
    if mark in MARKS:
        point["mark"] = mark
    return point


def _weeks(plan: dict, sessions: list, actuals: dict) -> list[dict]:
    if not isinstance(plan.get("sessions"), list):
        return []
    counting = {day: row for day, row in actuals.items() if _counts(row)}
    seen: list[int] = []
    for session in sessions:
        if not isinstance(session, dict):
            continue
        week = session.get("week_number")
        if isinstance(week, bool) or not isinstance(week, int) or week < 1 or week in seen:
            continue
        seen.append(week)
    found: list[dict] = []
    for week in seen:
        mark = week_mark(plan, week, counting)
        if mark in MARKS:
            found.append({"week": week, "mark": mark})
    return found


def _targets(
    sessions: list,
    dates: set[str],
    points: list[dict],
    inputs: object,
    *,
    actuals: object = None,
    activities: object = None,
) -> list[dict]:
    parsed = _inputs(inputs)
    if parsed is None:
        return []
    current, start_day, goal, goal_day = parsed
    logged = {
        (point.get("date"), point.get("template_id")): point
        for point in points
        if isinstance(point, dict)
    }
    logs: list[PaceLog] = []
    found: list[dict] = []
    ordered = [session for session in sessions if isinstance(session, dict)]
    ordered.sort(key=lambda session: str(session.get("date") or ""))
    for session in ordered:
        if is_race_day(session, dates):
            continue
        day_text = session.get("date")
        template = session.get("template_id")
        if not isinstance(day_text, str) or not isinstance(template, str) or not template.strip():
            continue
        try:
            day = date.fromisoformat(day_text)
        except ValueError:
            continue
        seconds = _target_seconds(
            template.strip(),
            current=current,
            goal=goal,
            start=start_day,
            goal_date=goal_day,
            on=day,
            logs=logs,
            actuals=actuals,
            activities=activities,
        )
        if seconds is not None:
            row: dict = {"date": day_text, "template_id": template.strip(), "seconds": seconds}
            week = session.get("week_number")
            if isinstance(week, int) and not isinstance(week, bool) and week >= 1:
                row["week"] = week
            found.append(row)
        point = logged.get((day_text, template.strip()))
        if isinstance(point, dict) and isinstance(point.get("seconds"), (int, float)):
            logs.append(PaceLog(day, float(point["seconds"]), template.strip()))
    return found


def _inputs(raw: object) -> tuple[str, date, str, date] | None:
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    current, start, goal, goal_day = raw
    if not all(isinstance(item, str) and item.strip() for item in (current, start, goal, goal_day)):
        return None
    try:
        return current.strip(), date.fromisoformat(start.strip()), goal.strip(), date.fromisoformat(goal_day.strip())
    except ValueError:
        return None


def _target_seconds(
    template: str,
    *,
    current: str,
    goal: str,
    start: date,
    goal_date: date,
    on: date,
    logs: list[PaceLog],
    actuals: object = None,
    activities: object = None,
) -> float | None:
    try:
        from ui.season_efforts import pace_kwargs_for

        found = workout_times(
            template,
            current_mark=current,
            goal_mark=goal,
            start=start,
            goal_date=goal_date,
            on=on,
            logs=logs,
            **pace_kwargs_for(
                start_mark=current,
                goal_mark=goal,
                start=start,
                goal_date=goal_date,
                on=on,
                actuals=actuals,
                activities=activities,
            ),
        )
    except (ValueError, TypeError, ArithmeticError):
        return None
    target = shown_rep_target(found)
    if target is None:
        return None
    return _tenth(target)


def _seconds(row: dict) -> float | None:
    values = _positive(row.get("numbers")) or _positive(row.get("slots")) or _positive(row.get("reps"))
    if not values:
        laps = row.get("laps")
        if isinstance(laps, list):
            for lap in laps:
                if isinstance(lap, dict):
                    values.extend(_positive([lap.get("elapsed_seconds")]))
    if not values:
        values = _positive([row.get("elapsed_seconds")]) or _positive([row.get("moving_seconds")])
    if not values:
        return None
    total = sum((Decimal(str(value)) for value in values), start=Decimal(0))
    return _tenth(total / Decimal(len(values)))


def _positive(values: object) -> list[float]:
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
        return []
    found: list[float] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        number = float(value)
        if math.isfinite(number) and number > 0:
            found.append(number)
    return found


def _tenth(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
