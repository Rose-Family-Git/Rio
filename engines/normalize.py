# normalize.py — canonical laps from an adapter payload. No labels.

"""Turn an adapter payload into work laps. Classification labels are dropped."""

from __future__ import annotations

import math
import re

# Keys that would tell a classifier the answer. Never copied onto a lap.
LABEL_KEYS = {
    "expected_family",
    "family",
    "label",
    "labels",
    "classification",
    "primary_stimulus",
    "secondary_stimulus",
    "ontology_version",
}

LAP_LIST_KEYS = ("laps", "intervals", "steps", "workout_steps")

REST_ROLES = {
    "rest",
    "recovery",
    "recover",
    "interval_rest",
    "recovery_interval",
}
SKIP_ROLES = {
    "warmup",
    "warm-up",
    "warm_up",
    "cooldown",
    "cool-down",
    "cool_down",
}

_MISSING = {"", "none", "null", "missing", "nan"}
_DISTANCE = re.compile(
    r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*"
    r"(mi|mile|miles|km|kilometer|kilometers|m|meter|meters)?$",
    re.IGNORECASE,
)
_PACE = re.compile(
    r"^(\d+):(\d+(?:\.\d+)?)\s*(?:/|per)\s*(km|mi|mile|miles)$",
    re.IGNORECASE,
)


# Auto-lap merge. Time and distance triggers are 1 and 2. Manual is 0.
_AUTO_TRIGGERS = {1, 2}
_MANUAL_TRIGGER = 0
_PACE_BAND = 0.03
_KM_M = 1000.0
_MILE_M = 1609.344
_MERGE_REASON = "auto_laps_merged"
_ROLE_KEYS = ("type", "kind", "role", "step_type", "interval_type")
_TRIGGER_KEYS = ("trigger", "lap_trigger")
_MANUAL_WORDS = {"manual", "lap_button", "button"}


def merge_auto_laps(steps: list) -> tuple[list, bool]:
    """Merge even auto-laps. Original steps stay unchanged.

    Consecutive work laps join only when no lap is manual, every lap is a
    time or distance auto-lap (or, with no trigger, every work lap is about
    1000 m or about 1609 m), and work-lap paces sit inside the ±3% band.
    Rest, recovery, warm-up, and cool-down laps stay as written.
    """
    if not isinstance(steps, list) or len(steps) < 2:
        return list(steps) if isinstance(steps, list) else [], False
    rows = [step for step in steps if isinstance(step, dict)]
    if len(rows) != len(steps):
        return [dict(step) if isinstance(step, dict) else step for step in steps], False
    if any(_manual_lap(step) for step in rows):
        return [dict(step) for step in rows], False
    work = [step for step in rows if _work_role(step)]
    if len(work) < 2:
        return [dict(step) for step in rows], False
    if not _auto_or_unit_laps(rows, work):
        return [dict(step) for step in rows], False
    if not _even_paces(work):
        return [dict(step) for step in rows], False
    merged: list[dict] = []
    group: list[dict] = []
    changed = False

    def flush() -> None:
        nonlocal changed
        if not group:
            return
        if len(group) == 1:
            merged.append(dict(group[0]))
        else:
            merged.append(_join_work(group))
            changed = True
        group.clear()

    for step in rows:
        if _work_role(step):
            if group and not _open_rest(group[-1]):
                flush()
            group.append(step)
            continue
        flush()
        merged.append(dict(step))
    flush()
    if not changed:
        return [dict(step) for step in rows], False
    return merged, True


def prepare_classify_payload(payload: dict | list) -> tuple[dict | list, bool, list]:
    """Apply the auto-lap merge unless the runner undid it. Original laps stay."""
    if isinstance(payload, list):
        original = [dict(step) if isinstance(step, dict) else step for step in payload]
        merged, changed = merge_auto_laps(original)
        return (merged if changed else payload), changed, original
    if not isinstance(payload, dict):
        return payload, False, []
    if payload.get("auto_laps_undo") is True:
        original = _payload_steps(payload)
        return payload, False, original
    key = None
    steps = None
    for name in LAP_LIST_KEYS:
        value = payload.get(name)
        if isinstance(value, list):
            key = name
            steps = value
            break
    if key is None or steps is None:
        return payload, False, []
    original = [dict(step) if isinstance(step, dict) else step for step in steps]
    merged, changed = merge_auto_laps(original)
    if not changed:
        return payload, False, original
    prepared = dict(payload)
    prepared[key] = merged
    return prepared, True, original


