# test_race_date.py — the race sits on the goal date and survives adapt().

"""Every new season places rr_800_r0_x1 on the entered goal date.

The weekday is whatever weekday that date is. No session falls after it.
A Tuesday or Thursday race is the race, not a quality day. A Sunday goal
keeps about eight days from the last long run, and a Monday goal about nine.
That shorter taper is the accepted shape.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.season import adapt, sequence
from services.season_commit import commit_result, quality_day as commit_quality_day
from ui.auto_adapt import _quality_day as auto_quality_day
from ui.auto_adapt import auto_adapt
from ui.no_watch import finish_session
from ui.no_watch import quality_day as watch_quality_day
from ui.result import goal_seconds, judge

FIXTURE = ROOT / "tests" / "fixtures" / "contracts" / "race_date.json"
START = date(2026, 4, 19)
CANONICAL_GOAL = date(2027, 3, 19)
WEEKDAYS = (
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
)
# Accepted taper: days from the last long run to a Sunday or Monday race.
TAPER_DAYS = {"Sunday": 8, "Monday": 9}
RACE_ID = "rr_800_r0_x1"


def _races(plan: dict) -> list[dict]:
    return [session for session in plan["sessions"] if session["template_id"] == RACE_ID]


def _long_runs(plan: dict) -> list[dict]:
    found = []
    for session in plan["sessions"]:
        template = str(session.get("template_id") or "")
        if session.get("day_of_week") != "Saturday" or not template.startswith("aer_"):
            continue
        if template == "aer_5000_r0_x1":
            continue
        if "weekly_aerobic_long_run" not in session.get("reason_codes", []):
            continue
        found.append(session)
    return found


def _tail(plan: dict, goal: date) -> list[dict]:
    cutoff = (goal - timedelta(days=14)).isoformat()
    rows = []
    for session in plan["sessions"]:
        if session["date"] < cutoff:
            continue
        rows.append(
            {
                "date": session["date"],
                "day_of_week": session["day_of_week"],
                "template_id": session["template_id"],
            }
        )
    return rows


def _case(start: date, goal: date) -> dict:
    plan = sequence("2:02.9", start, "1:55.0", goal)
    races = _races(plan)
    if len(races) != 1:
        raise AssertionError((start, goal, len(races)))
    race = races[0]
    longs = _long_runs(plan)
    gap = None
    if longs:
        gap = (goal - date.fromisoformat(longs[-1]["date"])).days
    return {
        "start_date": start.isoformat(),
        "goal_date": goal.isoformat(),
        "weekday": race["day_of_week"],
        "season_length_weeks": plan["season_length_weeks"],
        "ontology_version": plan["ontology_version"],
        "race": {
            "date": race["date"],
            "day_of_week": race["day_of_week"],
            "week_number": race["week_number"],
            "template_id": race["template_id"],
            "reason_codes": list(race["reason_codes"]),
        },
        "session_count": len(plan["sessions"]),
        "days_from_last_long_run": gap,
        "tail": _tail(plan, goal),
    }


def _contracts() -> dict:
    anchor = START + timedelta(days=10 * 7)
    cases = [_case(START, anchor + timedelta(days=offset)) for offset in range(7)]
    cases.append(_case(START, CANONICAL_GOAL))
    cases.append(_case(START, START))
    return {"ontology_version": "v0.1", "cases": cases}


def _assert_race_on_goal(plan: dict, goal: date) -> None:
    if plan.get("ontology_version") != "rio/v0.3":
        raise AssertionError(plan.get("ontology_version"))
    if "probability" in plan or "readiness_score" in plan or "readiness" in plan or "score" in plan:
        raise AssertionError("the season stored a score")
    races = _races(plan)
    if len(races) != 1:
        raise AssertionError(f"the season has {len(races)} races")
    race = races[0]
    if race["date"] != goal.isoformat() or race["day_of_week"] != WEEKDAYS[(goal.weekday() + 1) % 7]:
        raise AssertionError((race["date"], race["day_of_week"], goal.isoformat()))
    if race["template_id"] != RACE_ID:
        raise AssertionError(race["template_id"])
    if "race_on_goal_date" not in race["reason_codes"]:
        raise AssertionError(race["reason_codes"])
    if not any(code.startswith("phase_") and code[-1].isdigit() for code in race["reason_codes"]):
        raise AssertionError(race["reason_codes"])
    on_goal = [session for session in plan["sessions"] if session["date"] == goal.isoformat()]
    if on_goal != [race]:
        raise AssertionError("the goal date is not the race alone")
    for session in plan["sessions"]:
        if session["date"] > goal.isoformat():
            raise AssertionError(session["date"])
        if "probability" in session or "readiness_score" in session:
            raise AssertionError("a session stored a score")


def test_every_weekday_race_sits_on_the_goal_date() -> None:
    """The goal date's weekday is the race day. Nothing is scheduled after it."""
    anchor = START + timedelta(days=10 * 7)
    for offset, weekday in enumerate(WEEKDAYS):
        goal = anchor + timedelta(days=offset)
        plan = sequence("2:02.9", START, "1:55.0", goal)
        _assert_race_on_goal(plan, goal)
        race = _races(plan)[0]
        if race["day_of_week"] != weekday:
            raise AssertionError((weekday, race["day_of_week"]))
        longs = _long_runs(plan)
        if not longs:
            raise AssertionError("the season had no long run before the taper")
        gap = (goal - date.fromisoformat(longs[-1]["date"])).days
        if weekday in TAPER_DAYS and gap != TAPER_DAYS[weekday]:
            raise AssertionError((weekday, gap))
        for outcome in ("on_track", "not_hitting", "smashing"):
            updated = adapt(plan, 4, outcome)
            _assert_race_on_goal(updated, goal)
            if updated.get("goal_date") != goal.isoformat():
                raise AssertionError(updated.get("goal_date"))


