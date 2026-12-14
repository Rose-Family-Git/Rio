# test_coach_events.py — coach events on the plan.

"""An accepted main race feeds the same 800 taper and peak already follow.
A smaller race replaces one day and restores it when deleted before the
day, and only when that day is not done. Meet, practice, and travel days
are calendar facts. No score and no mark are stored.
"""

from __future__ import annotations

import copy
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.insight_flow import reject_score
from api.main import create_app
from api.season_service import _public_plan
from engines.season import check_season, replay_stored_season, season_race_reader, sequence
from ui.cloud_store import MemoryDirectory
from ui.races import COACH_REASON_CODES, add_race, apply_coach_events, delete_race
from ui.settings import local_today

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
TODAY = date(2026, 8, 1)
NEW_GOAL = date(2027, 4, 16)
ORIGIN = "http://localhost:3000"
INPUTS = ("2:02.9", START.isoformat(), "1:55.0", GOAL.isoformat())


def _plan() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL)


def _by_date(plan: dict) -> dict[str, dict]:
    return {session["date"]: session for session in plan["sessions"]}


def _changed(before: dict, after: dict) -> list[str]:
    left = _by_date(before)
    right = _by_date(after)
    return sorted(day for day in set(left) | set(right) if left.get(day) != right.get(day))


def _future(plan: dict, weekday: str = "Tuesday") -> dict:
    return next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == weekday and date.fromisoformat(session["date"]) > TODAY + timedelta(days=21)
    )


def _no_score(payload: object) -> None:
    raw = json.dumps(payload, default=str)
    for key in ('"score"', '"probability"', '"readiness"', '"readiness_score"', '"mark"'):
        if key in raw:
            raise AssertionError(key)


def _main(day: str, event_id: str = "main-1", status: str = "accepted") -> dict:
    return {
        "id": event_id,
        "event_on": day,
        "kind": "race",
        "name": "Goal race",
        "is_main": True,
        "status": status,
    }


def test_an_accepted_main_race_feeds_taper_and_peak() -> None:
    """The seated 800 moves, so the reader, the taper, and the peak follow it."""
    plan = _plan()
    before = json.dumps(plan)
    prior = season_race_reader(plan)
    fed = apply_coach_events(plan, [_main(NEW_GOAL.isoformat())], today=TODAY)
    if json.dumps(plan) != before:
        raise AssertionError("the caller's plan was edited")
    if not fed["ok"] or not fed["changed"] or fed["reason_code"] != "coach_main_fed":
        raise AssertionError(fed["reason_code"])
    if fed["reason_code"] not in COACH_REASON_CODES:
        raise AssertionError(fed["reason_code"])
    check_season(fed["plan"])
    reject_score(fed)
    reader = season_race_reader(fed["plan"])
    if reader["date"] != NEW_GOAL.isoformat() or not reader["taper"] or reader["taper"][-1] != NEW_GOAL.isoformat():
        raise AssertionError(reader)
    if reader["peak"] is None or reader["peak"]["date"] >= reader["date"]:
        raise AssertionError(reader["peak"])
    if reader["peak"]["date"] <= prior["peak"]["date"]:
        raise AssertionError((prior["peak"], reader["peak"]))
    kept = fed["kept_through_week"]
    old_past = [
        session
        for session in plan["sessions"]
        if session["week_number"] <= kept and session["template_id"] != "rr_800_r0_x1"
    ]
    new_past = [
        session
        for session in fed["plan"]["sessions"]
        if session["week_number"] <= kept and session["template_id"] != "rr_800_r0_x1"
    ]
    if new_past != old_past:
        raise AssertionError("a past week changed")
    again = apply_coach_events(fed["plan"], [_main(NEW_GOAL.isoformat())], today=TODAY)
    if again["changed"] or again["reason_code"] != "coach_events_bound" or again["plan"] is not fed["plan"]:
        raise AssertionError(again["reason_code"])
    _no_score(reader)