def _payload_steps(payload: dict) -> list:
    for name in LAP_LIST_KEYS:
        value = payload.get(name)
        if isinstance(value, list):
            return [dict(step) if isinstance(step, dict) else step for step in value]
    return []


def _manual_lap(step: dict) -> bool:
    trigger = _trigger_of(step)
    if trigger == _MANUAL_TRIGGER:
        return True
    if step.get("manual") is True:
        return True
    for key in ("lap", "lap_type", "marker"):
        value = step.get(key)
        if isinstance(value, str) and value.strip().lower().replace(" ", "_").replace("-", "_") in _MANUAL_WORDS:
            return True
    return False


def _trigger_of(step: dict) -> int | None:
    for key in _TRIGGER_KEYS:
        if key not in step:
            continue
        value = step.get(key)
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, int):
            return value
        if isinstance(value, float) and value == int(value):
            return int(value)
        if isinstance(value, str):
            text = value.strip().lower()
            if text in _MANUAL_WORDS or text == "0":
                return _MANUAL_TRIGGER
            if text in {"time", "1"}:
                return 1
            if text in {"distance", "2"}:
                return 2
    return None


def _work_role(step: dict) -> bool:
    role = _role(step)
    if role in SKIP_ROLES or role in REST_ROLES:
        return False
    return True


def _auto_or_unit_laps(rows: list[dict], work: list[dict]) -> bool:
    triggers = [_trigger_of(step) for step in rows]
    if any(trigger == _MANUAL_TRIGGER for trigger in triggers):
        return False
    if all(trigger in _AUTO_TRIGGERS for trigger in triggers):
        return True
    if any(trigger is not None for trigger in triggers):
        return False
    return _unit_distances(work)


def _safe_distance(step: dict) -> float | None:
    try:
        return _first_distance(step)
    except (TypeError, ValueError):
        return None


def _safe_seconds(step: dict) -> float | None:
    try:
        return _first_seconds(step)
    except (TypeError, ValueError):
        return None


def _unit_distances(work: list[dict]) -> bool:
    meters = []
    for step in work:
        distance = _safe_distance(step)
        if distance is None or distance <= 0:
            return False
        meters.append(distance)
    return _all_near(meters, _KM_M) or _all_near(meters, _MILE_M)


def _all_near(values: list[float], target: float) -> bool:
    return all(abs(value - target) <= target * _PACE_BAND + 1e-9 for value in values)


def _even_paces(work: list[dict]) -> bool:
    paces: list[float] = []
    total_m = 0.0
    total_s = 0.0
    for step in work:
        distance = _safe_distance(step)
        seconds = _safe_seconds(step)
        if distance is None or seconds is None or distance <= 0 or seconds <= 0:
            return False
        paces.append(seconds / distance)
        total_m += distance
        total_s += seconds
    if total_m <= 0 or not paces:
        return False
    mean = total_s / total_m
    if mean <= 0:
        return False
    return all(abs(pace - mean) <= mean * _PACE_BAND + 1e-9 for pace in paces)


def _open_rest(step: dict) -> bool:
    """A missing rest or a zero rest can sit between auto-laps. A real rest cannot."""
    for key in ("rest_s", "rest", "rest_seconds", "recovery_s", "rest_duration"):
        if key not in step:
            continue
        value = step.get(key)
        if value is None or value == "":
            return True
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            return False
        return seconds == 0
    return True


def _join_work(group: list[dict]) -> dict:
    distance = 0.0
    seconds = 0.0
    for step in group:
        meters = _safe_distance(step)
        clock = _safe_seconds(step)
        if meters is not None:
            distance += meters
        if clock is not None:
            seconds += clock
    joined = dict(group[0])
    joined["role"] = "work"
    joined["type"] = "work"
    if distance > 0:
        joined["distance_m"] = distance
        joined["distance"] = distance
    if seconds > 0:
        joined["seconds"] = seconds
        joined["elapsed_time"] = seconds
    joined["rest_s"] = 0
    return joined


