# heart_rate.py — Karvonen zones, or contiguous LTHR zones from threshold HR.

"""Five zones from heart-rate reserve, or from lactate-threshold heart rate.
Later prescriptions and analysis should call zones_for or lthr_zones_for.
This module does not read a database.

target = resting + (max - resting) x percent

Zone 1 recovery is 50–60%, zone 2 easy/long 60–70%, zone 3 tempo 70–80%,
zone 4 threshold 80–90%, and zone 5 VO2max/race 90–100%. Beats are rounded
half up to a whole number.

LTHR zones use Friel running cuts at 85%, 90%, 95%, and 100% of LTHR,
mapped onto Rio's five zones with no gaps and no overlaps.

max_hr_from_age is the hook for a later age formula. It does not estimate.
"""

from __future__ import annotations

import math
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from engines.hr_config import HR_BOUND_HIGH, HR_BOUND_LOW, MAX_LOW, RESTING_HIGH

RESTING_LOW = Decimal(HR_BOUND_LOW)
RESTING_HIGH = Decimal(RESTING_HIGH)
MAX_LOW = Decimal(MAX_LOW)
MAX_HIGH = Decimal(HR_BOUND_HIGH)
BOUND_LOW = HR_BOUND_LOW
BOUND_HIGH = HR_BOUND_HIGH
LTHR_LOW = Decimal("100")
LTHR_HIGH = Decimal("220")

METHOD = "karvonen"
METHOD_LABEL = "Karvonen (heart rate reserve)"
METHOD_SENTENCE = "Zones use the Karvonen (heart rate reserve) method."
LTHR_METHOD = "lthr"
LTHR_METHOD_LABEL = "Threshold HR (LTHR)"
LTHR_METHOD_SENTENCE = "Zones use threshold heart rate (LTHR)."
LTHR_HELP = (
    "Your threshold heart rate is about your average heart rate for the last 20 minutes of a hard 30-minute solo effort."
)
SWITCH_PROMPT = "Switching will replace your edited zones."
SAFETY_NOTE = (
    "This is not medical advice. Stop and seek help if your heart rate stays unusually high or you feel unwell."
)

# Percent of heart-rate reserve, low then high. Names stay here so a stored
# boundary row only has to keep the zone number and the beats.
ZONES = (
    (1, "recovery", "Recovery", 50, 60),
    (2, "easy", "Easy / long", 60, 70),
    (3, "tempo", "Tempo", 70, 80),
    (4, "threshold", "Threshold", 80, 90),
    (5, "vo2", "VO2max / race", 90, 100),
)

LTHR_ZONES = (
    (1, "recovery", "Recovery", 0, 85),
    (2, "easy", "Easy / long", 85, 90),
    (3, "tempo", "Tempo", 90, 95),
    (4, "threshold", "Threshold", 95, 100),
    (5, "vo2", "VO2max / race", 100, 100),
)


class HeartRateInput(ValueError):
    """A resting heart rate, max heart rate, or zone boundary the runner can fix."""


def max_hr_from_age(age: object) -> None:
    """Reserved for a later age formula. This phase always asks for a measured max."""
    return None


