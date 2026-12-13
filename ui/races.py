# races.py — smaller races on the stored plan. Rules only.

"""One smaller race replaces one day.

`races` on the plan is the list. `add_race` stores the workout that was on
that day and writes the race in its place. `delete_race` puts that workout
back. `move_race` restores the old day and replaces the new day. No other
day changes. The goal date stays the 800. A smaller race is under 800 m.

Nothing here calls a model. Nothing here writes a score, a probability,
or a readiness value. The ontology version is unchanged: this is not a
template, a constraint, or a weight.
"""

from __future__ import annotations

import copy
import re
from datetime import date

from engines.season import (
    SMALLER_RACE,
    check_season,
    copy_session,
    smaller_race_meters,
    smaller_race_session,
)

REASON_CODES = (
    SMALLER_RACE,
    "smaller_race_added",
    "smaller_race_moved",
    "smaller_race_deleted",
    "smaller_race_bound",
    "smaller_race_refused",
    "smaller_race_unknown",
    "smaller_race_goal",
)

_SCORE = ("score", "probability", "readiness", "readiness_score")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 '\\-]{0,39}$")
_GOAL_TEMPLATE = "rr_800_r0_x1"


def _scored(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _SCORE):
            return True
        return any(_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_scored(item) for item in value)
    return False


def _fail(reason_code: str, detail: str, plan: object) -> dict:
    return {
        "ok": False,
        "changed": False,
        "reason_code": reason_code,
        "detail": detail,
        "plan": plan,
        "race": None,
    }


def _done(reason_code: str, plan: dict, race: dict | None, changed: bool) -> dict:
    return {
        "ok": True,
        "changed": changed,
        "reason_code": reason_code,
        "detail": "",
        "plan": plan,
        "race": copy.deepcopy(race) if isinstance(race, dict) else None,
    }


def public_race(row: object) -> dict | None:
    """The race row the route returns. The replaced workout stays on the plan."""
    if not isinstance(row, dict):
        return None
    race_id = row.get("id")
    day = row.get("date")
    meters = row.get("meters")
    if not isinstance(race_id, str) or not isinstance(day, str):
        return None
    if isinstance(meters, bool) or not isinstance(meters, int):
        return None
    shown = {"id": race_id, "date": day, "meters": meters}
    name = row.get("name")
    if isinstance(name, str) and name:
        shown["name"] = name
    return shown


def _day(value: object) -> str | None:
    if isinstance(value, str):
        text = value.strip()
        if len(text) != 10:
            return None
        try:
            return date.fromisoformat(text).isoformat()
        except ValueError:
            return None
    return None


