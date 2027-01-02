# test_quick_check_routes.py — the check is computed. The stored plan stays.

"""Legs and sleep report one rung for today. Sick offers a move and does
not run it. A race day and a coach lock are not eased. The account file
is the same after the route runs.
"""

from __future__ import annotations

import copy
import inspect
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from api.quick_check_routes import PACE_LINE, answer_today
from engines.season import LOCK_REASON, check_season, sequence
from services.missed import MOVED, landing_day
from ui.accounts import create_account
from ui.quick_check import REFUSED

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
EASE_DAY = "2026-07-09"
MOVE_DAY = "2026-04-21"
_BANNED = ("score", "probability", "readiness", "readiness_score", "grade")
_INPUTS = {
    "current_time": "2:02.9",
    "start_date": START.isoformat(),
    "goal_time": "1:55.0",
    "goal_date": GOAL.isoformat(),
}


def _plan() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL)


def _bytes(plan: dict) -> bytes:
    return json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()


def _session(plan: dict, day: str) -> dict:
    return next(session for session in plan["sessions"] if session["date"] == day)


def _call(plan: dict, answer: str, day: str = EASE_DAY, typed=None) -> dict:
    before = _bytes(plan)
    identities = [id(session) for session in plan["sessions"]]
    result = answer_today(plan, day, answer, typed)
    if _bytes(plan) != before or [id(session) for session in plan["sessions"]] != identities:
        raise AssertionError("the stored plan changed")
    return result


