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

from engines.season import adapt, carry_session_locks, copy_adapt_log, keep_race_checklist, typed_result_dates
from ui.auto_adapt import auto_adapt
from ui.no_watch import timed_mark
from ui.plan_store import MARKS
from ui.result import day_targets, judge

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
    picks = plan.get("rio_picks")
    if isinstance(picks, dict):
        copied["rio_picks"] = {
            day: dict(row) if isinstance(row, dict) else row
            for day, row in picks.items()
            if isinstance(day, str)
        }
    races = plan.get("coach_race_dates")
    if isinstance(races, list):
        copied["coach_race_dates"] = [day for day in races if isinstance(day, str)]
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
        numbers = saved.get("numbers")
        if isinstance(numbers, list) and numbers:
            session["actual"] = list(numbers)


def week_mark(plan: dict, week: int, actuals: dict) -> str | None:
    """not_hitting wins, then smashing. Same order adapt() uses for a list.

    A Done choice with no clock time is not a timed effort.
    """
    found = []
    for session in plan["sessions"]:
        if session.get("week_number") != week or not quality_day(session):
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
    # after that snapshot stays too: carry_session_locks copied it, and the
    # saved rio session stays on the plan adapt returns.
    keep_race_checklist(plan, updated)
    if isinstance(plan, dict) and isinstance(plan.get("rio_picks"), dict):
        updated["rio_picks"] = {
            day: dict(row) if isinstance(row, dict) else row
            for day, row in plan["rio_picks"].items()
            if isinstance(day, str)
        }
    if isinstance(plan, dict) and isinstance(plan.get("coach_race_dates"), list):
        updated["coach_race_dates"] = [day for day in plan["coach_race_dates"] if isinstance(day, str)]
    attach_actuals(updated, actuals)
    return updated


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


def _markable_activities(activities: object) -> tuple[list, bool]:
    """Drop unconfirmed Strava rows. A confirmed row is a rio record."""
    from engines.activity_source import rio_record, strava_derived

    counted = []
    skipped = False
    for activity in activities or []:
        if isinstance(activity, dict) and strava_derived(activity) and not rio_record(activity):
            skipped = True
            continue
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

    Reps filled from Strava laps do not set a mark here. The runner confirms
    those reps, or logs them, and that save is what judge() marks. A row the
    runner already confirmed still counts. Leaving an unconfirmed Strava row
    out records activity_strava_excluded.
    """
    counted, skipped = _markable_activities(activities)
    excluded = ["activity_strava_excluded"] if skipped else None
    try:
        updated, new_actuals, week_marks = auto_adapt(
            plan,
            counted,
            actuals,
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
