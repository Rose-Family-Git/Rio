# intervals_import.py — map one hub activity into a rio row.

"""to_row reads a hub activity. import_activities stores, matches, and classifies it.

The row stays unconfirmed. It does not count, and it is not a pace anchor.
Classification uses reference_800 from the pace-anchor code. The goal file
is not read. This module does not call the hub, does not open a token, and
does not change a Strava row. A log line is the activity id only.
"""

from __future__ import annotations

import logging
import re
from datetime import date

from api.activity_dedupe import is_strava_stub
from api.intervals_config import CREDENTIAL_NAMES, configured, credential
from api.intervals_season import athlete_on
from engines.classify import classify
from engines.normalize import normalize
from engines.pace import reference_800
from ui.intervals_store import (
    REASON_HUB,
    SOURCE,
    activity_counts,
    list_activities,
    put_activities,
)

LOGGER_NAME = "rio.intervals"
_LOG = logging.getLogger(LOGGER_NAME)

# The four field names this mapper relies on. Anything else is optional.
VERIFIED_FIELDS = ("id", "start_date_local", "distance", "moving_time")

# Present on some hub bodies. Missing, null, or a shape we do not know is skipped.
# Nested interval keys are type, distance, and elapsed_time.
# Summary heart rate is read from the body already fetched. No extra hub call.
OPTIONAL_FIELDS = (
    "name",
    "type",
    "elapsed_time",
    "icu_intervals",
    "average_heartrate",
    "max_heartrate",
    "average_hr",
    "max_hr",
)
HR_MIN = 30
HR_MAX = 230

_RUN = "Run"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SCORE_KEYS = ("score", "probability", "readiness", "readiness_score")
_ATHLETE_KEYS = (
    "profile_mark",
    "current_mark",
    "current_800",
    "efforts",
    "marks",
    "goal_mark",
    "goal_time",
    "pace_in_use_seconds",
    "start_date",
    "goal_date",
)
_TEMPLATE_LIMIT = 80
_SPLIT_LIMIT = 40
REASON_REFERENCE = "reference_missing"


def to_row(activity: dict) -> dict | None:
    """Map one hub activity to a rio row.

    None means the body is not a run row. The row is unconfirmed, source
    intervals, and reason activity_intervals_hub. It does not count.
    """
    if not isinstance(activity, dict) or _scored(activity):
        return None
    sport = _sport(activity.get("type"))
    if sport is None:
        return None
    ident = _activity_id(activity.get("id"))
    day = _day(activity.get("start_date_local"))
    if ident is None or day is None:
        return None
    row = {
        "activity_id": ident,
        "name": _name(activity.get("name")),
        "sport_type": _RUN,
        "start_local": day,
        "date": day,
        "start": _start(activity.get("start_date_local")),
        "confirmed": False,
        "unconfirmed": True,
        "reason_code": REASON_HUB,
        "source": SOURCE,
        "ontology_version": "",
        "counts": False,
        "pace_anchor": False,
        "matched": False,
    }
    distance = _positive(activity.get("distance"), whole=False)
    moving = _positive(activity.get("moving_time"), whole=True)
    elapsed = _positive(activity.get("elapsed_time"), whole=True)
    if distance is not None:
        row["distance_m"] = distance
    if moving is not None:
        row["moving_seconds"] = moving
    if elapsed is not None:
        row["elapsed_seconds"] = elapsed
    if "icu_intervals" in activity and isinstance(activity.get("icu_intervals"), list):
        row["splits"] = _splits(activity.get("icu_intervals"))
    else:
        row["splits"] = None
    row["started_at"] = _clock(activity.get("start_date_local"))
    row["device_name"] = _device(activity)
    row["hub_source"] = _hub_source(activity)
    row["strava_stub"] = is_strava_stub(activity)
    average_hr, max_hr = _summary_pair(activity, stub=row["strava_stub"] is True)
    row["average_hr"] = average_hr
    row["max_hr"] = max_hr
    return row