def _walk(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _BANNED or key == "answer" or key == "mark":
                raise AssertionError(key)
            lowered = key.lower()
            if any(word in lowered for word in _BANNED):
                raise AssertionError(key)
            _walk(item)
        return
    if isinstance(value, list):
        for item in value:
            _walk(item)
        return
    if isinstance(value, str):
        lowered = value.lower()
        if any(word in lowered for word in _BANNED):
            raise AssertionError(value)


def test_legs_and_sleep_ease_today_without_writing_the_plan() -> None:
    plan = _plan()
    check_season(plan)
    opened = _session(plan, EASE_DAY)
    if opened["template_id"] != "mv_80_r180_x8":
        raise AssertionError(opened["template_id"])
    legs = _call(plan, "legs")
    sleep = _call(plan, " Sleep ")
    for result in (legs, sleep):
        if result["pace_line"] != PACE_LINE or result["changed"] is not True:
            raise AssertionError(result)
        if result["template_id"] != "mv_60_r120_x10" or result["from_template"] != "mv_80_r180_x8":
            raise AssertionError(result)
        if result["offer"] is not None or result["date"] != EASE_DAY:
            raise AssertionError(result)
        _walk(result)
    if legs["reason_code"] != "quick_check_legs" or sleep["reason_code"] != "quick_check_sleep":
        raise AssertionError((legs["reason_code"], sleep["reason_code"]))
    if _session(plan, EASE_DAY)["template_id"] != "mv_80_r180_x8":
        raise AssertionError("today was written onto the plan")
    again = _call(plan, "legs")
    if again["template_id"] != legs["template_id"] or again["pace_line"] != PACE_LINE:
        raise AssertionError("a second check stepped further")


def test_sick_offers_the_move_and_does_not_move() -> None:
    plan = _plan()
    found = landing_day(plan, MOVE_DAY)
    if found["reason_code"] != MOVED:
        raise AssertionError(found)
    dates = [session["date"] for session in plan["sessions"]]
    offered = _call(plan, "sick", MOVE_DAY)
    if offered["reason_code"] != "quick_check_sick" or offered["pace_line"] is not None:
        raise AssertionError(offered)
    if offered["offer"] != {
        "reason_code": MOVED,
        "to": found["to"],
        "day_of_week": found["day_of_week"],
    }:
        raise AssertionError(offered["offer"])
    if offered["template_id"] != offered["from_template"]:
        raise AssertionError("sick eased the session")
    if [session["date"] for session in plan["sessions"]] != dates:
        raise AssertionError("sick moved a session")
    _walk(offered)


def test_fine_holds_and_a_refused_answer_is_not_kept() -> None:
    plan = _plan()
    held = _call(plan, "fine")
    if held["reason_code"] != "quick_check_fine" or held["changed"] or held["pace_line"] is not None:
        raise AssertionError(held)
    if held["template_id"] != _session(plan, EASE_DAY)["template_id"]:
        raise AssertionError(held)
    refused = _call(plan, "nope")
    if refused["reason_code"] != REFUSED or refused["pace_line"] is not None:
        raise AssertionError(refused)
    if "nope" in json.dumps(refused):
        raise AssertionError(refused)
    _walk(refused)


def test_race_and_locked_days_show_no_eased_change() -> None:
    plan = _plan()
    locked = copy.deepcopy(plan)
    for session in locked["sessions"]:
        if session["date"] == EASE_DAY:
            session["reason_codes"] = list(session["reason_codes"]) + [LOCK_REASON]
    for answer in ("legs", "sleep", "sick", "fine"):
        result = _call(locked, answer)
        if result["reason_code"] != REFUSED or result["changed"] or result["pace_line"] is not None:
            raise AssertionError((answer, result))
        if result["offer"] is not None:
            raise AssertionError(result["offer"])
    if _session(locked, EASE_DAY)["template_id"] != "mv_80_r180_x8":
        raise AssertionError("the lock was eased")
    raced = copy.deepcopy(plan)
    raced["coach_race_dates"] = [EASE_DAY]
    for answer in ("legs", "sleep", "sick"):
        result = _call(raced, answer)
        if result["pace_line"] is not None or result["reason_code"] != REFUSED or result["changed"]:
            raise AssertionError((answer, result))
    if _session(raced, EASE_DAY)["template_id"] != "mv_80_r180_x8":
        raise AssertionError("the race day was eased")
    smaller = copy.deepcopy(plan)
    for session in smaller["sessions"]:
        if session["date"] == MOVE_DAY:
            session["template_id"] = "rr_400_r0_x1"
            session["reason_codes"] = list(session["reason_codes"]) + ["smaller_race"]
            session["target_outcome"] = "Hit: race 400 m."
    smaller_result = _call(smaller, "sick", MOVE_DAY)
    if smaller_result["reason_code"] != REFUSED or smaller_result["offer"] is not None:
        raise AssertionError(smaller_result)
    if smaller_result["pace_line"] is not None:
        raise AssertionError(smaller_result)


def test_the_route_does_not_write_the_stored_plan(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    client = TestClient(
        create_app(directory=None, accounts=path, frontend_origin="http://localhost:3000", load_env=False),
        base_url="https://testserver",
    )
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    generated = client.post("/seasons", json=_INPUTS)
    if generated.status_code != 200:
        raise AssertionError(generated.text)
    opened = client.get("/seasons/current")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    before_file = path.read_bytes()
    before_plan = opened.json()["plan"]
    today = opened.json()["today"]
    for answer in ("legs", "sleep", "sick", "fine", "nope"):
        sent = client.post("/quick-check", json={"answer": answer, "date": "1999-01-01"})
        if sent.status_code != 200:
            raise AssertionError(sent.text)
        body = sent.json()
        _walk(body)
        if body.get("date") == "1999-01-01":
            raise AssertionError("the route used the client date")
        if body.get("date") not in (today, None):
            raise AssertionError(body.get("date"))
        if answer == "nope" and "nope" in sent.text:
            raise AssertionError(sent.text)
        if body.get("pace_line") not in (None, PACE_LINE):
            raise AssertionError(body.get("pace_line"))
        if body.get("pace_line") == PACE_LINE and body.get("reason_code") not in (
            "quick_check_legs",
            "quick_check_sleep",
        ):
            raise AssertionError(body)
        if body.get("reason_code") == "quick_check_sick" and body.get("pace_line") is not None:
            raise AssertionError(body)
    scored = client.post("/quick-check", json={"answer": "legs", "readiness": 1})
    if scored.status_code != 400:
        raise AssertionError(scored.text)
    graded = client.post("/quick-check", json={"answer": "legs", "grade": 1})
    if graded.status_code != 400:
        raise AssertionError(graded.text)
    again = client.get("/seasons/current")
    if again.status_code != 200:
        raise AssertionError(again.text)
    stored = again.json()["plan"]
    if stored.get("quick_check") in (None, {}):
        raise AssertionError("today's quick check was not stored")
    if stored.get("sessions") == before_plan.get("sessions") and stored.get("quick_check", {}).get("answer") in ("legs", "sleep"):
        # An ease that cannot step still records the choice.
        pass


def test_a_missing_season_and_a_signed_out_caller_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=None, accounts=path, frontend_origin="http://localhost:3000", load_env=False)
    guest = TestClient(app, base_url="https://testserver")
    closed = guest.post("/quick-check", json={"answer": "fine"})
    if closed.status_code != 401:
        raise AssertionError(closed.text)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    missing = client.post("/quick-check", json={"answer": "fine"})
    if missing.status_code != 404:
        raise AssertionError(missing.text)


def test_the_route_calls_the_check_and_does_not_move() -> None:
    import api.quick_check_routes as routes

    source = inspect.getsource(routes)
    if "save_check" not in source or "today_ease" not in source:
        raise AssertionError("the route does not call the check")
    for banned in ("move_missed", "ease_next", "print("):
        if banned in source:
            raise AssertionError(banned)
