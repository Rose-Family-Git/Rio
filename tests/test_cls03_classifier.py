# test_cls03_classifier.py — CLS-03 pace windows, rest, and family shapes.

"""Synthetic laps only. Reference 800 is 2:02.9 unless a test says otherwise."""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.classify import ONTOLOGY_VERSION, classify
from engines.pace import family_fraction, reference_800
from engines.pace_config import get_pace_config

ON = date(2026, 8, 1)
ATHLETE = {"profile_mark": "2:02.90"}


def _ref() -> Decimal:
    return reference_800(ATHLETE, ON)["seconds"]


def _session(distances: list[float], ratio: Decimal, rest: float) -> dict:
    ref = _ref()
    laps = []
    for index, meters in enumerate(distances):
        seconds = float(Decimal(str(meters)) * ref / Decimal(800) * ratio)
        lap_rest = 0 if index == len(distances) - 1 else rest
        laps.append({"distance_m": meters, "seconds": seconds, "rest_s": lap_rest})
    return {"laps": laps}


def _label(distances: list[float], ratio: Decimal, rest: float) -> dict:
    result = classify(_session(distances, ratio, rest), ATHLETE, ON)
    if result["ontology_version"] != "rio/v0.3" or ONTOLOGY_VERSION != "rio/v0.3":
        raise AssertionError(result)
    if "score" in result or "probability" in result or "readiness" in result:
        raise AssertionError(result)
    return result


def test_threshold_one_percent_slower_still_classifies() -> None:
    line = family_fraction("thr", _ref())
    result = _label([1000, 1000, 1000, 1000], line * Decimal("1.01"), 60)
    if result["family"] != "threshold":
        raise AssertionError(result)


def test_anaerobic_one_percent_fast_is_not_unsure() -> None:
    band = get_pace_config().bands["anaerobic"]
    result = _label([600, 600, 600], band * Decimal("0.99"), 180)
    if result["family"] != "anaerobic_capacity":
        raise AssertionError(result)


def test_short_rest_600s_are_not_anaerobic() -> None:
    band = get_pace_config().bands["anaerobic"]
    result = _label([600, 600, 600, 600, 600], band, 30)
    if result["family"] == "anaerobic_capacity":
        raise AssertionError(result)


def test_continuous_threshold_at_the_line() -> None:
    line = family_fraction("thr", _ref())
    result = _label([5000], line, 0)
    if result["family"] != "threshold":
        raise AssertionError(result)


def test_threshold_1000s_are_not_aerobic_power() -> None:
    # 3:26/km is 1.5% slower than the 3:22.9/km threshold line at 2:02.9.
    seconds = 3 * 60 + 26
    ratio = (Decimal(seconds) / Decimal(1000)) / (_ref() / Decimal(800))
    result = _label([1000, 1000, 1000, 1000, 1000], ratio, 60)
    if result["family"] != "threshold":
        raise AssertionError(result)


def test_max_velocity_shapes_and_the_jogged_100s() -> None:
    mv = get_pace_config().bands["max_velocity"]
    fast_40 = _label([40] * 12, mv, 90)
    fast_60 = _label([60] * 10, mv, 120)
    if fast_40["family"] != "max_velocity" or fast_60["family"] != "max_velocity":
        raise AssertionError((fast_40, fast_60))
    jog = []
    for index in range(8):
        jog.append({"distance_m": 100, "seconds": 35, "rest_s": 0 if index == 7 else 180})
    jogged = classify({"laps": jog}, ATHLETE, ON)
    if jogged["family"] == "max_velocity":
        raise AssertionError(jogged)


def test_broken_800_pairs_and_straight_800s() -> None:
    band = get_pace_config().bands["anaerobic"]
    for distances in ([500, 300], [600, 200], [400, 400]):
        result = _label(distances, band, 30)
        if result["family"] != "anaerobic_capacity" or "broken_800" not in result["reason_codes"]:
            raise AssertionError((distances, result))
    straight = _label([800, 800, 800, 800], band, 180)
    if "broken_800" in straight["reason_codes"]:
        raise AssertionError(straight)


def test_single_1000_at_ap_pace_is_not_aerobic_power() -> None:
    power = family_fraction("ap", _ref())
    result = _label([1000], power, 0)
    if result["family"] == "aerobic_power":
        raise AssertionError(result)


def test_gps_800_races_classify_as_race_readiness() -> None:
    race = get_pace_config().bands["race"]
    for meters in (796, 804, 815):
        result = _label([meters], race, 0)
        if result["family"] != "race_readiness":
            raise AssertionError((meters, result))


def test_long_run_and_shakeout() -> None:
    easy = get_pace_config().easy_cutoff
    long_run = classify(
        {"laps": [{"distance_m": 28000, "seconds": 7200, "rest_s": 0}]},
        ATHLETE,
        ON,
    )
    shakeout = _label([3000], easy, 0)
    if long_run["family"] != "long_run":
        raise AssertionError(long_run)
    if shakeout["family"] != "aerobic":
        raise AssertionError(shakeout)


def test_speed_rest_and_the_150_200_gap() -> None:
    race = get_pace_config().bands["race"]
    two_hundred = _label([200] * 6, race, 120)
    gap = _label([180] * 6, race, 180)
    if two_hundred["family"] != "speed":
        raise AssertionError(two_hundred)
    if gap["family"] == "unsure":
        raise AssertionError(gap)


def test_borderline_threshold_returns_medium() -> None:
    line = family_fraction("thr", _ref())
    result = _label([1000, 1000, 1000, 1000], line * Decimal("1.025"), 60)
    if result["family"] != "threshold" or result["confidence"] != "medium":
        raise AssertionError(result)


def test_judge_tolerance_share_is_unchanged() -> None:
    pace = get_pace_config()
    band = pace.bands["anaerobic"]
    if pace.tolerance_share != get_pace_config().tolerance_share:
        raise AssertionError(pace.tolerance_share)
    if pace.classification_tolerance_share <= pace.tolerance_share:
        raise AssertionError(pace.classification_tolerance_share)
    if not pace.on_target(band, band):
        raise AssertionError("judge window missed the band")
    if pace.on_target(band * Decimal("1.01"), band):
        raise AssertionError("judge window used the classification share")
    source = (ROOT / "engines" / "pace.py").read_text(encoding="utf-8")
    if "classification_tolerance_share" in source:
        raise AssertionError("pace.py was edited")