def summary_bpm(value: object) -> int | None:
    """A summary heart rate in 30–230 bpm, or None. Zero is not stored."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
    if not isinstance(value, (int, float)):
        return None
    if value != value:
        return None
    bpm = int(round(float(value)))
    if bpm < HR_MIN or bpm > HR_MAX:
        return None
    return bpm


def import_activity(store, user_id: str, activity: dict, *, sessions: list | None = None, athlete: object = None) -> dict | None:
    """Store, match, and classify one hub activity. None when it is not stored."""
    rows = import_activities(store, user_id, [activity], sessions=sessions, athlete=athlete)
    if not rows:
        return None
    return rows[0]


def import_activities(
    store,
    user_id: str,
    activities: list,
    *,
    sessions: list | None = None,
    athlete: object = None,
    allow_closed: bool = False,
) -> list:
    """Map a batch, then store, match, and classify.

    A closed flag stores nothing unless allow_closed is true. Upload sets
    that so a file can be stored while Intervals is off. A confirmed row
    is left as written. Within one batch the earliest start on a free day
    matches the planned session. A day that already has a different stored
    row is not reassigned. The plan itself is not written.
    """
    if allow_closed is not True and not configured():
        return []
    if not isinstance(activities, list):
        return []
    mapped: list[dict] = []
    seen: set[str] = set()
    for activity in activities:
        row = to_row(activity)
        if row is None or row["activity_id"] in seen:
            continue
        seen.add(row["activity_id"])
        mapped.append(row)
    if not mapped:
        return []
    stored = _stored(store, user_id)
    kept: list[dict] = []
    fresh: list[dict] = []
    for row in mapped:
        current = stored.get(row["activity_id"])
        if isinstance(current, dict) and current.get("confirmed") is True:
            kept.append(_from_stored(current))
            continue
        fresh.append(row)
    _assign(fresh, sessions, stored)
    who = _athlete(athlete)
    results = [_finish(row, who, sessions) for row in fresh]
    if results:
        put_activities(store, user_id, [_stored_row(row) for row in results])
        if getattr(store, "rio_hr_columns_missing", False) is True:
            _LOG.info("hr columns missing")
        for row in results:
            _log(row["activity_id"])
    results.extend(kept)
    results.sort(key=lambda row: (row.get("date") or "", row.get("start") or "", row["activity_id"]))
    return [_public(row) for row in results]


def _finish(row: dict, athlete: dict | None, sessions: list | None = None) -> dict:
    """Classify through the reference 800. A missing reference stores the row unlabeled."""
    done = dict(row)
    payload = _payload(done)
    who = athlete_on(athlete, done.get("date")) if athlete is not None else None
    if who is None or payload is None:
        done["classification"] = _unsure(REASON_REFERENCE if who is None else "no_pattern")
        return done
    try:
        found = reference_800(who, done["date"])
    except (TypeError, ValueError):
        done["classification"] = _unsure(REASON_REFERENCE)
        return done
    done["reference"] = {
        "seconds": found.get("seconds"),
        "reason_codes": list(found.get("reason_codes") or []),
        "ontology_version": found.get("ontology_version"),
    }
    if done.get("auto_laps_undo") is True:
        payload = dict(payload)
        payload["auto_laps_undo"] = True
    payload = _with_planned_template(payload, done, sessions)
    labeled = classify(payload, who, done["date"])
    done["classification"] = {
        "family": labeled.get("family"),
        "reason_codes": list(labeled.get("reason_codes") or []),
        "confidence": labeled.get("confidence"),
        "ontology_version": labeled.get("ontology_version"),
    }
    if isinstance(labeled.get("original_laps"), list):
        done["original_laps"] = labeled.get("original_laps")
    version = labeled.get("ontology_version")
    if version in ("v0.1", "rio/v0.3"):
        done["ontology_version"] = version
    return done


def _payload(row: dict) -> dict | None:
    """Intervals become laps. A totals-only run is one continuous lap with rest 0."""
    steps = row.get("splits")
    if isinstance(steps, list) and steps:
        payload = {"intervals": steps, "date": row["date"]}
        try:
            laps = normalize(payload)["laps"]
        except (TypeError, ValueError):
            laps = []
        if any(isinstance(lap, dict) and lap.get("distance_m") for lap in laps):
            return payload
    distance = row.get("distance_m")
    seconds = row.get("moving_seconds")
    if distance is None or seconds is None:
        return None
    return {
        "distance_m": distance,
        "seconds": seconds,
        "rest_s": 0,
        "date": row["date"],
    }


def _planned_template_id(row: dict, sessions: list | None, day: str) -> str | None:
    """The stored match, else the planned session on this day."""
    stored = row.get("template_id")
    if isinstance(stored, str) and stored.strip() and (row.get("matched") is True or "matched" not in row):
        text = stored.strip()
        if text and len(text) <= _TEMPLATE_LIMIT:
            return text
    if not isinstance(day, str) or len(day) < 10:
        return None
    want = day[:10]
    for session in sessions or []:
        if not isinstance(session, dict):
            continue
        session_day = session.get("date")
        template = session.get("template_id")
        if not isinstance(session_day, str) or session_day[:10] != want:
            continue
        if not isinstance(template, str):
            continue
        text = template.strip()
        if text and len(text) <= _TEMPLATE_LIMIT:
            return text
    return None


def _with_planned_template(payload: dict | None, row: dict, sessions: list | None = None) -> dict | None:
    """Pass the matched planned template into classification."""
    if not isinstance(payload, dict):
        return payload
    if row.get("matched") is False:
        return payload
    template = _planned_template_id(row, sessions, str(row.get("date") or payload.get("date") or ""))
    if template:
        payload = dict(payload)
        payload["planned_template_id"] = template
    return payload


def _assign(rows: list[dict], sessions: list | None, stored: dict) -> None:
    planned: dict[str, str] = {}
    for session in sessions or []:
        if not isinstance(session, dict):
            continue
        day = session.get("date")
        template = session.get("template_id")
        if not isinstance(day, str) or day in planned:
            continue
        if not isinstance(template, str):
            continue
        text = template.strip()
        if text and len(text) <= _TEMPLATE_LIMIT:
            planned[day] = text
    batch = {row["activity_id"] for row in rows}
    occupied: set[str] = set()
    for item in stored.values():
        if not isinstance(item, dict):
            continue
        ident = item.get("activity_id")
        day = _day(item.get("start_local"))
        if isinstance(ident, str) and ident not in batch and day is not None:
            occupied.add(day)
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["date"], []).append(row)
    for day, group in grouped.items():
        group.sort(key=lambda row: (row.get("start") or "", row["activity_id"]))
        template = None if day in occupied else planned.get(day)
        chosen = group[0]["activity_id"] if template is not None else None
        for row in group:
            row["matched"] = chosen is not None and row["activity_id"] == chosen
            if row["matched"]:
                row["template_id"] = template
            else:
                row.pop("template_id", None)


def _stored(store, user_id: str) -> dict:
    found = {}
    rows = list_activities(store, user_id)
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("activity_id"), str):
            found[row["activity_id"]] = row
    return found


def _from_stored(row: dict) -> dict:
    """A confirmed row, unchanged. This import does not make it an anchor."""
    kept = {
        "activity_id": row.get("activity_id"),
        "name": row.get("name") or _RUN,
        "sport_type": row.get("sport_type") or _RUN,
        "start_local": row.get("start_local") or "",
        "date": _day(row.get("start_local")) or "",
        "start": "",
        "confirmed": True,
        "unconfirmed": False,
        "reason_code": row.get("reason_code"),
        "source": SOURCE,
        "ontology_version": row.get("ontology_version") or "",
        "counts": activity_counts(row),
        "pace_anchor": False,
        "matched": False,
        "splits": row.get("splits"),
    }
    if row.get("distance_m") is not None:
        kept["distance_m"] = row.get("distance_m")
    if row.get("moving_seconds") is not None:
        kept["moving_seconds"] = row.get("moving_seconds")
    if row.get("elapsed_seconds") is not None:
        kept["elapsed_seconds"] = row.get("elapsed_seconds")
    kept["average_hr"] = summary_bpm(row.get("average_hr"))
    kept["max_hr"] = summary_bpm(row.get("max_hr"))
    if isinstance(row.get("hr_stream_status"), str):
        kept["hr_stream_status"] = row.get("hr_stream_status")
    if isinstance(row.get("classification"), dict):
        kept["classification"] = row["classification"]
    if isinstance(row.get("reference"), dict):
        kept["reference"] = row["reference"]
    return kept


def _stored_row(row: dict) -> dict:
    stored = {
        "activity_id": row["activity_id"],
        "name": row["name"],
        "sport_type": row["sport_type"],
        "start_local": row["start_local"],
        "confirmed": False,
        "reason_code": REASON_HUB,
        "ontology_version": row.get("ontology_version") or "",
        "splits": row.get("splits"),
    }
    if "distance_m" in row:
        stored["distance_m"] = row["distance_m"]
    if "moving_seconds" in row:
        stored["moving_seconds"] = row["moving_seconds"]
    if "elapsed_seconds" in row:
        stored["elapsed_seconds"] = row["elapsed_seconds"]
    stored["started_at"] = row.get("started_at") or ""
    stored["device_name"] = row.get("device_name") or ""
    stored["hub_source"] = row.get("hub_source") or ""
    stored["strava_stub"] = row.get("strava_stub") is True
    stored["classification"] = row.get("classification") if isinstance(row.get("classification"), dict) else None
    stored["reference"] = row.get("reference") if isinstance(row.get("reference"), dict) else None
    stored["average_hr"] = summary_bpm(row.get("average_hr"))
    stored["max_hr"] = summary_bpm(row.get("max_hr"))
    status = row.get("hr_stream_status")
    if isinstance(status, str) and status:
        stored["hr_stream_status"] = status
    return stored


def _public(row: dict) -> dict:
    shown = {
        "activity_id": row["activity_id"],
        "date": row.get("date") or "",
        "name": row.get("name") or _RUN,
        "sport_type": row.get("sport_type") or _RUN,
        "confirmed": row.get("confirmed") is True,
        "unconfirmed": row.get("unconfirmed") is True,
        "reason_code": row.get("reason_code"),
        "source": SOURCE,
        "ontology_version": row.get("ontology_version") or "",
        "matched": row.get("matched") is True,
        "counts": row.get("counts") is True,
        "pace_anchor": False,
        "splits": row.get("splits"),
    }
    start = row.get("start")
    if isinstance(start, str) and start:
        shown["start"] = start
    for key in ("distance_m", "moving_seconds", "elapsed_seconds"):
        if key in row and row[key] is not None:
            shown[key] = row[key]
    if shown["matched"] and isinstance(row.get("template_id"), str):
        shown["template_id"] = row["template_id"]
    if isinstance(row.get("classification"), dict):
        shown["classification"] = row["classification"]
    if isinstance(row.get("reference"), dict):
        shown["reference"] = row["reference"]
    started = row.get("started_at")
    if isinstance(started, str) and started:
        shown["started_at"] = started
    device = row.get("device_name")
    if isinstance(device, str) and device:
        shown["device_name"] = device
    hub_source = row.get("hub_source")
    if isinstance(hub_source, str) and hub_source:
        shown["hub_source"] = hub_source
    if row.get("strava_stub") is True:
        shown["strava_stub"] = True
    average_hr = summary_bpm(row.get("average_hr"))
    max_hr = summary_bpm(row.get("max_hr"))
    if average_hr is not None:
        shown["average_hr"] = average_hr
    if max_hr is not None:
        shown["max_hr"] = max_hr
    return shown


def _athlete(athlete: object) -> dict | None:
    """The fields reference_800 reads. A goal time on the caller is not copied."""
    if not isinstance(athlete, dict):
        return None
    picked = {}
    for key in _ATHLETE_KEYS:
        if key in athlete:
            picked[key] = athlete[key]
    if not picked:
        return None
    return picked


def _unsure(code: str) -> dict:
    return {
        "family": "unsure",
        "reason_codes": [code],
        "confidence": "unsure",
        "ontology_version": "rio/v0.3",
    }


def _splits(raw: object) -> list:
    if not isinstance(raw, list):
        return []
    steps = []
    for item in raw:
        if len(steps) >= _SPLIT_LIMIT:
            break
        if not isinstance(item, dict) or _scored(item):
            continue
        step = {}
        role = item.get("type")
        if not isinstance(role, str):
            role = item.get("role")
        if isinstance(role, str):
            folded = role.strip().lower().replace(" ", "_").replace("-", "_")
            if folded == "work":
                step["role"] = "work"
            elif folded == "recovery":
                step["role"] = "rest"
            elif folded and len(folded) <= 40 and folded.replace("_", "").isalnum():
                step["role"] = folded
        distance = _positive(item.get("distance"), whole=False)
        if distance is None:
            distance = _positive(item.get("distance_m"), whole=False)
        if distance is not None:
            step["distance_m"] = distance
        seconds = _split_seconds(item.get("elapsed_time"))
        if seconds is None:
            seconds = _split_seconds(item.get("seconds"))
        if seconds is not None:
            step["seconds"] = seconds
        trigger = _lap_index(item.get("trigger"))
        if trigger is None:
            trigger = _lap_index(item.get("lap_trigger"))
        if trigger is not None:
            step["trigger"] = trigger
        wkt_step = _lap_index(item.get("wkt_step"))
        if wkt_step is None:
            wkt_step = _lap_index(item.get("wkt_step_index"))
        if wkt_step is not None:
            step["wkt_step"] = wkt_step
        if item.get("manual") is True or trigger == 0:
            step["trigger"] = 0
        rest = _split_rest(item)
        if rest is not None:
            step["rest_s"] = rest
        if step:
            steps.append(step)
    return steps


def _split_rest(item: dict):
    """Copy a stored rest, including zero. A missing rest stays off the split."""
    for key in ("rest_s", "rest", "rest_seconds", "recovery_s"):
        if key not in item:
            continue
        value = item.get(key)
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, str):
            text = value.strip()
            if not text:
                continue
            try:
                value = float(text)
            except ValueError:
                continue
        if not isinstance(value, (int, float)):
            continue
        if value != value or value < 0:
            continue
        if isinstance(value, int) or value == int(value):
            return int(value)
        return value
    return None


def _lap_index(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int) and value >= 0:
        return value
    if isinstance(value, float) and value == int(value) and value >= 0:
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _split_seconds(value: object):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value or value <= 0:
        return None
    if isinstance(value, int) or value == int(value):
        return int(value)
    return value


def _sport(value: object) -> str | None:
    """Missing type is a run. Any other sport is not stored."""
    if value is None or value == "":
        return _RUN
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text == "":
        return _RUN
    if text == _RUN:
        return _RUN
    return None


def _activity_id(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
    else:
        return None
    if _ID.fullmatch(text) is None:
        return None
    return text


def _name(value: object) -> str:
    if not isinstance(value, str):
        return _RUN
    text = "".join(char for char in value.strip() if 32 <= ord(char) < 127)[:80]
    if not text or text.startswith("f2."):
        return _RUN
    return text


def _day(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) < 10 or _DATE.fullmatch(text[:10]) is None:
        return None
    try:
        date(int(text[0:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        return None
    return text[:10]


def _start(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > 40 or text.startswith("f2."):
        return ""
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        return ""
    return text


def _positive(value: object, *, whole: bool):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if whole and not isinstance(value, int):
        return None
    if value != value or value <= 0:
        return None
    return value


def _clock(value: object) -> str:
    """The local start clock, or empty when the payload has a date only."""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if len(text) < 19 or len(text) > 40 or text[10] not in "T ":
        return ""
    if text.startswith("f2.") or any(ord(char) < 32 or ord(char) == 127 for char in text):
        return ""
    clock = text[11:19]
    if clock[2] != ":" or clock[5] != ":" or not clock[0:2].isdigit() or not clock[3:5].isdigit() or not clock[6:8].isdigit():
        return ""
    if text[10] == "T":
        return text[:19]
    return text[:10] + "T" + clock


def _device(activity: dict) -> str:
    for key in ("device_name", "device", "device_model"):
        value = activity.get(key)
        if not isinstance(value, str):
            continue
        text = " ".join(value.split())
        if not text or text.startswith("f2.") or len(text) > 80:
            continue
        if any(ord(char) < 32 or ord(char) == 127 for char in text):
            continue
        return text
    return ""


def _hub_source(activity: dict) -> str:
    """The provider token. A sport name is not a provider."""
    for key in ("source", "external_source", "provider"):
        value = activity.get(key)
        if not isinstance(value, str):
            continue
        token = "".join(char for char in value.strip() if char.isalnum() or char in "_-")[:40]
        folded = token.casefold().replace("-", "_")
        if folded in ("", "run", "ride", "intervals"):
            continue
        return token
    return ""


def _summary_pair(activity: dict, *, stub: bool) -> tuple[int | None, int | None]:
    """Summary average and max. A Strava stub stores neither."""
    if stub:
        return None, None
    average = summary_bpm(activity.get("average_hr"))
    if average is None:
        average = summary_bpm(activity.get("average_heartrate"))
    maximum = summary_bpm(activity.get("max_hr"))
    if maximum is None:
        maximum = summary_bpm(activity.get("max_heartrate"))
    return average, maximum


def _scored(value: object) -> bool:
    if isinstance(value, dict):
        for key in value:
            if key in _SCORE_KEYS:
                return True
        return any(_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_scored(item) for item in value)
    return False


def _row_on_day(store, user_id: str, day: str) -> dict | None:
    if not isinstance(day, str) or len(day) < 10:
        return None
    for row in list_activities(store, user_id):
        if not isinstance(row, dict):
            continue
        start = row.get("start_local")
        if isinstance(start, str) and start[:10] == day[:10]:
            return row
    return None


def session_device_view(
    store,
    user_id: str,
    day: str,
    athlete: object,
    *,
    undo: bool = False,
    sessions: list | None = None,
) -> dict | None:
    """Lap roles and the classification for one day's hub or upload row."""
    if not isinstance(day, str) or len(day) < 10:
        return None
    chosen = None
    for row in list_activities(store, user_id):
        if not isinstance(row, dict):
            continue
        start = row.get("start_local")
        if not isinstance(start, str) or start[:10] != day[:10]:
            continue
        splits = row.get("splits")
        if not isinstance(splits, list) or not splits:
            continue
        chosen = row
        break
    if chosen is None:
        return None
    laps = []
    for step in chosen.get("splits") or []:
        if not isinstance(step, dict):
            continue
        item = {"role": _display_role(step.get("role"))}
        if step.get("distance_m") is not None:
            item["distance_m"] = step.get("distance_m")
        if step.get("seconds") is not None:
            item["seconds"] = step.get("seconds")
        if isinstance(step.get("trigger"), int) and not isinstance(step.get("trigger"), bool):
            item["trigger"] = step.get("trigger")
        if isinstance(step.get("wkt_step"), int) and not isinstance(step.get("wkt_step"), bool):
            item["wkt_step"] = step.get("wkt_step")
        laps.append(item)
    payload = {"intervals": chosen.get("splits"), "date": day[:10]}
    if undo:
        payload["auto_laps_undo"] = True
    payload = _with_planned_template(payload, chosen, sessions) or payload
    who = athlete_on(_athlete(athlete), day[:10])
    labeled = classify(payload, who, day[:10]) if who is not None else _unsure("no_pattern")
    codes = list(labeled.get("reason_codes") or [])
    stored = chosen.get("classification") if isinstance(chosen.get("classification"), dict) else None
    return {
        "activity_id": chosen.get("activity_id") or "",
        "device_laps": laps,
        "auto_laps_merged": (not undo) and "auto_laps_merged" in codes,
        "auto_laps_undo": undo is True,
        "classification": {
            "family": labeled.get("family"),
            "reason_codes": codes,
            "confidence": labeled.get("confidence"),
            "ontology_version": labeled.get("ontology_version"),
        },
        "stored_classification": stored,
        "original_laps": list(chosen.get("splits") or []),
        "splits": list(chosen.get("splits") or []),
    }


