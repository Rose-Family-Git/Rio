# race_gap.py — typed race splits against the race-split model.

"""Four typed cumulative splits, compared with race_splits.

Each gap is the 200 m between those splits. Within 3% of the model
gap is on track. The 3% line itself stays on track. Slower is behind.
Faster is ahead. The family is the pace band that typed gap ran.
Strava laps are not splits. No score.
"""

from __future__ import annotations

from decimal import Decimal

from engines.pace import PACE_ONTOLOGY_VERSION, race_splits
from engines.pace_config import get_pace_config
from engines.time_parse import TimeError, read_clock, read_paste

# The same band judge() uses. The line itself stays on track.
BAND = Decimal("0.03")
_MARKS = (200, 400, 600, 800)
_ON_TRACK = "on_track"
_BEHIND = "not_hitting"
_AHEAD = "smashing"
RACE_GAP_TYPED = "race_gap_typed"
RACE_GAP_ON_TRACK = "race_gap_on_track"
RACE_GAP_BEHIND = "race_gap_behind"
RACE_GAP_AHEAD = "race_gap_ahead"
RACE_GAP_NOT_TYPED = "race_gap_not_typed"
RACE_GAP_STRAVA_REFUSED = "race_gap_strava_refused"
_MARK_CODE = {
    _ON_TRACK: RACE_GAP_ON_TRACK,
    _BEHIND: RACE_GAP_BEHIND,
    _AHEAD: RACE_GAP_AHEAD,
}
# The continuous-run map. A band name from the pace file, then the family.
_FAMILY = {
    "max_velocity": "max_velocity",
    "speed": "speed",
    "race": "race_readiness",
    "speed_endurance": "speed_endurance",
    "anaerobic": "anaerobic_capacity",
    "aerobic_power": "aerobic_power",
    "threshold": "threshold",
    "steady": "steady",
    "easy": "aerobic",
}
_FAMILY_CODES = tuple(f"race_gap_family_{name}" for name in _FAMILY.values())
_ROW_CODES = (
    RACE_GAP_TYPED,
    RACE_GAP_NOT_TYPED,
    RACE_GAP_STRAVA_REFUSED,
)
_GAP_CODES = (RACE_GAP_ON_TRACK, RACE_GAP_BEHIND, RACE_GAP_AHEAD, *_FAMILY_CODES)
_BANNED = frozenset({"score", "probability", "readiness", "readiness_score"})
# Keys that mark a lap payload. A typed split is a clock or a bare number.
_LAP_KEYS = frozenset(
    {
        "laps",
        "strava_id",
        "moving_time",
        "moving_seconds",
        "elapsed_time",
        "elapsed_seconds",
        "average_heartrate",
        "average_hr",
        "max_heartrate",
        "start_date",
        "start_date_local",
    }
)


def race_gaps(goal: object, splits: object) -> dict:
    """The four gaps, each with a 3% mark and the family that gap ran.

    `splits` is four cumulative clocks, a list of those clocks, or one
    pasted list. A lap dict, a Strava row, and a list of laps return no
    gaps. The same typed splits and the same goal always return the same
    row. A goal `race_splits` refuses still raises.
    """
    if _is_laps(splits):
        return _refused(RACE_GAP_STRAVA_REFUSED)
    try:
        typed = _cumulative(splits)
    except (TimeError, ValueError, ArithmeticError):
        return _refused(RACE_GAP_NOT_TYPED)
    if typed is None:
        return _refused(RACE_GAP_NOT_TYPED)
    model = race_splits(goal)
    basis = model["basis_seconds"]
    model_seconds = tuple(model["seconds"])
    if len(model_seconds) != 4:
        raise ValueError("race splits are not the four marks")
    gaps = []
    previous_model = Decimal(0)
    previous_typed = Decimal(0)
    for index, end_m in enumerate(_MARKS):
        model_gap = model_seconds[index] - previous_model
        typed_gap = typed[index] - previous_typed
        previous_model = model_seconds[index]
        previous_typed = typed[index]
        if model_gap <= 0 or typed_gap <= 0:
            return _refused(RACE_GAP_NOT_TYPED)
        mark = _mark(typed_gap, model_gap)
        family = _family(typed_gap, basis)
        model_family = _family(model_gap, basis)
        codes = [_MARK_CODE[mark], _family_code(family)]
        _known(codes, _GAP_CODES)
        gaps.append(
            {
                "meters": end_m,
                "from_m": end_m - 200,
                "model_seconds": model_gap,
                "typed_seconds": typed_gap,
                "model_clock": _clock(model_gap),
                "typed_clock": _clock(typed_gap),
                "mark": mark,
                "family": family,
                "model_family": model_family,
                "reason_codes": codes,
            }
        )
    reason = model["reason_codes"][0]
    row = {
        "split_meters": list(_MARKS),
        "model_line": model["line"],
        "typed_line": " / ".join(_clock(item) for item in typed),
        "band": format(BAND, "f"),
        "gaps": gaps,
        "reason_codes": [reason, RACE_GAP_TYPED],
        "ontology_version": model["ontology_version"],
    }
    _reject(row)
    return row


