# test_v8_autolap_continuous.py — continuous auto-laps merge; intervals stay split.

"""Synthetic laps only. No athlete file."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.intervals_import import to_row
from engines.classify import classify
from engines.normalize import merge_auto_laps, normalize

ON = date(2026, 6, 3)
ATHLETE = {"profile_mark": "2:10.0"}
MILE = 1609.344
CONTINUOUS = {"aerobic", "steady", "tempo", "long_run", "threshold"}


def _classify(laps: list[dict]) -> dict:
    return classify({"intervals": laps, "date": ON.isoformat()}, ATHLETE, ON)


def _assert_continuous(laps: list[dict]) -> None:
    merged, changed = merge_auto_laps(laps)
    if not changed:
        raise AssertionError(merged)
    result = _classify(laps)
    if result["family"] == "unsure" or "rest_missing" in (result.get("reason_codes") or []):
        raise AssertionError(result)
    if result["family"] not in CONTINUOUS:
        raise AssertionError(result)
    if "auto_laps_merged" not in result["reason_codes"]:
        raise AssertionError(result)


def test_five_point_three_mile_run_with_a_short_last_lap() -> None:
    laps = []
    for _ in range(5):
        laps.append({"role": "work", "distance_m": MILE, "seconds": 540, "trigger": 2})
    laps.append({"role": "work", "distance_m": 0.3 * MILE, "seconds": 162, "trigger": 2})
    _assert_continuous(laps)


def test_four_hundred_meter_auto_laps_merge() -> None:
    laps = [{"role": "work", "distance_m": 400, "seconds": 144, "trigger": 2} for _ in range(20)]
    _assert_continuous(laps)


def test_four_hundred_meter_laps_with_no_trigger_merge() -> None:
    laps = [{"role": "work", "distance_m": 400, "seconds": 144} for _ in range(20)]
    _assert_continuous(laps)


def test_hilly_kilometer_laps_merge() -> None:
    laps = []
    seconds = [360, 360, 382, 360, 338, 360, 360, 360]
    for clock in seconds:
        laps.append({"role": "work", "distance_m": 1000, "seconds": clock, "trigger": 2})
    _assert_continuous(laps)


def test_progression_run_merges() -> None:
    laps = []
    for index in range(6):
        laps.append({"role": "work", "distance_m": 1000, "seconds": 390 - index * 8, "trigger": 2})
    _assert_continuous(laps)


def test_kilometer_laps_with_no_trigger_and_a_short_last_lap() -> None:
    laps = [{"role": "work", "distance_m": 1000, "seconds": 360} for _ in range(5)]
    laps.append({"role": "work", "distance_m": 400, "seconds": 144})
    _assert_continuous(laps)


def test_one_manual_lap_among_auto_laps_still_merges() -> None:
    laps = [{"role": "work", "distance_m": 1000, "seconds": 360, "trigger": 2} for _ in range(6)]
    laps[3]["trigger"] = 0
    _assert_continuous(laps)


def test_short_rest_intervals_without_markers_stay_unmerged() -> None:
    laps = []
    for _ in range(8):
        laps.append({"role": "work", "distance_m": 400, "seconds": 80})
        laps.append({"role": "work", "distance_m": 200, "seconds": 70})
    merged, changed = merge_auto_laps(laps)
    if changed or len(merged) != 16:
        raise AssertionError(merged)
    result = _classify(laps)
    if result["family"] in CONTINUOUS and "auto_laps_merged" in result["reason_codes"]:
        raise AssertionError(result)
    if len(normalize({"intervals": laps})["laps"]) == 1:
        raise AssertionError(normalize({"intervals": laps})["laps"])


def test_recovery_on_the_last_auto_lap_of_a_rep_is_kept() -> None:
    laps = [
        {"role": "work", "distance_m": 200, "seconds": 48, "trigger": 2},
        {"role": "work", "distance_m": 200, "seconds": 48, "trigger": 2, "rest_s": 90},
        {"role": "work", "distance_m": 200, "seconds": 48, "trigger": 2},
        {"role": "work", "distance_m": 200, "seconds": 48, "trigger": 2, "rest_s": 0},
    ]
    merged, changed = merge_auto_laps(laps)
    if not changed or len(merged) != 2:
        raise AssertionError(merged)
    if merged[0].get("rest_s") != 90:
        raise AssertionError(merged)


def test_explicit_zero_rest_is_kept_when_a_recovery_follows() -> None:
    laps = [
        {"role": "work", "distance_m": 400, "seconds": 80, "rest_s": 0},
        {"role": "rest", "distance_m": 0, "seconds": 90},
        {"role": "work", "distance_m": 400, "seconds": 80, "rest_s": 75},
    ]
    found = normalize({"intervals": laps})["laps"]
    if len(found) != 2 or found[0].get("rest_s") != 0 or found[1].get("rest_s") != 75:
        raise AssertionError(found)


def test_import_copies_a_stored_rest() -> None:
    row = to_row(
        {
            "id": "restcopy1",
            "start_date_local": "2026-06-03T07:00:00",
            "distance": 2000,
            "moving_time": 480,
            "type": "Run",
            "icu_intervals": [
                {"type": "WORK", "distance": 1000, "elapsed_time": 240, "rest_s": 90},
                {"type": "WORK", "distance": 1000, "elapsed_time": 240, "recovery_s": 0},
            ],
        }
    )
    if row is None or row["splits"][0].get("rest_s") != 90 or row["splits"][1].get("rest_s") != 0:
        raise AssertionError(row)