def stored_read_for_day(store, user_id: str, day: str) -> dict | None:
    """The stored classification for the hub or upload row on this day."""
    row = _row_on_day(store, user_id, day)
    if not isinstance(row, dict):
        return None
    labeled = row.get("classification")
    if not isinstance(labeled, dict) or not labeled.get("family"):
        return None
    return {
        "activity_id": row.get("activity_id") or "",
        "classification": labeled,
        "splits": row.get("splits") if isinstance(row.get("splits"), list) else [],
    }


def persist_day_classification(
    store,
    user_id: str,
    day: str,
    athlete: object,
    *,
    undo: bool = False,
    sessions: list | None = None,
) -> dict | None:
    """Recompute the stored classification for the hub row on this day."""
    view = session_device_view(store, user_id, day, athlete, undo=undo, sessions=sessions)
    if not isinstance(view, dict):
        return None
    ident = view.get("activity_id")
    if not isinstance(ident, str) or not ident:
        return view
    labeled = view.get("classification")
    if isinstance(labeled, dict):
        _rewrite_activity(store, user_id, ident, {"classification": labeled})
        view["stored_classification"] = labeled
    return view


def confirm_read(store, user_id: str, activity_id: str) -> dict | None:
    """Mark the stored classification read as confirmed. The activity stays unconfirmed."""
    ident = _plain_activity_id(activity_id)
    if ident is None:
        return None
    row = _stored(store, user_id).get(ident)
    if not isinstance(row, dict):
        return None
    labeled = row.get("classification")
    if not isinstance(labeled, dict) or not labeled.get("family"):
        return None
    kept = dict(labeled)
    kept["read_confirmed"] = True
    _rewrite_activity(store, user_id, ident, {"classification": kept})
    return kept


