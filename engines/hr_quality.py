# hr_quality.py — mark suspect native heart-rate samples in memory.

"""Watch glitches are flagged on the stored native samples. Stored bytes
are never rewritten. Cut-offs live in this block so a later spec can move
them. Classification is rules, not a model.
"""

from __future__ import annotations

import math
from typing import Iterable

# Stream bounds. Entered-value bounds in heart_rate.py stay as they are.
HR_MIN = 30
HR_MAX = 230

# Single-point spike: both neighbours differ by more than this, same direction.
SPIKE_NEIGHBOUR_BPM = 12

# Multi-second spike: faster than this, and HR returns.
SPIKE_RATE_BPM_PER_S = 10
SPIKE_RETURN_S = 10
SPIKE_RETURN_BPM = 8

# Gaps longer than this are marked. zone_time still caps the counted span at 30 s.
GAP_S = 30

# Cadence-lock candidate.
LOCK_SHARE = 0.80
LOCK_BAND_BPM = 5
LOCK_MIN_S = 60
LOCK_HR_SD = 4.0
LOCK_CADENCE_SD = 5.0

# Pace decoupling that confirms a candidate.
FLAT_ROBUST_BPM = 4.0
SPEED_CHANGE_SHARE = 0.08
SPEED_HOLD_SHARE = 0.03
PRIOR_S = 30

# No-cadence / TCX fallback.
FALLBACK_MIN_S = 90
FALLBACK_HR_SD = 1.5
FALLBACK_RISE_BPM = 15.0

# Clean-share trust.
TIZ_SHARE = 0.70
HINT_SHARE = 0.85

# Hilly when altitude exists.
HILL_M_PER_KM = 10.0

INCOMPLETE = "Heart rate incomplete for this run."
UNRELIABLE = "Heart rate looked unreliable for part of this run."
LOWER_CONFIDENCE = "Lower confidence"

FLAGS = ("clean", "out_of_range", "spike", "cadence_lock", "gap")
INTERVAL_FAMILIES = frozenset({"se", "spd", "an", "rr", "mv", "ap"})
INTERVAL_KINDS = frozenset({"interval", "track", "reps"})


def flag_samples(
    time_s,
    hr_bpm,
    cadence_spm=None,
    speed_mps=None,
    cadence_unit: str = "spm",
) -> list[str]:
    """One flag per sample. Inputs are not mutated. Same length as hr_bpm."""
    times = _numbers(time_s)
    rates = _numbers(hr_bpm)
    n = len(rates)
    if n == 0:
        return []
    if len(times) < n:
        times = times + [float(i) for i in range(len(times), n)]
    flags = ["clean"] * n
    cadence = _optional_series(cadence_spm, n)
    speed = _optional_series(speed_mps, n)
    usable_cadence = _usable_cadence(cadence, cadence_unit)

    for index, bpm in enumerate(rates):
        if bpm is None or bpm < HR_MIN or bpm > HR_MAX:
            flags[index] = "out_of_range"

    for index in range(1, n):
        if times[index] is None or times[index - 1] is None:
            continue
        if times[index] - times[index - 1] > GAP_S:
            if flags[index] == "clean":
                flags[index] = "gap"

    _mark_single_spikes(rates, flags)
    _mark_returning_spikes(times, rates, flags)

    if usable_cadence:
        _mark_cadence_lock(times, rates, cadence, speed, flags)
    else:
        _mark_fallback_lock(times, rates, speed, flags)
    return flags


def clean_share(time_s, flags) -> float:
    """Clean moving time divided by moving time. Spans use the 30 s cap."""
    times = _numbers(time_s)
    marks = list(flags or [])
    limit = min(len(times), len(marks))
    moving = 0.0
    clean = 0.0
    for index in range(limit - 1):
        start = times[index]
        end = times[index + 1]
        if start is None or end is None or end <= start:
            continue
        span = end - start
        if span > GAP_S:
            span = float(GAP_S)
        moving += span
        if marks[index] == "clean":
            clean += span
    if moving <= 0:
        return 0.0
    return clean / moving


