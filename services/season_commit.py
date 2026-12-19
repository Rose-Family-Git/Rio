# season_commit.py — judge, adapt, and store one result or week mark.

"""The transaction behind a saved result, a week mark, and an activity match.

The caller's actuals dict and quality-base dict are updated in place, the
same way the shell used to update them. The plan dict that was passed in
is not modified. A failed adapt puts the day's previous actual back and
returns the error text. It does not roll the quality base back: the base
is recorded before adapt() runs.

No Streamlit. No session. No model. No score.
"""

from __future__ import annotations

from dataclasses import dataclass

from engines.season import (
    adapt,
    carry_session_locks,
    copy_adapt_log,
    keep_race_checklist,
    keep_races,
    keep_replay_fields,
    typed_result_dates,
)
from ui.auto_adapt import auto_adapt, unconfirmed_fills
from ui.no_watch import timed_mark
from ui.plan_store import MARKS
from ui.result import day_targets, judge
from ui.week_review import is_race_day, race_dates_of

PLAN_KEYS = (
    "week_number",
    "day_of_week",
    "date",
    "template_id",
    "reason_codes",
    "target_outcome",
)


@dataclass
class CommitOutcome:
    """What the shell writes after one result or one week mark."""

    committed: bool = False
    plan: dict | None = None
    marks: dict | None = None
    error: str | None = None
    note_mark: str | None = None
    note_detail: str | None = None


@dataclass
class ActivityMarkOutcome:
    """What the shell writes after a pull judges unmarked quality days."""

    applied: bool = False
    plan: dict | None = None
    marks: dict | None = None
    actuals: dict | None = None
    notice: str | None = None
    reason_codes: list | None = None


def quality_day(session: dict) -> bool:
    """Tuesday and Thursday work. Recovery, the long run, and the race stay closed."""
    codes = session.get("reason_codes")
    if isinstance(codes, list) and "smaller_race" in codes:
        return False
    if str(session.get("day_of_week")) not in ("Tuesday", "Thursday"):
        return False
    template_id = str(session.get("template_id") or "")
    if not template_id or template_id.startswith("aer_") or template_id == "rr_800_r0_x1":
        return False
    return True


def plan_for_adapt(plan: dict) -> dict:
    """The six session fields adapt() checks. Result numbers stay off this copy."""
    sessions = []
    for session in plan["sessions"]:
        row = {}
        for key in PLAN_KEYS:
            value = session[key]
            row[key] = list(value) if key == "reason_codes" else value
        sessions.append(row)
    copied = {
        "ontology_version": plan.get("ontology_version"),
        "season_length_weeks": plan.get("season_length_weeks"),
        "start_date": plan.get("start_date"),
        "sessions": sessions,
    }
    start = plan.get("long_run_start_m")
    if isinstance(start, int) and not isinstance(start, bool):
        copied["long_run_start_m"] = start
    if "weekly_km" in plan:
        from engines.season import coerce_weekly_km

        copied["weekly_km"] = coerce_weekly_km(plan.get("weekly_km"))
    goal_text = plan.get("goal_date")
    if isinstance(goal_text, str) and goal_text.strip():
        copied["goal_date"] = goal_text.strip()
    log = copy_adapt_log(plan)
    if log:
        copied["adapt_log"] = log
    keep_replay_fields(plan, copied)
    keep_races(plan, copied)
    return copied


