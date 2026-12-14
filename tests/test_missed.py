# test_missed.py — a missed quality day moves once inside its week.

"""The move lands on an empty day that is not before a hard day. It does
not land on a race, a smaller race, or a coach lock, and it does not move
those days. A second call does not move it again. The miss is not a mark.
"""

from __future__ import annotations

import copy
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.progress import counted_weeks, phase_7_week
from engines.season import (
    ADAPT_LOCKED_DAY,
    ADAPT_RACE_DAY,
    LOCK_REASON,
    SMALLER_RACE,
    check_season,
    sequence,
)
from services.missed import BOUND, MOVED, ONCE, landing_day, move_missed
from ui.cloud_store import MemoryDirectory
from ui.races import add_race

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)


def _plan() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL)


def _by_date(plan: dict) -> dict[str, dict]:
    return {session["date"]: session for session in plan["sessions"]}


def _week(plan: dict, number: int) -> list[dict]:
    return [session for session in plan["sessions"] if session["week_number"] == number]


def _full_week(plan: dict) -> list[dict]:
    for number in range(2, plan["season_length_weeks"]):
        rows = _week(plan, number)
        days = {session["day_of_week"] for session in rows}
        if {"Tuesday", "Thursday", "Saturday"} <= days and "Friday" not in days:
            if all(session["template_id"] != "rr_800_r0_x1" for session in rows):
                return rows
    raise AssertionError("no full training week")


def _day(rows: list[dict], weekday: str) -> dict:
    return next(session for session in rows if session["day_of_week"] == weekday)


def test_a_missed_quality_day_moves_once_and_makes_no_mark() -> None:
    plan = _plan()
    rows = _full_week(plan)
    tuesday = _day(rows, "Tuesday")
    thursday = _day(rows, "Thursday")
    result = move_missed(plan, tuesday["date"])
    if not result["changed"] or result["reason_code"] != MOVED:
        raise AssertionError(result["reason_code"])
    if result["plan"] is plan:
        raise AssertionError("the caller's plan was edited")
    landed = date.fromisoformat(result["to"])
    if landed <= date.fromisoformat(thursday["date"]):
        raise AssertionError("the session moved before a hard day")
    if result["to"] in _by_date(plan):
        raise AssertionError("the session moved onto a day that already had one")
    moved = _by_date(result["plan"])[result["to"]]
    if moved["template_id"] != tuesday["template_id"] or moved["week_number"] != tuesday["week_number"]:
        raise AssertionError(moved)
    if MOVED not in moved["reason_codes"] or "mark" in moved:
        raise AssertionError(moved)
    if tuesday["date"] in _by_date(result["plan"]):
        raise AssertionError("the original day still has the session")
    row = result["row"]
    if row.get("missed") is not True or row.get("numbers") != [] or "mark" in row:
        raise AssertionError(row)
    if any(key in result for key in ("marks", "score", "probability", "readiness")):
        raise AssertionError("the move stored a mark")
    check_season(result["plan"])
    other = [
        session["date"]
        for session in plan["sessions"]
        if session["week_number"] != tuesday["week_number"]
    ]
    after = _by_date(result["plan"])
    for day in other:
        if after[day] != _by_date(plan)[day]:
            raise AssertionError(day)
    again = move_missed(result["plan"], result["to"])
    if again["changed"] or again["reason_code"] != ONCE or again["plan"] is not result["plan"]:
        raise AssertionError("the session moved a second time")
    opening = phase_7_week(START, GOAL)
    counted = counted_weeks(START, GOAL)
    if counted != list(range(1, opening)):
        raise AssertionError(counted)
    if tuesday["week_number"] not in counted:
        raise AssertionError("a moved week dropped out of the counted weeks")
    missed_only = counted_weeks(START, GOAL, missed=[tuesday["week_number"]])
    if tuesday["week_number"] in missed_only or "mark" in missed_only:
        raise AssertionError(missed_only)


def test_the_move_refuses_a_day_before_a_hard_day_or_a_day_with_a_session() -> None:
    plan = _plan()
    rows = _full_week(plan)
    tuesday = _day(rows, "Tuesday")
    thursday = _day(rows, "Thursday")
    bare = copy.deepcopy(plan)
    bare["sessions"] = [
        session
        for session in bare["sessions"]
        if session["date"] not in {tuesday["date"], _day(rows, "Monday")["date"], _day(rows, "Wednesday")["date"]}
        or session["date"] == tuesday["date"]
    ]
    # Monday and Wednesday are empty. Thursday is still hard. Friday is empty.
    found = landing_day(bare, tuesday["date"])
    if found["reason_code"] != MOVED:
        raise AssertionError(found)
    if date.fromisoformat(found["to"]) <= date.fromisoformat(thursday["date"]):
        raise AssertionError("an empty day before the hard day was chosen")
    if found["to"] in {_day(rows, "Monday")["date"], _day(rows, "Wednesday")["date"], thursday["date"]}:
        raise AssertionError(found["to"])
    occupied = copy.deepcopy(plan)
    friday = (date.fromisoformat(tuesday["date"]) + timedelta(days=3)).isoformat()
    occupied["sessions"] = list(occupied["sessions"]) + [
        {
            "week_number": tuesday["week_number"],
            "day_of_week": "Friday",
            "date": friday,
            "template_id": "aer_5000_r0_x1",
            "reason_codes": ["phase_1"],
            "target_outcome": "Hit: easy.",
        }
    ]
    blocked = landing_day(occupied, tuesday["date"])
    if blocked["to"] == friday or blocked["reason_code"] == MOVED:
        raise AssertionError(blocked)


