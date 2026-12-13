# test_strava_fill.py — NF-07. A Strava-filled result waits for Confirm.

"""Rows filled from Strava laps are stored unconfirmed.

They set no mark, completion, count, recap line, chart point, or pace
target. Confirm writes the same result a typed time would.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.coach_view import _actuals as coach_actuals
from api.screens import _pace_logs, session_view
from engines.activity_source import unconfirmed_strava_result
from engines.season import sequence
from services.season_commit import apply_activity_marks, commit_result
from ui.activity_board import build_cards, heart_points, week_summary, weekly_meters
from ui.activity_data import heart_rate_points, session_rows, weekly_completed_meters
from ui.auto_adapt import _result_row
from ui.no_watch import session_completed, timed_mark
from ui.plan_store import dump_record, load_record
from ui.recap import recap_view
from ui.result import goal_seconds

START = date(2026, 4, 19)
GOAL_DAY = date(2027, 3, 19)
GOAL = goal_seconds("1:55.0")


def _plan() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL_DAY)


def _tuesday(plan: dict) -> dict:
    for session in plan["sessions"]:
        if session["week_number"] == 1 and session["day_of_week"] == "Tuesday":
            return session
    raise AssertionError("week 1 has no Tuesday")


def _activity(session: dict) -> dict:
    return {
        "id": "strava-1",
        "source": "strava",
        "date": session["date"],
        "matched": True,
        "name": "Morning Run",
        "reps": [20],
        "template_id": session["template_id"],
        "work_m": 400,
        "distance": 400,
        "heart_rate": 160,
    }


class _Season:
    def __init__(self, plan: dict, activity: dict, actuals: dict) -> None:
        self.plan = plan
        self.activities = [activity]
        self.actuals = actuals
        self.notes = {}
        self.digest = "digest-1"
        self.inputs = ("2:02.9", START.isoformat(), "1:55.0", GOAL_DAY.isoformat())
        self.marks = {}
        self.bases = {}


def test_a_strava_fill_is_stored_unconfirmed_and_counts_after_confirm() -> None:
    """Unconfirmed laps set nothing. Confirm behaves like a typed result."""
    plan = _plan()
    session = _tuesday(plan)
    activity = _activity(session)
    before = [row["template_id"] for row in plan["sessions"]]
    row = _result_row(session["template_id"], activity, GOAL)
    if row is None or row.get("mark") or row.get("confirmed") is not False or row.get("source") != "strava":
        raise AssertionError(row)
    if "activity_strava_excluded" not in (row.get("reason_codes") or []):
        raise AssertionError(row)
    if "probability" in row or "readiness" in row or "score" in row:
        raise AssertionError(row)
    outcome = apply_activity_marks(plan, [activity], {}, GOAL, {}, {})
    if outcome.applied or outcome.marks or outcome.plan is not None:
        raise AssertionError("an unconfirmed fill adapted the season")
    if [row["template_id"] for row in plan["sessions"]] != before:
        raise AssertionError("apply changed the caller's plan")
    stored = (outcome.actuals or {}).get(session["date"])
    if not unconfirmed_strava_result(stored) or timed_mark(stored) is not None:
        raise AssertionError(stored)
    kept = load_record(dump_record({}, outcome.actuals, [activity]))
    reloaded = kept[1].get(session["date"])
    if not unconfirmed_strava_result(reloaded) or reloaded.get("mark"):
        raise AssertionError(reloaded)
    if session_completed(session, outcome.actuals):
        raise AssertionError("an unconfirmed fill completed the day")
    recap = recap_view(
        week=1,
        sessions=plan["sessions"],
        actuals=outcome.actuals,
        marks={},
    )
    if not str(recap["completed"]).startswith("0 of ") or recap["marks"] != "—":
        raise AssertionError(recap)
    season = _Season(plan, activity, outcome.actuals or {})
    if _pace_logs(season):
        raise AssertionError("an unconfirmed fill set a pace target")
    cards = build_cards(
        [],
        [activity],
        plan["sessions"],
        current="2:02.9",
        goal="1:55.0",
        start=START,
        goal_day=GOAL_DAY,
    )
    points = heart_points(cards)
    if any(point.get("date") == session["date"] for point in points):
        raise AssertionError(points)
    rows = session_rows([activity], plan["sessions"])
    if heart_rate_points(rows) or weekly_completed_meters(rows, start=START, length=plan["season_length_weeks"]):
        raise AssertionError("an unconfirmed fill drew a chart point")
    summary = week_summary(cards, START, "mi")
    counted = summary.get("counts") if isinstance(summary, dict) else None
    if not isinstance(counted, dict) or any(counted.get(label) for label in counted):
        raise AssertionError(summary)
    meters = weekly_meters(cards, START, plan["season_length_weeks"])
    if any(meters):
        raise AssertionError(meters)
    if coach_actuals(outcome.actuals, {"strava-1"}):
        raise AssertionError("an unconfirmed fill reached the coach")
    view = session_view(season, session["date"], {"prefs": {}})
    if not isinstance(view, dict) or view.get("seed_from_strava") is not True or view.get("summary"):
        raise AssertionError(view)
    actuals = dict(outcome.actuals or {})
    confirmed = commit_result(
        plan,
        session,
        str(stored.get("text") or "20"),
        stored.get("slots") if isinstance(stored.get("slots"), list) else None,
        None,
        actuals,
        {},
        {},
        GOAL,
    )
    if not confirmed.committed or confirmed.marks != {1: "smashing"}:
        raise AssertionError(confirmed)
    entered = actuals.get(session["date"])
    if not isinstance(entered, dict) or entered.get("mark") != "smashing" or entered.get("source") == "strava":
        raise AssertionError(entered)
    if unconfirmed_strava_result(entered) or timed_mark(entered) != "smashing":
        raise AssertionError(entered)
    if not session_completed(session, actuals):
        raise AssertionError("a confirmed row did not complete the day")
    after = recap_view(week=1, sessions=plan["sessions"], actuals=actuals, marks=confirmed.marks or {})
    if not after["completed"].startswith("1 of ") or "Tuesday" not in after["marks"]:
        raise AssertionError(after)
    season.actuals = actuals
    logs = _pace_logs(season)
    if not logs or logs[0].on.isoformat() != session["date"]:
        raise AssertionError(logs)
    if coach_actuals(actuals, {"strava-1"}).get(session["date"], {}).get("mark") != "smashing":
        raise AssertionError("a confirmed row did not behave like a typed result")


def main() -> None:
    test_a_strava_fill_is_stored_unconfirmed_and_counts_after_confirm()
    print("strava fill ok")


if __name__ == "__main__":
    main()
