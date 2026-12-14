# test_quick_check.py — one answer settles today. The stored plan stays.

"""Legs and sleep take one rung on a quality day. Sick offers a move and
leaves the session where it is. Fine holds the session. A race day, a
coach lock, an easy day, and a long run stay. No mark and no score.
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

from engines.season import LOCK_REASON, check_season, sequence
from services.missed import MOVED, hard_day, landing_day
from ui.ease import BOUND as EASE_BOUND
from ui.ease import EASED, ease_next, fixed_step
from ui.quick_check import CHANGES, REFUSED, save_check, today_ease

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
EASE_DAY = "2026-07-09"
CAP_DAY = "2026-09-10"
MOVE_DAY = "2026-04-21"
LOW_DAY = "2026-04-23"
EASY_DAY = "2026-04-20"
LONG_DAY = "2026-04-25"
RACE_DAY = "2027-03-19"
STORED_STEP = "2027-01-19"
_SCORE = ("score", "probability", "readiness", "readiness_score", "mark")
_PRIVATE = ("session_undo", "hard_day_noted")


def _plan() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL)


def _bytes(plan: dict) -> bytes:
    return json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()


def _session(plan: dict, day: str) -> dict:
    return next(session for session in plan["sessions"] if session["date"] == day)


def _call(plan: dict, fn):
    before = _bytes(plan)
    identities = [id(session) for session in plan["sessions"]]
    result = fn()
    if _bytes(plan) != before or [id(session) for session in plan["sessions"]] != identities:
        raise AssertionError("the stored plan changed")
    return result


def _walk(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _SCORE or key in _PRIVATE or key == "answer":
                raise AssertionError(key)
            _walk(item)
        return
    if isinstance(value, list):
        for item in value:
            _walk(item)


def test_the_table_is_one_rung_today_or_an_offer() -> None:
    """The only per-answer table. One rung, no other day, sick offers."""
    if set(CHANGES) != {"legs", "sleep", "sick", "fine"}:
        raise AssertionError(sorted(CHANGES))
    for answer, row in CHANGES.items():
        if row["days"] != 0 or row["rungs"] not in (0, 1):
            raise AssertionError(row)
        if row["reason_code"] != f"quick_check_{answer}":
            raise AssertionError(row["reason_code"])
        if row["rungs"] == 1 and row["offer_move"] is True:
            raise AssertionError(answer)
    if CHANGES["legs"]["rungs"] != 1 or CHANGES["sleep"]["rungs"] != 1:
        raise AssertionError("legs and sleep are not the one rung")
    if CHANGES["sick"]["offer_move"] is not True or CHANGES["sick"]["rungs"] != 0:
        raise AssertionError(CHANGES["sick"])
    if CHANGES["fine"]["rungs"] != 0 or CHANGES["fine"]["offer_move"] is not False:
        raise AssertionError(CHANGES["fine"])
    if fixed_step("mv_80_r180_x8") != "mv_60_r120_x10":
        raise AssertionError(fixed_step("mv_80_r180_x8"))
    if fixed_step("mv_60_r120_x10") is not None:
        raise AssertionError("the low rung stepped again")


def test_legs_and_sleep_ease_today_and_leave_the_plan() -> None:
    """Today steps one rung. The later session ease_next would touch stays."""
    plan = _plan()
    check_season(plan)
    opened = _session(plan, EASE_DAY)
    if opened["template_id"] != "mv_80_r180_x8" or opened["day_of_week"] != "Thursday":
        raise AssertionError(opened["template_id"])
    later = ease_next(plan, EASE_DAY)
    if later["date"] == EASE_DAY or later["reason_code"] != EASED:
        raise AssertionError(later["date"])
    eased = _call(plan, lambda: today_ease(plan, date.fromisoformat(EASE_DAY)))
    legs = _call(plan, lambda: save_check(plan, EASE_DAY, "legs"))
    sleep = _call(plan, lambda: save_check(plan, f" {EASE_DAY} ", " Sleep "))
    if eased["changed"] is not True or eased["reason_code"] != EASED:
        raise AssertionError(eased["reason_code"])
    if eased["date"] != EASE_DAY or eased["template_id"] != "mv_60_r120_x10":
        raise AssertionError(eased)
    if eased["from_template"] != "mv_80_r180_x8" or "offer" in eased:
        raise AssertionError(eased)
    if legs["reason_code"] != "quick_check_legs" or sleep["reason_code"] != "quick_check_sleep":
        raise AssertionError((legs["reason_code"], sleep["reason_code"]))
    for result in (legs, sleep):
        if result["changed"] is not True or result["offer"] is not None:
            raise AssertionError(result)
        if result["date"] != EASE_DAY or result["template_id"] != eased["template_id"]:
            raise AssertionError(result)
        if result["from_template"] != "mv_80_r180_x8":
            raise AssertionError(result)
        _walk(result)
    if _session(plan, EASE_DAY)["template_id"] != "mv_80_r180_x8":
        raise AssertionError("today was written onto the plan")
    if _session(plan, later["date"])["template_id"] == "mv_60_r120_x10":
        raise AssertionError("a later day was eased")
    again = _call(plan, lambda: save_check(plan, EASE_DAY, "legs"))
    if again != legs:
        raise AssertionError("a second check stepped further")


def test_a_step_past_the_cap_or_a_stored_step_is_refused() -> None:
    """One rung that would break a later week stays. A stored step stays."""
    plan = _plan()
    opened = _session(plan, CAP_DAY)
    if fixed_step(opened["template_id"]) is None or not hard_day(plan, CAP_DAY):
        raise AssertionError(opened["template_id"])
    refused = _call(plan, lambda: save_check(plan, CAP_DAY, "legs"))
    bound = _call(plan, lambda: today_ease(plan, CAP_DAY))
    if refused["reason_code"] != REFUSED or refused["changed"] or refused["template_id"] is not None:
        raise AssertionError(refused)
    if bound["reason_code"] != EASE_BOUND or bound["changed"]:
        raise AssertionError(bound)
    if _session(plan, CAP_DAY)["template_id"] != opened["template_id"]:
        raise AssertionError("the capped day was eased")
    low = _call(plan, lambda: save_check(plan, LOW_DAY, "sleep"))
    if low["reason_code"] != REFUSED or _session(plan, LOW_DAY)["template_id"] != "mv_60_r120_x10":
        raise AssertionError(low)
    marked = copy.deepcopy(plan)
    for session in marked["sessions"]:
        if session["date"] == STORED_STEP:
            session["reason_codes"] = list(session["reason_codes"]) + [EASED]
    if fixed_step(_session(marked, STORED_STEP)["template_id"]) is None:
        raise AssertionError("the stored-step fixture has no further rung")
    held = _call(marked, lambda: today_ease(marked, STORED_STEP))
    if held["changed"] or held["reason_code"] != EASE_BOUND:
        raise AssertionError(held)
    if EASED not in _session(marked, STORED_STEP)["reason_codes"]:
        raise AssertionError("the stored step code was removed")


def test_sick_offers_the_move_and_leaves_the_session() -> None:
    """The offer names the landing. The session stays on its date."""
    plan = _plan()
    found = landing_day(plan, MOVE_DAY)
    if found["reason_code"] != MOVED or found["to"] == MOVE_DAY:
        raise AssertionError(found)
    offered = _call(plan, lambda: save_check(plan, MOVE_DAY, "sick"))
    if offered["reason_code"] != "quick_check_sick" or offered["changed"] is not True:
        raise AssertionError(offered["reason_code"])
    if offered["offer"] != {
        "reason_code": MOVED,
        "to": found["to"],
        "day_of_week": found["day_of_week"],
    }:
        raise AssertionError(offered["offer"])
    if offered["template_id"] != offered["from_template"]:
        raise AssertionError("sick eased the session")
    if _session(plan, MOVE_DAY)["template_id"] != offered["template_id"]:
        raise AssertionError("the session left its date")
    packed = copy.deepcopy(plan)
    tuesday = _session(packed, MOVE_DAY)
    packed["sessions"] = list(packed["sessions"]) + [
        {
            "week_number": tuesday["week_number"],
            "day_of_week": "Friday",
            "date": found["to"],
            "template_id": "aer_5000_r0_x1",
            "reason_codes": ["phase_1"],
            "target_outcome": "Hit: one continuous easy run, talkable the whole way.",
        }
    ]
    blocked = _call(packed, lambda: save_check(packed, MOVE_DAY, "sick"))
    if blocked["reason_code"] != REFUSED or blocked["offer"] is not None or blocked["changed"]:
        raise AssertionError(blocked)
    if _session(packed, MOVE_DAY)["template_id"] != tuesday["template_id"]:
        raise AssertionError("a blocked move eased the session")
    quality = landing_day(plan, EASE_DAY)
    eased_day = _call(plan, lambda: save_check(plan, EASE_DAY, "sick"))
    if eased_day["template_id"] != "mv_80_r180_x8" or eased_day["offer"]["to"] != quality["to"]:
        raise AssertionError(eased_day)
    _walk(offered)
    _walk(eased_day)


def test_fine_holds_the_quality_day() -> None:
    plan = _plan()
    opened = _session(plan, EASE_DAY)
    held = _call(plan, lambda: save_check(plan, EASE_DAY, "fine"))
    if held["reason_code"] != "quick_check_fine" or held["changed"] or held["offer"] is not None:
        raise AssertionError(held)
    if held["template_id"] != opened["template_id"] or held["from_template"] != opened["template_id"]:
        raise AssertionError(held)
    if held["date"] != EASE_DAY:
        raise AssertionError(held["date"])
    typed = _call(plan, lambda: save_check(plan, EASE_DAY, "fine", typed_dates=[EASE_DAY]))
    if typed != held:
        raise AssertionError(typed)
    blocked = _call(plan, lambda: save_check(plan, EASE_DAY, "legs", typed_dates=[date.fromisoformat(EASE_DAY)]))
    if blocked["reason_code"] != REFUSED or blocked["template_id"] is not None:
        raise AssertionError(blocked)
    ease_blocked = _call(plan, lambda: today_ease(plan, EASE_DAY, typed_dates=EASE_DAY))
    if ease_blocked["reason_code"] != EASE_BOUND:
        raise AssertionError(ease_blocked)


def test_easy_long_race_and_locked_days_stay() -> None:
    plan = _plan()
    for day in (EASY_DAY, LONG_DAY, RACE_DAY):
        if hard_day(plan, day):
            raise AssertionError(day)
        for answer in ("legs", "sleep", "sick", "fine"):
            result = _call(plan, lambda answer=answer, day=day: save_check(plan, day, answer))
            if result["reason_code"] != REFUSED or result["changed"] or result["offer"] is not None:
                raise AssertionError((day, answer, result["reason_code"]))
        bound = _call(plan, lambda day=day: today_ease(plan, day))
        if bound["reason_code"] != EASE_BOUND or bound["changed"]:
            raise AssertionError(bound)
    locked = copy.deepcopy(plan)
    for session in locked["sessions"]:
        if session["date"] == EASE_DAY:
            session["reason_codes"] = list(session["reason_codes"]) + [LOCK_REASON]
    if not hard_day(locked, EASE_DAY):
        raise AssertionError("the lock fixture is not a quality day")
    for answer in ("legs", "sick", "fine"):
        result = _call(locked, lambda answer=answer: save_check(locked, EASE_DAY, answer))
        if result["reason_code"] != REFUSED or result["offer"] is not None:
            raise AssertionError(result)
    raced = copy.deepcopy(plan)
    raced["coach_race_dates"] = [EASE_DAY]
    if not hard_day(raced, EASE_DAY):
        raise AssertionError("the race-day fixture is not a quality day")
    for answer in ("sleep", "sick"):
        result = _call(raced, lambda answer=answer: save_check(raced, EASE_DAY, answer))
        if result["reason_code"] != REFUSED or result["changed"] or result["offer"] is not None:
            raise AssertionError(result)
    smaller = copy.deepcopy(plan)
    for session in smaller["sessions"]:
        if session["date"] == MOVE_DAY:
            session["template_id"] = "rr_400_r0_x1"
            session["reason_codes"] = list(session["reason_codes"]) + ["smaller_race"]
            session["target_outcome"] = "Hit: race 400 m."
    smaller_result = _call(smaller, lambda: save_check(smaller, MOVE_DAY, "sick"))
    if smaller_result["reason_code"] != REFUSED or smaller_result["offer"] is not None:
        raise AssertionError(smaller_result)
    if _session(smaller, MOVE_DAY)["template_id"] != "rr_400_r0_x1":
        raise AssertionError("the smaller race moved")


def test_a_refused_answer_is_not_kept_and_a_score_is_not_returned() -> None:
    plan = _plan()
    refused = _call(plan, lambda: save_check(plan, EASE_DAY, "nope"))
    if refused["reason_code"] != REFUSED or "nope" in json.dumps(refused):
        raise AssertionError(refused)
    blank = _call(plan, lambda: save_check(plan, EASE_DAY, ""))
    if blank["reason_code"] != REFUSED:
        raise AssertionError(blank)
    missing = _call(plan, lambda: save_check(None, EASE_DAY, "legs"))
    if missing["changed"] or missing["reason_code"] != REFUSED:
        raise AssertionError(missing)
    scored = copy.deepcopy(plan)
    scored["score"] = 1
    held = _call(scored, lambda: save_check(scored, EASE_DAY, "legs"))
    if held["reason_code"] != REFUSED or "score" in held:
        raise AssertionError(held)
    _walk(held)
    if scored["score"] != 1:
        raise AssertionError("the score key was removed from the plan")
    private = copy.deepcopy(plan)
    private["session_undo"] = {"on": EASE_DAY, "plan": {"sessions": []}, "actuals": {}}
    private["hard_day_noted"] = [EASE_DAY]
    kept = _call(private, lambda: save_check(private, EASE_DAY, "fine"))
    if kept["reason_code"] != "quick_check_fine":
        raise AssertionError(kept["reason_code"])
    _walk(kept)
    if private["session_undo"]["on"] != EASE_DAY or private["hard_day_noted"] != [EASE_DAY]:
        raise AssertionError("a private key was edited")


def test_the_module_does_not_run_the_move_or_read_the_clock() -> None:
    import ui.quick_check as quick_check

    source = inspect.getsource(quick_check)
    for banned in (
        "move_missed",
        "date.today",
        "datetime.now",
        "requests",
        "httpx",
        "supabase",
        "socket",
        "urllib",
    ):
        if banned in source:
            raise AssertionError(banned)
