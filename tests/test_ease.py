# test_ease.py — one tap eases the next same-family session by one rung.

"""The tap changes one later session inside 21 days. The opened session
stays. A session that cannot step, a lock, and a day outside the window
stay as written. workout_times reads that step. No mark is stored.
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
from engines.pace import workout_times
from engines.season import LOCK_REASON, _HARDER, check_season, sequence
from ui.cloud_store import MemoryDirectory
from ui.ease import BOUND, EASED, FIXED_STEP, WINDOW_DAYS, ease_next, ease_target, fixed_step

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
CURRENT = "2:02.9"
GOAL_TIME = "1:55.0"


def _plan() -> dict:
    return sequence(CURRENT, START, GOAL_TIME, GOAL)


def _by_date(plan: dict) -> dict[str, dict]:
    return {session["date"]: session for session in plan["sessions"]}


def _changed(before: dict, after: dict) -> list[str]:
    left = _by_date(before)
    right = _by_date(after)
    if set(left) != set(right):
        raise AssertionError(set(left) ^ set(right))
    return sorted(day for day in left if left[day] != right[day])


def _quality(plan: dict, weekday: str, template_id: str) -> dict:
    return next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == weekday and session["template_id"] == template_id
    )


def _clock(template: str, on: date, ease=None) -> dict:
    found = workout_times(
        template,
        current_mark=CURRENT,
        goal_mark=GOAL_TIME,
        start=START,
        goal_date=GOAL,
        on=on,
        ease=ease,
    )
    if not isinstance(found, dict):
        raise AssertionError(template)
    return found


def test_one_tap_eases_the_next_same_family_within_21_days() -> None:
    """Exactly one later session steps one rung. The opened day stays."""
    if WINDOW_DAYS != 21:
        raise AssertionError(WINDOW_DAYS)
    if FIXED_STEP != {harder: prior for prior, harder in _HARDER.items()}:
        raise AssertionError("the fixed step is not the reverse of the harder step")
    if fixed_step("mv_80_r180_x8") != "mv_60_r120_x10":
        raise AssertionError(fixed_step("mv_80_r180_x8"))
    plan = _plan()
    opened = _quality(plan, "Thursday", "mv_80_r180_x8")
    opened_day = date.fromisoformat(opened["date"])
    later = [
        session
        for session in plan["sessions"]
        if session["template_id"].startswith("mv_") and session["date"] > opened["date"]
    ]
    nxt = later[0]
    if (date.fromisoformat(nxt["date"]) - opened_day).days > 21:
        raise AssertionError("the fixture's next session is outside 21 days")
    result = ease_next(plan, opened["date"])
    if not result["changed"] or result["reason_code"] != EASED:
        raise AssertionError(result["reason_code"])
    if result["plan"] is plan or _changed(plan, result["plan"]) != [nxt["date"]]:
        raise AssertionError(_changed(plan, result["plan"]))
    eased = _by_date(result["plan"])[nxt["date"]]
    if eased["template_id"] != "mv_60_r120_x10" or EASED not in eased["reason_codes"]:
        raise AssertionError(eased)
    if eased["day_of_week"] != nxt["day_of_week"] or eased["week_number"] != nxt["week_number"]:
        raise AssertionError("the eased session moved")
    if _by_date(result["plan"])[opened["date"]]["template_id"] != opened["template_id"]:
        raise AssertionError("the opened session was eased")
    if "mark" in eased or any(key in result["plan"] for key in ("score", "probability", "readiness")):
        raise AssertionError("the tap stored a mark or a score")
    check_season(result["plan"])
    again = ease_next(result["plan"], opened["date"])
    if again["changed"] or again["plan"] is not result["plan"] or again["reason_code"] != BOUND:
        raise AssertionError("a second tap from the same day eased another session")
    if _by_date(again["plan"])[later[1]["date"]]["template_id"] != later[1]["template_id"]:
        raise AssertionError("the tap skipped ahead to the session after the next one")


def test_a_session_outside_21_days_and_a_different_family_stay() -> None:
    opened = date(2026, 7, 9)
    near = {
        "week_number": 1,
        "day_of_week": "Tuesday",
        "date": (opened + timedelta(days=1)).isoformat(),
        "template_id": "spd_150_r150_x8",
        "reason_codes": ["phase_2"],
        "target_outcome": "Hit: speed.",
    }
    inside = {
        "week_number": 2,
        "day_of_week": "Thursday",
        "date": (opened + timedelta(days=21)).isoformat(),
        "template_id": "mv_80_r180_x8",
        "reason_codes": ["phase_2"],
        "target_outcome": "Hit: fast.",
    }
    outside = dict(inside)
    outside["date"] = (opened + timedelta(days=22)).isoformat()
    first = {
        "week_number": 1,
        "day_of_week": "Thursday",
        "date": opened.isoformat(),
        "template_id": "mv_80_r180_x8",
        "reason_codes": ["phase_2"],
        "target_outcome": "Hit: fast.",
    }
    held = ease_target({"sessions": [first, near, outside]}, opened)
    if held["reason_code"] != BOUND or held["date"] is not None:
        raise AssertionError(held)
    chosen = ease_target({"sessions": [first, near, inside]}, opened)
    if chosen["reason_code"] != EASED or chosen["date"] != inside["date"]:
        raise AssertionError(chosen)
    if chosen["template_id"] != "mv_60_r120_x10" or chosen["from_template"] != "mv_80_r180_x8":
        raise AssertionError(chosen)


def test_the_next_session_that_cannot_step_is_not_skipped() -> None:
    """The next same-family session is the low rung. A later one stays."""
    plan = _plan()
    low = _quality(plan, "Thursday", "mv_60_r120_x10")
    result = ease_next(plan, low["date"])
    if result["changed"] or result["plan"] is not plan or result["reason_code"] != BOUND:
        raise AssertionError(result["reason_code"])
    later = _quality(plan, "Thursday", "mv_80_r180_x8")
    if _by_date(result["plan"])[later["date"]] != later:
        raise AssertionError("the tap eased a later session past the next one")


def test_a_locked_next_session_is_not_eased() -> None:
    plan = _plan()
    opened = _quality(plan, "Thursday", "mv_80_r180_x8")
    locked = copy.deepcopy(plan)
    nxt = next(
        session
        for session in locked["sessions"]
        if session["template_id"].startswith("mv_") and session["date"] > opened["date"]
    )
    nxt["reason_codes"] = list(nxt["reason_codes"]) + [LOCK_REASON]
    result = ease_next(locked, opened["date"])
    if result["changed"] or result["plan"] is not locked:
        raise AssertionError("a locked session was eased")
    if nxt["template_id"] != "mv_80_r180_x8":
        raise AssertionError(nxt["template_id"])


def test_workout_times_reads_the_ease_step() -> None:
    on = date(2026, 7, 16)
    plain = _clock("mv_80_r180_x8", on)
    stepped = _clock("mv_60_r120_x10", on)
    read = _clock("mv_80_r180_x8", on, ease=True)
    if read["reps"] != stepped["reps"] or read["reps"] == plain["reps"]:
        raise AssertionError("ease did not clock the fixed step")
    if "eased_one_step" not in read["reason_codes"]:
        raise AssertionError(read["reason_codes"])
    if "eased_one_step" in plain["reason_codes"]:
        raise AssertionError("a clock without ease named the step")
    stored = _clock("mv_60_r120_x10", on, ease=["phase_2", "eased_one_step"])
    if stored["reps"] != stepped["reps"] or "eased_one_step" not in stored["reason_codes"]:
        raise AssertionError("a stored ease was stepped again")
    for key in ("score", "probability", "readiness", "readiness_score"):
        if key in read:
            raise AssertionError(key)


def test_the_ease_route_stores_one_step() -> None:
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
            "current_time": CURRENT,
            "start_date": START.isoformat(),
            "goal_time": GOAL_TIME,
            "goal_date": GOAL.isoformat(),
        },
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    plan = opened.json()["plan"]
    thursday = _quality(plan, "Thursday", "mv_80_r180_x8")
    tapped = client.post("/seasons/current/ease", json={"date": thursday["date"]})
    if tapped.status_code != 200 or tapped.json().get("reason_code") != EASED or tapped.json().get("committed") is not True:
        raise AssertionError(tapped.text)
    changed = _changed(plan, tapped.json()["plan"])
    if len(changed) != 1:
        raise AssertionError(changed)
    eased = _by_date(tapped.json()["plan"])[changed[0]]
    if eased["template_id"] != "mv_60_r120_x10" or EASED not in eased["reason_codes"]:
        raise AssertionError(eased)
    if any(key in tapped.json()["plan"] for key in ("score", "probability", "readiness")):
        raise AssertionError("the route stored a score")