def test_a_pending_main_race_and_a_race_inside_the_taper_stay_off() -> None:
    plan = _plan()
    pending = apply_coach_events(plan, [_main(NEW_GOAL.isoformat(), status="pending")], today=TODAY)
    if pending["changed"] or pending["plan"] is not plan or season_race_reader(plan)["date"] != GOAL.isoformat():
        raise AssertionError(pending)
    inside = apply_coach_events(plan, [_main((TODAY + timedelta(days=14)).isoformat())], today=TODAY)
    if inside["changed"] or inside["reason_code"] != "main_race_inside_taper" or inside["plan"] is not plan:
        raise AssertionError(inside["reason_code"])
    same = apply_coach_events(plan, [_main(GOAL.isoformat())], today=TODAY)
    if same["changed"] or same["reason_code"] != "coach_events_bound":
        raise AssertionError(same["reason_code"])


def test_a_smaller_race_replaces_one_day_and_delete_restores_it_when_it_is_not_done() -> None:
    plan = _plan()
    tuesday = _future(plan, "Tuesday")
    thursday = _future(plan, "Thursday")
    events = [
        {
            "id": "tune",
            "event_on": tuesday["date"],
            "kind": "race",
            "name": "Club 400",
            "is_main": False,
            "status": "placed",
        }
    ]
    seated = apply_coach_events(plan, events, today=TODAY)
    if not seated["ok"] or seated["reason_code"] != "coach_smaller_seated":
        raise AssertionError(seated)
    if _changed(plan, seated["plan"]) != [tuesday["date"]]:
        raise AssertionError(_changed(plan, seated["plan"]))
    day = _by_date(seated["plan"])[tuesday["date"]]
    if day["template_id"] != "rr_400_r0_x1" or "smaller_race" not in day["reason_codes"]:
        raise AssertionError(day)
    reader = season_race_reader(seated["plan"])
    if reader["smaller"] != [{"id": "r1", "date": tuesday["date"], "meters": 400, "name": "Club 400", "coach_event_id": "tune"}]:
        raise AssertionError(reader["smaller"])
    if reader["date"] != GOAL.isoformat():
        raise AssertionError("a smaller race moved the 800")
    check_season(seated["plan"])
    moved = apply_coach_events(
        seated["plan"],
        [{**events[0], "event_on": thursday["date"]}],
        today=TODAY,
    )
    if not moved["ok"] or _changed(plan, moved["plan"]) != [thursday["date"]]:
        raise AssertionError(_changed(plan, moved["plan"]))
    if _by_date(moved["plan"])[tuesday["date"]] != tuesday:
        raise AssertionError("the old day was not restored")
    if _by_date(moved["plan"])[thursday["date"]]["template_id"] != "rr_400_r0_x1":
        raise AssertionError(_by_date(moved["plan"])[thursday["date"]])
    restored = apply_coach_events(moved["plan"], [], today=TODAY)
    if not restored["ok"] or restored["reason_code"] != "coach_smaller_restored":
        raise AssertionError(restored["reason_code"])
    if _changed(plan, restored["plan"]) or "races" in restored["plan"]:
        raise AssertionError(_changed(plan, restored["plan"]))


def test_deleting_a_done_or_arrived_smaller_race_does_not_restore_the_day() -> None:
    plan = _plan()
    tuesday = _future(plan)
    events = [
        {
            "id": "tune",
            "event_on": tuesday["date"],
            "kind": "race",
            "name": "Club 400",
            "is_main": False,
            "status": "placed",
            "meters": 400,
        }
    ]
    seated = apply_coach_events(plan, events, today=TODAY)["plan"]
    done = apply_coach_events(
        seated,
        [],
        today=TODAY,
        actuals={tuesday["date"]: {"completed": True, "template_id": "rr_400_r0_x1"}},
    )
    if done["changed"] or done["reason_code"] != "coach_smaller_kept" or done["plan"] is not seated:
        raise AssertionError(done["reason_code"])
    if _by_date(done["plan"])[tuesday["date"]]["template_id"] != "rr_400_r0_x1":
        raise AssertionError("a done day was restored")
    arrived = apply_coach_events(seated, [], today=date.fromisoformat(tuesday["date"]))
    if arrived["changed"] or arrived["reason_code"] != "coach_smaller_kept":
        raise AssertionError(arrived["reason_code"])
    if _by_date(arrived["plan"])[tuesday["date"]]["template_id"] != "rr_400_r0_x1":
        raise AssertionError("a day that has arrived was restored")
    # The athlete's own delete still restores the day. That route is unchanged.
    athlete = add_race(plan, {"date": tuesday["date"], "meters": 400})
    removed = delete_race(athlete["plan"], "r1")
    if not removed["ok"] or _changed(plan, removed["plan"]):
        raise AssertionError("the athlete delete stopped restoring the day")


