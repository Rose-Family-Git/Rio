# test_adapt_slide.py — one boundary by one week, cap 3, and a saved result.

"""Not hitting slides one boundary one week later. Smashing skips one week earlier.

Six not-hitting marks keep every phase. The taper does not gain or lose a week.
A valid outcome in any week does not raise, including the last weeks, so the
result is stored. 8,420 adapt calls are the fuzz.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.season import (
    MOVED_BACK_ONE_WEEK,
    SKIPPED_AHEAD_ONE_WEEK,
    SLIDE_CAP_WEEKS,
    adapt,
    sequence,
)
from services.season_commit import commit_result, plan_for_adapt
from ui.auto_adapt import _strip
from ui.result import goal_seconds

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
FUZZ_CALLS = 8420


def _plan(weeks: int = 48, weekday: int = 0, weekly_km=None) -> dict:
    day = START + timedelta(days=weekday)
    goal = day + timedelta(days=(weeks - 1) * 7)
    return sequence("2:02.9", day, "1:55.0", goal, weekly_km=weekly_km)


def _phases(plan: dict) -> list[int]:
    found: list[int] = []
    for number in range(1, plan["season_length_weeks"] + 1):
        phases = set()
        for session in plan["sessions"]:
            if session["week_number"] != number:
                continue
            for code in session["reason_codes"]:
                if len(code) == 7 and code.startswith("phase_") and code[-1].isdigit():
                    phases.add(int(code[-1]))
        if len(phases) != 1:
            raise AssertionError(f"week {number} phases are {phases}")
        found.append(phases.pop())
    return found


def _boundaries(phases: list[int]) -> list[int]:
    return [index for index in range(1, len(phases)) if phases[index] != phases[index - 1]]


def _ids(plan: dict, week: int) -> list[str]:
    return [
        session["template_id"]
        for session in plan["sessions"]
        if session["week_number"] == week
    ]


def _canonical() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL)


def test_six_not_hitting_marks_keep_all_eight_phases() -> None:
    """Six marks slide at most three weeks. Every phase stays. The taper stays."""
    if SLIDE_CAP_WEEKS != 3:
        raise AssertionError(SLIDE_CAP_WEEKS)
    plan = _canonical()
    before = _phases(plan)
    if set(before) != set(range(1, 9)):
        raise AssertionError(sorted(set(before)))
    taper = [index for index, phase in enumerate(before) if phase == 8]
    for week in (1, 8, 15, 22, 30, 36):
        plan = adapt(plan, week, "not_hitting")
    after = _phases(plan)
    if set(after) != set(range(1, 9)):
        raise AssertionError(sorted(set(after)))
    if [index for index, phase in enumerate(after) if phase == 8] != taper:
        raise AssertionError("the taper moved")
    log = plan.get("adapt_log") or []
    backs = [item for item in log if item.get("code") == MOVED_BACK_ONE_WEEK]
    if len(backs) != SLIDE_CAP_WEEKS:
        raise AssertionError(log)
    if any(item.get("code") == "moved_back_one_phase" for item in log):
        raise AssertionError(log)
    dumped = str(plan.get("adapt_log"))
    if "score" in dumped or "probability" in dumped or "readiness" in dumped:
        raise AssertionError(dumped)


def test_one_mark_moves_at_most_one_boundary_by_one_week() -> None:
    """Each outcome on each week moves one boundary by one week, or none."""
    plan = _canonical()
    before = _phases(plan)
    taper = [index for index, phase in enumerate(before) if phase == 8]
    moved = {"not_hitting": 0, "smashing": 0}
    for week in range(1, plan["season_length_weeks"] + 1):
        judged = _ids(plan, week)
        for outcome in ("on_track", "not_hitting", "smashing"):
            updated = adapt(plan, week, outcome)
            if _ids(updated, week) != judged:
                raise AssertionError(f"week {week} {outcome} rewrote the judged week")
            after = _phases(updated)
            if [index for index, phase in enumerate(after) if phase == 8] != taper:
                raise AssertionError(f"week {week} {outcome} moved the taper")
            for index in taper:
                if _ids(updated, index + 1) != _ids(plan, index + 1):
                    raise AssertionError(f"week {week} {outcome} changed taper week {index + 1}")
            changed_weeks = [
                number
                for number in range(1, plan["season_length_weeks"] + 1)
                if _ids(updated, number) != _ids(plan, number)
            ]
            if len(changed_weeks) > 1:
                raise AssertionError(f"week {week} {outcome} rewrote {changed_weeks}")
            if set(after) != set(before):
                raise AssertionError(f"week {week} {outcome} dropped a phase")
            old = _boundaries(before)
            new = _boundaries(after)
            if outcome == "on_track":
                if updated["sessions"] != plan["sessions"] or new != old:
                    raise AssertionError("on track moved a boundary")
                continue
            if len(new) != len(old):
                raise AssertionError(f"week {week} {outcome} changed the boundary count")
            shifts = [(left, right) for left, right in zip(old, new) if left != right]
            if len(shifts) > 1 or (shifts and abs(shifts[0][0] - shifts[0][1]) != 1):
                raise AssertionError(f"week {week} {outcome} moved {shifts}")
            if shifts:
                moved[outcome] += 1
                code = MOVED_BACK_ONE_WEEK if outcome == "not_hitting" else SKIPPED_AHEAD_ONE_WEEK
                # The week that changed phase is the earlier of the two boundary indexes.
                changed = min(shifts[0]) + 1
                codes = {
                    item
                    for session in updated["sessions"]
                    if session["week_number"] == changed
                    for item in session["reason_codes"]
                }
                if code not in codes:
                    raise AssertionError(f"week {changed} missed {code}")
                if "probability" in updated or "readiness_score" in updated:
                    raise AssertionError("adapt stored a score")
    if moved["not_hitting"] < 1 or moved["smashing"] < 1:
        raise AssertionError(moved)


def test_the_same_week_does_not_slide_twice_and_the_log_is_kept() -> None:
    plan = _canonical()
    once = adapt(plan, 1, "not_hitting")
    twice = adapt(once, 1, "not_hitting")
    if twice["sessions"] != once["sessions"] or twice.get("adapt_log") != once.get("adapt_log"):
        raise AssertionError("the same week slid twice")
    if plan_for_adapt(once).get("adapt_log") != once.get("adapt_log"):
        raise AssertionError("plan_for_adapt dropped adapt_log")
    if _strip(once).get("adapt_log") != once.get("adapt_log"):
        raise AssertionError("_strip dropped adapt_log")
    replay = adapt(plan_for_adapt(plan), 1, "not_hitting")
    if replay["sessions"] != once["sessions"]:
        raise AssertionError("a stripped base did not slide the same way")


def test_a_result_in_the_last_weeks_saves() -> None:
    """No outcome in the closing weeks raises, and the typed result stays stored."""
    plan = _canonical()
    late = [
        session
        for session in plan["sessions"]
        if session["week_number"] >= plan["season_length_weeks"] - 2
        and session["day_of_week"] in ("Tuesday", "Thursday")
        and not str(session["template_id"]).startswith("aer_")
        and session["template_id"] != "rr_800_r0_x1"
    ]
    if len(late) < 2:
        raise AssertionError(late)
    for session in late:
        for outcome_name in ("on_track", "not_hitting", "smashing"):
            held = adapt(plan, session["week_number"], outcome_name)
            if held["season_length_weeks"] != plan["season_length_weeks"]:
                raise AssertionError("the last weeks changed the season length")
        actuals: dict = {}
        saved = commit_result(
            plan,
            session,
            "90",
            None,
            None,
            actuals,
            {},
            {},
            goal_seconds("1:55.0"),
        )
        if saved.error or not saved.committed or saved.plan is None:
            raise AssertionError((session["date"], session["template_id"], saved.error))
        row = actuals.get(session["date"])
        if not isinstance(row, dict) or row.get("mark") not in ("on_track", "not_hitting", "smashing"):
            raise AssertionError(row)
        if "probability" in row or "readiness" in row or "score" in row:
            raise AssertionError(row)


def test_fuzz_8420_calls_raise_nothing() -> None:
    """8,420 adapt calls, across lengths and weeks, raise nothing."""
    seeds = [_plan(weeks, weekday) for weeks in (1, 2, 8, 9, 16, 24, 48) for weekday in range(7)]
    seeds.append(_plan(17, 3, weekly_km=40))
    outcomes = (
        "on_track",
        "not_hitting",
        "smashing",
        "not hitting",
        "Smashing",
        ["not_hitting", "smashing"],
        ["on_track"],
    )
    cursor = seeds[0]
    errors: list[str] = []
    calls = 0
    while calls < FUZZ_CALLS:
        target = cursor if calls % 17 == 0 else seeds[calls % len(seeds)]
        week = (calls % target["season_length_weeks"]) + 1
        outcome = outcomes[calls % len(outcomes)]
        try:
            cursor = adapt(target, week, outcome)
        except Exception as exc:
            errors.append(f"{calls} {type(exc).__name__}: {exc}")
            if len(errors) >= 5:
                break
        calls += 1
    if calls != FUZZ_CALLS or errors:
        raise AssertionError((calls, errors[:5]))