def trust_for_share(share: float) -> dict:
    """70% shows time in zone. 85% may feed later drift, easy-run, and fatigue checks."""
    value = float(share)
    show_tiz = value >= TIZ_SHARE
    use_hints = value >= HINT_SHARE
    return {
        "clean_share": value,
        "show_tiz": show_tiz,
        "use_for_drift": use_hints,
        "use_for_easy": use_hints,
        "use_for_fatigue": use_hints,
        "message": "" if show_tiz else INCOMPLETE,
        "zone_breakdown": show_tiz,
    }


def tiz_confidence(
    *,
    session_kind: object = None,
    family: object = None,
    elevation_gain_m: object = None,
    distance_km: object = None,
    altitude_m: object = None,
) -> str:
    """Lower confidence on interval/track sessions and hilly runs."""
    kind = str(session_kind or "").strip().casefold()
    fam = str(family or "").strip().casefold()
    if kind in INTERVAL_KINDS or fam in INTERVAL_FAMILIES:
        return LOWER_CONFIDENCE
    gain = _float(elevation_gain_m)
    distance = _float(distance_km)
    if gain is None and altitude_m is not None:
        gain = elevation_gain(altitude_m)
    if gain is not None and distance is not None and distance > 0:
        if gain / distance > HILL_M_PER_KM:
            return LOWER_CONFIDENCE
    return ""


def elevation_gain(altitude_m) -> float | None:
    """Climb from altitude samples. Packed 0 and missing values are absent."""
    series = _optional_series(altitude_m, None) or []
    values = [item for item in series if item is not None and item != 0]
    if len(values) < 2:
        return None
    gain = 0.0
    for before, after in zip(values, values[1:]):
        delta = after - before
        if delta > 0:
            gain += delta
    return gain


def assess_stream(
    time_s,
    hr_bpm,
    cadence_spm=None,
    speed_mps=None,
    cadence_unit: str = "spm",
    *,
    session_kind: object = None,
    family: object = None,
    elevation_gain_m: object = None,
    distance_km: object = None,
    altitude_m: object = None,
) -> dict:
    """Flags, clean share, trust, and the calm display line for one run."""
    flags = flag_samples(
        time_s,
        hr_bpm,
        cadence_spm=cadence_spm,
        speed_mps=speed_mps,
        cadence_unit=cadence_unit,
    )
    share = clean_share(time_s, flags)
    trust = trust_for_share(share)
    locked = any(flag == "cadence_lock" for flag in flags)
    confidence = tiz_confidence(
        session_kind=session_kind,
        family=family,
        elevation_gain_m=elevation_gain_m,
        distance_km=distance_km,
        altitude_m=altitude_m,
    )
    message = trust["message"]
    hide = not trust["show_tiz"]
    if locked:
        message = UNRELIABLE
        hide = True
        trust = dict(trust)
        trust["show_tiz"] = False
        trust["zone_breakdown"] = False
        trust["use_for_drift"] = False
        trust["use_for_easy"] = False
        trust["use_for_fatigue"] = False
        trust["message"] = UNRELIABLE
    return {
        "flags": flags,
        "clean_share": share,
        "trust": trust,
        "unreliable": locked,
        "hide": hide,
        "message": message,
        "tiz_confidence": confidence if not hide else "",
        "confidence": "low" if (not _usable_cadence(_optional_series(cadence_spm, len(flags)), cadence_unit) and locked) else "",
    }


def filtered_zone_stream(
    payload: object,
    *,
    session_kind: object = None,
    family: object = None,
    distance_m: object = None,
) -> dict | None:
    """Parsed native stream with in-memory flags. None when the stream is missing.

    Quality problems hide the breakdown and set message. They never raise.
    """
    try:
        series = series_from_payload(payload)
        if series is None:
            return None
        distance_km = None
        meters = _float(distance_m)
        if meters is not None and meters > 0:
            distance_km = meters / 1000.0
        assessed = assess_stream(
            series["time"],
            series["hr"],
            cadence_spm=series.get("cadence"),
            speed_mps=series.get("speed"),
            cadence_unit=str(series.get("cadence_unit") or "none"),
            session_kind=session_kind,
            family=family,
            distance_km=distance_km,
            altitude_m=series.get("altitude"),
        )
        stream = {
            "time": [int(item) if item is not None else 0 for item in series["time"]],
            "hr": [int(item) if item is not None else 0 for item in series["hr"]],
            "flags": assessed["flags"],
            "clean_share": assessed["clean_share"],
            "trust": assessed["trust"],
            "hide": assessed["hide"],
            "message": assessed["message"],
            "tiz_confidence": assessed["tiz_confidence"],
            "unreliable": assessed["unreliable"],
        }
        return stream
    except Exception:
        return None