def _meters(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value <= 0 or value >= 800:
        return None
    return value


def _name(value: object) -> str | None | bool:
    """A stored name, None when the field is blank, False when it is refused."""
    if value is None:
        return None
    if not isinstance(value, str):
        return False
    text = value.strip()
    if text == "":
        return None
    if _NAME.fullmatch(text) is None:
        return False
    return text


def _sessions(plan: dict) -> list[dict]:
    raw = plan.get("sessions")
    if not isinstance(raw, list):
        return []
    return [session for session in raw if isinstance(session, dict)]


def _on(plan: dict, day: str) -> dict | None:
    for session in _sessions(plan):
        if session.get("date") == day:
            return session
    return None


def _rows(plan: dict) -> list[dict]:
    raw = plan.get("races")
    if not isinstance(raw, list):
        return []
    return [row for row in raw if isinstance(row, dict)]


def _goal(plan: dict) -> str | None:
    text = plan.get("goal_date")
    if isinstance(text, str):
        found = _day(text)
        if found is not None:
            return found
    for session in _sessions(plan):
        if session.get("template_id") == _GOAL_TEMPLATE:
            found = session.get("date")
            if isinstance(found, str):
                return found
    return None


def _next_id(rows: list[dict]) -> str:
    used = {row.get("id") for row in rows}
    number = 1
    while f"r{number}" in used:
        number += 1
    return f"r{number}"


def _replace(plan: dict, day: str, session: dict) -> None:
    sessions = []
    for item in plan["sessions"]:
        if isinstance(item, dict) and item.get("date") == day:
            sessions.append(session)
        else:
            sessions.append(item)
    plan["sessions"] = sessions


def _write_rows(plan: dict, rows: list[dict]) -> None:
    if rows:
        plan["races"] = sorted(rows, key=lambda row: (row["date"], row["id"]))
    else:
        plan.pop("races", None)


def _checked(updated: dict, original: dict) -> dict | None:
    """None when the season still checks out. The refusal uses the original plan."""
    try:
        check_season(updated)
    except (ValueError, KeyError, TypeError):
        return _fail(
            "smaller_race_refused",
            "That day cannot hold a smaller race.",
            original,
        )
    return None


def add_race(plan: object, payload: object) -> dict:
    """Replace one day with a smaller race. The caller's plan is not edited.

    The replaced session is stored on the race row. Every other day stays.
    """
    if _scored(payload):
        return _fail("smaller_race_refused", "A plan with a score is rejected.", plan)
    if not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        return _fail("smaller_race_refused", "That day is not in this season.", plan)
    if not isinstance(payload, dict):
        return _fail("smaller_race_refused", "Enter the day and the distance.", plan)
    day = _day(payload.get("date"))
    meters = _meters(payload.get("meters"))
    name = _name(payload.get("name")) if "name" in payload else None
    if payload.get("meters") is not None and meters is None:
        return _fail("smaller_race_refused", "A smaller race is under 800 m.", plan)
    if day is None or meters is None or name is False:
        detail = "Enter a name of up to 40 characters." if name is False else "Enter the day and the distance."
        return _fail("smaller_race_refused", detail, plan)
    if day == _goal(plan) or (_on(plan, day) or {}).get("template_id") == _GOAL_TEMPLATE:
        return _fail("smaller_race_goal", "The goal date stays the 800.", plan)
    if _on(plan, day) is None:
        return _fail("smaller_race_refused", "That day is not in this season.", plan)
    if any(row.get("date") == day for row in _rows(plan)):
        return _fail("smaller_race_refused", "That day already has a smaller race.", plan)
    updated = copy.deepcopy(plan)
    current = _on(updated, day)
    if current is None:
        return _fail("smaller_race_refused", "That day is not in this season.", plan)
    try:
        displaced = copy_session(current)
        seated = smaller_race_session(current, meters)
    except (KeyError, TypeError, ValueError):
        return _fail("smaller_race_refused", "That day cannot hold a smaller race.", plan)
    race = {
        "id": _next_id(_rows(updated)),
        "date": day,
        "meters": meters,
        "displaced": displaced,
    }
    if isinstance(name, str):
        race["name"] = name
    _replace(updated, day, seated)
    _write_rows(updated, _rows(updated) + [race])
    refused = _checked(updated, plan)
    if refused is not None:
        return refused
    return _done("smaller_race_added", updated, race, True)


def move_race(plan: object, race_id: object, payload: object) -> dict:
    """Move one smaller race onto another day. The caller's plan is not edited.

    The old day gets its workout back. The new day is replaced. Every other
    day stays. The same day changes nothing.
    """
    if _scored(payload):
        return _fail("smaller_race_refused", "A plan with a score is rejected.", plan)
    if not isinstance(race_id, str) or not race_id.strip():
        return _fail("smaller_race_unknown", "That race is not on the plan.", plan)
    if not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        return _fail("smaller_race_refused", "That day is not in this season.", plan)
    if not isinstance(payload, dict):
        return _fail("smaller_race_refused", "Enter the day.", plan)
    day = _day(payload.get("date"))
    if day is None:
        return _fail("smaller_race_refused", "Enter the day.", plan)
    rows = _rows(plan)
    current = next((row for row in rows if row.get("id") == race_id), None)
    if current is None or not isinstance(current.get("displaced"), dict):
        return _fail("smaller_race_unknown", "That race is not on the plan.", plan)
    if current.get("date") == day:
        return _done("smaller_race_bound", plan, current, False)
    if day == _goal(plan) or (_on(plan, day) or {}).get("template_id") == _GOAL_TEMPLATE:
        return _fail("smaller_race_goal", "The goal date stays the 800.", plan)
    if _on(plan, day) is None:
        return _fail("smaller_race_refused", "That day is not in this season.", plan)
    if any(row.get("date") == day and row.get("id") != race_id for row in rows):
        return _fail("smaller_race_refused", "That day already has a smaller race.", plan)
    meters = current.get("meters")
    if smaller_race_meters(f"rr_{meters}_r0_x1") != meters:
        return _fail("smaller_race_refused", "A smaller race is under 800 m.", plan)
    updated = copy.deepcopy(plan)
    held = next(row for row in _rows(updated) if row.get("id") == race_id)
    old = held["date"]
    try:
        restored = copy_session(held["displaced"])
        target = _on(updated, day)
        if target is None:
            raise ValueError("missing day")
        displaced = copy_session(target)
        seated = smaller_race_session(target, meters)
    except (KeyError, TypeError, ValueError):
        return _fail("smaller_race_refused", "That day cannot hold a smaller race.", plan)
    _replace(updated, old, restored)
    moved = {
        "id": held["id"],
        "date": day,
        "meters": meters,
        "displaced": displaced,
    }
    if isinstance(held.get("name"), str) and held["name"]:
        moved["name"] = held["name"]
    _replace(updated, day, seated)
    _write_rows(updated, [row for row in _rows(updated) if row.get("id") != race_id] + [moved])
    refused = _checked(updated, plan)
    if refused is not None:
        return refused
    return _done("smaller_race_moved", updated, moved, True)


def delete_race(plan: object, race_id: object) -> dict:
    """Remove one smaller race and restore its day. The caller's plan is not edited.

    Every other day stays, including any other smaller race.
    """
    if not isinstance(race_id, str) or not race_id.strip():
        return _fail("smaller_race_unknown", "That race is not on the plan.", plan)
    if not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        return _fail("smaller_race_refused", "That day is not in this season.", plan)
    rows = _rows(plan)
    current = next((row for row in rows if row.get("id") == race_id), None)
    if current is None or not isinstance(current.get("displaced"), dict):
        return _fail("smaller_race_unknown", "That race is not on the plan.", plan)
    updated = copy.deepcopy(plan)
    held = next(row for row in _rows(updated) if row.get("id") == race_id)
    try:
        restored = copy_session(held["displaced"])
    except (KeyError, TypeError, ValueError):
        return _fail("smaller_race_refused", "That day cannot hold a smaller race.", plan)
    _replace(updated, held["date"], restored)
    _write_rows(updated, [row for row in _rows(updated) if row.get("id") != race_id])
    refused = _checked(updated, plan)
    if refused is not None:
        return refused
    return _done("smaller_race_deleted", updated, None, True)
