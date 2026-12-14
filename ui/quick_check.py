# quick_check.py — one answer for today. Rules only.

"""One answer settles today. The caller's plan stays as written.

Legs and sleep take one rung, the step ui.ease already uses. Sick offers
the missed-session move and does not run it. Fine holds the session.
Quality days only. A race day and a coach-locked day stay. No mark.
No score.
"""

from __future__ import annotations

import copy
import re
from datetime import date, datetime

from engines.season import (
    LOCK_REASON,
    SMALLER_RACE,
    check_season,
    copy_session,
    smaller_race_meters,
    target_outcome,
)
from services.missed import MOVED, hard_day, landing_day
from ui.ease import BOUND as EASE_BOUND
from ui.ease import EASED, fixed_step, read_ease

# Pages 44–46 are not in the repo. rungs is the one step ui.ease takes.
# days is 0: the 21-day window is not used. Sick offers the move.
CHANGES = {
    "legs": {"rungs": 1, "days": 0, "offer_move": False, "reason_code": "quick_check_legs"},
    "sleep": {"rungs": 1, "days": 0, "offer_move": False, "reason_code": "quick_check_sleep"},
    "sick": {"rungs": 0, "days": 0, "offer_move": True, "reason_code": "quick_check_sick"},
    "fine": {"rungs": 0, "days": 0, "offer_move": False, "reason_code": "quick_check_fine"},
}

REFUSED = "quick_check_refused"
_RACE = "rr_800_r0_x1"
_GOAL = re.compile(r"(\d+:[0-5]\d(?:\.\d+)?)")
_SCORE = ("score", "probability", "readiness", "readiness_score")
_LEAK = _SCORE + ("mark", "session_undo", "hard_day_noted")
_TEXT = ("score", "probability", "readiness")


def save_check(plan: object, today: object, answer: object, typed_dates: object = None) -> dict:
    """The answer's fixed change for today. The caller's plan is not edited."""
    row = _rule(answer)
    session, day = _open(plan, today)
    if row is None or session is None or not _open_day(plan, session, day):
        return _refused(day)
    if row["rungs"] == 1:
        eased = today_ease(plan, today, typed_dates)
        stepped = eased.get("template_id")
        prior = eased.get("from_template")
        if eased.get("changed") is not True or not isinstance(stepped, str) or stepped == prior:
            return _refused(day)
        return _emit(
            {
                "ok": True,
                "changed": True,
                "reason_code": row["reason_code"],
                "date": day,
                "template_id": stepped,
                "from_template": prior,
                "offer": None,
            }
        )
    template = _template(session)
    if row["offer_move"] is True:
        offer = _offer(plan, today)
        if offer is None or template is None:
            return _refused(day)
        return _emit(
            {
                "ok": True,
                "changed": True,
                "reason_code": row["reason_code"],
                "date": day,
                "template_id": template,
                "from_template": template,
                "offer": offer,
            }
        )
    if template is None:
        return _refused(day)
    return _emit(
        {
            "ok": True,
            "changed": False,
            "reason_code": row["reason_code"],
            "date": day,
            "template_id": template,
            "from_template": template,
            "offer": None,
        }
    )


def today_ease(plan: object, today: object, typed_dates: object = None) -> dict:
    """One rung easier, today only, when the season still checks out.

    The caller's plan is not edited. A race, a lock, a typed result, and a
    day that is not a quality day stay as written.
    """
    session, day = _open(plan, today)
    if session is None or not _open_day(plan, session, day) or _typed(day, typed_dates):
        return _ease_bound(day)
    _kept, already = read_ease(session.get("template_id"), session)
    if already:
        return _ease_bound(day)
    stepped = fixed_step(session.get("template_id"))
    goal = _goal(plan) if isinstance(plan, dict) else None
    prior = _template(session)
    if stepped is None or goal is None or prior is None or not _fits(plan, session, stepped, goal):
        return _ease_bound(day)
    return {
        "ok": True,
        "changed": True,
        "reason_code": EASED,
        "date": day,
        "template_id": stepped,
        "from_template": prior,
    }


def _rule(answer: object) -> dict | None:
    """The table row. Anything else is refused, and the text is not kept."""
    if not isinstance(answer, str):
        return None
    row = CHANGES.get(answer.strip().lower())
    if not isinstance(row, dict):
        return None
    if row.get("days") != 0 or row.get("rungs") not in (0, 1):
        return None
    if row.get("offer_move") not in (True, False):
        return None
    if row.get("rungs") == 1 and row.get("offer_move") is True:
        return None
    reason = row.get("reason_code")
    if not isinstance(reason, str) or not reason.startswith("quick_check_"):
        return None
    return row


def _refused(day: str | None) -> dict:
    return {
        "ok": True,
        "changed": False,
        "reason_code": REFUSED,
        "date": day,
        "template_id": None,
        "from_template": None,
        "offer": None,
    }


def _ease_bound(day: str | None) -> dict:
    return {
        "ok": True,
        "changed": False,
        "reason_code": EASE_BOUND,
        "date": day,
        "template_id": None,
        "from_template": None,
    }