def save_day_laps(
    store,
    user_id: str,
    day: str,
    splits: object,
    athlete: object,
    sessions: list | None = None,
) -> dict | None:
    """Store edited laps, then recompute and store the classification."""
    if not isinstance(splits, list) or not splits:
        return None
    view = session_device_view(store, user_id, day, athlete, undo=True, sessions=sessions)
    if not isinstance(view, dict):
        return None
    ident = view.get("activity_id")
    if not isinstance(ident, str) or not ident:
        return None
    cleaned = []
    for step in splits:
        if not isinstance(step, dict):
            continue
        item = {}
        role = _display_role(step.get("role"))
        item["role"] = role
        if step.get("distance_m") is not None:
            item["distance_m"] = step.get("distance_m")
        if step.get("seconds") is not None:
            item["seconds"] = step.get("seconds")
        if isinstance(step.get("trigger"), int) and not isinstance(step.get("trigger"), bool):
            item["trigger"] = step.get("trigger")
        if isinstance(step.get("wkt_step"), int) and not isinstance(step.get("wkt_step"), bool):
            item["wkt_step"] = step.get("wkt_step")
        cleaned.append(item)
    if not cleaned:
        return None
    _rewrite_activity(store, user_id, ident, {"splits": cleaned})
    return persist_day_classification(store, user_id, day, athlete, undo=True, sessions=sessions)