def series_from_payload(payload: object) -> dict | None:
    """Native series from a parse_hr_stream payload or a parsed {time, hr} stream."""
    if not isinstance(payload, dict):
        return None
    if isinstance(payload.get("heartrate"), dict) and isinstance(payload.get("time"), dict):
        times = payload["time"].get("data")
        rates = payload["heartrate"].get("data")
        cadence = None
        speed = None
        altitude = None
        if isinstance(payload.get("cadence"), dict):
            cadence = payload["cadence"].get("data")
        if isinstance(payload.get("speed"), dict):
            speed = payload["speed"].get("data")
        if isinstance(payload.get("altitude"), dict):
            altitude = payload["altitude"].get("data")
        unit = payload.get("cadence_unit") or "none"
        kept_t: list = []
        kept_hr: list = []
        kept_cad: list = []
        kept_spd: list = []
        kept_alt: list = []
        if not isinstance(times, list) or not isinstance(rates, list):
            return None
        count = min(len(times), len(rates), 20000)
        for index in range(count):
            moment = _float(times[index])
            bpm = _float(rates[index])
            if moment is None or bpm is None or bpm <= 0:
                continue
            if kept_t and moment < kept_t[-1]:
                continue
            kept_t.append(moment)
            kept_hr.append(bpm)
            kept_cad.append(_series_at(cadence, index))
            kept_spd.append(_series_at(speed, index))
            kept_alt.append(_series_at(altitude, index))
        if len(kept_t) < 2:
            return None
        return {
            "time": kept_t,
            "hr": kept_hr,
            "cadence": kept_cad,
            "speed": kept_spd,
            "altitude": kept_alt,
            "cadence_unit": unit if isinstance(unit, str) else "none",
        }
    times = payload.get("time")
    rates = payload.get("hr")
    if not isinstance(times, list) or not isinstance(rates, list) or len(times) < 2:
        return None
    return {
        "time": list(times),
        "hr": list(rates),
        "cadence": payload.get("cadence"),
        "speed": payload.get("speed"),
        "altitude": payload.get("altitude"),
        "cadence_unit": payload.get("cadence_unit") or "none",
        "flags": payload.get("flags"),
    }


def _mark_single_spikes(rates: list, flags: list[str]) -> None:
    for index in range(1, len(rates) - 1):
        if flags[index] != "clean":
            continue
        left, mid, right = rates[index - 1], rates[index], rates[index + 1]
        if left is None or mid is None or right is None:
            continue
        up = mid - left > SPIKE_NEIGHBOUR_BPM and mid - right > SPIKE_NEIGHBOUR_BPM
        down = left - mid > SPIKE_NEIGHBOUR_BPM and right - mid > SPIKE_NEIGHBOUR_BPM
        if up or down:
            flags[index] = "spike"


def _mark_returning_spikes(times: list, rates: list, flags: list[str]) -> None:
    last_clean = None
    index = 0
    n = len(rates)
    while index < n:
        if flags[index] != "clean" or rates[index] is None or times[index] is None:
            index += 1
            continue
        if last_clean is None:
            last_clean = index
            index += 1
            continue
        dt = times[index] - times[last_clean]
        if dt <= 0:
            index += 1
            continue
        rate = abs(rates[index] - rates[last_clean]) / dt
        if rate <= SPIKE_RATE_BPM_PER_S:
            last_clean = index
            index += 1
            continue
        pre = rates[last_clean]
        returned = None
        look = index
        while look < n:
            if times[look] is None:
                look += 1
                continue
            if times[look] - times[index] > SPIKE_RETURN_S:
                break
            if (
                flags[look] == "clean"
                and rates[look] is not None
                and abs(rates[look] - pre) <= SPIKE_RETURN_BPM
                and look > index
                and _spike_settled(rates, flags, look, pre)
            ):
                returned = look
                break
            look += 1
        if returned is None:
            last_clean = index
            index += 1
            continue
        for mark in range(index, returned):
            if flags[mark] == "clean":
                flags[mark] = "spike"
        last_clean = returned
        index = returned


