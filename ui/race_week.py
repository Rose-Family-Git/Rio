# race_week.py — the goal-race checklist on Today. Rules only.

"""The card is the goal 800, from seven days before through race day.

A smaller race is not listed. That list is NF-13. The plan key is
`race_checklist`: the goal date, the ticks, and the start time once the
athlete knows it. Morning rows use the same minutes as the race warm-up.
Until a start time is stored they say how many minutes before the start.
After that they say the clock time.

Nothing here calls a model. Nothing here writes a score, a probability,
or a readiness value. The ontology version is unchanged: this is not a
template, a constraint, or a weight.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from ui.settings import format_date

WINDOW_DAYS = 7
HEADING = "Race week"
EVENT = "Goal 800"
START_HINT = "Add the start time to see clock times."

# Stable order. A tick is stored in this order, not the order it was clicked.
ITEMS = (
    {"id": "confirm", "group": "prep", "label": "Confirm you are entered in the 800", "minutes_before": None},
    {"id": "travel", "group": "prep", "label": "Check how you will get there, and when", "minutes_before": None},
    {"id": "kit", "group": "prep", "label": "Lay out spikes, kit, and bib", "minutes_before": None},
    {"id": "meal", "group": "prep", "label": "Plan the meal before the race", "minutes_before": None},
    {"id": "night", "group": "prep", "label": "Set an early night the day before", "minutes_before": None},
    {"id": "jog", "group": "morning", "label": "Easy jog", "minutes_before": 45},
    {"id": "drills", "group": "morning", "label": "Drills", "minutes_before": 30},
    {"id": "strides", "group": "morning", "label": "Strides", "minutes_before": 20},
    {"id": "spikes", "group": "morning", "label": "Spikes on", "minutes_before": 12},
    {"id": "line", "group": "morning", "label": "Walk to the line", "minutes_before": 5},
)
GROUPS = (
    ("prep", "This week"),
    ("morning", "Race morning"),
)
ITEM_IDS = tuple(item["id"] for item in ITEMS)
MORNING_MINUTES = tuple(item["minutes_before"] for item in ITEMS if item["minutes_before"] is not None)

REASON_CODES = (
    "race_checklist_goal",
    "race_checklist_window",
    "race_checklist_before",
    "race_checklist_after",
    "race_checklist_clock",
    "race_checklist_clock_waiting",
    "race_checklist_ticked",
    "race_checklist_unticked",
    "race_checklist_start",
    "race_checklist_start_cleared",
    "race_checklist_closed",
    "race_checklist_unknown",
    "race_checklist_refused",
)

_SCORE = ("score", "probability", "readiness", "readiness_score")
_CLOCK = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_ACTIONS = ("id", "ticked", "start_time")


def _scored(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _SCORE):
            return True
        return any(_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_scored(item) for item in value)
    return False


def _day(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if type(value) is date:
        return value
    if isinstance(value, str):
        text = value.strip()
        if len(text) != 10:
            return None
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    return None


def _clock(value: object) -> str | None:
    """HH:MM, or None when the text is not a time of day."""
    if not isinstance(value, str):
        return None
    match = _CLOCK.fullmatch(value.strip())
    if match is None:
        return None
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def _subtract(start: str, minutes: int) -> str:
    hour, minute = (int(part) for part in start.split(":"))
    moment = datetime(2000, 1, 2, hour, minute) - timedelta(minutes=minutes)
    return f"{moment.hour:02d}:{moment.minute:02d}"


def _when(minutes: object, start: str | None) -> str | None:
    if not isinstance(minutes, int) or isinstance(minutes, bool):
        return None
    if start is None:
        return f"{minutes} min before"
    return _subtract(start, minutes)


def _label(offset: int) -> str:
    if offset == 0:
        return "Race day"
    if offset == -1:
        return "1 day to the race"
    if offset == 1:
        return "The day after the race"
    if offset < 0:
        return f"{-offset} days to the race"
    return f"{offset} days after the race"


def _clean(stored: object, goal_iso: str) -> dict:
    """Ticks and a start time for this goal date. Another date starts empty."""
    ticks: list[str] = []
    start = None
    if isinstance(stored, dict) and stored.get("goal_date") == goal_iso and not _scored(stored):
        raw = stored.get("ticks")
        chosen = {item for item in raw if isinstance(item, str)} if isinstance(raw, list) else set()
        ticks = [item_id for item_id in ITEM_IDS if item_id in chosen]
        start = _clock(stored.get("start_time"))
    cleaned = {"goal_date": goal_iso, "ticks": ticks}
    if start is not None:
        cleaned["start_time"] = start
    return cleaned


def race_week_view(today: object, goal: object, stored: object, date_format: str = "iso") -> dict | None:
    """The Today card, or None when there is no goal date.

    Visible from D−7 through D0. Hidden the day after, and before D−7.
    `stored` is the plan's `race_checklist`. A list of smaller races is not
    an argument: this card is the goal race only.
    """
    goal_day = _day(goal)
    today_day = _day(today)
    if goal_day is None or today_day is None:
        return None
    offset = (today_day - goal_day).days
    visible = -WINDOW_DAYS <= offset <= 0
    cleaned = _clean(stored, goal_day.isoformat())
    start = cleaned.get("start_time")
    if not isinstance(start, str):
        start = None
    codes = ["race_checklist_goal"]
    if offset < -WINDOW_DAYS:
        codes.append("race_checklist_before")
    elif offset > 0:
        codes.append("race_checklist_after")
    else:
        codes.append("race_checklist_window")
        codes.append("race_checklist_clock" if start else "race_checklist_clock_waiting")
    items = []
    if visible:
        ticked = set(cleaned["ticks"])
        for item in ITEMS:
            minutes = item["minutes_before"]
            items.append(
                {
                    "id": item["id"],
                    "group": item["group"],
                    "label": item["label"],
                    "ticked": item["id"] in ticked,
                    "when": _when(minutes, start),
                    "minutes_before": minutes,
                }
            )
    return {
        "visible": visible,
        "heading": HEADING,
        "event": EVENT,
        "goal_date": goal_day.isoformat(),
        "shown_date": format_date(goal_day, date_format if isinstance(date_format, str) else "iso"),
        "offset": offset,
        "label": _label(offset),
        "start_time": start if visible else None,
        "start_hint": START_HINT if visible and start is None else "",
        "reason_codes": codes,
        "groups": [{"id": group_id, "title": title} for group_id, title in GROUPS],
        "items": items,
    }


def _fail(reason_code: str, detail: str, plan: object, view: dict | None) -> dict:
    return {
        "ok": False,
        "changed": False,
        "reason_code": reason_code,
        "detail": detail,
        "plan": plan,
        "view": view,
    }


def _done(reason_code: str, plan: dict, view: dict, changed: bool) -> dict:
    return {
        "ok": True,
        "changed": changed,
        "reason_code": reason_code,
        "detail": "",
        "plan": plan,
        "view": view,
    }


def apply_race_checklist(plan: object, goal: object, today: object, payload: object) -> dict:
    """Tick one item, or store the start time. The caller's plan is not edited.

    One action per call. A score is refused. Outside D−7 through D0 nothing
    is stored. The returned plan is a shallow copy with `race_checklist` set
    when something changed.
    """
    view = race_week_view(today, goal, plan.get("race_checklist") if isinstance(plan, dict) else None)
    if not isinstance(payload, dict) or _scored(payload):
        return _fail("race_checklist_refused", "A plan with a score is rejected.", plan, view)
    rest = {key: value for key, value in payload.items() if key in _ACTIONS}
    has_start = "start_time" in rest
    has_tick = "id" in rest or "ticked" in rest
    if has_start == has_tick or (has_tick and ("id" not in rest or "ticked" not in rest)):
        return _fail("race_checklist_refused", "Tick one item, or send a start time.", plan, view)
    goal_day = _day(goal)
    today_day = _day(today)
    if goal_day is None or today_day is None or not isinstance(plan, dict):
        return _fail("race_checklist_refused", "Tick one item, or send a start time.", plan, view)
    if has_start:
        parsed = rest.get("start_time")
        if not isinstance(parsed, str):
            return _fail("race_checklist_refused", "Enter a start time as HH:MM.", plan, view)
        text = parsed.strip()
        if text == "":
            start = None
            reason = "race_checklist_start_cleared"
        else:
            start = _clock(text)
            if start is None:
                return _fail("race_checklist_refused", "Enter a start time as HH:MM.", plan, view)
            reason = "race_checklist_start"
        item_id = None
        ticked = None
    else:
        item_id = rest.get("id")
        ticked = rest.get("ticked")
        if not isinstance(item_id, str) or type(ticked) is not bool:
            return _fail("race_checklist_refused", "Tick one item, or send a start time.", plan, view)
        reason = "race_checklist_ticked" if ticked else "race_checklist_unticked"
    offset = (today_day - goal_day).days
    if not -WINDOW_DAYS <= offset <= 0:
        return _fail("race_checklist_closed", "The race-week list is not on today.", plan, view)
    if item_id is not None and item_id not in ITEM_IDS:
        return _fail("race_checklist_unknown", "That item is not on the race-week list.", plan, view)
    cleaned = _clean(plan.get("race_checklist"), goal_day.isoformat())
    if item_id is not None:
        chosen = [tick for tick in cleaned["ticks"] if tick != item_id]
        if ticked:
            chosen.append(item_id)
        cleaned["ticks"] = [tick for tick in ITEM_IDS if tick in set(chosen)]
    else:
        if start is None:
            cleaned.pop("start_time", None)
        else:
            cleaned["start_time"] = start
    raw = plan.get("race_checklist")
    changed = raw != cleaned
    updated = plan
    if changed:
        updated = dict(plan)
        updated["race_checklist"] = cleaned
    shown = race_week_view(today_day, goal_day, cleaned)
    return _done(reason, updated, shown if isinstance(shown, dict) else {}, changed)