def stored_slot(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = round(float(value), 2)
    if number <= 0:
        return None
    return number


def intervals_ref(value: object) -> str | None:
    """Activity id or filename kept with the actual. The record allows 120 characters."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > 120:
        return None
    return text


def attach_actuals(plan: dict, actuals: dict) -> None:
    """Write stored numbers onto sessions that still use that template."""
    by_date = {session["date"]: session for session in plan["sessions"]}
    for day in list(actuals):
        saved = actuals[day]
        session = by_date.get(day)
        if (
            not isinstance(saved, dict)
            or session is None
            or session.get("template_id") != saved.get("template_id")
        ):
            actuals.pop(day, None)
            continue
        if saved.get("unconfirmed") is True:
            continue
        numbers = saved.get("numbers")
        if isinstance(numbers, list) and numbers:
            session["actual"] = list(numbers)


def week_mark(plan: dict, week: int, actuals: dict) -> str | None:
    """not_hitting wins, then smashing. Same order adapt() uses for a list.

    A Done choice with no clock time is not a timed effort. A race day
    is not a quality day, including a coach race date that still shows
    a workout. An unconfirmed fill is not a mark.
    """
    dates = race_dates_of(plan)
    found = []
    for session in plan["sessions"]:
        if session.get("week_number") != week or is_race_day(session, dates):
            continue
        if not quality_day(session):
            continue
        saved = actuals.get(session.get("date"))
        if not isinstance(saved, dict) or saved.get("template_id") != session.get("template_id"):
            continue
        mark = timed_mark(saved)
        if mark in MARKS:
            found.append(mark)
    if not found:
        return None
    if "not_hitting" in found:
        return "not_hitting"
    if "smashing" in found:
        return "smashing"
    return "on_track"


def adapt_from_result(plan: dict, week: int, outcome: str, bases: dict, actuals: dict) -> dict:
    """One adapt for this week, from the plan before this week's results."""
    if week not in bases:
        bases[week] = plan_for_adapt(plan)
    for later in list(bases):
        if later > week:
            del bases[later]
    prepared = carry_session_locks(bases[week], plan)
    races = plan.get("coach_race_dates") if isinstance(plan, dict) else None
    updated = adapt(
        prepared,
        week,
        outcome,
        typed_dates=typed_result_dates(actuals),
        race_dates=races,
    )
    # The base is the plan from before this week's results. Ticks made after
    # that snapshot stay on the plan the athlete has open. A coach pick made
    # after that snapshot stays too.
    keep_race_checklist(plan, updated)
    keep_replay_fields(plan, updated)
    keep_races(plan, updated)
    attach_actuals(updated, actuals)
    return updated


def _has_unconfirmed(actuals: object) -> bool:
    if not isinstance(actuals, dict):
        return False
    return any(isinstance(row, dict) and row.get("unconfirmed") is True for row in actuals.values())


def _marks_copy(marks: object) -> dict:
    return dict(marks or {})


def _restore_day(actuals: dict, day: str, previous: object) -> None:
    if previous is None:
        actuals.pop(day, None)
    else:
        actuals[day] = previous


def commit_result(
    plan: dict,
    session: dict,
    text: str,
    slots: list | None,
    intervals: str | None,
    actuals: dict,
    marks: object,
    bases: dict,
    goal_seconds: float | None,
    targets: object = None,
    *,
    current: object = None,
    goal_mark: object = None,
    logs: object = None,
    easy_pace: object = None,
    easy_unit: object = None,
) -> CommitOutcome:
    """Store the numbers and call adapt once. Empty or invalid text does nothing.

    `targets` is the day's shown per-rep seconds. When the caller does not
    pass them, they are that day's family target from the plan dates.
    """
    if not text:
        return CommitOutcome()
    if targets is None:
        targets = day_targets(
            session.get("template_id"),
            goal_seconds,
            goal_mark=goal_mark,
            on=session.get("date"),
            current=current,
            start=plan.get("start_date") if isinstance(plan, dict) else None,
            goal_date=plan.get("goal_date") if isinstance(plan, dict) else None,
            logs=logs,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
            actuals=actuals,
        )
    judged = judge(session.get("template_id"), text, goal_seconds, targets)
    if judged is None:
        return CommitOutcome()
    day = str(session["date"])
    week = session["week_number"]
    previous = actuals.get(day)
    row = {
        "text": text,
        "numbers": list(judged["numbers"]),
        "mark": judged["mark"],
        "template_id": session.get("template_id"),
    }
    reasons = judged.get("reason_codes")
    if isinstance(reasons, list) and reasons:
        row["reason_codes"] = list(reasons)
    if isinstance(slots, list):
        row["slots"] = [stored_slot(item) for item in slots]
    ref = intervals_ref(intervals)
    if ref is not None:
        row["intervals"] = ref
    actuals[day] = row
    mark = week_mark(plan, week, actuals)
    if mark is None:
        _restore_day(actuals, day, previous)
        return CommitOutcome()
    try:
        updated = adapt_from_result(plan, week, mark, bases, actuals)
    except ValueError as exc:
        _restore_day(actuals, day, previous)
        return CommitOutcome(error=str(exc))
    stored = _marks_copy(marks)
    stored[week] = mark
    return CommitOutcome(
        committed=True,
        plan=updated,
        marks=stored,
        note_mark=str(row["mark"]),
        note_detail=text,
    )


def _has_clock(row: dict) -> bool:
    numbers = row.get("numbers")
    if not isinstance(numbers, list):
        return False
    for item in numbers:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            continue
        if float(item) > 0:
            return True
    return False


def commit_watchless_mark(
    plan: dict,
    session: dict,
    row: dict,
    actuals: dict,
    marks: object,
    bases: dict,
    goal_seconds: float | None = None,
    targets: object = None,
    *,
    current: object = None,
    goal_mark: object = None,
    logs: object = None,
    easy_pace: object = None,
    easy_unit: object = None,
) -> CommitOutcome:
    """Store the completion. Rules set the mark from a clock time.

    The outcome string is not a mark. A hand-supplied mark on the row is
    ignored. A time on a quality day is graded by judge(). Done with no
    time stores the completion and does not adapt.
    """
    day = str(session["date"])
    week = session["week_number"]
    previous = actuals.get(day)
    graded = dict(row)
    graded.pop("mark", None)
    text = str(graded.get("text") or "").strip()
    if _has_clock(graded) and text:
        if targets is None:
            targets = day_targets(
                session.get("template_id"),
                goal_seconds,
                goal_mark=goal_mark,
                on=session.get("date"),
                current=current,
                start=plan.get("start_date") if isinstance(plan, dict) else None,
                goal_date=plan.get("goal_date") if isinstance(plan, dict) else None,
                logs=logs,
                easy_pace=easy_pace,
                easy_unit=easy_unit,
                actuals=actuals,
            )
        judged = judge(session.get("template_id"), text, goal_seconds, targets)
        if isinstance(judged, dict) and judged.get("mark") in MARKS:
            graded["mark"] = judged["mark"]
            numbers = judged.get("numbers")
            if isinstance(numbers, list) and numbers:
                graded["numbers"] = list(numbers)
            reasons = judged.get("reason_codes")
            if isinstance(reasons, list) and reasons:
                graded["reason_codes"] = list(reasons)
    actuals[day] = graded
    mark = week_mark(plan, week, actuals)
    if mark is None:
        return CommitOutcome(
            committed=True,
            plan=plan,
            marks=_marks_copy(marks),
            note_detail=text,
        )
    try:
        updated = adapt_from_result(plan, week, mark, bases, actuals)
    except ValueError as exc:
        _restore_day(actuals, day, previous)
        return CommitOutcome(error=str(exc))
    stored = _marks_copy(marks)
    stored[week] = mark
    return CommitOutcome(
        committed=True,
        plan=updated,
        marks=stored,
        note_mark=str(graded.get("mark") or mark),
        note_detail=text,
    )


def manual_rep_times(activity: object) -> list:
    """Rep seconds the runner typed on a rio run.

    A list already stored as reps keeps its gaps. Otherwise each lap contributes
    its elapsed time, then its moving time.
    """
    if not isinstance(activity, dict):
        return []
    reps = activity.get("reps")
    if isinstance(reps, list) and _has_time(reps):
        return list(reps)
    laps = activity.get("laps")
    if not isinstance(laps, list):
        return []
    found = []
    for lap in laps:
        if isinstance(lap, dict):
            seconds = lap.get("elapsed_seconds")
            if seconds is None:
                seconds = lap.get("moving_seconds")
            if seconds is None:
                seconds = lap.get("seconds")
        else:
            seconds = lap
        number = _one_time(seconds)
        if number is not None:
            found.append(number)
    return found


def _one_time(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number <= 0:
        return None
    if number == int(number):
        return int(number)
    return number


def _has_time(values: list) -> bool:
    return any(_one_time(item) is not None for item in values)


def _manual_row(activity: dict) -> bool:
    """A run rio stored because the runner logged it."""
    if activity.get("source") == "rio":
        return True
    if activity.get("reason_code") == "activity_manual_run":
        return True
    codes = activity.get("reason_codes")
    return isinstance(codes, list) and "activity_manual_run" in codes


def _ready_manual(plan: dict, activity: dict) -> dict:
    """Give a rio run its typed reps and the planned day on that date.

    The caller's row is not changed. An unconfirmed Strava row never reaches here.
    """
    if not _manual_row(activity):
        return activity
    row = dict(activity)
    reps = manual_rep_times(row)
    if reps:
        row["reps"] = reps
    if row.get("matched") is True:
        return row
    day = row.get("date")
    sessions = plan.get("sessions") if isinstance(plan, dict) else None
    if not isinstance(day, str) or not isinstance(sessions, list):
        return row
    for session in sessions:
        if not isinstance(session, dict) or session.get("date") != day:
            continue
        row["matched"] = True
        named = row.get("template_id")
        template = session.get("template_id")
        if (not isinstance(named, str) or not named.strip()) and isinstance(template, str):
            row["template_id"] = template
        break
    return row


def _markable_activities(plan: dict, activities: object) -> tuple[list, bool]:
    """Drop unconfirmed Strava rows. A confirmed row is a rio record.

    A rio-owned manual run keeps its typed reps and matches the planned day
    on that date, so judge() can mark a quality week.
    """
    from engines.activity_source import rio_record, strava_derived

    counted = []
    skipped = False
    for activity in activities or []:
        if isinstance(activity, dict) and strava_derived(activity) and not rio_record(activity):
            skipped = True
            continue
        if isinstance(activity, dict):
            counted.append(_ready_manual(plan, activity))
        else:
            counted.append(activity)
    return counted, skipped


def apply_activity_marks(
    plan: dict,
    activities: object,
    actuals: dict,
    goal_seconds: float | None,
    bases: dict,
    marks: object,
    *,
    current: object = None,
    goal_mark: object = None,
    logs: object = None,
    easy_pace: object = None,
    easy_unit: object = None,
) -> ActivityMarkOutcome:
    """Store a matched quality day's mark, then adapt later weeks.

    A day that already has a mark is left as stored. Nothing is sent to a model.
    The day's targets are the shown family times for that session.

    Reps filled from Strava laps are stored unconfirmed and do not set a mark
    here. The runner confirms those reps, or logs them, and that save is what
    judge() marks. A row the runner already confirmed still counts. A
    rio-owned manual run with rep times is that log: the reps go through
    judge() and the week is marked. Leaving an unconfirmed Strava row out of
    the mark records activity_strava_excluded.
    """
    counted, skipped = _markable_activities(plan, activities)
    excluded = ["activity_strava_excluded"] if skipped else None
    base = actuals if isinstance(actuals, dict) else {}
    filled = unconfirmed_fills(
        plan,
        activities,
        base,
        goal_seconds,
        current=current,
        goal_mark=goal_mark,
        logs=logs,
        easy_pace=easy_pace,
        easy_unit=easy_unit,
    )
    try:
        updated, new_actuals, week_marks = auto_adapt(
            plan,
            counted,
            filled,
            goal_seconds,
            bases,
            current=current,
            goal_mark=goal_mark,
            logs=logs,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
        )
    except ValueError as exc:
        return ActivityMarkOutcome(notice=str(exc), reason_codes=excluded)
    if not week_marks:
        if new_actuals is not base and _has_unconfirmed(new_actuals):
            return ActivityMarkOutcome(applied=False, actuals=new_actuals, reason_codes=excluded)
        return ActivityMarkOutcome(reason_codes=excluded)
    stored = _marks_copy(marks)
    stored.update(week_marks)
    return ActivityMarkOutcome(
        applied=True,
        plan=updated,
        marks=stored,
        actuals=new_actuals,
        reason_codes=excluded,
    )


@dataclass
class RaceTimeOutcome:
    """A committed 800, the pace log it feeds, and whether it is a PB."""

    ok: bool = False
    reason_code: str = ""
    reason_codes: list | None = None
    detail: str = ""
    row: dict | None = None
    pace_log: object = None
    effort: object = None
    pb: bool = False


def commit_race_time(session: object, text: object, efforts: object = None) -> RaceTimeOutcome:
    """Store one 800 race time. It feeds a pace log and a committed anchor.

    The pace log spends the 1% weekly log cap when a later day reads it.
    The anchor spends that same share, in `engines/progress.py`. A shorter
    race is not a personal best and is not stored. A Strava time is not
    read here. Nothing here writes a score, a probability, or a readiness.
    """
    from datetime import date
    from decimal import Decimal

    from engines.pace import PaceLog, parse_mark
    from engines.progress import Effort, personal_bests
    from engines.season import smaller_race_meters

    if not isinstance(session, dict):
        return RaceTimeOutcome(reason_code="race_time_refused", detail="That day is not the 800.")
    template_id = session.get("template_id")
    codes = session.get("reason_codes")
    smaller = smaller_race_meters(template_id) is not None or (
        isinstance(codes, list) and "smaller_race" in codes
    )
    if smaller:
        return RaceTimeOutcome(
            reason_code="race_pb_800_only",
            detail="A personal best counts from an 800 only.",
            reason_codes=["race_pb_800_only"],
        )
    if template_id != "rr_800_r0_x1":
        return RaceTimeOutcome(reason_code="race_time_refused", detail="That day is not the 800.")
    day_text = session.get("date")
    try:
        day = date.fromisoformat(day_text) if isinstance(day_text, str) else None
    except ValueError:
        day = None
    if day is None:
        return RaceTimeOutcome(reason_code="race_time_refused", detail="That day is not the 800.")
    if not isinstance(text, str) or not text.strip():
        return RaceTimeOutcome(
            reason_code="race_time_refused",
            detail="Enter one race time, like 2:05.0.",
        )
    try:
        seconds = parse_mark(text.strip())
    except ValueError as exc:
        message = str(exc)
        if not message.startswith("An 800 is between"):
            message = "Enter one race time, like 2:05.0."
        return RaceTimeOutcome(reason_code="race_time_refused", detail=message)
    earlier = personal_bests(efforts if isinstance(efforts, (list, tuple)) else [])
    best = None
    for item in earlier:
        if item.get("on", "") >= day.isoformat():
            continue
        number = item.get("seconds")
        if isinstance(number, Decimal) and (best is None or number < best):
            best = number
    pb = best is None or seconds < best
    reason_codes = ["race_time_logged"]
    if pb:
        reason_codes.append("race_pb_800")
    shown = text.strip()
    number = float(seconds)
    row = {
        "template_id": "rr_800_r0_x1",
        "text": shown,
        "numbers": [int(number) if number == int(number) else number],
        "kind": "race",
        "source": "rio",
        "meters": 800,
        "committed": True,
        "reason_codes": list(reason_codes),
    }
    return RaceTimeOutcome(
        ok=True,
        reason_code="race_time_logged",
        reason_codes=reason_codes,
        row=row,
        pace_log=PaceLog(day, number, "rr_800_r0_x1"),
        effort=Effort(day, seconds, "race", "rio", 800, committed=True),
        pb=pb,
    )