def _rewrite_activity(store, user_id: str, activity_id: str, updates: dict) -> None:
    row = _stored(store, user_id).get(activity_id)
    if not isinstance(row, dict):
        return
    payload = {
        "activity_id": row.get("activity_id"),
        "name": row.get("name") or _RUN,
        "sport_type": row.get("sport_type") or _RUN,
        "start_local": row.get("start_local") or "",
        "confirmed": row.get("confirmed") is True,
        "reason_code": row.get("reason_code") or REASON_HUB,
        "ontology_version": row.get("ontology_version") or "",
        "splits": row.get("splits"),
        "started_at": row.get("started_at") or "",
        "device_name": row.get("device_name") or "",
        "hub_source": row.get("hub_source") or "",
        "strava_stub": row.get("strava_stub") is True,
        "classification": row.get("classification") if isinstance(row.get("classification"), dict) else None,
        "reference": row.get("reference") if isinstance(row.get("reference"), dict) else None,
        "average_hr": summary_bpm(row.get("average_hr")),
        "max_hr": summary_bpm(row.get("max_hr")),
        "hr_stream_status": row.get("hr_stream_status") if isinstance(row.get("hr_stream_status"), str) else None,
    }
    if row.get("distance_m") is not None:
        payload["distance_m"] = row.get("distance_m")
    if row.get("moving_seconds") is not None:
        payload["moving_seconds"] = row.get("moving_seconds")
    if row.get("elapsed_seconds") is not None:
        payload["elapsed_seconds"] = row.get("elapsed_seconds")
    payload.update(updates)
    put_activities(store, user_id, [payload])


def _plain_activity_id(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.startswith("intervals-"):
        text = text[len("intervals-") :]
    return _activity_id(text)


def _display_role(role: object) -> str:
    text = str(role or "work").strip().lower().replace("-", "_").replace(" ", "_")
    if text in {"rest", "recovery", "recover"}:
        return "rest"
    if text in {"warmup", "warm_up"}:
        return "warmup"
    if text in {"cooldown", "cool_down"}:
        return "cooldown"
    return "work"


def _log(activity_id: str) -> None:
    """The activity id only. A line that contains a credential is skipped."""
    if not isinstance(activity_id, str) or not activity_id:
        return
    line = "import " + activity_id
    for name in CREDENTIAL_NAMES:
        secret = credential(name)
        if isinstance(secret, str) and secret and secret in line:
            return
    _LOG.info("%s", line)
