# result.py — quality-day result to on_track, not_hitting, or smashing.

"""One entered result, compared with the session target.

Rep times use the shown family target. That target is family_share of
the 800 the family uses, over the rep. The day's targets, when the
caller passes them, are those shown seconds. A distance alone uses the
rep length from the template id. Within 3% is on track. Slower or
shorter than that is not hitting. Faster or longer than that is
smashing. Empty and unreadable input is ignored. No score.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from engines.pace import family_fraction, workout_recipe, workout_times
from engines.time_parse import TimeError, leading_structure, read_clock, require_800

_BAND = 0.03
# Float noise on an exact 3% line stays inside the band.
_BAND_SLACK = 1e-9
# Grade and target codes live on the actual. They are not session reason codes.
GRADE_ON_SHOWN_TARGET = "grade_on_shown_target"
GRADE_SHORT_OF_SHOWN_TARGET = "grade_short_of_shown_target"
GRADE_PAST_SHOWN_TARGET = "grade_past_shown_target"
TARGET_FAMILY_FRACTION = "target_family_fraction"
TARGET_PRESCRIBED_DISTANCE = "target_prescribed_distance"
ACTUAL_REASONS = (
    GRADE_ON_SHOWN_TARGET,
    GRADE_SHORT_OF_SHOWN_TARGET,
    GRADE_PAST_SHOWN_TARGET,
    TARGET_FAMILY_FRACTION,
    TARGET_PRESCRIBED_DISTANCE,
)
_GRADE_CODE = {
    "on_track": GRADE_ON_SHOWN_TARGET,
    "not_hitting": GRADE_SHORT_OF_SHOWN_TARGET,
    "smashing": GRADE_PAST_SHOWN_TARGET,
}
_SIX = Decimal("0.000001")
_TENTH = Decimal("0.1")
_EIGHT_HUNDRED = Decimal(800)
_REP = re.compile(r"_(\d+)_r\d+_x(\d+)$")
_TOKEN = re.compile(
    r"(\d+):(\d{2}(?:\.\d+)?)(?:\s*(?:seconds|second|secs|sec|s)\b)?"
    r"|(\d+(?:\.\d+)?)\s*(kilometers|kilometer|km|meters|meter|m|seconds|second|secs|sec|s)\b"
    r"|(\d+(?:\.\d+)?)\b",
    re.IGNORECASE,
)
_GAP = re.compile(
    r"^(?:[\s,;/]+|(?:in|at|for|avg|average|rep|reps|time|times|pace|of|the|a|an|on|and|x)\b\s*)*$",
    re.IGNORECASE,
)
_COUNT_GAP = re.compile(r"^[\s,;]*x[\s,;]*$", re.IGNORECASE)


def goal_seconds(mark: object) -> float | None:
    """Seconds in an 800 time such as 1:55.0. Anything else is unusable."""
    try:
        return float(require_800(mark, invalid_message="800 time is not a mark").total)
    except TimeError:
        return None


def _rep_match(template_id: object) -> re.Match | None:
    if not isinstance(template_id, str):
        return None
    return _REP.search(template_id.strip())


def rep_meters(template_id: object) -> int | None:
    """Rep length written in a frozen id. The rep count is not the target."""
    found = _rep_match(template_id)
    if found is None:
        return None
    meters = int(found.group(1))
    if meters <= 0:
        return None
    return meters


def rep_count(template_id: object) -> int | None:
    """Reps named by a frozen id. One is a single continuous effort."""
    found = _rep_match(template_id)
    if found is None:
        return None
    count = int(found.group(2))
    if count <= 0:
        return None
    return count


def result_box_count(template_id: object) -> int:
    """One box per rep. Continuous work, and an id with no count, stay one."""
    count = rep_count(template_id)
    if count is None or count < 2:
        return 1
    return count


def filled_times(values: object) -> str:
    """Times that were entered, in order. Empty boxes are left out."""
    if not isinstance(values, (list, tuple)):
        return ""
    parts = []
    for value in values:
        token = _time_token(value)
        if token is not None:
            parts.append(token)
    return ", ".join(parts)


def _time_token(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = round(float(value), 2)
    if number <= 0:
        return None
    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def parse_result(text: object) -> dict | None:
    """Times, one distance, or one distance with times. None if unreadable.

    A leading `3 × 800` is structure. Those meters are not a time.
    """
    if not isinstance(text, str):
        return None
    raw = text.strip()
    if not raw:
        return None
    structure, rest = leading_structure(raw)
    if structure is None:
        return _parse_pieces(raw)
    body = _parse_pieces(rest.strip()) if rest.strip() else None
    if rest.strip() and body is None:
        return None
    found = {
        "text": structure.text,
        "count": structure.count,
        "meters": structure.meters,
        "reason": structure.reason,
    }
    if body is None:
        return {
            "kind": "structure",
            "numbers": [],
            "distance": None,
            "times": [],
            "structure": found,
        }
    body["structure"] = found
    return body


def _parse_pieces(raw: str) -> dict | None:
    """Times and distances after any structure prefix has been set aside."""
    if not raw:
        return None
    pieces: list[dict] = []
    cursor = 0
    for match in _TOKEN.finditer(raw):
        gap = raw[cursor:match.start()]
        if not _GAP.fullmatch(gap):
            return None
        cursor = match.end()
        piece = _piece(match)
        if piece is None:
            return None
        piece["gap"] = gap
        pieces.append(piece)
    if not _GAP.fullmatch(raw[cursor:]):
        return None
    if (
        len(pieces) > 1
        and pieces[0]["unit"] == ""
        and isinstance(pieces[0]["value"], int)
        and _COUNT_GAP.fullmatch(pieces[1]["gap"])
    ):
        pieces = pieces[1:]
    if not pieces:
        return None
    distances = [piece for piece in pieces if piece["kind"] == "distance"]
    times = [piece for piece in pieces if piece["kind"] == "time"]
    if len(distances) > 1 or (not distances and not times):
        return None
    numbers = [piece["value"] for piece in pieces]
    if distances and not times:
        return {
            "kind": "distance",
            "numbers": numbers,
            "distance": distances[0]["value"],
            "times": [],
        }
    if times and not distances:
        return {
            "kind": "pace",
            "numbers": numbers,
            "distance": None,
            "times": [piece["value"] for piece in times],
        }
    return {
        "kind": "pace_at",
        "numbers": numbers,
        "distance": distances[0]["value"],
        "times": [piece["value"] for piece in times],
    }


def family_share(template_id: object, base_seconds: object) -> Decimal | None:
    """The family's fraction of an 800 of `base_seconds` seconds.

    A smaller share is faster. Threshold and aerobic power are the lines
    at that 800. The other families are the constant multipliers. None
    when the template or the 800 cannot be read.
    """
    recipe = workout_recipe(template_id)
    if recipe is None:
        return None
    seconds = _decimal(base_seconds)
    if seconds is None or seconds <= 0:
        return None
    try:
        return family_fraction(str(recipe.get("family") or ""), seconds)
    except ValueError:
        return None


def day_targets(
    template_id: object,
    goal: object,
    *,
    goal_mark: object = None,
    on: object = None,
    current: object = None,
    start: object = None,
    goal_date: object = None,
    logs: object = None,
    easy_pace: object = None,
    easy_unit: object = None,
    pace_in_use_seconds: object = None,
    anchor_seconds: object = None,
    actuals: object = None,
    activities: object = None,
) -> list[float]:
    """The per-rep seconds the day showed.

    With the current mark and the season dates, this is the clock
    `workout_times` already prints. Otherwise each rep is family_share
    of the goal 800, rounded the same way that clock rounds.
    """
    shown = _scheduled_targets(
        template_id,
        goal,
        goal_mark=goal_mark,
        on=on,
        current=current,
        start=start,
        goal_date=goal_date,
        logs=logs,
        easy_pace=easy_pace,
        easy_unit=easy_unit,
        pace_in_use_seconds=pace_in_use_seconds,
        anchor_seconds=anchor_seconds,
        actuals=actuals,
        activities=activities,
    )
    if shown:
        return shown
    return _seconds_from_share(template_id, goal, family_share(template_id, _goal_number(goal)))


def judge(
    template_id: object,
    text: object,
    goal: float | None,
    targets: object = None,
) -> dict | None:
    """Map one result onto a mark. None means empty or invalid, so ignore it.

    Times use the shown family target (`family_share`). `targets` is the
    day's shown per-rep seconds. Without that list, the target is
    family_share of the goal 800 over the rep. A distance alone uses the
    rep length from the template id. The band stays 3 percent.
    """
    parsed = parse_result(text)
    if parsed is None or parsed.get("kind") == "structure":
        return None
    rep = rep_meters(template_id)
    if rep is None:
        return None
    if parsed["kind"] == "distance":
        mark = _against(
            float(parsed["distance"]),
            float(rep),
            high="smashing",
            low="not_hitting",
        )
        pace = False
    else:
        distance = rep if parsed["distance"] is None else float(parsed["distance"])
        if distance <= 0:
            return None
        shown = _target_numbers(targets)
        if not shown:
            shown = _seconds_from_share(template_id, goal, family_share(template_id, goal))
        target = _pace_from_shown(shown, distance, rep)
        if target is None:
            return None
        actual = sum(float(item) for item in parsed["times"]) / len(parsed["times"])
        mark = _against(actual, target, high="not_hitting", low="smashing")
        pace = True
    if mark is None:
        return None
    code = _GRADE_CODE.get(mark)
    if code is None:
        return None
    target_code = TARGET_FAMILY_FRACTION if pace else TARGET_PRESCRIBED_DISTANCE
    return {
        "numbers": list(parsed["numbers"]),
        "mark": mark,
        "reason_codes": [code, target_code],
    }


def _scheduled_targets(
    template_id: object,
    goal: object,
    *,
    goal_mark: object,
    on: object,
    current: object,
    start: object,
    goal_date: object,
    logs: object,
    easy_pace: object,
    easy_unit: object,
    pace_in_use_seconds: object = None,
    anchor_seconds: object = None,
    actuals: object = None,
    activities: object = None,
) -> list[float]:
    """Shown rep seconds from the same clock the session page prints."""
    mark = goal_mark if isinstance(goal_mark, str) and goal_mark.strip() else None
    if mark is None and isinstance(goal, str) and ":" in goal:
        mark = goal.strip()
    on_day = _as_day(on)
    start_day = _as_day(start)
    goal_day = _as_day(goal_date)
    if mark is None or current is None or on_day is None or start_day is None or goal_day is None:
        return []
    try:
        extra = {}
        if pace_in_use_seconds is None and (actuals is not None or activities is not None):
            from ui.season_efforts import pace_kwargs_for

            extra = pace_kwargs_for(
                start_mark=current,
                goal_mark=mark,
                start=start_day,
                goal_date=goal_day,
                on=on_day,
                actuals=actuals,
                activities=activities,
            )
        elif pace_in_use_seconds is not None:
            extra["pace_in_use_seconds"] = pace_in_use_seconds
            if anchor_seconds is not None:
                extra["anchor_seconds"] = anchor_seconds
        clock = workout_times(
            template_id,
            current_mark=current,
            goal_mark=mark,
            start=start_day,
            goal_date=goal_day,
            on=on_day,
            logs=logs if isinstance(logs, (list, tuple)) else None,
            easy_pace=easy_pace,
            easy_unit=easy_unit,
            **extra,
        )
    except (TypeError, ValueError):
        return []
    if not isinstance(clock, dict):
        return []
    return _target_numbers(clock.get("reps"), key="seconds")


def _seconds_from_share(template_id: object, goal: object, share: Decimal | None) -> list[float]:
    """Per-rep seconds at family_share of the goal. Tenths, half up."""
    if share is None:
        return []
    seconds = _goal_number(goal)
    if seconds is None:
        return []
    recipe = workout_recipe(template_id)
    if recipe is None:
        return []
    distances = recipe.get("distances") or []
    base = Decimal(str(seconds))
    found: list[float] = []
    for meters in distances:
        if isinstance(meters, bool) or not isinstance(meters, (int, float)):
            continue
        raw = (Decimal(int(meters)) * base / _EIGHT_HUNDRED) * share
        found.append(float(_tenths(raw)))
    return found


def _pace_from_shown(shown: list[float], distance: float, rep: int) -> float | None:
    """Mean shown rep time, scaled when the logged distance is not the rep."""
    if not shown:
        return None
    target = _mean(shown)
    if target <= 0:
        return None
    if rep > 0 and distance != float(rep):
        target = float(Decimal(str(target)) * Decimal(str(distance)) / Decimal(rep))
    if target <= 0:
        return None
    return target


def _target_numbers(values: object, *, key: str | None = None) -> list[float]:
    """Positive seconds from a list of numbers or of rep rows."""
    if not isinstance(values, (list, tuple)):
        return []
    found: list[float] = []
    for item in values:
        if key is not None:
            if not isinstance(item, dict):
                continue
            item = item.get(key)
        number = _plain(item)
        if number is None or number <= 0:
            continue
        found.append(number)
    return found


def _goal_number(goal: object) -> float | None:
    if isinstance(goal, str):
        return goal_seconds(goal)
    return _plain(goal)


def _plain(value: object) -> float | None:
    if isinstance(value, Decimal):
        number = float(value)
    elif isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    else:
        number = float(value)
    if number <= 0:
        return None
    return number


def _mean(values: list[float]) -> float:
    total = sum((Decimal(str(item)) for item in values), Decimal(0))
    return float(total / Decimal(len(values)))


def _tenths(value: Decimal) -> Decimal:
    quiet = value.quantize(_SIX, rounding=ROUND_HALF_UP)
    return quiet.quantize(_TENTH, rounding=ROUND_HALF_UP)


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = Decimal(str(value).strip()) if isinstance(value, str) else Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None
    if not number.is_finite():
        return None
    return number


def _as_day(value: object) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    return None


def _against(actual: float, target: float, *, high: str, low: str) -> str | None:
    """More than 3% above or below the target. The 3% line itself stays on track."""
    if actual <= 0 or target <= 0:
        return None
    change = (actual - target) / target
    if change > _BAND + _BAND_SLACK:
        return high
    if change < -(_BAND + _BAND_SLACK):
        return low
    return "on_track"


def _piece(match: re.Match) -> dict | None:
    if match.group(1) is not None:
        try:
            reading = read_clock(f"{match.group(1)}:{match.group(2)}")
        except TimeError:
            return None
        value = float(reading.total)
        kind = "time"
        unit = "s"
    elif match.group(3) is not None:
        value = float(match.group(3))
        unit_name = match.group(4).lower()
        if unit_name in ("km", "kilometer", "kilometers"):
            value *= 1000
            kind = "distance"
        elif unit_name in ("m", "meter", "meters"):
            kind = "distance"
        else:
            kind = "time"
        unit = "m" if kind == "distance" else "s"
    else:
        value = float(match.group(5))
        kind = "time"
        unit = ""
    if value <= 0:
        return None
    return {"kind": kind, "value": _whole(value), "unit": unit}


def _whole(value: float) -> float | int:
    if value.is_integer():
        return int(value)
    return value
