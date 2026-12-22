# hr_suggest.py — upward-only LTHR and max-HR suggestion candidates.

"""Suggestions read opted-in stored streams after the HR-03 quality filter.
They never lower a saved value, never change workouts or paces, and never
run for a no-monitor runner. Classification is rules, not a model.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from engines.heart_rate import round_bpm
from engines.hr_config import (
    HR_BOUND_HIGH,
    HR_BOUND_LOW,
    LTHR_CLEAN_SHARE,
    LTHR_FACTOR,
    LTHR_STEADY_S,
    LTHR_WINDOW_S,
    MAX_LOOKBACK_DAYS,
    MAX_SESSIONS,
    MAX_WINDOW_S,
    SUGGESTION_COOLDOWN_DAYS,
    SUGGESTION_FLOOR_BPM,
)
from engines.hr_quality import clean_share, flag_samples
from engines.hr_stream import unpack_samples

FLOOR_BPM = SUGGESTION_FLOOR_BPM
COOLDOWN_DAYS = SUGGESTION_COOLDOWN_DAYS

LTHR_COPY = "Your recent runs suggest your threshold heart rate may be about {bpm} bpm."
MAX_COPY = "Your recent runs suggest your max heart rate may be about {bpm} bpm."


def suggestion_copy(kind: str, bpm: int) -> str:
    template = LTHR_COPY if kind == "lthr" else MAX_COPY
    return template.format(bpm=int(bpm))


def cooldown_until(decided_at: datetime) -> datetime:
    moment = decided_at if decided_at.tzinfo is not None else decided_at.replace(tzinfo=timezone.utc)
    return moment + timedelta(days=COOLDOWN_DAYS)


def upward_enough(candidate: object, current: object) -> bool:
    try:
        rise = int(candidate) - int(current)
    except (TypeError, ValueError):
        return False
    return rise >= FLOOR_BPM


def lthr_eligible(*, current_bpm: object, candidate_bpm: object, clean_share: object, steady_minutes: object) -> dict:
    """Golden helper: +5 bpm floor, never lower, 90% clean, 20-minute steady effort."""
    try:
        share = float(clean_share)
        minutes = float(steady_minutes)
    except (TypeError, ValueError):
        return {"show_card": False, "reason": "incomplete"}
    if minutes < 20 or share < LTHR_CLEAN_SHARE:
        return {"show_card": False, "reason": "effort_or_clean_share"}
    try:
        current = int(current_bpm)
        candidate = int(candidate_bpm)
    except (TypeError, ValueError):
        return {"show_card": False, "reason": "incomplete"}
    if candidate < current:
        return {"show_card": False, "reason": "never_suggest_lowering"}
    if candidate < current + FLOOR_BPM:
        return {"show_card": False, "reason": "below_plus_5_floor"}
    return {
        "show_card": True,
        "suggested_bpm": candidate,
        "copy": suggestion_copy("lthr", candidate),
        "buttons": [f"Use {candidate} bpm", "Keep mine"],
        "equal_weight": True,
    }


def max_hr_eligible(*, current_bpm: object, candidate_bpm: object, sessions_within_60_days: object) -> dict:
    try:
        current = int(current_bpm)
        candidate = int(candidate_bpm)
        sessions = int(sessions_within_60_days)
    except (TypeError, ValueError):
        return {"show_card": False, "reason": "incomplete"}
    if candidate < current:
        return {"show_card": False, "reason": "never_suggest_lowering"}
    if candidate < current + FLOOR_BPM:
        return {"show_card": False, "reason": "below_plus_5_floor"}
    if sessions < MAX_SESSIONS:
        return {"show_card": False, "reason": "seen_in_only_one_session"}
    return {
        "show_card": True,
        "suggested_bpm": candidate,
        "copy": suggestion_copy("max_hr", candidate),
        "buttons": [f"Use {candidate} bpm", "Keep mine"],
        "equal_weight": True,
    }


def _parse_started(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def _stream_series(row: dict) -> dict | None:
    blob = row.get("samples")
    opened = unpack_samples(blob) if blob is not None else None
    if opened is None and isinstance(row.get("samples"), list):
        opened = {"samples": row["samples"]}
    samples = opened.get("samples") if isinstance(opened, dict) else None
    if not isinstance(samples, list) or len(samples) < 2:
        return None
    times = []
    rates = []
    cadence = []
    speed = []
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        t_s = sample.get("t_s")
        hr = sample.get("hr")
        if isinstance(t_s, bool) or not isinstance(t_s, (int, float)):
            continue
        times.append(int(t_s))
        rates.append(int(hr) if isinstance(hr, int) and not isinstance(hr, bool) else 0)
        cad = sample.get("cadence_spm")
        cadence.append(int(cad) if isinstance(cad, (int, float)) and not isinstance(cad, bool) else 0)
        spd = sample.get("speed_mps")
        speed.append(float(spd) if isinstance(spd, (int, float)) and not isinstance(spd, bool) else 0.0)
    if len(times) < 2 or len(rates) < 2:
        return None
    cadence_unit = row.get("cadence_unit") if isinstance(row.get("cadence_unit"), str) else "unknown"
    flags = flag_samples(
        times,
        rates,
        cadence_spm=cadence,
        speed_mps=speed,
        cadence_unit=cadence_unit if cadence_unit in ("spm", "unknown", "none") else "unknown",
    )
    return {
        "time": times,
        "hr": rates,
        "flags": flags,
        "share": clean_share(times, flags),
        "started_at": _parse_started(row.get("started_at")),
        "duration_s": int(times[-1]) - int(times[0]) if times else 0,
    }


def _clean_points(series: dict) -> list[tuple[int, int]]:
    points = []
    for moment, bpm, flag in zip(series["time"], series["hr"], series["flags"]):
        if flag != "clean":
            continue
        if not isinstance(bpm, (int, float)) or isinstance(bpm, bool):
            continue
        value = int(bpm)
        if value < HR_BOUND_LOW or value > HR_BOUND_HIGH:
            continue
        points.append((int(moment), value))
    return points


def best_20min_average(series: dict) -> float | None:
    """Highest average clean HR over any 20-minute window."""
    points = _clean_points(series)
    if len(points) < 2:
        return None
    best = None
    start = 0
    for end in range(len(points)):
        while points[end][0] - points[start][0] > LTHR_WINDOW_S:
            start += 1
        if points[end][0] - points[start][0] < LTHR_WINDOW_S - 1:
            continue
        window = [bpm for _t, bpm in points[start : end + 1]]
        if not window:
            continue
        average = sum(window) / len(window)
        if best is None or average > best:
            best = average
    return best


def highest_30s_median(series: dict) -> int | None:
    points = _clean_points(series)
    if len(points) < 2:
        return None
    best = None
    start = 0
    for end in range(len(points)):
        while points[end][0] - points[start][0] > MAX_WINDOW_S:
            start += 1
        if points[end][0] - points[start][0] < MAX_WINDOW_S - 1:
            continue
        if (end - start + 1) < 2:
            continue
        window = sorted(bpm for _t, bpm in points[start : end + 1])
        if not window:
            continue
        mid = len(window) // 2
        if len(window) % 2:
            median = window[mid]
        else:
            median = round_bpm(Decimal(window[mid - 1] + window[mid]) / Decimal(2))
        if best is None or median > best:
            best = median
    return best


def lthr_candidate_from_streams(rows: object) -> dict | None:
    """98% of the best 20-minute average clean HR on a steady opted-in stream."""
    if not isinstance(rows, list):
        return None
    best_avg = None
    best_share = 0.0
    best_minutes = 0.0
    for row in rows:
        if not isinstance(row, dict):
            continue
        series = _stream_series(row)
        if series is None:
            continue
        minutes = series["duration_s"] / 60.0
        if series["duration_s"] < LTHR_STEADY_S or series["share"] < LTHR_CLEAN_SHARE:
            continue
        average = best_20min_average(series)
        if average is None:
            continue
        if best_avg is None or average > best_avg:
            best_avg = average
            best_share = series["share"]
            best_minutes = minutes
    if best_avg is None:
        return None
    candidate = round_bpm(LTHR_FACTOR * Decimal(str(best_avg)))
    return {
        "candidate_bpm": candidate,
        "clean_share": best_share,
        "steady_minutes": best_minutes,
        "best_20min_average": best_avg,
    }


def max_hr_candidate_from_streams(rows: object, *, now: datetime | None = None) -> dict | None:
    """Highest 30-second median of clean HR, counted across sessions in 60 days."""
    if not isinstance(rows, list):
        return None
    clock = now or datetime.now(timezone.utc)
    cutoff = clock - timedelta(days=MAX_LOOKBACK_DAYS)
    session_peaks: list[int] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        series = _stream_series(row)
        if series is None:
            continue
        started = series["started_at"]
        if started is not None and started < cutoff:
            continue
        peak = highest_30s_median(series)
        if peak is None:
            continue
        session_peaks.append(peak)
    if not session_peaks:
        return None
    if len(session_peaks) == 1:
        return {"candidate_bpm": session_peaks[0], "sessions_within_60_days": 1}
    sorted_peaks = sorted(session_peaks, reverse=True)
    candidate = sorted_peaks[1]
    seen = sum(1 for peak in session_peaks if peak >= candidate)
    return {"candidate_bpm": candidate, "sessions_within_60_days": seen}