def test_a_race_and_a_smaller_race_are_not_moved_onto() -> None:
    plan = _plan()
    race = next(session for session in plan["sessions"] if session["template_id"] == "rr_800_r0_x1")
    held = move_missed(plan, race["date"])
    if held["changed"] or held["reason_code"] != ADAPT_RACE_DAY or held["plan"] is not plan:
        raise AssertionError(held["reason_code"])
    if "mark" in (held["row"] or {}):
        raise AssertionError(held["row"])
    rows = _full_week(plan)
    tuesday = _day(rows, "Tuesday")
    placed = add_race(plan, {"date": tuesday["date"], "meters": 400})
    if not placed["ok"]:
        raise AssertionError(placed)
    smaller = move_missed(placed["plan"], tuesday["date"])
    if smaller["changed"] or smaller["reason_code"] != SMALLER_RACE or smaller["plan"] is not placed["plan"]:
        raise AssertionError(smaller["reason_code"])
    friday = (date.fromisoformat(tuesday["date"]) + timedelta(days=3)).isoformat()
    onto = copy.deepcopy(plan)
    onto["sessions"] = list(onto["sessions"]) + [
        {
            "week_number": tuesday["week_number"],
            "day_of_week": "Friday",
            "date": friday,
            "template_id": "rr_400_r0_x1",
            "reason_codes": ["phase_2", SMALLER_RACE],
            "target_outcome": "Hit: race 400 m.",
        }
    ]
    refused = landing_day(onto, tuesday["date"])
    if refused["reason_code"] != SMALLER_RACE or refused["to"] is not None:
        raise AssertionError(refused)
    raced = copy.deepcopy(plan)
    raced["coach_race_dates"] = [friday]
    race_day = landing_day(raced, tuesday["date"])
    if race_day["reason_code"] != ADAPT_RACE_DAY or race_day["to"] is not None:
        raise AssertionError(race_day)


def test_a_coach_lock_is_not_moved_and_not_landed_on() -> None:
    plan = _plan()
    rows = _full_week(plan)
    tuesday = _day(rows, "Tuesday")
    locked = copy.deepcopy(plan)
    for session in locked["sessions"]:
        if session["date"] == tuesday["date"]:
            session["reason_codes"] = list(session["reason_codes"]) + [LOCK_REASON]
    held = move_missed(locked, tuesday["date"])
    if held["changed"] or held["reason_code"] != ADAPT_LOCKED_DAY or held["plan"] is not locked:
        raise AssertionError(held["reason_code"])
    check_season(locked)
    friday = (date.fromisoformat(tuesday["date"]) + timedelta(days=3)).isoformat()
    onto = copy.deepcopy(plan)
    onto["sessions"] = list(onto["sessions"]) + [
        {
            "week_number": tuesday["week_number"],
            "day_of_week": "Friday",
            "date": friday,
            "template_id": "aer_5000_r0_x1",
            "reason_codes": ["phase_2", LOCK_REASON],
            "target_outcome": "Hit: easy.",
        }
    ]
    refused = landing_day(onto, tuesday["date"])
    if refused["reason_code"] != ADAPT_LOCKED_DAY or refused["to"] is not None:
        raise AssertionError(refused)
    easy = _day(rows, "Sunday")
    if move_missed(plan, easy["date"])["reason_code"] != BOUND:
        raise AssertionError("an easy day moved")


def test_the_miss_route_moves_the_day_and_stores_no_mark() -> None:
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=directory, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    opened = client.post(
        "/seasons",
        json={
            "current_time": "2:02.9",
            "start_date": START.isoformat(),
            "goal_time": "1:55.0",
            "goal_date": GOAL.isoformat(),
        },
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    plan = opened.json()["plan"]
    rows = _full_week(plan)
    tuesday = _day(rows, "Tuesday")
    missed = client.post("/seasons/current/watchless", json={"date": tuesday["date"], "missed": True})
    if missed.status_code != 200:
        raise AssertionError(missed.text)
    body = missed.json()
    stored = body["plan"]
    if tuesday["date"] in _by_date(stored):
        raise AssertionError("the missed day stayed on its date")
    landed = [
        session
        for session in stored["sessions"]
        if session["week_number"] == tuesday["week_number"] and session["template_id"] == tuesday["template_id"]
    ]
    if len(landed) != 1 or MOVED not in landed[0]["reason_codes"]:
        raise AssertionError(landed)
    row = body["actuals"][tuesday["date"]]
    if row.get("missed") is not True or "mark" in row or row.get("numbers") != []:
        raise AssertionError(row)
    marks = body.get("marks") or {}
    if tuesday["week_number"] in marks or str(tuesday["week_number"]) in marks:
        raise AssertionError(marks)
