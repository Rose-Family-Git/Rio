# intervals_season.py — the open season's sessions and reference 800.

"""Read-only. The backfill and the webhook pass these into import_activities.

This is the same pair the Strava recent sync already uses: planned
sessions from the open plan, and the profile mark plus committed 800s
that reference_800 reads. Classification also reads the season goal,
start, goal date, and the pace in use. A missing season returns no
sessions and no athlete, and the hub row is still stored.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from ui.season_efforts import pace_kwargs_for


def season_pair(directory, store, user_id: str, today: object = None) -> tuple[list | None, dict | None]:
    """Planned sessions, and the athlete fields classification reads.

    (None, None) means there is nothing to match or classify against.
    The plan is not written.
    """
    if not isinstance(user_id, str) or not user_id.strip():
        return None, None
    on = _today(today)
    rows = _rows(directory, store, user_id.strip())
    if not rows:
        return None, None
    chosen = _open_row(rows, on)
    if chosen is None:
        return None, None
    sessions = _sessions(chosen.get("plan"))
    athlete = _athlete(chosen, on)
    return (sessions or None), athlete


def athlete_on(athlete: object, on: object) -> dict | None:
    """Copy the season athlete and set the pace in use for this date."""
    if not isinstance(athlete, dict):
        return None
    who = dict(athlete)
    pace = _pace_in_use_seconds(who, on)
    if pace is not None:
        who["pace_in_use_seconds"] = pace
    return who


def _rows(directory, store, user_id: str) -> list:
    plans = getattr(directory, "plans", None)
    if isinstance(plans, dict):
        found = plans.get(user_id)
        if isinstance(found, list):
            return [row for row in found if isinstance(row, dict)]
        return []
    tables = getattr(store, "tables", None)
    if isinstance(tables, dict):
        found = tables.get("plans")
        if not isinstance(found, list):
            return []
        return _owned(found, user_id)
    if not callable(getattr(store, "table", None)):
        return []
    try:
        result = (
            store.table("plans")
            .select("user_id,current_time,start_date,goal_time,goal_date,plan,actuals")
            .eq("user_id", user_id)
            .execute()
        )
    except Exception:
        return []
    data = getattr(result, "data", None)
    if not isinstance(data, list):
        return []
    return _owned(data, user_id)


def _owned(rows: list, user_id: str) -> list:
    found = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        owner = row.get("user_id")
        if isinstance(owner, str) and owner and owner != user_id:
            continue
        found.append(row)
    return found


def _open_row(rows: list, today: date) -> dict | None:
    chosen = None
    for row in rows:
        goal = _day(row.get("goal_date"))
        plan = row.get("plan")
        if goal is None or goal < today or not isinstance(plan, dict):
            continue
        chosen = row
    return chosen


def _sessions(plan: object) -> list:
    if not isinstance(plan, dict):
        return []
    raw = plan.get("sessions")
    if not isinstance(raw, list):
        return []
    found = []
    for session in raw:
        if not isinstance(session, dict):
            continue
        found.append({"date": session.get("date"), "template_id": session.get("template_id")})
    return found


def _athlete(row: dict, on: date) -> dict | None:
    """Profile mark, committed 800s, and the season fields classification reads."""
    athlete: dict = {}
    mark = row.get("current_time")
    if isinstance(mark, str) and mark.strip():
        athlete["profile_mark"] = mark.strip()
    efforts = _efforts(row.get("actuals"))
    if efforts:
        athlete["efforts"] = efforts
    goal = row.get("goal_time")
    if isinstance(goal, str) and goal.strip():
        athlete["goal_mark"] = goal.strip()
    start = row.get("start_date")
    if isinstance(start, str) and start.strip():
        athlete["start_date"] = start.strip()[:10]
    goal_date = row.get("goal_date")
    if isinstance(goal_date, str) and goal_date.strip():
        athlete["goal_date"] = goal_date.strip()[:10]
    stored_pace = row.get("pace_in_use_seconds")
    if stored_pace not in (None, ""):
        athlete["pace_in_use_seconds"] = stored_pace
    else:
        pace = _pace_in_use_seconds(athlete, on)
        if pace is not None:
            athlete["pace_in_use_seconds"] = pace
    if not athlete.get("profile_mark") and not athlete.get("efforts"):
        return None
    return athlete


def _pace_in_use_seconds(athlete: dict, on: object) -> Decimal | None:
    start_mark = athlete.get("profile_mark") or athlete.get("current_mark")
    goal_mark = athlete.get("goal_mark") or athlete.get("goal_time")
    start = athlete.get("start_date") or athlete.get("start")
    goal_date = athlete.get("goal_date")
    if not start_mark or not goal_mark or not start or not goal_date:
        return None
    found = pace_kwargs_for(
        start_mark=start_mark,
        goal_mark=goal_mark,
        start=start,
        goal_date=goal_date,
        on=on,
        efforts=athlete.get("efforts"),
    )
    pace = found.get("pace_in_use_seconds")
    if isinstance(pace, Decimal):
        return pace
    return None


def _efforts(actuals: object) -> list:
    if not isinstance(actuals, dict):
        return []
    found = []
    for day, item in actuals.items():
        if not isinstance(day, str) or not isinstance(item, dict) or item.get("unconfirmed") is True:
            continue
        if item.get("meters") != 800 and item.get("template_id") != "rr_800_r0_x1":
            continue
        numbers = item.get("numbers")
        if not isinstance(numbers, list) or not numbers:
            continue
        seconds = numbers[0]
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or float(seconds) <= 0:
            continue
        kind = item.get("kind") if isinstance(item.get("kind"), str) else "race"
        effort = {
            "on": day[:10],
            "seconds": seconds,
            "distance_m": 800,
            "kind": "race" if item.get("committed") is True or kind == "race" else kind,
            "source": "rio",
        }
        if item.get("committed") is True or kind == "race":
            effort["committed"] = True
            effort["kind"] = "race"
        found.append(effort)
    return found


def _today(value: object) -> date:
    if type(value) is date:
        return value
    if isinstance(value, datetime):
        return value.date()
    return date.today()


def _day(value: object) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    text = value[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None
