# missed.py — a missed quality day moves once inside its week. Rules only.

"""A missed quality day moves once, inside the same week.

The landing day has no session, and it is not before a hard day. The
move does not land on a race day or a smaller-race day, and it does not
move a race. A coach-locked session stays, and the move does not land
on a coach lock. The move does not write a mark.

No model. No score.
"""

from __future__ import annotations

import copy
from datetime import date, datetime, timedelta

from engines.season import (
    ADAPT_LOCKED_DAY,
    ADAPT_RACE_DAY,
    LOCK_REASON,
    SMALLER_RACE,
    check_season,
    copy_session,
    smaller_race_meters,
)

MOVED = "missed_moved"
ONCE = "missed_once"
BOUND = "missed_bound"
_RACE = "rr_800_r0_x1"
_WEEK = (
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
)
_QUALITY = ("Tuesday", "Thursday")
_SCORE = ("score", "probability", "readiness", "readiness_score")


def hard_day(plan: object, on: object) -> bool:
    """Whether this day is a hard session the miss rules would move.

    The plan is not edited. Easy runs, the long run, and races are not hard.
    """
    session = _on(plan, _day(on))
    if not isinstance(session, dict):
        return False
    return _quality(session)


def landing_day(plan: object, on: object) -> dict:
    """Where the missed quality day would move. The plan is not edited."""
    session = _on(plan, _day(on))
    if session is None:
        return _answer(BOUND, None)
    codes = session.get("reason_codes")
    if isinstance(codes, list) and MOVED in codes:
        return _answer(ONCE, None)
    if _locked(session):
        return _answer(ADAPT_LOCKED_DAY, None)
    if _smaller(session):
        return _answer(SMALLER_RACE, None)
    if _race(session, plan):
        return _answer(ADAPT_RACE_DAY, None)
    if not _quality(session):
        return _answer(BOUND, None)
    return _landing(plan, session)


def move_missed(plan: object, on: object) -> dict:
    """Move the session when the season still checks out.

    The caller's plan is not edited. A refusal returns that same plan.
    The row is the miss: no time and no mark.
    """
    if not isinstance(plan, dict):
        return _done(False, BOUND, None, None, None, None)
    found = landing_day(plan, on)
    session = _on(plan, _day(on))
    row = _row(session)
    if found["reason_code"] != MOVED or not isinstance(found.get("to"), str):
        return _done(False, found["reason_code"], plan, _text(_day(on)), None, row)
    updated = _place(plan, session, found["to"], found["day_of_week"])
    if updated is None or _scored(updated):
        return _done(False, BOUND, plan, _text(_day(on)), None, row)
    try:
        check_season(updated)
    except (ValueError, KeyError, TypeError):
        return _done(False, BOUND, plan, _text(_day(on)), None, row)
    return _done(True, MOVED, updated, _text(_day(on)), found["to"], row)


def _answer(reason: str, to: str | None, weekday: str | None = None) -> dict:
    return {"reason_code": reason, "to": to, "day_of_week": weekday}


def _done(changed: bool, reason: str, plan, origin, landed, row) -> dict:
    return {
        "ok": isinstance(plan, dict),
        "changed": changed,
        "reason_code": reason,
        "plan": plan,
        "from": origin,
        "to": landed,
        "row": row,
    }


def _row(session: dict | None) -> dict | None:
    """The miss. No time and no mark."""
    if not isinstance(session, dict):
        return None
    template_id = session.get("template_id")
    if not isinstance(template_id, str) or not template_id.strip():
        return None
    return {
        "template_id": template_id.strip(),
        "missed": True,
        "numbers": [],
        "text": "",
    }


def _sessions(plan: object) -> list[dict]:
    if not isinstance(plan, dict):
        return []
    raw = plan.get("sessions")
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict)]


def _on(plan: object, day: date | None) -> dict | None:
    if day is None:
        return None
    text = day.isoformat()
    for session in _sessions(plan):
        if session.get("date") == text:
            return session
    return None


