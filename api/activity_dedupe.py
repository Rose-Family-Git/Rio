# activity_dedupe.py — one run across Strava, a typed row, and the hub.

"""A match is a start within 60 seconds, distance within 1 percent, and
duration within 2 percent. A date with no clock does not match.

An unconfirmed Strava copy is marked hidden. It is not deleted.
A typed rio row that matches a hub run keeps the label You + {device},
or You + {source} when the hub did not name a device.
A confirmed row is a rio record and is never hidden.

A Strava stub (the hub source is Strava) is not a partner. It does not
hide a Strava copy and it does not label a typed row. The status warning
is what tells the runner rio got nothing from that path.
"""

from __future__ import annotations

import re
from datetime import datetime

START_SECONDS = 60
DISTANCE_RATIO = 0.01
DURATION_RATIO = 0.02

_STAMP = re.compile(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2}):(\d{2})")
_SOURCE_NAMES = {
    "garmin": "Garmin",
    "garmin_connect": "Garmin",
    "garminconnect": "Garmin",
    "coros": "Coros",
    "polar": "Polar",
    "suunto": "Suunto",
    "apple": "Apple Watch",
    "apple_watch": "Apple Watch",
    "wahoo": "Wahoo",
    "strava": "Strava",
    "strava_activity": "Strava",
    "upload": "Upload",
    "intervals": "Intervals",
}
_SKIP_SOURCE = frozenset({"", "run", "ride", "intervals"})
_CONFIRMED_CODES = frozenset({"activity_runner_confirmed", "activity_manual_run"})


def is_strava_stub(activity: object) -> bool:
    """True when the hub says the activity came from Strava.

    A watch file that also names a Strava id is not a stub. The source
    field has to be Strava.
    """
    if not isinstance(activity, dict):
        return False
    for key in ("source", "external_source", "provider"):
        if _fold(activity.get(key)) in ("strava", "strava_activity"):
            return True
    return False


def you_plus(hub: object) -> str:
    """You + the device name, else You + the source name.

    No device and no source uses Intervals, which is the hub itself.
    """
    if not isinstance(hub, dict):
        return "You + Intervals"
    device = _label_text(hub.get("device_name"))
    if device:
        return "You + " + device
    named = source_name(hub.get("hub_source"))
    if named:
        return "You + " + named
    return "You + Intervals"


def source_name(value: object) -> str:
    token = _fold(value)
    if not token or token in _SKIP_SOURCE:
        return ""
    if token in _SOURCE_NAMES:
        return _SOURCE_NAMES[token]
    if len(token) > 40 or not token.replace("_", "").isalnum():
        return ""
    return " ".join(part.capitalize() for part in token.split("_") if part)


def same_run(left: object, right: object) -> bool:
    """Start within 60 seconds, distance within 1 percent, duration within 2 percent."""
    if not isinstance(left, dict) or not isinstance(right, dict):
        return False
    start_left = _moment(left)
    start_right = _moment(right)
    if start_left is None or start_right is None:
        return False
    if abs((start_left - start_right).total_seconds()) > START_SECONDS:
        return False
    distance_left = _distance(left)
    distance_right = _distance(right)
    if not _within(distance_left, distance_right, DISTANCE_RATIO):
        return False
    if not _within(_duration(left), _duration(right), DURATION_RATIO):
        return False
    return True


def dedupe_rows(activities: object, hub_rows: object) -> list:
    """Copy the list, hide Strava copies, label typed rows, append hub runs.

    The input list and its dicts are not changed. A hidden row stays in
    the result so the caller can see it was not deleted.
    """
    rows = []
    for row in activities or []:
        if isinstance(row, dict):
            rows.append(dict(row))
    hubs = []
    for raw in hub_rows or []:
        shown = _hub_row(raw)
        if shown is not None:
            hubs.append(shown)
    for hub in hubs:
        for row in rows:
            if not same_run(row, hub):
                continue
            if _typed(row):
                if not isinstance(row.get("source_label"), str) or not row.get("source_label"):
                    row["source_label"] = you_plus(hub)
                if hub.get("confirmed") is not True:
                    hub["hidden"] = True
            elif _strava_copy(row):
                row["hidden"] = True
    rows.extend(hub for hub in hubs if hub.get("hidden") is not True)
    return rows


def present_activities(app, user_id: str, activities: object) -> list:
    """The activity list plus hub runs, after dedupe. A closed flag changes nothing."""
    original = activities if isinstance(activities, list) else []
    from api.intervals_config import configured

    if not configured():
        return original
    try:
        from api.errors import ApiError
        from api.intervals_flow import store_for
        from ui.intervals_store import IntervalsStoreError, list_activities

        hub = list_activities(store_for(app), user_id)
    except (ApiError, IntervalsStoreError):
        return original
    except Exception:
        return original
    if not hub:
        return original
    return dedupe_rows(original, hub)