def normalize(payload: dict | list) -> dict[str, list]:
    """Return {"laps": [...]} with only distance_m, seconds, and rest_s.

    A missing rest stays None. Zero is a real rest value, not a missing one.
    """
    if isinstance(payload, list):
        return {"laps": _finish(_work_laps(payload))}
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict or a list of laps")

    activity_distance = _first_distance(payload)
    activity_seconds = _first_seconds(payload)
    activity_rest = _first_rest(payload)
    activity_pace = _pace_value(payload)

    for key in LAP_LIST_KEYS:
        laps_value = payload.get(key)
        if isinstance(laps_value, list):
            laps = _work_laps(laps_value)
            _fill_single_lap(laps, activity_distance, activity_seconds, activity_rest)
            _apply_activity_pace(laps, activity_pace)
            return {"laps": _finish(laps)}

    if "laps" in payload and not isinstance(payload.get("laps"), list):
        return {"laps": _finish(_expand_repeated(payload))}

    if (
        activity_distance is not None
        or activity_seconds is not None
        or activity_pace is not None
    ):
        lap = _canonical_lap(payload)
        _fill_single_lap([lap], activity_distance, activity_seconds, activity_rest)
        _apply_activity_pace([lap], activity_pace)
        return {"laps": _finish([lap])}

    return {"laps": []}


def _expand_repeated(payload: dict) -> list[dict]:
    count = _parse_count(payload.get("laps"))
    if count < 1:
        raise ValueError("laps must be at least 1")
    lap = _canonical_lap(payload)
    return [dict(lap) for _ in range(count)]


def _work_laps(raw_laps: list) -> list[dict]:
    work: list[dict] = []
    for raw in raw_laps:
        if not isinstance(raw, dict):
            raise TypeError("each lap must be a dict")
        role = _role(raw)
        if role in SKIP_ROLES:
            continue
        if role in REST_ROLES or _is_zero_distance_rest(raw, work):
            _attach_rest(work, raw)
            continue
        work.append(_canonical_lap(raw))
    return work


def _fill_single_lap(
    laps: list[dict],
    distance_m: float | None,
    seconds: float | None,
    rest_s: float | None,
) -> None:
    """Use activity-level fields only when the single lap left them blank."""
    if len(laps) != 1:
        return
    lap = laps[0]
    if lap["distance_m"] is None:
        lap["distance_m"] = distance_m
    if lap["seconds"] is None:
        lap["seconds"] = seconds
    if lap["rest_s"] is None:
        lap["rest_s"] = rest_s


def _canonical_lap(raw: dict) -> dict:
    return {
        "distance_m": _first_distance(raw),
        "seconds": _first_seconds(raw),
        "rest_s": _first_rest(raw),
        "_pace": _pace_value(raw),
        "_speed": _optional_speed(raw),
    }


def _attach_rest(work: list[dict], raw: dict) -> None:
    if not work:
        return
    if work[-1]["rest_s"] is not None:
        return
    seconds = _first_seconds(raw)
    if seconds is None:
        seconds = _first_rest(raw)
    work[-1]["rest_s"] = seconds


def _is_zero_distance_rest(raw: dict, work: list[dict]) -> bool:
    if not work:
        return False
    distance = _first_distance(raw)
    return distance == 0


def _role(raw: dict) -> str:
    for key in ("type", "kind", "role", "step_type", "interval_type"):
        value = raw.get(key)
        if value is None or key in LABEL_KEYS:
            continue
        return str(value).strip().lower().replace(" ", "_")
    return ""


def _first_distance(raw: dict) -> float | None:
    return _first_parsed(raw, ("distance_m", "distance", "lap_distance"), _parse_distance_m)


def _first_seconds(raw: dict) -> float | None:
    return _first_parsed(
        raw,
        ("seconds", "elapsed_s", "elapsed_time", "moving_time"),
        _parse_seconds,
    )


def _optional_speed(raw: dict) -> float | None:
    for key in ("average_speed", "avg_speed"):
        if key not in raw or key in LABEL_KEYS:
            continue
        try:
            return _parse_seconds(raw.get(key))
        except ValueError:
            return None
    return None


def _first_rest(raw: dict) -> float | None:
    return _first_parsed(
        raw,
        ("rest_s", "rest", "rest_seconds", "recovery_s", "rest_duration"),
        _parse_seconds,
    )