def _spike_settled(rates, flags, index: int, pre: float) -> bool:
    """Returned when this sample is back near the pre-jump level and the next sample stays there."""
    nxt = index + 1
    if nxt >= len(rates):
        return True
    if flags[nxt] != "clean" or rates[nxt] is None:
        return True
    if abs(rates[nxt] - pre) > SPIKE_RETURN_BPM:
        return False
    return abs(rates[index] - rates[nxt]) <= 5


def _mark_cadence_lock(times, rates, cadence, speed, flags) -> None:
    n = len(rates)
    index = 0
    while index < n:
        if not _in_band(rates[index], cadence[index] if cadence else None) or flags[index] != "clean":
            index += 1
            continue
        end = index
        while end + 1 < n and flags[end + 1] == "clean" and _window_ok(
            times, rates, cadence, flags, index, end + 1, fallback=False, require_duration=False
        ):
            end += 1
        long_enough = _window_ok(times, rates, cadence, flags, index, end, fallback=False)
        if long_enough and _decoupled(times, rates, speed, index, end):
            for mark in range(index, end + 1):
                if flags[mark] == "clean":
                    flags[mark] = "cadence_lock"
            index = end + 1
            continue
        if long_enough:
            index = end + 1
            continue
        index += 1


def _mark_fallback_lock(times, rates, speed, flags) -> None:
    n = len(rates)
    index = 0
    while index < n:
        if flags[index] != "clean" or rates[index] is None:
            index += 1
            continue
        end = index
        while end + 1 < n and flags[end + 1] == "clean" and _window_ok(
            times, rates, None, flags, index, end + 1, fallback=True, require_duration=False
        ):
            end += 1
        if (
            _window_ok(times, rates, None, flags, index, end, fallback=True)
            and _fallback_rise(times, rates, flags, index)
            and _decoupled(times, rates, speed, index, end)
        ):
            for mark in range(index, end + 1):
                if flags[mark] == "clean":
                    flags[mark] = "cadence_lock"
            index = end + 1
            continue
        if _window_ok(times, rates, None, flags, index, end, fallback=True):
            index = end + 1
            continue
        index += 1


def _window_ok(
    times, rates, cadence, flags, start: int, end: int, *, fallback: bool, require_duration: bool = True
) -> bool:
    if end < start:
        return False
    duration = _duration(times, start, end)
    need = FALLBACK_MIN_S if fallback else LOCK_MIN_S
    # A 1 Hz stretch of N samples covers N seconds even when the last stamp is N-1.
    covered = max(duration, float(end - start + 1) if duration >= (end - start) else duration)
    if require_duration and covered < need and duration < need:
        return False
    hr_vals = []
    cad_vals = []
    clean = 0
    in_band = 0
    for index in range(start, end + 1):
        if flags[index] != "clean" or rates[index] is None:
            continue
        clean += 1
        hr_vals.append(rates[index])
        if cadence is not None:
            cad = cadence[index]
            if cad is not None:
                cad_vals.append(cad)
            if _in_band(rates[index], cad):
                in_band += 1
    if clean <= 0 or not hr_vals:
        return False
    if fallback:
        return _sd(hr_vals) <= FALLBACK_HR_SD or _robust_range(hr_vals) <= FALLBACK_HR_SD
    if clean and (in_band / clean) < LOCK_SHARE:
        return False
    if _sd(hr_vals) > LOCK_HR_SD:
        return False
    if cad_vals and _sd(cad_vals) > LOCK_CADENCE_SD:
        return False
    return True


def _decoupled(times, rates, speed, start: int, end: int) -> bool:
    hr_vals = [rates[index] for index in range(start, end + 1) if rates[index] is not None]
    if not hr_vals:
        return False
    speeds = []
    if speed is not None:
        speeds = [speed[index] for index in range(start, end + 1) if speed[index] is not None and speed[index] > 0]
    if len(speeds) >= 2:
        flat = _robust_range(hr_vals) <= FLAT_ROBUST_BPM
        change = (max(speeds) - min(speeds)) / max(min(speeds), 1e-9)
        if flat and change >= SPEED_CHANGE_SHARE:
            return True
        prior_speed = _prior_values(times, speed, start, PRIOR_S)
        if prior_speed:
            prior_mid = _median(prior_speed)
            onset_speed = speeds[: max(1, min(len(speeds), 10))]
            held = prior_mid > 0 and all(abs(item - prior_mid) / prior_mid <= SPEED_HOLD_SHARE for item in onset_speed)
            jumped = _onset_jump(times, rates, start)
            later = not _tracks_speed(rates, speed, start, end)
            if jumped and held and later:
                return True
    return False


