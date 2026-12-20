# test_hr03_quality.py — native-rate HR quality flags. Synthetic data only.

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.heart_rate import zones_for
from engines.hr_quality import (
    INCOMPLETE,
    LOWER_CONFIDENCE,
    UNRELIABLE,
    assess_stream,
    clean_share,
    filtered_zone_stream,
    flag_samples,
    tiz_confidence,
    trust_for_share,
)
from engines.hr_stream import pack_samples, unpack_samples, zone_payload
from engines.zone_time import parse_hr_stream, zone_report

GOLDEN = ROOT / "tests" / "fixtures" / "hr_golden" / "hr03_quality.json"


def _zones() -> list:
    return zones_for(60, 180)["zones"]


def _cases() -> dict[str, dict]:
    payload = json.loads(GOLDEN.read_text(encoding="utf-8"))
    return {case["id"]: case for case in payload["cases"]}


def test_golden_flag_samples_match_expected_flags() -> None:
    for case in _cases().values():
        inputs = case["inputs"]
        if "hr_bpm" not in inputs:
            continue
        original = list(inputs["hr_bpm"])
        flags = flag_samples(
            inputs["time_s"],
            inputs["hr_bpm"],
            cadence_spm=inputs.get("cadence_spm"),
            speed_mps=inputs.get("speed_mps"),
            cadence_unit=inputs.get("cadence_unit", "spm"),
        )
        if list(flags) != case["expected"]["flags"]:
            raise AssertionError((case["id"], flags, case["expected"]["flags"]))
        if inputs["hr_bpm"] != original:
            raise AssertionError(case["id"])


def test_out_of_range_samples_are_excluded_from_zone_seconds() -> None:
    case = _cases()["hr03-bounds-20-250"]
    times = case["inputs"]["time_s"]
    rates = case["inputs"]["hr_bpm"]
    flags = flag_samples(times, rates, cadence_unit="none")
    today = zone_report({"time": times, "hr": rates}, _zones(), None)
    filtered = zone_report({"time": times, "hr": rates, "flags": flags}, _zones(), None)
    if today is None or filtered is None:
        raise AssertionError((today, filtered))
    today_s = sum(row["seconds"] for row in today["zones"]) + today["above_seconds"]
    filtered_s = sum(row["seconds"] for row in filtered["zones"]) + filtered["above_seconds"]
    if filtered_s >= today_s:
        raise AssertionError((today_s, filtered_s, today, filtered))
    if flags[3] != "out_of_range" or flags[8] != "out_of_range":
        raise AssertionError(flags)


def test_gap_45s_still_counts_30s_on_clean_prefix() -> None:
    case = _cases()["hr03-gap-45s"]
    times = case["inputs"]["time_s"]
    rates = case["inputs"]["hr_bpm"]
    flags = flag_samples(
        times,
        rates,
        cadence_spm=case["inputs"]["cadence_spm"],
        speed_mps=case["inputs"]["speed_mps"],
        cadence_unit="spm",
    )
    if flags[10] != "gap":
        raise AssertionError(flags)
    report = zone_report({"time": times, "hr": rates, "flags": flags}, _zones(), None)
    if report is None:
        raise AssertionError("gap report")
    counted = sum(row["seconds"] for row in report["zones"])
    # Nine 1 s steps, the 45 s gap capped at 30 s, then two 1 s steps after the gap sample is skipped.
    if counted != 9 + 30 + 2:
        raise AssertionError(counted)
    today = zone_report({"time": times, "hr": rates}, _zones(), None)
    if today is None or sum(row["seconds"] for row in today["zones"]) != 9 + 30 + 3:
        raise AssertionError(today)


def test_clean_stream_zone_time_matches_unflagged_report() -> None:
    times = list(range(0, 40))
    rates = [140 + (i % 3) for i in times]
    today = zone_report({"time": times, "hr": rates}, _zones(), 2)
    flags = flag_samples(times, rates, cadence_spm=[168] * len(times), speed_mps=[3.1] * len(times))
    if any(flag != "clean" for flag in flags):
        raise AssertionError(flags)
    filtered = zone_report({"time": times, "hr": rates, "flags": flags}, _zones(), 2)
    if today != filtered:
        raise AssertionError((today, filtered))


def test_clean_share_trust_rules() -> None:
    cases = _cases()
    for case_id, share in (
        ("hr03-clean-share-60", 0.60),
        ("hr03-clean-share-75", 0.75),
        ("hr03-clean-share-85", 0.85),
    ):
        trust = trust_for_share(share)
        expected = cases[case_id]["expected"]
        for key in ("show_tiz", "use_for_drift", "use_for_easy", "use_for_fatigue", "message", "zone_breakdown"):
            if trust[key] != expected[key]:
                raise AssertionError((case_id, key, trust[key], expected[key]))
    if trust_for_share(0.60)["message"] != INCOMPLETE:
        raise AssertionError(trust_for_share(0.60))
    times = list(range(100))
    flags = ["clean"] * 75 + ["spike"] * 25
    share = clean_share(times, flags)
    if abs(share - 75 / 99) > 0.02:
        raise AssertionError(share)


