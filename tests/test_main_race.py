# test_main_race.py — a new 800 moves the taper, and a race time feeds pace.

"""Past weeks stay. A main race inside 15 days is refused. A committed 800
feeds a pace log under the 1% cap and can be a personal best. A shorter
race cannot. A week mark skips a race day. No score is stored.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.pace import correction_factor, parse_mark
from engines.season import (
    ADAPT_RACE_DAY,
    LOCK_REASON,
    MAIN_RACE_TAPER_DAYS,
    _ordered,
    adapt,
    check_season,
    rebuild_main_race,
    sequence,
)
from services.season_commit import commit_race_time, week_mark
from ui.cloud_store import MemoryDirectory
from ui.races import add_race, delete_race
from ui.recap import recap_view
from ui.settings import local_today

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
TODAY = date(2026, 8, 1)
NEW_GOAL = date(2027, 4, 16)
ORIGIN = "http://localhost:3000"


def _plan() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL)


def _weeks(plan: dict, last: int) -> list[dict]:
    return [
        session
        for session in plan["sessions"]
        if isinstance(session.get("week_number"), int) and session["week_number"] <= last
    ]


def _no_score(payload: object) -> None:
    raw = json.dumps(payload, default=str)
    for key in ('"score"', '"probability"', '"readiness"', '"readiness_score"'):
        if key in raw:
            raise AssertionError(key)


def test_a_new_main_race_moves_the_taper_and_keeps_past_weeks() -> None:
    """F2 places the new taper. F3 seats the 800. Weeks before today stay."""
    stored = _plan()
    before = json.dumps(stored)
    moved = rebuild_main_race(stored, NEW_GOAL, today=TODAY)
    if json.dumps(stored) != before:
        raise AssertionError("the caller's plan was edited")
    if not moved["ok"] or moved["reason_code"] != "main_race_rebuilt" or not moved["changed"]:
        raise AssertionError(moved["reason_code"])
    check_season(moved["plan"])
    kept = moved["kept_through_week"]
    old_past = [
        session
        for session in stored["sessions"]
        if session["week_number"] <= kept and session["template_id"] != "rr_800_r0_x1"
    ]
    if _weeks(moved["plan"], kept) != old_past:
        raise AssertionError("a past week changed")
    race = [session for session in moved["plan"]["sessions"] if session["template_id"] == "rr_800_r0_x1"]
    if len(race) != 1 or race[0]["date"] != NEW_GOAL.isoformat():
        raise AssertionError(race)
    if "race_on_goal_date" not in race[0]["reason_codes"]:
        raise AssertionError(race[0]["reason_codes"])
    if "race_adjusted_to_goal_date" not in race[0]["reason_codes"]:
        raise AssertionError(race[0]["reason_codes"])
    taper = [session["date"] for session in moved["plan"]["sessions"] if "taper_volume" in session["reason_codes"]]
    old_taper = [session["date"] for session in stored["sessions"] if "taper_volume" in session["reason_codes"]]
    if not taper or taper[0] <= old_taper[0] or taper[-1] != NEW_GOAL.isoformat():
        raise AssertionError((taper[0], taper[-1], old_taper[0]))
    if moved["plan"]["goal_date"] != NEW_GOAL.isoformat():
        raise AssertionError(moved["plan"]["goal_date"])
    _no_score(moved)
    adapted = adapt(stored, 4, "not_hitting")
    again = rebuild_main_race(adapted, NEW_GOAL, today=TODAY)
    if not again["ok"]:
        raise AssertionError(again["detail"])
    check_season(again["plan"])
    kept_adapt = [
        session
        for session in adapted["sessions"]
        if session["week_number"] <= again["kept_through_week"] and session["template_id"] != "rr_800_r0_x1"
    ]
    if _weeks(again["plan"], again["kept_through_week"]) != kept_adapt:
        raise AssertionError("an adapted past week changed")


def test_a_main_race_inside_fifteen_days_is_blocked() -> None:
    """Day 14 is inside the taper. Day 15 can hold the 800. The same date stays."""
    stored = _plan()
    if MAIN_RACE_TAPER_DAYS != 15:
        raise AssertionError(MAIN_RACE_TAPER_DAYS)
    blocked = rebuild_main_race(stored, TODAY + timedelta(days=14), today=TODAY)
    if blocked["ok"] or blocked["changed"] or blocked["reason_code"] != "main_race_inside_taper":
        raise AssertionError(blocked["reason_code"])
    if blocked["detail"] != "A main race inside the 15-day taper stays off the plan.":
        raise AssertionError(blocked["detail"])
    if blocked["plan"] is not stored:
        raise AssertionError("a refused race replaced the plan")
    allowed = rebuild_main_race(stored, TODAY + timedelta(days=15), today=TODAY)
    if not allowed["ok"] or allowed["plan"]["goal_date"] != (TODAY + timedelta(days=15)).isoformat():
        raise AssertionError(allowed["reason_code"])
    check_season(allowed["plan"])
    same = rebuild_main_race(stored, GOAL, today=TODAY)
    if not same["ok"] or same["changed"] or same["reason_code"] != "main_race_bound":
        raise AssertionError(same["reason_code"])
    if same["detail"] != "That date is already the 800.":
        raise AssertionError(same["detail"])
    run = rebuild_main_race(stored, NEW_GOAL, today=GOAL + timedelta(days=1))
    if run["ok"] or run["detail"] != "That race has already been run.":
        raise AssertionError(run["detail"])


def test_a_smaller_race_stays_and_a_lock_on_the_800_loses_to_the_race() -> None:
    stored = _plan()
    tuesdays = [session for session in stored["sessions"] if session["day_of_week"] == "Tuesday"]
    goal_day = TODAY + timedelta(days=21)
    later = next(
        session
        for session in tuesdays
        if TODAY < date.fromisoformat(session["date"]) < goal_day
    )
    raced = add_race(stored, {"date": tuesdays[2]["date"], "meters": 400, "name": "Club"})
    raced = add_race(raced["plan"], {"date": later["date"], "meters": 300, "name": "Open"})
    for session in raced["plan"]["sessions"]:
        if session["date"] == goal_day.isoformat():
            session["reason_codes"] = _ordered(list(session["reason_codes"]) + [LOCK_REASON])
    moved = rebuild_main_race(raced["plan"], goal_day, today=TODAY)
    if not moved["ok"]:
        raise AssertionError(moved["detail"])
    check_season(moved["plan"])
    dates = [row["date"] for row in moved["plan"]["races"]]
    if dates != sorted((tuesdays[2]["date"], later["date"])):
        raise AssertionError(dates)
    race = next(session for session in moved["plan"]["sessions"] if session["template_id"] == "rr_800_r0_x1")
    if race["date"] != goal_day.isoformat():
        raise AssertionError(race["date"])
    if ADAPT_RACE_DAY not in race["reason_codes"] or LOCK_REASON not in race["reason_codes"]:
        raise AssertionError(race["reason_codes"])
    if race["template_id"] != "rr_800_r0_x1":
        raise AssertionError(race["template_id"])
    deleted = delete_race(moved["plan"], moved["plan"]["races"][0]["id"])
    if not deleted["ok"] or deleted["plan"]["sessions"] == moved["plan"]["sessions"]:
        raise AssertionError("delete did not restore the day")


def test_commit_race_time_feeds_the_log_and_week_mark_skips_the_race() -> None:
    outcome = commit_race_time(
        {"template_id": "rr_800_r0_x1", "date": "2026-08-01", "reason_codes": ["phase_8"]},
        "1:40.0",
    )
    if not outcome.ok or not outcome.pb or outcome.reason_code != "race_time_logged":
        raise AssertionError(outcome.reason_code)
    factor = correction_factor(
        parse_mark("2:00.0"),
        parse_mark("1:50.0"),
        START,
        GOAL,
        date(2026, 8, 2),
        [outcome.pace_log],
    )
    if factor != Decimal("0.99"):
        raise AssertionError(factor)
    shorter = commit_race_time(
        {"template_id": "rr_400_r0_x1", "date": "2026-08-02", "reason_codes": ["smaller_race"]},
        "55.0",
    )
    if shorter.ok or shorter.reason_code != "race_pb_800_only":
        raise AssertionError(shorter.reason_code)
    if shorter.detail != "A personal best counts from an 800 only.":
        raise AssertionError(shorter.detail)
    plan = {
        "sessions": [
            {
                "week_number": 1,
                "day_of_week": "Tuesday",
                "date": "2026-04-21",
                "template_id": "spd_150_r150_x8",
                "reason_codes": ["phase_1"],
                "target_outcome": "Hit: speed.",
            },
            {
                "week_number": 1,
                "day_of_week": "Saturday",
                "date": "2026-04-25",
                "template_id": "rr_800_r0_x1",
                "reason_codes": ["phase_8", "taper_volume"],
                "target_outcome": "Hit: the race.",
            },
        ],
        "coach_race_dates": ["2026-04-21"],
    }
    race_only = {
        "2026-04-25": {
            "template_id": "rr_800_r0_x1",
            "numbers": [110],
            "mark": "smashing",
        }
    }
    if week_mark(plan, 1, race_only) is not None:
        raise AssertionError("a race day marked the week")
    both = dict(race_only)
    both["2026-04-21"] = {
        "template_id": "spd_150_r150_x8",
        "numbers": [20],
        "mark": "not_hitting",
        "unconfirmed": True,
    }
    if week_mark(plan, 1, both) is not None:
        raise AssertionError("an unconfirmed fill or a coach race day marked the week")
    confirmed = dict(both)
    confirmed["2026-04-21"] = dict(both["2026-04-21"])
    confirmed["2026-04-21"]["unconfirmed"] = False
    if week_mark(plan, 1, confirmed) is not None:
        raise AssertionError("a coach race date marked the week")
    view = recap_view(week=1, sessions=plan["sessions"], actuals=race_only, marks={})
    if view["marks"] != "—":
        raise AssertionError(view["marks"])
    _no_score(view)


def _client(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def test_the_routes_move_the_main_race_and_save_an_800() -> None:
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    zone = client.patch("/settings", json={"timezone": "UTC"})
    if zone.status_code != 200:
        raise AssertionError(zone.text)
    today = local_today("UTC")
    opened = client.post(
        "/seasons",
        json={
            "current_time": "2:02.9",
            "start_date": (today - timedelta(days=40)).isoformat(),
            "goal_time": "1:55.0",
            "goal_date": (today + timedelta(days=80)).isoformat(),
        },
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    inside = client.post("/seasons/current/main-race", json={"goal_date": (today + timedelta(days=10)).isoformat()})
    if inside.status_code != 400 or inside.json().get("reason_code") != "main_race_inside_taper":
        raise AssertionError(inside.text)
    if inside.json().get("detail") != "A main race inside the 15-day taper stays off the plan.":
        raise AssertionError(inside.text)
    scored = client.post(
        "/seasons/current/main-race",
        json={"goal_date": (today + timedelta(days=40)).isoformat(), "score": 1},
    )
    if scored.status_code != 400:
        raise AssertionError(scored.text)
    moved = client.post(
        "/seasons/current/main-race",
        json={"goal_date": (today + timedelta(days=120)).isoformat()},
    )
    if moved.status_code != 200 or moved.json().get("reason_code") != "main_race_rebuilt":
        raise AssertionError(moved.text)
    body = moved.json()
    _no_score(body)
    if body["inputs"]["goal_date"] != (today + timedelta(days=120)).isoformat():
        raise AssertionError(body["inputs"])
    race = [session for session in body["plan"]["sessions"] if session["template_id"] == "rr_800_r0_x1"]
    if len(race) != 1 or race[0]["date"] != body["inputs"]["goal_date"]:
        raise AssertionError(race)
    if not any("taper_volume" in (session.get("reason_codes") or []) for session in body["plan"]["sessions"]):
        raise AssertionError("the taper was not placed")
    current = client.get("/seasons/current")
    if current.json()["inputs"]["goal_date"] != body["inputs"]["goal_date"]:
        raise AssertionError(current.text)
    tuesday = next(
        session
        for session in body["plan"]["sessions"]
        if session["day_of_week"] == "Tuesday" and session["template_id"] != "rr_800_r0_x1"
    )
    added = client.post("/seasons/current/races", json={"date": tuesday["date"], "meters": 400})
    if added.status_code != 200:
        raise AssertionError(added.text)
    shorter = client.post(
        "/seasons/current/race-time",
        json={"date": tuesday["date"], "time": "55.0"},
    )
    if shorter.status_code != 400 or shorter.json().get("reason_code") != "race_pb_800_only":
        raise AssertionError(shorter.text)
    if shorter.json().get("detail") != "A personal best counts from an 800 only.":
        raise AssertionError(shorter.text)
    saved = client.post(
        "/seasons/current/race-time",
        json={"date": race[0]["date"], "time": "1:40.0"},
    )
    if saved.status_code != 200 or saved.json().get("reason_code") != "race_time_logged":
        raise AssertionError(saved.text)
    timed = saved.json()
    _no_score(timed)
    if timed.get("pb") is not True or "race_anchor_1pct" not in timed.get("reason_codes", []):
        raise AssertionError(timed.get("reason_codes"))
    if timed.get("marks"):
        raise AssertionError(timed["marks"])
    stored = timed["actuals"].get(race[0]["date"])
    if not isinstance(stored, dict) or stored.get("committed") is not True or stored.get("meters") != 800:
        raise AssertionError(stored)
    if stored.get("mark"):
        raise AssertionError("a race time marked the day")
