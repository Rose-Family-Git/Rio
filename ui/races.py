# races.py — smaller races on the stored plan. Rules only.

"""One smaller race replaces one day.

`races` on the plan is the list. `add_race` stores the workout that was on
that day and writes the race in its place. `delete_race` puts that workout
back. `move_race` restores the old day and replaces the new day. No other
day changes. The goal date stays the 800. A smaller race is under 800 m.

An accepted coach main race is seated through the same 800, so taper and
peak follow it. A coach smaller race uses the same replace and restore.
Meet, practice, and travel days are calendar facts and do not change a
session.

Nothing here calls a model. Nothing here writes a score, a probability,
a readiness value, or a mark. The ontology version is unchanged: this is
not a template, a constraint, or a weight.
"""

from __future__ import annotations

import copy
import re
from datetime import date, datetime

from engines.season import (
    CALENDAR_FACT_KINDS,
    SMALLER_RACE,
    check_season,
    copy_session,
    day_is_done,
    _public_facts,
    main_race_follows,
    rebuild_main_race,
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

# Coach events on the plan. These are not the athlete's race-route codes.
COACH_MAIN_FED = "coach_main_fed"
COACH_BOUND = "coach_events_bound"
COACH_SEATED = "coach_smaller_seated"
COACH_RESTORED = "coach_smaller_restored"
COACH_KEPT = "coach_smaller_kept"
COACH_METERS = "coach_race_meters"
COACH_FACT = "coach_fact_noted"
COACH_REFUSED = "coach_event_refused"
COACH_REASON_CODES = (
    COACH_MAIN_FED,
    COACH_BOUND,
    COACH_SEATED,
    COACH_RESTORED,
    COACH_KEPT,
    COACH_METERS,
    COACH_FACT,
    COACH_REFUSED,
    "main_race_inside_taper",
    "main_race_refused",
    "smaller_race_goal",
    "smaller_race_refused",
)
_PRIVATE = ("session_undo", "hard_day_noted", "race_adjust_undo")
_METERS_IN_NAME = re.compile(r"(?<!\d)(\d{1,3})(?:\s*[mM])?(?!\d)")
_FACT_WORD = re.compile(r"^(meet|practice|travel)\b", re.IGNORECASE)
_PRIORITY = (
    COACH_MAIN_FED,
    COACH_RESTORED,
    COACH_SEATED,
    COACH_FACT,
    COACH_KEPT,
    COACH_METERS,
    "main_race_inside_taper",
    "main_race_refused",
    "smaller_race_goal",
    "smaller_race_refused",
)
_DETAIL = {
    COACH_REFUSED: "A plan with a score is rejected.",
    COACH_MAIN_FED: "An accepted main race feeds the season race.",
    COACH_RESTORED: "The day was restored.",
    COACH_SEATED: "A smaller race replaces that day.",
    COACH_KEPT: "That day stays. It is done or it has arrived.",
    COACH_METERS: "A smaller race needs a distance under 800 m.",
    COACH_FACT: "Meet, practice, and travel stay on the calendar.",
    COACH_BOUND: "",
    "main_race_inside_taper": "A main race inside the 15-day taper stays off the plan.",
    "main_race_refused": "That date could not move the taper.",
    "smaller_race_goal": "The goal date stays the 800.",
    "smaller_race_refused": "That day cannot hold a smaller race.",
}

_SCORE = ("score", "probability", "readiness", "readiness_score")
_BANNED = _SCORE + ("mark",)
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


def _banned(value: object) -> bool:
    """True when a coach event carries a score or a mark. Strings are not scanned."""
    if isinstance(value, dict):
        if any(key in value for key in _BANNED):
            return True
        return any(_banned(item) for item in value.values())
    if isinstance(value, list):
        return any(_banned(item) for item in value)
    return False


def _event_day(value: object) -> str | None:
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        text = value.strip()
        if "T" in text:
            text = text.split("T", 1)[0]
        if len(text) > 10:
            text = text[:10]
        return _day(text)
    return None


def _event_id(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or text != value or len(text) > 80:
        return None
    return text


def _event_label(value: object) -> str | None | bool:
    """A stored name, None when it is blank, False when it is refused."""
    if value is None:
        return None
    if not isinstance(value, str):
        return False
    text = value.strip()
    if text == "":
        return None
    if text != value.strip() or len(text) > 80 or any(ord(char) < 32 or ord(char) == 127 for char in text):
        return False
    return text


def _meters_in_name(name: object) -> int | None:
    """The last whole number under 800 m in a coach race name."""
    if not isinstance(name, str):
        return None
    found = None
    for match in _METERS_IN_NAME.finditer(name):
        value = int(match.group(1))
        if 1 <= value < 800:
            found = value
    return found


def _event_meters(row: dict, name: str | None) -> int | None | bool:
    """Meters, None when the name has none, False when an explicit distance is refused."""
    if "meters" in row and row.get("meters") is not None:
        value = row.get("meters")
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value < 800:
            return False
        return value
    return _meters_in_name(name)


def _fact_kind(name: str | None) -> str:
    if isinstance(name, str):
        match = _FACT_WORD.match(name)
        if match is not None:
            return match.group(1).lower()
    return "event"


def _classify(row: object) -> dict | None:
    """One coach event the plan can apply, or None when it stays off the plan."""
    if not isinstance(row, dict):
        return None
    event_id = _event_id(row.get("id"))
    day = _event_day(row.get("event_on") if "event_on" in row else row.get("date"))
    if event_id is None or day is None:
        return None
    name = _event_label(row.get("name")) if "name" in row else None
    if name is False:
        return None
    explicit = row.get("event_kind")
    kind = row.get("kind")
    status = row.get("status")
    main = row.get("is_main") is True or row.get("main") is True
    if isinstance(explicit, str) and explicit in ("main", "smaller", *CALENDAR_FACT_KINDS):
        label = explicit
    elif kind == "race" and main:
        label = "main"
    elif kind == "race":
        label = "smaller"
    elif kind == "event":
        label = _fact_kind(name if isinstance(name, str) else None)
    else:
        return None
    if label == "main":
        named = explicit == "main"
        if status == "accepted" or (status is None and named):
            pass
        else:
            return None
    elif status not in (None, "placed", "accepted"):
        return None
    item = {"id": event_id, "date": day, "label": label, "name": name if isinstance(name, str) else None}
    if label == "smaller":
        meters = _event_meters(row, item["name"])
        item["meters"] = meters
    return item


def _open_day(day: str, today: date, actuals: object, template: object = None) -> bool:
    """True when today is before this date and the day is not done."""
    try:
        when = date.fromisoformat(day)
    except ValueError:
        return False
    if when <= today:
        return False
    return not _day_done(actuals, day, template)


def _day_done(actuals: object, day: str, template: object) -> bool:
    if not isinstance(actuals, dict):
        return False
    row = actuals.get(day)
    if day_is_done(row, template):
        return True
    return day_is_done(row)


def _coach_rows(plan: dict) -> dict[str, dict]:
    found = {}
    for row in _rows(plan):
        event_id = row.get("coach_event_id")
        if isinstance(event_id, str) and event_id:
            found[event_id] = row
    return found


def _stamp(plan: dict, race_id: object, event_id: str) -> None:
    for row in _rows(plan):
        if row.get("id") == race_id:
            row["coach_event_id"] = event_id
            return


def _race_name(name: str | None) -> str | None:
    if not isinstance(name, str) or _NAME.fullmatch(name) is None:
        return None
    return name


def _keep_private(source: dict, updated: dict) -> None:
    for key in _PRIVATE:
        if key in source and key not in updated:
            updated[key] = copy.deepcopy(source[key])


def _primary(effects: list[str]) -> str:
    for code in _PRIORITY:
        if code in effects:
            return code
    return COACH_BOUND


def _coach_result(
    ok: bool,
    changed: bool,
    reason: str,
    plan: object,
    effects: list[str],
    kept: int | None,
    detail: str | None = None,
) -> dict:
    return {
        "ok": ok,
        "changed": changed,
        "reason_code": reason,
        "detail": _DETAIL.get(reason, "") if detail is None else detail,
        "plan": plan,
        "effects": list(effects),
        "kept_through_week": kept,
    }


def apply_coach_events(plan: object, events: object, *, today: object, actuals: object = None) -> dict:
    """Seat stored coach events on a copy of the plan.

    An accepted main race is fed through `rebuild_main_race`, so taper and
    peak follow that date. A smaller race replaces its day. Moving or
    deleting it before the day restores the workout, and only when the day
    is not done. Meet, practice, and travel days are calendar facts.
    The caller's plan is not edited. The same events return the same plan.
    """
    if not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        return _coach_result(False, False, COACH_REFUSED, plan if isinstance(plan, dict) else {}, [], None, "That day is not in this season.")
    if type(today) is not date:
        return _coach_result(False, False, COACH_REFUSED, plan, [], None, "Enter the events.")
    if events is None:
        events = []
    if not isinstance(events, list) or _banned(events):
        detail = "A plan with a score is rejected." if _banned(events) else "Enter the events."
        return _coach_result(False, False, COACH_REFUSED, plan, [], None, detail)
    parsed: list[dict] = []
    for row in events:
        if _banned(row):
            return _coach_result(False, False, COACH_REFUSED, plan, [], None)
        item = _classify(row)
        if item is not None:
            parsed.append(item)
    by_id: dict[str, dict] = {}
    for item in parsed:
        by_id[item["id"]] = item
    ordered = list(by_id.values())
    mains = [item for item in ordered if item["label"] == "main"]
    smaller = [item for item in ordered if item["label"] == "smaller"]
    facts = [item for item in ordered if item["label"] in CALENDAR_FACT_KINDS and isinstance(item.get("name"), str)]
    updated = copy.deepcopy(plan)
    effects: list[str] = []
    changed = False
    kept: int | None = None
    if mains:
        mains.sort(key=lambda item: (item["date"], item["id"]))
        chosen = mains[-1]
        if not main_race_follows(updated, chosen["date"]):
            result = rebuild_main_race(updated, chosen["date"], today=today)
            if result["reason_code"] not in effects:
                effects.append(result["reason_code"])
            if result["ok"] and result["changed"]:
                updated = result["plan"]
                changed = True
                number = result.get("kept_through_week")
                if isinstance(number, int) and not isinstance(number, bool):
                    kept = number
                effects.append(COACH_MAIN_FED)
    desired: dict[str, dict] = {}
    for item in smaller:
        meters = item.get("meters")
        if meters is False or not isinstance(meters, int):
            if COACH_METERS not in effects:
                effects.append(COACH_METERS)
            continue
        desired[item["id"]] = item
    for event_id, row in list(_coach_rows(updated).items()):
        if event_id in desired:
            continue
        template = f"rr_{row.get('meters')}_r0_x1"
        if _open_day(str(row.get("date")), today, actuals, template):
            removed = delete_race(updated, row.get("id"))
            if removed["ok"] and removed["changed"]:
                updated = removed["plan"]
                changed = True
                if COACH_RESTORED not in effects:
                    effects.append(COACH_RESTORED)
            elif not removed["ok"] and removed["reason_code"] not in effects:
                effects.append(removed["reason_code"])
        elif COACH_KEPT not in effects:
            effects.append(COACH_KEPT)
    for event_id, item in desired.items():
        current = _coach_rows(updated).get(event_id)
        name = _race_name(item.get("name"))
        if current is None:
            if not _open_day(item["date"], today, actuals):
                if COACH_KEPT not in effects:
                    effects.append(COACH_KEPT)
                continue
            payload = {"date": item["date"], "meters": item["meters"]}
            if name is not None:
                payload["name"] = name
            added = add_race(updated, payload)
            if added["ok"] and added["changed"] and isinstance(added.get("race"), dict):
                updated = added["plan"]
                _stamp(updated, added["race"].get("id"), event_id)
                changed = True
                if COACH_SEATED not in effects:
                    effects.append(COACH_SEATED)
            elif not added["ok"] and added["reason_code"] not in effects:
                effects.append(added["reason_code"])
            continue
        same_day = current.get("date") == item["date"] and current.get("meters") == item["meters"]
        if same_day:
            if name is not None and current.get("name") != name:
                for row in _rows(updated):
                    if row.get("coach_event_id") == event_id:
                        row["name"] = name
                        changed = True
                        if COACH_SEATED not in effects:
                            effects.append(COACH_SEATED)
            continue
        template = f"rr_{current.get('meters')}_r0_x1"
        if not _open_day(str(current.get("date")), today, actuals, template) or not _open_day(item["date"], today, actuals):
            if COACH_KEPT not in effects:
                effects.append(COACH_KEPT)
            continue
        if current.get("meters") == item["meters"]:
            moved = move_race(updated, current.get("id"), {"date": item["date"]})
            if moved["ok"] and moved["changed"] and isinstance(moved.get("race"), dict):
                updated = moved["plan"]
                _stamp(updated, moved["race"].get("id"), event_id)
                if name is not None:
                    for row in _rows(updated):
                        if row.get("coach_event_id") == event_id:
                            row["name"] = name
                changed = True
                if COACH_RESTORED not in effects:
                    effects.append(COACH_RESTORED)
                if COACH_SEATED not in effects:
                    effects.append(COACH_SEATED)
            elif not moved["ok"] and moved["reason_code"] not in effects:
                effects.append(moved["reason_code"])
            continue
        removed = delete_race(updated, current.get("id"))
        if not removed["ok"] or not removed["changed"]:
            if COACH_KEPT not in effects:
                effects.append(COACH_KEPT)
            continue
        updated = removed["plan"]
        payload = {"date": item["date"], "meters": item["meters"]}
        if name is not None:
            payload["name"] = name
        added = add_race(updated, payload)
        if added["ok"] and added["changed"] and isinstance(added.get("race"), dict):
            updated = added["plan"]
            _stamp(updated, added["race"].get("id"), event_id)
            changed = True
            effects.append(COACH_RESTORED)
            effects.append(COACH_SEATED)
        else:
            changed = True
            if COACH_RESTORED not in effects:
                effects.append(COACH_RESTORED)
    shown = []
    for item in facts:
        shown.append({"id": item["id"], "date": item["date"], "kind": item["label"], "name": item["name"]})
    shown.sort(key=lambda row: (row["date"], row["id"]))
    current_facts = _public_facts(updated.get("calendar_facts"))
    if shown != current_facts:
        if shown:
            updated["calendar_facts"] = shown
        else:
            updated.pop("calendar_facts", None)
        changed = True
        if COACH_FACT not in effects:
            effects.append(COACH_FACT)
    if not changed:
        return _coach_result(True, False, _primary(effects), plan, effects, None)
    _keep_private(plan, updated)
    try:
        check_season(updated)
    except (ValueError, KeyError, TypeError):
        return _coach_result(False, False, COACH_REFUSED, plan, effects, None, "That day cannot hold a smaller race.")
    return _coach_result(True, True, _primary(effects), updated, effects, kept)
