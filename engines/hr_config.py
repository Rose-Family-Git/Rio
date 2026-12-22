# hr_config.py — every tunable heart-rate threshold in one place.

"""HR-03, HR-04, and HR-05 read these values. Nothing here is a teen study.
Each value is an engineering default, not teen-validated.
"""

from __future__ import annotations

from decimal import Decimal

# One block. Importers use the names below; they do not restate the numbers.
THRESHOLDS = {
    # Stream and zone bounds. engineering default, not teen-validated
    "hr_bound_low": 30,  # engineering default, not teen-validated
    "hr_bound_high": 230,  # engineering default, not teen-validated
    "resting_low": 30,  # engineering default, not teen-validated
    "resting_high": 100,  # engineering default, not teen-validated
    "max_low": 140,  # engineering default, not teen-validated
    "max_high": 230,  # engineering default, not teen-validated
    # Spike rules. engineering default, not teen-validated
    "spike_neighbour_bpm": 12,  # engineering default, not teen-validated
    "spike_rate_bpm_per_s": 10,  # engineering default, not teen-validated
    "spike_return_s": 10,  # engineering default, not teen-validated
    "spike_return_bpm": 8,  # engineering default, not teen-validated
    # Gap. engineering default, not teen-validated
    "gap_s": 30,  # engineering default, not teen-validated
    # Cadence-lock rules. engineering default, not teen-validated
    "lock_share": 80 / 100,  # engineering default, not teen-validated
    "lock_band_bpm": 5,  # engineering default, not teen-validated
    "lock_min_s": 60,  # engineering default, not teen-validated
    "lock_hr_sd": 4.0,  # engineering default, not teen-validated
    "lock_cadence_sd": 5.0,  # engineering default, not teen-validated
    # Decoupling. engineering default, not teen-validated
    "flat_robust_bpm": 4.0,  # engineering default, not teen-validated
    "speed_change_share": 8 / 100,  # engineering default, not teen-validated
    "speed_hold_share": 3 / 100,  # engineering default, not teen-validated
    "prior_s": 30,  # engineering default, not teen-validated
    "fallback_min_s": 90,  # engineering default, not teen-validated
    "fallback_hr_sd": 1.5,  # engineering default, not teen-validated
    "fallback_rise_bpm": 15.0,  # engineering default, not teen-validated
    # Clean share. engineering default, not teen-validated
    "clean_share_tiz": 70 / 100,  # engineering default, not teen-validated
    "clean_share_hints": 85 / 100,  # engineering default, not teen-validated
    # Hills. engineering default, not teen-validated
    "hill_m_per_km": 10.0,  # engineering default, not teen-validated
    # Easy-run guardrail. engineering default, not teen-validated
    "easy_above_share": 25 / 100,  # engineering default, not teen-validated
    "easy_above_min_s": 5 * 60,  # engineering default, not teen-validated
    "easy_stretch_min_s": 3 * 60,  # engineering default, not teen-validated
    "easy_run_min_s": 20 * 60,  # engineering default, not teen-validated
    "easy_of_last": 3,  # engineering default, not teen-validated
    "easy_need": 2,  # engineering default, not teen-validated
    # Aerobic drift. engineering default, not teen-validated
    "drift_min_s": 30 * 60,  # engineering default, not teen-validated
    "drift_trim_s": 10 * 60,  # engineering default, not teen-validated
    "drift_cv_pct": 10,  # engineering default, not teen-validated
    "drift_stop_share": 2 / 100,  # engineering default, not teen-validated
    "drift_stop_s": 30,  # engineering default, not teen-validated
    "drift_stop_speed_mps": 1 / 2,  # engineering default, not teen-validated
    "drift_pace_half_pct": 5,  # engineering default, not teen-validated
    "drift_gentle_low_pct": 5,  # engineering default, not teen-validated
    "drift_high_pct": 8,  # engineering default, not teen-validated
    "drift_of_last": 3,  # engineering default, not teen-validated
    "drift_need": 2,  # engineering default, not teen-validated
    # Fatigue at a comparable pace. engineering default, not teen-validated
    "fatigue_pace_pct": 5,  # engineering default, not teen-validated
    "fatigue_rise_bpm": 5,  # engineering default, not teen-validated
    "fatigue_rise_pct": 3,  # engineering default, not teen-validated
    "fatigue_baseline_day_min": 8,  # engineering default, not teen-validated
    "fatigue_baseline_day_max": 42,  # engineering default, not teen-validated
    "fatigue_baseline_runs": 4,  # engineering default, not teen-validated
    "fatigue_recent_days": 10,  # engineering default, not teen-validated
    "fatigue_recent_runs": 3,  # engineering default, not teen-validated
    # Resting history. engineering default, not teen-validated
    "resting_rise_bpm": 6,  # engineering default, not teen-validated
    "resting_rise_share": 10 / 100,  # engineering default, not teen-validated
    "resting_window_days": 28,  # engineering default, not teen-validated
    "resting_min_readings": 14,  # engineering default, not teen-validated
    "resting_recent_days": 3,  # engineering default, not teen-validated
    "resting_recent_min": 2,  # engineering default, not teen-validated
    "resting_consecutive": 2,  # engineering default, not teen-validated
    # Suggestions. engineering default, not teen-validated
    "suggestion_floor_bpm": 5,  # engineering default, not teen-validated
    "suggestion_cooldown_days": 42,  # engineering default, not teen-validated
    "lthr_clean_share": 90 / 100,  # engineering default, not teen-validated
    "lthr_steady_s": 20 * 60,  # engineering default, not teen-validated
    "lthr_window_s": 20 * 60,  # engineering default, not teen-validated
    "lthr_factor_percent": 98,  # engineering default, not teen-validated
    "max_window_s": 30,  # engineering default, not teen-validated
    "max_lookback_days": 60,  # engineering default, not teen-validated
    "max_sessions": 2,  # engineering default, not teen-validated
}