def parse_bpm(value: object) -> Decimal | None:
    """A finite heart rate to one decimal, or None when it is not a real number."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            return None
        number = Decimal(str(value))
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            number = Decimal(text)
        except InvalidOperation:
            return None
    else:
        return None
    if not number.is_finite():
        return None
    return number.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def require_anchors(resting: object, maximum: object) -> tuple[Decimal, Decimal]:
    """Measured resting and max heart rate, or HeartRateInput with a sentence."""
    low = parse_bpm(resting)
    high = parse_bpm(maximum)
    if low is None or low < RESTING_LOW or low > RESTING_HIGH:
        raise HeartRateInput("Enter a resting heart rate between 30 and 100.")
    if high is None or high < MAX_LOW or high > MAX_HIGH:
        raise HeartRateInput("Enter a max heart rate between 140 and 230.")
    if high <= low:
        raise HeartRateInput("Max heart rate has to be above resting heart rate.")
    return low, high


def anchors_in_order(resting: Decimal, maximum: Decimal) -> bool:
    """True when max is above resting. Ranges already make this true today."""
    return maximum > resting


def karvonen_bpm(resting: Decimal, maximum: Decimal, percent: int) -> int:
    """Beats at this percent of heart-rate reserve, rounded half up."""
    rest = int((resting * 10).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    top = int((maximum * 10).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    raw = Decimal(rest) + Decimal(top - rest) * Decimal(percent) / Decimal(100)
    return int((raw / Decimal(10)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def round_bpm(value: object) -> int:
    """Whole beats, rounded half up. Matches karvonen_bpm and the golden fixtures."""
    number = value if isinstance(value, Decimal) else Decimal(str(value))
    return int(number.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def require_lthr(value: object) -> Decimal:
    """Measured threshold heart rate, or HeartRateInput with a sentence."""
    number = parse_bpm(value)
    if number is None or number < LTHR_LOW or number > LTHR_HIGH:
        raise HeartRateInput("Enter a threshold heart rate between 100 and 220.")
    return number


def lthr_cut_points(lthr: object) -> dict[str, int]:
    """Friel cuts rounded half up: 85%, 90%, 95%, and 100% of LTHR."""
    anchor = require_lthr(lthr)
    return {
        "c1": round_bpm(Decimal(85) / Decimal(100) * anchor),
        "c2": round_bpm(Decimal(90) / Decimal(100) * anchor),
        "c3": round_bpm(Decimal(95) / Decimal(100) * anchor),
        "c4": round_bpm(anchor),
    }


def _public_number(number: Decimal) -> int | float:
    if number == number.to_integral_value():
        return int(number)
    return float(number)


def _zone_row(spec: tuple, low_bpm: int, high_bpm: int) -> dict:
    number, key, name, low_percent, high_percent = spec
    return {
        "zone": number,
        "key": key,
        "name": name,
        "low_percent": low_percent,
        "high_percent": high_percent,
        "low_bpm": low_bpm,
        "high_bpm": high_bpm,
    }


def default_zones(resting: Decimal, maximum: Decimal) -> list[dict]:
    """The five Karvonen ranges for these anchors."""
    rows = []
    for spec in ZONES:
        rows.append(_zone_row(spec, karvonen_bpm(resting, maximum, spec[3]), karvonen_bpm(resting, maximum, spec[4])))
    return rows


def _bound_bpm(value: object) -> int | None:
    number = parse_bpm(value)
    if number is None:
        return None
    whole = int(number.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if whole < BOUND_LOW or whole > BOUND_HIGH:
        return None
    return whole


def normalize_bounds(resting: Decimal, maximum: Decimal, bounds: object) -> list[dict] | None:
    """Custom edges, or None when they are the Karvonen defaults.

    Five zones, each low below high, each edge shared with the next zone,
    and every beat from 30 through 230.
    """
    if not isinstance(bounds, list) or len(bounds) != 5:
        raise HeartRateInput("Zone boundaries have to stay in order.")
    found: dict[int, tuple[int, int]] = {}
    for row in bounds:
        if not isinstance(row, dict):
            raise HeartRateInput("Zone boundaries have to stay in order.")
        zone = row.get("zone")
        if isinstance(zone, bool) or not isinstance(zone, int) or zone not in range(1, 6) or zone in found:
            raise HeartRateInput("Zone boundaries have to stay in order.")
        low = _bound_bpm(row.get("low_bpm"))
        high = _bound_bpm(row.get("high_bpm"))
        if low is None or high is None:
            raise HeartRateInput("Enter a heart rate between 30 and 230.")
        if low >= high:
            raise HeartRateInput("Zone boundaries have to stay in order.")
        found[zone] = (low, high)
    if set(found) != {1, 2, 3, 4, 5}:
        raise HeartRateInput("Zone boundaries have to stay in order.")
    for zone in range(1, 5):
        if found[zone][1] != found[zone + 1][0]:
            raise HeartRateInput("Zone boundaries have to stay in order.")
    defaults = default_zones(resting, maximum)
    custom = []
    same = True
    for spec, default in zip(ZONES, defaults):
        low, high = found[spec[0]]
        if low != default["low_bpm"] or high != default["high_bpm"]:
            same = False
        custom.append(_zone_row(spec, low, high))
    if same:
        return None
    return custom


def zones_for(resting: object, maximum: object, bounds: object = None) -> dict:
    """The zones later prescriptions and post-run analysis should read.

    bounds is None for Karvonen defaults, or five zone rows the runner edited.
    A row that matches the defaults is stored as not custom.
    """
    low, high = require_anchors(resting, maximum)
    defaults = default_zones(low, high)
    custom = None
    if bounds is not None:
        custom = normalize_bounds(low, high, bounds)
    zones = custom if custom is not None else defaults
    return {
        "method": METHOD,
        "method_label": METHOD_LABEL,
        "method_sentence": METHOD_SENTENCE,
        "safety": SAFETY_NOTE,
        "zone_method": METHOD,
        "lthr": None,
        "resting_hr": _public_number(low),
        "max_hr": _public_number(high),
        "custom": custom is not None,
        "zones": zones,
    }


def default_lthr_zones(lthr: object) -> list[dict]:
    """The five contiguous LTHR ranges. Zone 1 starts at 30. Zone 5 ends at 230."""
    cuts = lthr_cut_points(lthr)
    edges = (
        (BOUND_LOW, cuts["c1"] - 1),
        (cuts["c1"], cuts["c2"] - 1),
        (cuts["c2"], cuts["c3"] - 1),
        (cuts["c3"], cuts["c4"] - 1),
        (cuts["c4"], BOUND_HIGH),
    )
    rows = []
    for spec, (low_bpm, high_bpm) in zip(LTHR_ZONES, edges):
        rows.append(_zone_row(spec, low_bpm, high_bpm))
    return rows


def normalize_lthr_bounds(lthr: object, bounds: object) -> list[dict] | None:
    """Custom LTHR edges, or None when they match the LTHR defaults.

    Five zones, each inside 30–230, contiguous, and strictly ordered.
    Resting and max heart rate are not used.
    """
    if not isinstance(bounds, list) or len(bounds) != 5:
        raise HeartRateInput("Zone boundaries have to stay in order.")
    found: dict[int, tuple[int, int]] = {}
    for row in bounds:
        if not isinstance(row, dict):
            raise HeartRateInput("Zone boundaries have to stay in order.")
        zone = row.get("zone")
        if isinstance(zone, bool) or not isinstance(zone, int) or zone not in range(1, 6) or zone in found:
            raise HeartRateInput("Zone boundaries have to stay in order.")
        low = _bound_bpm(row.get("low_bpm"))
        high = _bound_bpm(row.get("high_bpm"))
        if low is None or high is None:
            raise HeartRateInput("Enter a heart rate between 30 and 230.")
        if low >= high:
            raise HeartRateInput("Zone boundaries have to stay in order.")
        found[zone] = (low, high)
    if set(found) != {1, 2, 3, 4, 5}:
        raise HeartRateInput("Zone boundaries have to stay in order.")
    if found[1][0] != BOUND_LOW or found[5][1] != BOUND_HIGH:
        raise HeartRateInput("Zone boundaries have to stay in order.")
    for zone in range(1, 5):
        if found[zone][1] + 1 != found[zone + 1][0]:
            raise HeartRateInput("Zone boundaries have to stay in order.")
        if found[zone][0] >= found[zone + 1][0]:
            raise HeartRateInput("Zone boundaries have to stay in order.")
    defaults = default_lthr_zones(lthr)
    custom = []
    same = True
    for spec, default in zip(LTHR_ZONES, defaults):
        low, high = found[spec[0]]
        if low != default["low_bpm"] or high != default["high_bpm"]:
            same = False
        custom.append(_zone_row(spec, low, high))
    if same:
        return None
    return custom


def lthr_zones_for(lthr: object, bounds: object = None) -> dict:
    """Contiguous LTHR zones. Does not call require_anchors."""
    anchor = require_lthr(lthr)
    defaults = default_lthr_zones(anchor)
    custom = None
    if bounds is not None:
        custom = normalize_lthr_bounds(anchor, bounds)
    zones = custom if custom is not None else defaults
    return {
        "method": LTHR_METHOD,
        "method_label": LTHR_METHOD_LABEL,
        "method_sentence": LTHR_METHOD_SENTENCE,
        "safety": SAFETY_NOTE,
        "zone_method": LTHR_METHOD,
        "lthr": _public_number(anchor),
        "custom": custom is not None,
        "zones": zones,
        "cut_points": lthr_cut_points(anchor),
    }


def _stored_pair(raw: dict) -> tuple[int | float | None, int | float | None]:
    resting = parse_bpm(raw.get("resting_hr"))
    maximum = parse_bpm(raw.get("max_hr"))
    low = None
    high = None
    if resting is not None and RESTING_LOW <= resting <= RESTING_HIGH:
        low = _public_number(resting)
    if maximum is not None and MAX_LOW <= maximum <= MAX_HIGH:
        high = _public_number(maximum)
    if resting is not None and maximum is not None and maximum <= resting:
        return None, None
    if (low is None) != (high is None):
        return None, None
    return low, high


def empty_profile() -> dict:
    """No anchors yet. Zones stay empty until Karvonen or LTHR inputs are saved."""
    return {
        "method": METHOD,
        "method_label": METHOD_LABEL,
        "method_sentence": METHOD_SENTENCE,
        "safety": SAFETY_NOTE,
        "zone_method": METHOD,
        "lthr": None,
        "no_monitor": False,
        "resting_hr": None,
        "max_hr": None,
        "custom": False,
        "zones": [],
        "suggestions": [],
    }


def profile_from_stored(raw: dict) -> dict:
    """The API body for one stored row. A bad custom list falls back to the method defaults."""
    no_monitor = raw.get("no_monitor") is True
    method = raw.get("zone_method") if raw.get("zone_method") in (METHOD, LTHR_METHOD) else METHOD
    stored_lthr = parse_bpm(raw.get("lthr"))
    resting_hr, max_hr = _stored_pair(raw)
    bounds = raw.get("zones")
    if method == LTHR_METHOD and stored_lthr is not None and LTHR_LOW <= stored_lthr <= LTHR_HIGH:
        try:
            body = lthr_zones_for(stored_lthr, bounds if bounds else None)
        except HeartRateInput:
            body = lthr_zones_for(stored_lthr, None)
        body["no_monitor"] = no_monitor
        body["resting_hr"] = resting_hr
        body["max_hr"] = max_hr
        body["suggestions"] = []
        return body
    resting = parse_bpm(raw.get("resting_hr"))
    maximum = parse_bpm(raw.get("max_hr"))
    if resting is None or maximum is None or resting < RESTING_LOW or resting > RESTING_HIGH:
        body = empty_profile()
        body["no_monitor"] = no_monitor
        body["zone_method"] = method
        if stored_lthr is not None and LTHR_LOW <= stored_lthr <= LTHR_HIGH:
            body["lthr"] = _public_number(stored_lthr)
        return body
    if maximum < MAX_LOW or maximum > MAX_HIGH or maximum <= resting:
        body = empty_profile()
        body["no_monitor"] = no_monitor
        body["zone_method"] = method
        if stored_lthr is not None and LTHR_LOW <= stored_lthr <= LTHR_HIGH:
            body["lthr"] = _public_number(stored_lthr)
        return body
    try:
        body = zones_for(resting, maximum, bounds if bounds else None)
    except HeartRateInput:
        body = zones_for(resting, maximum, None)
    body["no_monitor"] = no_monitor
    body["zone_method"] = METHOD
    if stored_lthr is not None and LTHR_LOW <= stored_lthr <= LTHR_HIGH:
        body["lthr"] = _public_number(stored_lthr)
    body["suggestions"] = []
    return body
