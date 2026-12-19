# season_efforts.py — stored efforts for progress(). Rules only.

"""Gather the season rows progress() already knows how to read.

A rio record counts. A row the runner confirmed counts. An unconfirmed
fill and a Strava-derived row stay out. The list is not a mark.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from engines.activity_source import counts_toward_number, rio_record, unconfirmed_result
from engines.progress import progress


def efforts_from_store(*, actuals: object = None, activities: object = None) -> list[dict]:
    """Efforts already stored on this season. Unconfirmed rows stay out."""
    found: list[dict] = []
    if isinstance(actuals, dict):
        for day, row in actuals.items():
            effort = _from_actual(day, row)
            if effort is not None:
                found.append(effort)
    if isinstance(activities, list):
        for row in activities:
            effort = _from_activity(row)
            if effort is not None:
                found.append(effort)
    return found


def pace_kwargs_for(
    *,
    start_mark: object,
    goal_mark: object,
    start: object,
    goal_date: object,
    on: object,
    actuals: object = None,
    activities: object = None,
    efforts: object = None,
) -> dict:
    """pace_in_use_seconds and anchor_seconds for one date, or {}."""
    rows = efforts if isinstance(efforts, (list, tuple)) else efforts_from_store(
        actuals=actuals,
        activities=activities,
    )
    try:
        found = progress(
            start_mark=start_mark,
            goal_mark=goal_mark,
            start=start,
            goal_date=goal_date,
            on=on,
            efforts=list(rows),
        )
    except (TypeError, ValueError):
        return {}
    pace = found.get("pace_in_use_seconds")
    anchor = found.get("anchor_seconds")
    if not isinstance(pace, Decimal) or not isinstance(anchor, Decimal):
        return {}
    return {"pace_in_use_seconds": pace, "anchor_seconds": anchor}


def _from_actual(day: object, row: object) -> dict | None:
    if not isinstance(day, str) or not isinstance(row, dict):
        return None
    if unconfirmed_result(row) or row.get("missed") is True or row.get("skipped") is True:
        return None
    text = day[:10]
    try:
        date.fromisoformat(text)
    except ValueError:
        return None
    seconds = _first_seconds(row)
    if seconds is None:
        return None
    template = str(row.get("template_id") or "")
    meters = row.get("meters")
    race = row.get("committed") is True or row.get("kind") == "race" or template == "rr_800_r0_x1"
    if race and (meters in (None, 800) or template == "rr_800_r0_x1"):
        return {
            "on": text,
            "seconds": seconds,
            "kind": "race",
            "source": "rio",
            "meters": 800,
            "committed": True,
        }
    if row.get("kind") == "time_trial" and (meters in (None, 800)):
        return {
            "on": text,
            "seconds": seconds,
            "kind": "time_trial",
            "source": "rio",
            "meters": 800,
        }
    kind = "typed_rep" if template and not template.startswith("aer_") else "workout"
    return {
        "on": text,
        "seconds": seconds,
        "kind": kind,
        "source": "rio",
        "meters": meters if isinstance(meters, int) and not isinstance(meters, bool) and meters > 0 else 1,
    }


def _from_activity(row: object) -> dict | None:
    if not isinstance(row, dict) or unconfirmed_result(row):
        return None
    if not counts_toward_number(row) or not rio_record(row):
        return None
    day = row.get("date")
    if not isinstance(day, str) or len(day) < 10:
        return None
    text = day[:10]
    try:
        date.fromisoformat(text)
    except ValueError:
        return None
    seconds = _activity_seconds(row)
    meters = _activity_meters(row)
    if seconds is None or meters is None:
        return None
    source = "runner_confirmed" if row.get("confirmed") is True and row.get("source") != "rio" else "rio"
    if abs(meters - 800) <= 8:
        return {
            "on": text,
            "seconds": seconds,
            "kind": "time_trial",
            "source": source,
            "meters": 800,
        }
    return {
        "on": text,
        "seconds": seconds,
        "kind": "workout",
        "source": source,
        "meters": meters,
    }


def _first_seconds(row: dict) -> float | None:
    for key in ("numbers", "slots", "reps"):
        values = row.get(key)
        if not isinstance(values, list) or not values:
            continue
        first = values[0]
        if isinstance(first, bool) or not isinstance(first, (int, float)):
            continue
        number = float(first)
        if number > 0:
            return number
    return _activity_seconds(row)


def _activity_seconds(row: dict) -> float | None:
    for key in ("elapsed_seconds", "moving_seconds", "seconds"):
        value = row.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        number = float(value)
        if number > 0:
            return number
    return None


def _activity_meters(row: dict) -> int | None:
    for key in ("distance_m", "meters", "distance"):
        value = row.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        meters = int(value)
        if meters > 0:
            return meters
    return None