def _day(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 10:
            try:
                return date.fromisoformat(text[:10])
            except ValueError:
                return None
    return None


def _text(day: date | None) -> str | None:
    return None if day is None else day.isoformat()


def _codes(session: dict) -> list:
    codes = session.get("reason_codes")
    return codes if isinstance(codes, list) else []


def _locked(session: dict) -> bool:
    return LOCK_REASON in _codes(session)


def _smaller(session: dict) -> bool:
    if SMALLER_RACE in _codes(session):
        return True
    return smaller_race_meters(session.get("template_id")) is not None


def _race(session: dict, plan: object) -> bool:
    if session.get("template_id") == _RACE:
        return True
    day = session.get("date")
    if not isinstance(day, str) or not isinstance(plan, dict):
        return False
    if plan.get("goal_date") == day:
        return True
    races = plan.get("coach_race_dates")
    return isinstance(races, (list, tuple, set)) and day in races


def _quality(session: dict) -> bool:
    """Tuesday and Thursday work. Easy, long, and the race stay put."""
    if session.get("day_of_week") not in _QUALITY:
        return False
    template_id = session.get("template_id")
    if not isinstance(template_id, str) or not template_id or template_id.startswith("aer_"):
        return False
    if template_id == _RACE or _smaller(session):
        return False
    return True


def _hard(session: dict) -> bool:
    """A quality session. Easy runs, the long run, and races are not hard."""
    template_id = session.get("template_id")
    if not isinstance(template_id, str) or template_id.startswith("aer_") or template_id == _RACE:
        return False
    if _smaller(session):
        return False
    return True


def _span(session: dict) -> list[date] | None:
    opened = _day(session.get("date"))
    weekday = session.get("day_of_week")
    if opened is None or weekday not in _WEEK:
        return None
    sunday = opened - timedelta(days=_WEEK.index(weekday))
    return [sunday + timedelta(days=index) for index in range(7)]


def _by_date(plan: object) -> dict[str, dict]:
    found = {}
    for session in _sessions(plan):
        day = session.get("date")
        if isinstance(day, str) and day not in found:
            found[day] = session
    return found


def _race_dates(plan: object) -> set[str]:
    found: set[str] = set()
    if not isinstance(plan, dict):
        return found
    goal = plan.get("goal_date")
    if isinstance(goal, str):
        found.add(goal)
    races = plan.get("coach_race_dates")
    if isinstance(races, (list, tuple, set)):
        found.update(day for day in races if isinstance(day, str))
    for session in _sessions(plan):
        if session.get("template_id") == _RACE and isinstance(session.get("date"), str):
            found.add(session["date"])
    return found


def _smaller_dates(plan: object) -> set[str]:
    found: set[str] = set()
    if isinstance(plan, dict):
        raw = plan.get("races")
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict) and isinstance(item.get("date"), str):
                    found.add(item["date"])
    for session in _sessions(plan):
        if _smaller(session) and isinstance(session.get("date"), str):
            found.add(session["date"])
    return found


def _landing(plan: object, session: dict) -> dict:
    span = _span(session)
    opened = _day(session.get("date"))
    if span is None or opened is None:
        return _answer(BOUND, None)
    occupied = _by_date(plan)
    hard = []
    for item in _sessions(plan):
        if item.get("date") == session.get("date") or item.get("week_number") != session.get("week_number"):
            continue
        day = _day(item.get("date"))
        if day is not None and _hard(item):
            hard.append(day)
    blocked = None
    races = _race_dates(plan)
    smaller = _smaller_dates(plan)
    goal = _day(plan.get("goal_date")) if isinstance(plan, dict) else None
    for index, day in enumerate(span):
        if day <= opened or any(day < item for item in hard):
            continue
        if goal is not None and day > goal:
            continue
        text = day.isoformat()
        sitting = occupied.get(text)
        if sitting is not None:
            if _locked(sitting):
                blocked = blocked or ADAPT_LOCKED_DAY
            elif _smaller(sitting) or text in smaller:
                blocked = blocked or SMALLER_RACE
            elif _race(sitting, plan) or text in races:
                blocked = blocked or ADAPT_RACE_DAY
            continue
        if text in smaller:
            blocked = blocked or SMALLER_RACE
            continue
        if text in races:
            blocked = blocked or ADAPT_RACE_DAY
            continue
        return _answer(MOVED, text, _WEEK[index])
    return _answer(blocked or BOUND, None)


def _place(plan: dict, session: dict | None, landed: str, weekday: str | None) -> dict | None:
    if not isinstance(session, dict) or weekday not in _WEEK:
        return None
    try:
        row = copy_session(session)
    except (ValueError, KeyError, TypeError):
        return None
    codes = list(row["reason_codes"])
    if MOVED not in codes:
        codes.append(MOVED)
    moved = {
        "week_number": row["week_number"],
        "day_of_week": weekday,
        "date": landed,
        "template_id": row["template_id"],
        "reason_codes": codes,
        "target_outcome": row["target_outcome"],
    }
    updated = copy.deepcopy(plan)
    sessions = []
    hit = False
    for item in updated.get("sessions") or []:
        if isinstance(item, dict) and item.get("date") == session.get("date"):
            sessions.append(moved)
            hit = True
        else:
            sessions.append(item)
    if not hit:
        return None
    sessions.sort(key=lambda item: _order(item))
    updated["sessions"] = sessions
    return updated


def _order(session: object) -> tuple:
    if not isinstance(session, dict):
        return (10**9, 7)
    week = session.get("week_number")
    if isinstance(week, bool) or not isinstance(week, int):
        week = 10**9
    weekday = session.get("day_of_week")
    index = _WEEK.index(weekday) if weekday in _WEEK else 7
    return (week, index)


def _scored(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _SCORE):
            return True
        return any(_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_scored(item) for item in value)
    return False