def _fallback_rise(times, rates, flags, start: int) -> bool:
    prior = []
    for index in range(start):
        if flags[index] != "clean" or rates[index] is None or times[index] is None or times[start] is None:
            continue
        if times[start] - times[index] <= PRIOR_S:
            prior.append(rates[index])
    if not prior:
        return False
    onset = [rates[index] for index in range(start, min(len(rates), start + 10)) if rates[index] is not None]
    if not onset:
        return False
    return (_median(onset) - _median(prior)) >= FALLBACK_RISE_BPM


def _onset_jump(times, rates, start: int) -> bool:
    prior = _prior_values(times, rates, start, PRIOR_S)
    onset = [rates[index] for index in range(start, min(len(rates), start + 10)) if rates[index] is not None]
    if not prior or not onset:
        return False
    return (_median(onset) - _median(prior)) >= 12


def _tracks_speed(rates, speed, start: int, end: int) -> bool:
    if speed is None:
        return False
    pairs = [
        (rates[index], speed[index])
        for index in range(start, end + 1)
        if rates[index] is not None and speed[index] is not None and speed[index] > 0
    ]
    if len(pairs) < 8:
        return False
    hr = [item[0] for item in pairs]
    spd = [item[1] for item in pairs]
    if _sd(spd) <= 0 or _sd(hr) <= 0:
        return False
    corr = _corr(hr, spd)
    return corr >= 0.6


def _prior_values(times, series, start: int, window: float) -> list[float]:
    if series is None or start <= 0 or times[start] is None:
        return []
    found = []
    for index in range(start):
        if times[index] is None:
            continue
        if times[start] - times[index] <= window:
            value = series[index]
            if value is not None:
                found.append(value)
    return found


def _duration(times, start: int, end: int) -> float:
    if times[start] is None or times[end] is None:
        return float(end - start)
    return float(times[end] - times[start])


def _in_band(bpm, cadence) -> bool:
    if bpm is None or cadence is None:
        return False
    return abs(bpm - cadence) <= LOCK_BAND_BPM


def _usable_cadence(cadence, unit: object) -> bool:
    if str(unit or "") != "spm":
        return False
    if not cadence:
        return False
    return any(value is not None and value > 0 for value in cadence)


def _sd(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    var = sum((item - mean) ** 2 for item in values) / len(values)
    return math.sqrt(var)


def _robust_range(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return _percentile(ordered, 9 / 10) - _percentile(ordered, 1 / 10)


def _percentile(ordered: list[float], share: float) -> float:
    if not ordered:
        return 0.0
    if len(ordered) == 1:
        return ordered[0]
    pos = (len(ordered) - 1) * share
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    frac = pos - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _corr(left: list[float], right: list[float]) -> float:
    n = min(len(left), len(right))
    if n < 2:
        return 0.0
    mean_l = sum(left[:n]) / n
    mean_r = sum(right[:n]) / n
    num = sum((left[i] - mean_l) * (right[i] - mean_r) for i in range(n))
    den_l = math.sqrt(sum((left[i] - mean_l) ** 2 for i in range(n)))
    den_r = math.sqrt(sum((right[i] - mean_r) ** 2 for i in range(n)))
    if den_l <= 0 or den_r <= 0:
        return 0.0
    return num / (den_l * den_r)


def _numbers(values) -> list:
    if not isinstance(values, Iterable) or isinstance(values, (str, bytes)):
        return []
    return [_float(item) for item in values]


def _optional_series(values, n: int | None):
    if values is None:
        return None
    if not isinstance(values, Iterable) or isinstance(values, (str, bytes)):
        return None
    series = [_float(item) for item in values]
    if n is None:
        return series
    if len(series) < n:
        series = series + [None] * (n - len(series))
    return series[:n]


def _series_at(values, index: int):
    if not isinstance(values, list) or index >= len(values):
        return None
    number = _float(values[index])
    if number is None or number == 0:
        return None
    return number


def _float(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        if value != value or math.isinf(value):
            return None
        return float(value)
    return None
