# ease.py — one tap eases the next same-family session. Rules only.

"""One tap steps exactly the next same-family session within 21 days.

The step is one rung, the reverse of the season's harder step. The
tapped session stays. A locked day, a race, a smaller race, and a day
with a typed result are not eased. A second step happens only when
another tap finds a session that can still step. Nothing here writes a
mark. No model. No score.
"""

from __future__ import annotations

import copy
import re
from datetime import date, datetime, timedelta

from engines.pace_config import get_pace_config
from engines.season import (
    LOCK_REASON,
    SMALLER_RACE,
    _HARDER,
    _family_of,
    check_season,
    copy_session,
    smaller_race_meters,
    target_outcome,
)

# The same 21 days as the pace file's flat hold.
WINDOW_DAYS = get_pace_config().flat_hold_days
EASED = "eased_one_step"
BOUND = "ease_bound"
# One rung easier. The season map steps the other way.
FIXED_STEP = {harder: prior for prior, harder in _HARDER.items()}
_RACE = "rr_800_r0_x1"
_GOAL = re.compile(r"(\d+:[0-5]\d(?:\.\d+)?)")
_SCORE = ("score", "probability", "readiness", "readiness_score")


def fixed_step(template_id: object) -> str | None:
    """The easier template, or None when this id is already the low rung."""
    if not isinstance(template_id, str):
        return None
    return FIXED_STEP.get(template_id.strip())


def read_ease(template_id: object, ease: object) -> tuple[str, bool]:
    """The template workout_times should clock, and whether ease applied.

    True applies the fixed step. A reason list that already names the
    ease keeps this id, so a stored step is not stepped again.
    """
    text = template_id.strip() if isinstance(template_id, str) else ""
    if ease is True:
        stepped = fixed_step(text)
        if stepped is None:
            return text, False
        return stepped, True
    codes = ease.get("reason_codes") if isinstance(ease, dict) else ease
    if isinstance(codes, (list, tuple)) and EASED in codes:
        return text, True
    return text, False


def ease_target(plan: object, on: object, typed_dates: object = None) -> dict:
    """The one session a tap would ease. The plan is not edited."""
    session = _on(plan, _day(on))
    if session is None:
        return _bound()
    family = _family(session.get("template_id"))
    if family is None:
        return _bound()
    opened = _day(session.get("date"))
    if opened is None:
        return _bound()
    typed = _dates(typed_dates)
    nxt = _next(plan, opened, family)
    if nxt is None:
        return _bound()
    if _blocked(nxt):
        return _bound()
    if isinstance(nxt.get("date"), str) and nxt["date"] in typed:
        return _bound()
    stepped = fixed_step(nxt.get("template_id"))
    if stepped is None or _week_has(plan, nxt, stepped):
        return _bound()
    return {
        "reason_code": EASED,
        "date": nxt["date"],
        "template_id": stepped,
        "from_template": nxt["template_id"],
    }


def ease_next(plan: object, on: object, typed_dates: object = None) -> dict:
    """Apply one tap when the season still checks out.

    The caller's plan is not edited. A tap that cannot ease returns that
    same plan. No mark is written.
    """
    if not isinstance(plan, dict):
        return _done(False, BOUND, plan if isinstance(plan, dict) else None, None, None)
    found = ease_target(plan, on, typed_dates)
    if found["reason_code"] != EASED:
        return _done(False, BOUND, plan, None, None)
    goal = _goal(plan)
    if goal is None:
        return _done(False, BOUND, plan, None, None)
    try:
        outcome = target_outcome(found["template_id"], goal)
    except (ValueError, KeyError, TypeError):
        return _done(False, BOUND, plan, None, None)
    updated = copy.deepcopy(plan)
    sessions = []
    hit = False
    for item in updated.get("sessions") or []:
        if not isinstance(item, dict) or item.get("date") != found["date"]:
            sessions.append(item)
            continue
        try:
            row = copy_session(item)
        except (ValueError, KeyError, TypeError):
            return _done(False, BOUND, plan, None, None)
        codes = list(row["reason_codes"])
        if EASED not in codes:
            codes.append(EASED)
        sessions.append(
            {
                "week_number": row["week_number"],
                "day_of_week": row["day_of_week"],
                "date": row["date"],
                "template_id": found["template_id"],
                "reason_codes": codes,
                "target_outcome": outcome,
            }
        )
        hit = True
    if not hit:
        return _done(False, BOUND, plan, None, None)
    updated["sessions"] = sessions
    if _scored(updated):
        return _done(False, BOUND, plan, None, None)
    try:
        check_season(updated)
    except (ValueError, KeyError, TypeError):
        return _done(False, BOUND, plan, None, None)
    return _done(True, EASED, updated, found["date"], found["template_id"], found["from_template"])


def _done(changed: bool, reason: str, plan, day, template_id, prior=None) -> dict:
    return {
        "ok": True,
        "changed": changed,
        "reason_code": reason,
        "plan": plan,
        "date": day,
        "template_id": template_id,
        "from_template": prior,
    }


def _bound() -> dict:
    return {
        "reason_code": BOUND,
        "date": None,
        "template_id": None,
        "from_template": None,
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


def _family(template_id: object) -> str | None:
    if not isinstance(template_id, str) or not template_id.strip():
        return None
    try:
        return _family_of(template_id.strip())
    except ValueError:
        return None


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


def _blocked(session: dict) -> bool:
    """A lock, the goal race, or a smaller race is not the session a tap eases."""
    codes = session.get("reason_codes")
    if isinstance(codes, list) and (LOCK_REASON in codes or SMALLER_RACE in codes):
        return True
    template_id = session.get("template_id")
    if template_id == _RACE:
        return True
    return smaller_race_meters(template_id) is not None


def _next(plan: object, opened: date, family: str) -> dict | None:
    """The earliest later same-family session inside the window."""
    limit = opened + timedelta(days=WINDOW_DAYS)
    chosen = None
    chosen_day = None
    for session in _sessions(plan):
        if _family(session.get("template_id")) != family:
            continue
        day = _day(session.get("date"))
        if day is None or day <= opened or day > limit:
            continue
        if chosen_day is not None and day >= chosen_day:
            continue
        chosen = session
        chosen_day = day
    return chosen


def _week_has(plan: object, session: dict, template_id: str) -> bool:
    """True when that week already holds the easier template."""
    week = session.get("week_number")
    day = session.get("date")
    for item in _sessions(plan):
        if item.get("week_number") != week or item.get("date") == day:
            continue
        if item.get("template_id") == template_id:
            return True
    return False


def _goal(plan: dict) -> str | None:
    for session in _sessions(plan):
        if session.get("template_id") != _RACE:
            continue
        text = session.get("target_outcome")
        if not isinstance(text, str):
            continue
        match = _GOAL.search(text)
        if match is not None:
            return match.group(1)
    return None


def _scored(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _SCORE):
            return True
        return any(_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_scored(item) for item in value)
    return False