def _hub_row(raw: object) -> dict | None:
    if not isinstance(raw, dict) or raw.get("strava_stub") is True:
        return None
    ident = raw.get("activity_id")
    if not isinstance(ident, str) or not ident.strip():
        return None
    day = raw.get("start_local") if isinstance(raw.get("start_local"), str) else ""
    if len(day) >= 10:
        day = day[:10]
    started = raw.get("started_at") if isinstance(raw.get("started_at"), str) else ""
    confirmed = raw.get("confirmed") is True
    row = {
        "id": ident if ident.startswith("intervals-") else "intervals-" + ident,
        "date": day,
        "name": raw.get("name") or "Run",
        "distance_m": raw.get("distance_m"),
        "distance": raw.get("distance_m"),
        "work_m": raw.get("distance_m"),
        "moving_seconds": raw.get("moving_seconds"),
        "elapsed_seconds": raw.get("elapsed_seconds"),
        "start": started,
        "started_at": started,
        "source": "intervals",
        "confirmed": confirmed,
        "reason_code": raw.get("reason_code") or "activity_intervals_hub",
        "device_name": _label_text(raw.get("device_name")),
        "hub_source": _label_text(raw.get("hub_source")),
        "unconfirmed": not confirmed,
        "activity_id": ident,
    }
    labeled = raw.get("classification")
    if isinstance(labeled, dict) and labeled.get("family"):
        row["classification"] = labeled
    if not row["device_name"]:
        row.pop("device_name")
    if not row["hub_source"]:
        row.pop("hub_source")
    if _fold(raw.get("hub_source")) == "upload":
        row["source_label"] = "Upload"
    average_hr = raw.get("average_hr")
    if isinstance(average_hr, int) and not isinstance(average_hr, bool) and 30 <= average_hr <= 230:
        row["average_hr"] = average_hr
        row["heart_rate"] = average_hr
    max_hr = raw.get("max_hr")
    if isinstance(max_hr, int) and not isinstance(max_hr, bool) and 30 <= max_hr <= 230:
        row["max_hr"] = max_hr
    return row


def _typed(row: dict) -> bool:
    if row.get("source") == "rio":
        return True
    ident = row.get("id")
    if isinstance(ident, str) and ident.startswith("rio-"):
        return True
    return _has_code(row, "activity_manual_run")


def _strava_copy(row: dict) -> bool:
    """An unconfirmed Strava row. A confirmed row is not a copy to hide."""
    if _confirmed(row):
        return False
    if row.get("source") == "strava" or row.get("derived_from") == "strava":
        return True
    ident = row.get("id")
    return isinstance(ident, str) and ident.startswith("strava-")


def _confirmed(row: dict) -> bool:
    if row.get("confirmed") is True or row.get("source") == "confirmed":
        return True
    return _has_code(row, "activity_runner_confirmed")


def _has_code(row: dict, code: str) -> bool:
    if code not in _CONFIRMED_CODES and code not in ("activity_manual_run", "activity_runner_confirmed"):
        return False
    if row.get("reason_code") == code:
        return True
    codes = row.get("reason_codes")
    return isinstance(codes, list) and code in codes


def _moment(row: dict) -> datetime | None:
    for key in ("start", "started_at", "start_local", "start_date_local"):
        value = row.get(key)
        if not isinstance(value, str):
            continue
        match = _STAMP.match(value.strip())
        if match is None:
            continue
        try:
            return datetime(
                int(match.group(1)[0:4]),
                int(match.group(1)[5:7]),
                int(match.group(1)[8:10]),
                int(match.group(2)),
                int(match.group(3)),
                int(match.group(4)),
            )
        except ValueError:
            continue
    return None


def _distance(row: dict) -> float | None:
    for key in ("distance_m", "distance", "work_m"):
        number = _positive(row.get(key))
        if number is not None:
            return number
    return None


def _duration(row: dict) -> float | None:
    moving = _positive(row.get("moving_seconds"))
    if moving is not None:
        return moving
    return _positive(row.get("elapsed_seconds"))


def _positive(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value or value <= 0:
        return None
    return float(value)


def _within(left: float | None, right: float | None, ratio: float) -> bool:
    if left is None or right is None:
        return False
    scale = left if left > right else right
    if scale <= 0:
        return False
    return abs(left - right) <= ratio * scale


def _fold(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return "_".join(value.strip().lower().replace("-", "_").split())


def _label_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    if not text or text.startswith("f2.") or len(text) > 80:
        return ""
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        return ""
    return text