def test_hilly_and_interval_runs_are_lower_confidence() -> None:
    hilly = _cases()["hr03-hilly-lower-confidence"]
    interval = _cases()["hr03-interval-lower-confidence"]
    if (
        tiz_confidence(
            session_kind=hilly["inputs"]["session_kind"],
            elevation_gain_m=hilly["inputs"]["elevation_gain_m"],
            distance_km=hilly["inputs"]["distance_km"],
        )
        != hilly["expected"]["tiz_confidence"]
    ):
        raise AssertionError("hilly")
    if tiz_confidence(session_kind=interval["inputs"]["session_kind"]) != interval["expected"]["tiz_confidence"]:
        raise AssertionError("interval")
    if tiz_confidence(family="se") != LOWER_CONFIDENCE:
        raise AssertionError("family")
    if tiz_confidence(session_kind="easy", elevation_gain_m=20, distance_km=8) != "":
        raise AssertionError("flat easy")


def test_cadence_lock_hides_behind_the_unreliable_line() -> None:
    case = _cases()["hr03-cadence-lock-decoupled"]
    assessed = assess_stream(
        case["inputs"]["time_s"],
        case["inputs"]["hr_bpm"],
        cadence_spm=case["inputs"]["cadence_spm"],
        speed_mps=case["inputs"]["speed_mps"],
        cadence_unit="spm",
        session_kind="easy",
    )
    if not assessed["unreliable"] or assessed["message"] != UNRELIABLE:
        raise AssertionError(assessed)
    if assessed["trust"]["show_tiz"] is not False:
        raise AssertionError(assessed["trust"])


def test_tcx_unknown_unit_uses_fallback_not_cadence_lock_detection() -> None:
    times = list(range(120))
    # Within 5 bpm of the stored cadence, but SD is too high for the fallback.
    rates = [168 if i % 2 == 0 else 172 for i in times]
    cadence = [170] * 120
    speed = [3.0 if i < 60 else 2.7 for i in times]
    as_spm = flag_samples(times, rates, cadence_spm=cadence, speed_mps=speed, cadence_unit="spm")
    unknown = flag_samples(times, rates, cadence_spm=cadence, speed_mps=speed, cadence_unit="unknown")
    none = flag_samples(times, rates, cadence_spm=cadence, speed_mps=speed, cadence_unit="none")
    if "cadence_lock" not in as_spm:
        raise AssertionError(as_spm)
    if "cadence_lock" in unknown or "cadence_lock" in none:
        raise AssertionError((unknown, none))


def test_no_cadence_fallback_sd1_catch_rate_and_true_efforts() -> None:
    caught = 0
    seeds = 40
    for seed in range(seeds):
        rng = random.Random(seed)
        times = list(range(130))
        rates = []
        speed = []
        for t in times:
            base = 140.0 if t < 30 else 158.0
            rates.append(int(round(base + rng.gauss(0.0, 1.0))))
            speed.append(3.2 if t < 50 else 2.88)
        flags = flag_samples(times, rates, cadence_spm=None, speed_mps=speed, cadence_unit="none")
        if flags[30:].count("cadence_lock") >= 80:
            caught += 1
    rate = caught / seeds
    if rate < 0.5:
        raise AssertionError(("fallback catch rate", rate, caught, seeds))
    print(f"no-cadence fallback SD 1.0 catch rate: {caught}/{seeds} = {rate:.2f}")

    cases = _cases()
    for case_id in ("hr03-threshold-not-flagged", "hr03-tempo-not-flagged"):
        case = cases[case_id]
        flags = flag_samples(
            case["inputs"]["time_s"],
            case["inputs"]["hr_bpm"],
            cadence_spm=None,
            speed_mps=case["inputs"]["speed_mps"],
            cadence_unit="none",
        )
        if "cadence_lock" in flags:
            raise AssertionError((case_id, flags))


def test_stored_packed_samples_stay_unchanged_after_filtering() -> None:
    record = {
        "samples": [
            {"t_s": i, "hr": 140 + (i % 3), "cadence_spm": 168, "speed_mps": 3.1, "alt_m": None}
            for i in range(12)
        ],
        "cadence_unit": "spm",
    }
    packed = pack_samples(record)
    before = bytes(packed)
    opened = unpack_samples(packed)
    payload = zone_payload({**opened, "cadence_unit": "spm"})
    parsed = parse_hr_stream(payload)
    filtered = filtered_zone_stream(payload)
    if parsed is None or filtered is None:
        raise AssertionError((parsed, filtered))
    if packed != before:
        raise AssertionError("packed bytes changed")
    again = unpack_samples(packed)
    if again != opened:
        raise AssertionError("stored samples changed")
    if filtered["hr"] != parsed["hr"]:
        raise AssertionError((filtered["hr"], parsed["hr"]))


def test_quality_errors_do_not_raise() -> None:
    if filtered_zone_stream(None) is not None:
        raise AssertionError("none")
    if filtered_zone_stream({"heartrate": "bad"}) is not None:
        raise AssertionError("bad")
