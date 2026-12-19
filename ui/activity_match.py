# activity_match.py — match stored runs to the plan, and compare planned vs actual.

"""Date matching, earlier pace logs, and the planned-versus-actual card.

These helpers do not call a network and do not import a source client.
A Strava-derived row still does not move the pace. A rio record still can.
"""

from __future__ import annotations

from datetime import date

from engines.pace import PaceLog, display_workout, shown_rep_target, workout_times


def match_runs(runs: list[dict], sessions: object) -> list[dict]:
    """A run matches the planned session on the same local date."""
    planned: set[str] = set()
    templates: dict[str, str] = {}
    if isinstance(sessions, list):
        for session in sessions:
            if not isinstance(session, dict):
                continue
            day = session.get("date")
            if isinstance(day, str):
                planned.add(day)
                template = session.get("template_id")
                if isinstance(template, str) and day not in templates:
                    templates[day] = template
    matched = []
    for run in runs:
        row = dict(run)
        day = row.get("date")
        row["matched"] = isinstance(day, str) and day in planned
        row["template_id"] = templates.get(day, "") if isinstance(day, str) else ""
        matched.append(row)
    return matched


def earlier_logs(runs: object, on: date) -> list[PaceLog]:
    """Logs dated before this day. The run on this day does not correct itself.

    A Strava-derived row does not move the pace. A rio record still can.
    """
    from engines.activity_source import counts_toward_number

    found = []
    if not isinstance(runs, list):
        return found
    for run in runs:
        if not counts_toward_number(run):
            continue
        entry = _one_log(run)
        if entry is not None and entry.on < on:
            found.append(entry)
    return found


def _rep_count(template: str) -> int | None:
    if "_x" not in template:
        return None
    tail = template.rsplit("_x", 1)[-1]
    if tail.isdigit():
        return int(tail)
    return None


def _lap_times(run: dict) -> list[int]:
    laps = run.get("laps")
    if not isinstance(laps, list):
        return []
    found = []
    for lap in laps:
        if not isinstance(lap, dict):
            continue
        seconds = lap.get("moving_seconds")
        if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds <= 0:
            continue
        found.append(seconds)
    return found


def _with_shown_target(
    entry: PaceLog,
    *,
    current: str,
    goal: str,
    start: date,
    goal_day: date,
    logs: list[PaceLog],
    easy_pace: object,
    easy_unit: object,
    pace_in_use_seconds: object = None,
    anchor_seconds: object = None,
) -> PaceLog | None:
    """The same log, with the target the page showed that day.

    Grading reads that target. A day with no shown target stays unset.
    """
    try:
        extra = {}
        if pace_in_use_seconds is not None:
            extra["pace_in_use_seconds"] = pace_in_use_seconds
        if anchor_seconds is not None:
            extra["anchor_seconds"] = anchor_seconds
        found = workout_times(
            entry.template_id,
            current_mark=current,
            goal_mark=goal,
            start=start,
            goal_date=goal_day,
            on=entry.on,
            logs=logs,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
            **extra,
        )
    except ValueError:
        return None
    target = shown_rep_target(found)
    if target is None:
        return entry
    return PaceLog(entry.on, entry.actual_seconds, entry.template_id, target)


def _one_log(run: object) -> PaceLog | None:
    """A pace log only when the laps are the prescribed reps.

    The whole moving time is used for a one-rep day. A longer lap list is
    left out so a warm-up does not move the correction.
    """
    if not isinstance(run, dict):
        return None
    try:
        day = date.fromisoformat(str(run.get("date")))
    except ValueError:
        return None
    template = str(run.get("template_id") or "")
    reps = _rep_count(template)
    times = _lap_times(run)
    actual = None
    if reps is not None and times and len(times) == reps:
        actual = sum(times) / len(times)
    elif reps == 1 and isinstance(run.get("moving_seconds"), int) and not isinstance(run.get("moving_seconds"), bool):
        actual = float(run["moving_seconds"])
    if actual is None or actual <= 0:
        return None
    return PaceLog(day, float(actual), template)


def planned_vs_actual(
    run: dict,
    *,
    current: str,
    goal: str,
    start: date,
    goal_day: date,
    on: date,
    logs: list[PaceLog] | tuple[PaceLog, ...] | None = None,
    unit: str = "mi",
    easy_pace: object = None,
    easy_unit: object = None,
    pace_in_use_seconds: object = None,
    anchor_seconds: object = None,
    actuals: object = None,
    activities: object = None,
) -> dict:
    """Planned line and status from workout_times, next to this run.

    Continuous runs are pace in `unit` (per mile unless km is asked).
    A saved easy pace replaces that line for an easy or long run.
    Rep workouts keep the per-rep target. An int distance still counts.
    """
    template = run.get("template_id") or ""
    collected: list[PaceLog] = []
    if isinstance(logs, (list, tuple)):
        collected.extend(entry for entry in logs if isinstance(entry, PaceLog))
    extra = {}
    if pace_in_use_seconds is None and (actuals is not None or activities is not None):
        from ui.season_efforts import pace_kwargs_for

        extra = pace_kwargs_for(
            start_mark=current,
            goal_mark=goal,
            start=start,
            goal_date=goal_day,
            on=on,
            actuals=actuals,
            activities=activities,
        )
        pace_in_use_seconds = extra.get("pace_in_use_seconds")
        anchor_seconds = extra.get("anchor_seconds")
    if pace_in_use_seconds is not None:
        extra["pace_in_use_seconds"] = pace_in_use_seconds
    if anchor_seconds is not None:
        extra["anchor_seconds"] = anchor_seconds
    own = _one_log(run)
    if own is not None:
        earlier = [entry for entry in collected if entry.on < own.on]
        stamped = _with_shown_target(
            own,
            current=current,
            goal=goal,
            start=start,
            goal_day=goal_day,
            logs=earlier,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
            pace_in_use_seconds=pace_in_use_seconds,
            anchor_seconds=anchor_seconds,
        )
        collected.append(stamped if stamped is not None else own)
    found = None
    if template:
        try:
            found = workout_times(
                template,
                current_mark=current,
                goal_mark=goal,
                start=start,
                goal_date=goal_day,
                on=on,
                logs=collected,
                easy_pace=easy_pace,
                easy_unit=easy_unit,
                **extra,
            )
        except ValueError:
            found = None
    status = "On track"
    if isinstance(found, dict):
        text = str(found.get("status") or "on track")
        status = text[:1].upper() + text[1:]
    shown = display_workout(found if isinstance(found, dict) else None, run, unit)
    return {
        "date": run.get("date") or "",
        "name": run.get("name") or "Run",
        "planned": shown["planned"],
        "actual": shown["detail"],
        "status": status,
        "laps": shown["laps"],
        "continuous": shown["continuous"],
        "speed": shown["speed"],
    }