def _value(name: str):
    if name not in THRESHOLDS:
        raise KeyError(name)
    return THRESHOLDS[name]


HR_BOUND_LOW = _value("hr_bound_low")
HR_BOUND_HIGH = _value("hr_bound_high")
RESTING_LOW = _value("resting_low")
RESTING_HIGH = _value("resting_high")
MAX_LOW = _value("max_low")
MAX_HIGH = _value("max_high")

SPIKE_NEIGHBOUR_BPM = _value("spike_neighbour_bpm")
SPIKE_RATE_BPM_PER_S = _value("spike_rate_bpm_per_s")
SPIKE_RETURN_S = _value("spike_return_s")
SPIKE_RETURN_BPM = _value("spike_return_bpm")
GAP_S = _value("gap_s")

LOCK_SHARE = _value("lock_share")
LOCK_BAND_BPM = _value("lock_band_bpm")
LOCK_MIN_S = _value("lock_min_s")
LOCK_HR_SD = _value("lock_hr_sd")
LOCK_CADENCE_SD = _value("lock_cadence_sd")

FLAT_ROBUST_BPM = _value("flat_robust_bpm")
SPEED_CHANGE_SHARE = _value("speed_change_share")
SPEED_HOLD_SHARE = _value("speed_hold_share")
PRIOR_S = _value("prior_s")
FALLBACK_MIN_S = _value("fallback_min_s")
FALLBACK_HR_SD = _value("fallback_hr_sd")
FALLBACK_RISE_BPM = _value("fallback_rise_bpm")

CLEAN_SHARE_TIZ = _value("clean_share_tiz")
CLEAN_SHARE_HINTS = _value("clean_share_hints")
HILL_M_PER_KM = _value("hill_m_per_km")

EASY_ABOVE_SHARE = _value("easy_above_share")
EASY_ABOVE_MIN_S = _value("easy_above_min_s")
EASY_STRETCH_MIN_S = _value("easy_stretch_min_s")
EASY_RUN_MIN_S = _value("easy_run_min_s")
EASY_OF_LAST = _value("easy_of_last")
EASY_NEED = _value("easy_need")

DRIFT_MIN_S = _value("drift_min_s")
DRIFT_TRIM_S = _value("drift_trim_s")
DRIFT_CV_PCT = _value("drift_cv_pct")
DRIFT_STOP_SHARE = _value("drift_stop_share")
DRIFT_STOP_S = _value("drift_stop_s")
DRIFT_STOP_SPEED_MPS = _value("drift_stop_speed_mps")
DRIFT_PACE_HALF_PCT = _value("drift_pace_half_pct")
DRIFT_GENTLE_LOW_PCT = _value("drift_gentle_low_pct")
DRIFT_HIGH_PCT = _value("drift_high_pct")
DRIFT_OF_LAST = _value("drift_of_last")
DRIFT_NEED = _value("drift_need")

FATIGUE_PACE_PCT = _value("fatigue_pace_pct")
FATIGUE_RISE_BPM = _value("fatigue_rise_bpm")
FATIGUE_RISE_PCT = _value("fatigue_rise_pct")
FATIGUE_BASELINE_DAY_MIN = _value("fatigue_baseline_day_min")
FATIGUE_BASELINE_DAY_MAX = _value("fatigue_baseline_day_max")
FATIGUE_BASELINE_RUNS = _value("fatigue_baseline_runs")
FATIGUE_RECENT_DAYS = _value("fatigue_recent_days")
FATIGUE_RECENT_RUNS = _value("fatigue_recent_runs")

RESTING_RISE_BPM = _value("resting_rise_bpm")
RESTING_RISE_SHARE = _value("resting_rise_share")
RESTING_WINDOW_DAYS = _value("resting_window_days")
RESTING_MIN_READINGS = _value("resting_min_readings")
RESTING_RECENT_DAYS = _value("resting_recent_days")
RESTING_RECENT_MIN = _value("resting_recent_min")
RESTING_CONSECUTIVE = _value("resting_consecutive")

SUGGESTION_FLOOR_BPM = _value("suggestion_floor_bpm")
SUGGESTION_COOLDOWN_DAYS = _value("suggestion_cooldown_days")
LTHR_CLEAN_SHARE = _value("lthr_clean_share")
LTHR_STEADY_S = _value("lthr_steady_s")
LTHR_WINDOW_S = _value("lthr_window_s")
LTHR_FACTOR = Decimal(_value("lthr_factor_percent")) / Decimal(100)
MAX_WINDOW_S = _value("max_window_s")
MAX_LOOKBACK_DAYS = _value("max_lookback_days")
MAX_SESSIONS = _value("max_sessions")