def _emit(result: dict) -> dict:
    """Drop the change when a score key or score word would leave with it."""
    if _keyed(result, _LEAK) or _banned_text(result):
        day = result.get("date")
        return _refused(day if isinstance(day, str) else None)
    return result


def _offer(plan: object, today: object) -> dict | None:
    """The landing the move rules would use. The plan is not edited."""
    found = landing_day(plan, today)
    if not isinstance(found, dict) or found.get("reason_code") != MOVED:
        return None
    landed = found.get("to")
    weekday = found.get("day_of_week")
    opened = _text(_day(today))
    if not isinstance(landed, str) or not isinstance(weekday, str) or landed == opened:
        return None
    return {"reason_code": MOVED, "to": landed, "day_of_week": weekday}


def _open(plan: object, today: object) -> tuple[dict | None, str | None]:
    day = _day(today)
    if day is None:
        return None, None
    text = day.isoformat()
    if not isinstance(plan, dict):
        return None, text
    raw = plan.get("sessions")
    if not isinstance(raw, list):
        return None, text
    for item in raw:
        if isinstance(item, dict) and item.get("date") == text:
            return item, text
    return None, text


def _open_day(plan: object, session: dict, day: str | None) -> bool:
    """A quality day that is not a race and not a coach lock."""
    if day is None or _keyed(plan, _SCORE) or not hard_day(plan, day):
        return False
    if _locked(session) or _race_day(plan, session):
        return False
    return True


def _fits(plan: dict, session: dict, stepped: str, goal: str) -> bool:
    """True when today's one rung still passes the season checks."""
    try:
        outcome = target_outcome(stepped, goal)
    except (ValueError, KeyError, TypeError):
        return False
    updated = copy.deepcopy(plan)
    raw = updated.get("sessions")
    if not isinstance(raw, list):
        return False
    sessions = []
    hit = False
    for item in raw:
        if not isinstance(item, dict) or item.get("date") != session.get("date"):
            sessions.append(item)
            continue
        try:
            row = copy_session(item)
        except (ValueError, KeyError, TypeError):
            return False
        codes = list(row["reason_codes"])
        if EASED not in codes:
            codes.append(EASED)
        sessions.append(
            {
                "week_number": row["week_number"],
                "day_of_week": row["day_of_week"],
                "date": row["date"],
                "template_id": stepped,
                "reason_codes": codes,
                "target_outcome": outcome,
            }
        )
        hit = True
    if not hit:
        return False
    updated["sessions"] = sessions
    if _keyed(updated, _SCORE):
        return False
    try:
        check_season(updated)
    except (ValueError, KeyError, TypeError):
        return False
    return True


def _goal(plan: dict) -> str | None:
    raw = plan.get("sessions")
    if not isinstance(raw, list):
        return None
    for session in raw:
        if not isinstance(session, dict) or session.get("template_id") != _RACE:
            continue
        text = session.get("target_outcome")
        if not isinstance(text, str):
            continue
        match = _GOAL.search(text)
        if match is not None:
            return match.group(1)
    return None


def _template(session: dict) -> str | None:
    template_id = session.get("template_id")
    if not isinstance(template_id, str):
        return None
    text = template_id.strip()
    return text or None


def _locked(session: dict) -> bool:
    return LOCK_REASON in _codes(session)


def _race_day(plan: object, session: dict) -> bool:
    template_id = session.get("template_id")
    if template_id == _RACE or smaller_race_meters(template_id) is not None:
        return True
    if SMALLER_RACE in _codes(session):
        return True
    day = session.get("date")
    if not isinstance(day, str) or not isinstance(plan, dict):
        return False
    if plan.get("goal_date") == day:
        return True
    races = plan.get("coach_race_dates")
    if isinstance(races, (list, tuple, set)) and day in races:
        return True
    rows = plan.get("races")
    if isinstance(rows, list):
        for item in rows:
            if isinstance(item, dict) and item.get("date") == day:
                return True
    return False


def _codes(session: dict) -> list:
    codes = session.get("reason_codes")
    return codes if isinstance(codes, list) else []


def _typed(day: str | None, typed_dates: object) -> bool:
    return day is not None and day in _dates(typed_dates)


def _dates(value: object) -> set[str]:
    if isinstance(value, str):
        day = _day(value)
        return {day.isoformat()} if day is not None else set()
    if not isinstance(value, (list, tuple, set)):
        return set()
    found = set()
    for item in value:
        day = _day(item)
        if day is not None:
            found.add(day.isoformat())
    return found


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


def _keyed(value: object, keys: tuple[str, ...]) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in keys):
            return True
        return any(_keyed(item, keys) for item in value.values())
    if isinstance(value, list):
        return any(_keyed(item, keys) for item in value)
    return False


def _banned_text(value: object) -> bool:
    if isinstance(value, str):
        lowered = value.lower()
        return any(word in lowered for word in _TEXT)
    if isinstance(value, dict):
        return any(_banned_text(item) for item in value.values()) or any(
            _banned_text(key) for key in value
        )
    if isinstance(value, list):
        return any(_banned_text(item) for item in value)
    return False