def _apply_activity_pace(laps: list[dict], pace: object) -> None:
    if len(laps) != 1 or pace is None:
        return
    if laps[0].get("_pace") is None:
        laps[0]["_pace"] = pace


def _finish(laps: list[dict]) -> list[dict]:
    """Drop adapter fields. Pace becomes seconds once distance is known."""
    finished: list[dict] = []
    for lap in laps:
        pace = lap.get("_pace")
        seconds = lap.get("seconds")
        distance_m = lap.get("distance_m")
        speed = lap.get("_speed")
        if (
            seconds is None
            and distance_m is not None
            and distance_m > 0
            and speed is not None
            and speed > 0
        ):
            seconds = distance_m / speed
        if seconds is None and pace is not None:
            seconds = _seconds_from_pace(pace, distance_m)
        finished.append(
            {
                "distance_m": distance_m,
                "seconds": seconds,
                "rest_s": lap.get("rest_s"),
            }
        )
    return finished


def _pace_value(raw: dict) -> object:
    for key in ("pace", "avg_pace", "average_pace"):
        if key not in raw or key in LABEL_KEYS:
            continue
        value = raw.get(key)
        if not _is_blank(value):
            return value
    return None


def _first_parsed(raw: dict, keys: tuple[str, ...], parser) -> float | None:
    for key in keys:
        if key not in raw or key in LABEL_KEYS:
            continue
        return parser(raw.get(key))
    return None


def _parse_count(value: object) -> int:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"laps is not a count: {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value) or not value.is_integer():
            raise ValueError(f"laps is not a count: {value!r}")
        return int(value)
    text = _clean_text(value)
    if text is None or not re.fullmatch(r"\d+", text):
        raise ValueError(f"laps is not a count: {value!r}")
    return int(text)


def _parse_distance_m(value: object) -> float | None:
    if _is_blank(value):
        return None
    if isinstance(value, bool):
        raise ValueError(f"distance is not a number: {value!r}")
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = _clean_text(value)
    if text is None:
        return None
    match = _DISTANCE.match(text)
    if not match:
        raise ValueError(f"distance is not a number: {value!r}")
    amount = float(match.group(1))
    unit = (match.group(2) or "m").lower()
    if unit in {"mi", "mile", "miles"}:
        return amount * 1609.344
    if unit in {"km", "kilometer", "kilometers"}:
        return amount * 1000.0
    return amount


def _parse_seconds(value: object) -> float | None:
    if _is_blank(value):
        return None
    if isinstance(value, bool):
        raise ValueError(f"time is not a number: {value!r}")
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = _clean_text(value)
    if text is None:
        return None
    if ":" in text:
        parts = text.split(":")
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        raise ValueError(f"time is not a number: {value!r}")
    unit = re.fullmatch(
        r"(\d+(?:\.\d+)?)\s*(s|sec|secs|second|seconds|min|mins|minute|minutes)",
        text,
        re.IGNORECASE,
    )
    if unit:
        amount = float(unit.group(1))
        if unit.group(2).lower().startswith("min"):
            return amount * 60
        return amount
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"time is not a number: {value!r}") from exc


def _seconds_from_pace(pace: object, distance_m: float | None) -> float | None:
    if _is_blank(pace) or isinstance(pace, bool):
        return None
    if isinstance(pace, (int, float)):
        if isinstance(pace, float) and math.isnan(pace):
            return None
        return float(pace)
    text = _clean_text(pace)
    if text is None:
        return None
    match = _PACE.match(text)
    if match:
        if distance_m is None or distance_m <= 0:
            return None
        pace_s = int(match.group(1)) * 60 + float(match.group(2))
        unit = match.group(3).lower()
        meters = 1609.344 if unit.startswith("mi") else 1000.0
        return (pace_s / meters) * distance_m
    if ":" in text and "/" not in text.lower() and "per" not in text.lower():
        return _parse_seconds(text)
    raise ValueError(f"pace is not a time: {pace!r}")


def _clean_text(value: object) -> str | None:
    text = str(value).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    if text.lower() in _MISSING:
        return None
    return text


def _is_blank(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and value.strip().lower() in _MISSING:
        return True
    return False