def _refused(code: str) -> dict:
    if code not in _ROW_CODES or code == RACE_GAP_TYPED:
        raise ValueError("race gap refusal is not in the list")
    row = {
        "split_meters": list(_MARKS),
        "band": format(BAND, "f"),
        "gaps": [],
        "reason_codes": [code],
        "ontology_version": PACE_ONTOLOGY_VERSION,
    }
    _reject(row)
    return row


def _is_laps(value: object) -> bool:
    """A Strava row or a list of laps. The times on it are not read."""
    if isinstance(value, dict):
        if value.get("source") == "strava" or "strava_id" in value:
            return True
        ident = value.get("id")
        if isinstance(ident, str) and ident.startswith("strava-"):
            return True
        return bool(_LAP_KEYS & set(value))
    if isinstance(value, (list, tuple)) and value:
        return all(isinstance(item, dict) for item in value)
    return False


def _cumulative(value: object) -> tuple[Decimal, ...] | None:
    """Four increasing cumulative times, or None when they are not that."""
    if isinstance(value, str):
        reading = read_paste(value)
        if len(reading.splits) != 4:
            return None
        times = tuple(Decimal(item.seconds) for item in reading.splits)
    elif isinstance(value, (list, tuple)) and len(value) == 4:
        times = tuple(_one(item) for item in value)
    else:
        return None
    previous = Decimal(0)
    for item in times:
        if item <= previous:
            return None
        previous = item
    return times


def _one(value: object) -> Decimal:
    if isinstance(value, str):
        text = value.strip()
        if ":" in text:
            return read_clock(text).total
        return Decimal(text)
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("split is not a time")
    return Decimal(str(value))


def _mark(typed: Decimal, model: Decimal) -> str:
    """More than 3% slower is behind. More than 3% faster is ahead."""
    change = (typed - model) / model
    if change > BAND:
        return _BEHIND
    if change < -BAND:
        return _AHEAD
    return _ON_TRACK


def _family(gap: Decimal, basis: Decimal) -> str:
    """The band of this 200 m against the 800 the splits used."""
    ratio = gap * Decimal(800) / (Decimal(200) * basis)
    band = get_pace_config().band_for_ratio(ratio, basis)
    family = _FAMILY.get(band)
    if family is None:
        raise ValueError("race gap family is not in the list")
    return family


def _family_code(family: str) -> str:
    code = f"race_gap_family_{family}"
    if code not in _FAMILY_CODES:
        raise ValueError("race gap family is not in the list")
    return code


def _known(codes: list[str], allowed: tuple[str, ...]) -> None:
    for code in codes:
        if code not in allowed:
            raise ValueError("race gap reason code is not in the list")


def _clock(seconds: Decimal) -> str:
    """A tenth under a minute. A clock from a minute up. Extra places stay."""
    if seconds < 60:
        return _seconds_text(seconds)
    minutes = int(seconds // 60)
    remain = seconds - Decimal(minutes * 60)
    text = _seconds_text(remain)
    if len(text.split(".", 1)[0]) < 2:
        text = "0" + text
    return f"{minutes}:{text}"


def _seconds_text(seconds: Decimal) -> str:
    text = format(seconds, "f")
    if "." in text:
        whole, frac = text.split(".", 1)
        frac = frac.rstrip("0")
        text = whole if not frac else f"{whole}.{frac}"
    if "." not in text:
        text = f"{text}.0"
    return text


def _reject(row: dict) -> None:
    _walk(row)


def _walk(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _BANNED:
                raise ValueError(f"{key} is not a race gap field")
            _walk(item)
    elif isinstance(value, list):
        for item in value:
            _walk(item)