def test_meet_practice_and_travel_are_calendar_facts() -> None:
    plan = _plan()
    day = _future(plan)["date"]
    other = _future(plan, "Thursday")["date"]
    events = [
        {"id": "m1", "event_on": day, "kind": "event", "name": "Meet day", "status": "placed"},
        {"id": "p1", "event_on": other, "kind": "event", "name": "Practice squad", "status": "placed"},
        {"id": "t1", "event_on": day, "kind": "event", "name": "Travel day", "status": "placed"},
        {"id": "e1", "event_on": other, "kind": "event", "name": "Team time trial", "status": "placed"},
    ]
    noted = apply_coach_events(plan, events, today=TODAY)
    if not noted["ok"] or noted["reason_code"] != "coach_fact_noted":
        raise AssertionError(noted["reason_code"])
    if _changed(plan, noted["plan"]):
        raise AssertionError(_changed(plan, noted["plan"]))
    facts = season_race_reader(noted["plan"])["facts"]
    kinds = {(row["id"], row["kind"]) for row in facts}
    if kinds != {("m1", "meet"), ("p1", "practice"), ("t1", "travel"), ("e1", "event")}:
        raise AssertionError(facts)
    check_season(noted["plan"])
    if noted["plan"]["ontology_version"] != plan["ontology_version"]:
        raise AssertionError(noted["plan"]["ontology_version"])
    replayed = replay_stored_season(
        noted["plan"],
        INPUTS,
        {},
        ignored=None,
        today=TODAY,
        stamp_collapse=False,
    )
    if season_race_reader(replayed)["facts"] != facts:
        raise AssertionError("replay dropped a calendar fact")
    _no_score(noted)


def test_a_score_is_refused_and_private_keys_stay_off_the_reader() -> None:
    plan = _plan()
    plan["session_undo"] = {"on": TODAY.isoformat(), "plan": {"sessions": []}, "actuals": {}}
    plan["hard_day_noted"] = ["2026-08-04"]
    plan["race_adjust_undo"] = {"on": TODAY.isoformat(), "plan": {"leak": "race_adjust_undo"}}
    refused = apply_coach_events(
        plan,
        [_main(NEW_GOAL.isoformat()), {"id": "x", "event_on": "2026-09-01", "kind": "event", "name": "Meet", "score": 1}],
        today=TODAY,
    )
    if refused["ok"] or refused["changed"] or refused["plan"] is not plan:
        raise AssertionError(refused)
    fed = apply_coach_events(plan, [_main(NEW_GOAL.isoformat())], today=TODAY)
    if fed["plan"].get("race_adjust_undo") != plan["race_adjust_undo"]:
        raise AssertionError("the race-adjustment undo was dropped")
    if fed["plan"].get("session_undo") != plan["session_undo"] or fed["plan"].get("hard_day_noted") != plan["hard_day_noted"]:
        raise AssertionError("the missed-session undo was dropped")
    shown = json.dumps(season_race_reader(fed["plan"]))
    if "race_adjust_undo" in shown or "session_undo" in shown or "leak" in shown:
        raise AssertionError(shown)
    public = json.dumps(_public_plan(fed["plan"]))
    if "race_adjust_undo" in public or "session_undo" in public or "hard_day_noted" in public or "leak" in public:
        raise AssertionError("the private keys leaked")
    replayed = replay_stored_season(
        fed["plan"],
        ("2:02.9", START.isoformat(), "1:55.0", NEW_GOAL.isoformat()),
        {},
        ignored=None,
        today=TODAY,
        stamp_collapse=False,
    )
    text = json.dumps(replayed)
    if "race_adjust_undo" in text or "session_undo" in text or "leak" in text:
        raise AssertionError("replay kept a private snapshot")
    marked = apply_coach_events(
        _plan(),
        [{"id": "m", "event_on": NEW_GOAL.isoformat(), "kind": "race", "name": "Goal", "is_main": True, "status": "accepted", "mark": "on_track"}],
        today=TODAY,
    )
    if marked["ok"] or marked["changed"]:
        raise AssertionError(marked)