def test_the_canonical_season_and_a_same_day_season() -> None:
    """A Friday goal and a season that starts on the race both land on that date."""
    canonical = sequence("2:02.9", START, "1:55.0", CANONICAL_GOAL)
    _assert_race_on_goal(canonical, CANONICAL_GOAL)
    if canonical["season_length_weeks"] != 48:
        raise AssertionError(canonical["season_length_weeks"])
    same_day = sequence("2:02.9", START, "1:55.0", START)
    _assert_race_on_goal(same_day, START)
    if [session["template_id"] for session in same_day["sessions"]] != [RACE_ID]:
        raise AssertionError(same_day["sessions"])
    held = adapt(same_day, 1, "not_hitting")
    _assert_race_on_goal(held, START)


def test_a_tuesday_or_thursday_race_is_not_a_quality_day() -> None:
    """The race does not adapt later weeks from season commit, auto adapt, or no watch."""
    anchor = START + timedelta(days=10 * 7)
    quality = {
        "day_of_week": "Tuesday",
        "template_id": "se_400_r90_x6",
        "date": "2026-04-21",
        "week_number": 1,
    }
    if not commit_quality_day(quality) or not watch_quality_day(quality) or not auto_quality_day(quality):
        raise AssertionError("a Tuesday quality session was closed")
    for offset in (2, 4):
        goal = anchor + timedelta(days=offset)
        plan = sequence("2:02.9", START, "1:55.0", goal)
        race = _races(plan)[0]
        if race["day_of_week"] not in ("Tuesday", "Thursday"):
            raise AssertionError(race["day_of_week"])
        if commit_quality_day(race) or watch_quality_day(race) or auto_quality_day(race):
            raise AssertionError("the race was treated as a quality day")
        judged = judge(RACE_ID, "2:05.0", goal_seconds("2:05.0"))
        if not isinstance(judged, dict) or judged.get("mark") not in ("on_track", "not_hitting", "smashing"):
            raise AssertionError(judged)
        actuals: dict = {}
        committed = commit_result(plan, race, "2:05.0", None, None, actuals, {}, {}, goal_seconds("2:05.0"))
        if committed.committed or committed.plan is not None or actuals:
            raise AssertionError("a race result adapted the season")
        updated, actuals_out, marks = auto_adapt(
            plan,
            [
                {
                    "id": 1,
                    "date": race["date"],
                    "matched": True,
                    "name": "Run",
                    "template_id": RACE_ID,
                    "reps": [125],
                }
            ],
            {},
            goal_seconds("2:05.0"),
        )
        if marks or actuals_out or updated["sessions"] != plan["sessions"]:
            raise AssertionError("auto adapt treated the race as a quality day")
        finished = finish_session(race, None, "")
        if not finished["ok"] or not isinstance(finished["row"], dict):
            raise AssertionError(finished)
        if "mark" in finished["row"]:
            raise AssertionError("a race Done stored a quality mark")


def test_race_dates_match_the_golden_contract() -> None:
    """The pinned file is the race-date contract."""
    if not FIXTURE.is_file():
        raise AssertionError("the race-date contract fixture is missing")
    golden = json.loads(FIXTURE.read_text(encoding="utf-8"))
    live = _contracts()
    if live != golden:
        raise AssertionError("the race-date contract drifted")
    goals = [case["goal_date"] for case in live["cases"]]
    if len(goals) != len(set(goals)):
        raise AssertionError("a goal date was pinned twice")
    weekdays = [case["weekday"] for case in live["cases"][:7]]
    if weekdays != list(WEEKDAYS):
        raise AssertionError(weekdays)
    by_day = {case["weekday"]: case for case in live["cases"][:7]}
    if by_day["Sunday"]["days_from_last_long_run"] != 8:
        raise AssertionError(by_day["Sunday"]["days_from_last_long_run"])
    if by_day["Monday"]["days_from_last_long_run"] != 9:
        raise AssertionError(by_day["Monday"]["days_from_last_long_run"])
    for case in live["cases"]:
        if case["race"]["date"] != case["goal_date"]:
            raise AssertionError(case["goal_date"])
        if "race_on_goal_date" not in case["race"]["reason_codes"]:
            raise AssertionError(case["race"]["reason_codes"])
        if any(row["date"] > case["goal_date"] for row in case["tail"]):
            raise AssertionError(case["goal_date"])


if __name__ == "__main__":
    if "--write" in sys.argv:
        FIXTURE.write_text(json.dumps(_contracts(), indent=2) + "\n", encoding="utf-8")
        print(f"wrote {FIXTURE}")
    else:
        test_every_weekday_race_sits_on_the_goal_date()
        test_the_canonical_season_and_a_same_day_season()
        test_a_tuesday_or_thursday_race_is_not_a_quality_day()
        test_race_dates_match_the_golden_contract()
        print("race date ok")
