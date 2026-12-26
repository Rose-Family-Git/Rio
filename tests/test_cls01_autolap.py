# test_cls01_autolap.py — auto-lap merge, manual laps, and undo.

"""Synthetic laps only. Classification stays rules. No athlete file."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.classify import classify
from engines.normalize import merge_auto_laps, normalize

ON = date(2026, 6, 3)
ATHLETE = {"profile_mark": "2:10.0"}


def _km_laps(count: int = 10, seconds: float = 360.0, trigger: int | None = 2) -> list[dict]:
    laps = []
    for _ in range(count):
        step = {"role": "work", "distance_m": 1000, "seconds": seconds, "rest_s": 0}
        if trigger is not None:
            step["trigger"] = trigger
        laps.append(step)
    return laps


def test_ten_even_km_auto_laps_merge_to_one_easy_run() -> None:
    payload = {"intervals": _km_laps(), "date": ON.isoformat()}
    raw = normalize(payload)["laps"]
    if len(raw) != 10:
        raise AssertionError(raw)
    result = classify(payload, ATHLETE, ON)
    if result["family"] not in ("aerobic", "long_run"):
        raise AssertionError(result)
    if "auto_laps_merged" not in result["reason_codes"]:
        raise AssertionError(result)
    if len(result.get("original_laps") or []) != 10:
        raise AssertionError(result.get("original_laps"))
    if "score" in result or "probability" in result or "readiness" in result:
        raise AssertionError(result)


def test_manual_5x1000_is_not_merged() -> None:
    laps = []
    for _ in range(5):
        laps.append({"role": "work", "distance_m": 1000, "seconds": 240, "trigger": 0})
        laps.append({"role": "rest", "distance_m": 0, "seconds": 90, "trigger": 0})
    merged, changed = merge_auto_laps(laps)
    if changed or len(merged) != 10:
        raise AssertionError(merged)
    result = classify({"intervals": laps, "date": ON.isoformat()}, ATHLETE, ON)
    if "auto_laps_merged" in result["reason_codes"]:
        raise AssertionError(result)
    if len(normalize({"intervals": laps})["laps"]) != 5:
        raise AssertionError(normalize({"intervals": laps})["laps"])


def test_uneven_auto_laps_are_not_merged() -> None:
    laps = _km_laps()
    laps[4]["seconds"] = 300
    merged, changed = merge_auto_laps(laps)
    if not changed or len(merged) != 1:
        raise AssertionError(merged)
    result = classify({"intervals": laps, "date": ON.isoformat()}, ATHLETE, ON)
    if "auto_laps_merged" not in (result.get("reason_codes") or []):
        raise AssertionError(result)
    if result["family"] not in ("aerobic", "steady", "tempo", "long_run", "threshold"):
        raise AssertionError(result)


def test_undo_classifies_the_original_laps() -> None:
    payload = {"intervals": _km_laps(), "date": ON.isoformat()}
    merged = classify(payload, ATHLETE, ON)
    undone = classify({**payload, "auto_laps_undo": True}, ATHLETE, ON)
    if "auto_laps_merged" not in merged["reason_codes"]:
        raise AssertionError(merged)
    if "auto_laps_merged" in undone["reason_codes"]:
        raise AssertionError(undone)
    if undone["family"] == merged["family"] and undone["reason_codes"] == merged["reason_codes"]:
        raise AssertionError((merged, undone))


def test_missing_trigger_km_laps_still_merge_when_even() -> None:
    merged, changed = merge_auto_laps(_km_laps(trigger=None))
    if not changed or len(merged) != 1:
        raise AssertionError(merged)
    if merged[0].get("distance_m") != 10000:
        raise AssertionError(merged)


def test_positive_rest_between_km_reps_is_not_merged() -> None:
    laps = [
        {"role": "work", "distance_m": 1000, "seconds": 240, "rest_s": 60},
        {"role": "work", "distance_m": 1000, "seconds": 240, "rest_s": 0},
    ]
    merged, changed = merge_auto_laps(laps)
    if changed or len(merged) != 2:
        raise AssertionError(merged)


def test_rest_lap_blocks_a_merge_across_it() -> None:
    laps = [
        {"role": "work", "distance_m": 1000, "seconds": 360, "trigger": 2},
        {"role": "rest", "distance_m": 200, "seconds": 60, "trigger": 2},
        {"role": "work", "distance_m": 1000, "seconds": 360, "trigger": 2},
    ]
    merged, changed = merge_auto_laps(laps)
    if changed:
        raise AssertionError(merged)