def test_opening_the_season_seats_a_stored_coach_event() -> None:
    """The stored team event reaches the plan on the next open."""
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = TestClient(create_app(directory=directory, frontend_origin=ORIGIN, load_env=False), base_url="https://testserver")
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
    body = opened.json()
    athlete_id = directory.by_email["ada@example.com"]
    tuesday = next(
        session
        for session in body["plan"]["sessions"]
        if session["day_of_week"] == "Tuesday" and date.fromisoformat(session["date"]) > today
    )
    before = copy.deepcopy(body["plan"]["sessions"])
    directory.api_teams = {
        "events": [
            {
                "id": "tune",
                "athlete_id": athlete_id,
                "event_on": tuesday["date"],
                "kind": "race",
                "name": "Club 400",
                "is_main": False,
                "status": "placed",
            },
            {
                "id": "meet",
                "athlete_id": athlete_id,
                "event_on": tuesday["date"],
                "kind": "event",
                "name": "Meet day",
                "is_main": False,
                "status": "placed",
            },
        ]
    }
    current = client.get("/seasons/current")
    if current.status_code != 200:
        raise AssertionError(current.text)
    seated = current.json()["plan"]
    if _public_changed(before, seated["sessions"]) != [tuesday["date"]]:
        raise AssertionError(_public_changed(before, seated["sessions"]))
    day = next(session for session in seated["sessions"] if session["date"] == tuesday["date"])
    if day["template_id"] != "rr_400_r0_x1":
        raise AssertionError(day)
    facts = seated.get("calendar_facts")
    if facts != [{"id": "meet", "date": tuesday["date"], "kind": "meet", "name": "Meet day"}]:
        raise AssertionError(facts)
    directory.api_teams["events"] = [row for row in directory.api_teams["events"] if row["id"] != "tune"]
    cleared = client.get("/seasons/current")
    if cleared.status_code != 200:
        raise AssertionError(cleared.text)
    restored = next(session for session in cleared.json()["plan"]["sessions"] if session["date"] == tuesday["date"])
    original = next(session for session in before if session["date"] == tuesday["date"])
    if restored["template_id"] != original["template_id"]:
        raise AssertionError(restored)
    goal = (today + timedelta(days=140)).isoformat()
    directory.api_teams["events"].append(
        {
            "id": "main",
            "athlete_id": athlete_id,
            "event_on": goal,
            "kind": "race",
            "name": "Goal race",
            "is_main": True,
            "status": "accepted",
        }
    )
    moved = client.get("/seasons/current")
    if moved.status_code != 200:
        raise AssertionError(moved.text)
    payload = moved.json()
    if payload["inputs"]["goal_date"] != goal:
        raise AssertionError(payload["inputs"])
    reader = season_race_reader(payload["plan"])
    if reader["date"] != goal or not reader["taper"] or reader["taper"][-1] != goal:
        raise AssertionError(reader)
    if "race_adjust_undo" in json.dumps(payload) or "session_undo" in json.dumps(payload):
        raise AssertionError("the response leaked a private key")
    reject_score(payload)


def _public_changed(before: list, after: list) -> list[str]:
    left = {session["date"]: session["template_id"] for session in before}
    right = {session["date"]: session["template_id"] for session in after}
    return sorted(day for day in set(left) | set(right) if left.get(day) != right.get(day))
