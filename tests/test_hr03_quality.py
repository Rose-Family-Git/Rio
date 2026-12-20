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
    elevation_gain,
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
    # Nine 1 s steps, the 45 s gap capped at 30 s, then three 1 s steps. The gap flag stays on the first sample after the hole.
    if counted != 9 + 30 + 3:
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


def test_missing_altitude_zero_is_not_counted_as_climb() -> None:
    altitude = []
    for index in range(400):
        if index % 50 == 0:
            altitude.append(0)
        else:
            altitude.append(100.0 + (20.0 * index / 399.0))
    gain = elevation_gain(altitude)
    if gain is None or gain > 25 or gain < 15:
        raise AssertionError(gain)
    packed_missing = [None if index % 50 == 0 else 100.0 + (20.0 * index / 399.0) for index in range(400)]
    skipped = elevation_gain(packed_missing)
    if skipped is None or abs(skipped - gain) > 0.01:
        raise AssertionError((gain, skipped))
    if tiz_confidence(session_kind="easy", elevation_gain_m=gain, distance_km=8.0) != "":
        raise AssertionError("sparse missing altitude labelled a flat run hilly")


def _signed_client():
    from datetime import date, timedelta

    from fastapi.testclient import TestClient

    from api.hr_consent import seed_stream_for_tests
    from api.main import create_app
    from engines.hr_stream import pack_samples
    from ui.cloud_store import MemoryDirectory

    directory = MemoryDirectory()
    app = create_app(directory=directory, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    user_id = directory.by_email["ada@example.com"]
    client.put("/heart-rate", json={"resting_hr": 60, "max_hr": 180})
    client.put("/hr-consent", json={"streams_opt_in": True})
    start = date.today()
    made = client.post(
        "/seasons",
        json={
            "current_time": "2:05.0",
            "start_date": start.isoformat(),
            "goal_time": "1:55.0",
            "goal_date": (start + timedelta(days=140)).isoformat(),
        },
    )
    if made.status_code != 200:
        raise AssertionError(made.text)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    easy = next(
        row
        for row in plan.json().get("sessions") or []
        if isinstance(row, dict) and row.get("week_number") == 1 and str(row.get("template_id") or "").startswith("aer_")
    )
    return client, directory, user_id, easy, seed_stream_for_tests, pack_samples


def _seed_run(client, directory, user_id, day, samples, seed_stream_for_tests, pack_samples, distance_m=8000):
    from datetime import datetime, timezone

    saved = client.post("/manual", json={"date": day, "distance_m": distance_m, "elapsed_seconds": 2400})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    activity_id = saved.json()["activities"][0]["id"]
    packed = pack_samples({"samples": samples, "cadence_unit": "spm"})
    seed_stream_for_tests(
        directory,
        user_id,
        {
            "activity_id": activity_id,
            "source": "fit",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "samples": packed,
            "cadence_unit": "spm",
            "sample_count": len(samples),
            "encoding": "packed-v1-gzip",
        },
    )
    return activity_id


def test_session_hilly_easy_run_is_lower_confidence() -> None:
    client, directory, user_id, easy, seed_stream_for_tests, pack_samples = _signed_client()
    samples = []
    for index in range(200):
        alt = 100.0 + (120.0 * index / 199.0)
        if index % 50 == 0:
            alt = None
        samples.append(
            {
                "t_s": index,
                "hr": 140,
                "cadence_spm": 168,
                "speed_mps": 3.1,
                "alt_m": alt,
            }
        )
    _seed_run(client, directory, user_id, easy["date"], samples, seed_stream_for_tests, pack_samples, 8000)
    session = client.get(f"/sessions/{easy['date']}")
    if session.status_code != 200:
        raise AssertionError(session.text)
    body = session.json()
    if body.get("hr_fallback") != LOWER_CONFIDENCE:
        raise AssertionError(body)
    if not isinstance(body.get("zones"), dict) or not body["zones"].get("zones"):
        raise AssertionError(body)


def test_plan_and_home_surface_weekly_quality_lines() -> None:
    client, directory, user_id, easy, seed_stream_for_tests, pack_samples = _signed_client()
    incomplete = [
        {"t_s": index, "hr": 20 if index < 160 else 140, "cadence_spm": 168, "speed_mps": 3.1, "alt_m": 110}
        for index in range(200)
    ]
    _seed_run(client, directory, user_id, easy["date"], incomplete, seed_stream_for_tests, pack_samples, 8000)
    plan = client.get("/plan")
    home = client.get("/home")
    if plan.status_code != 200 or home.status_code != 200:
        raise AssertionError((plan.text, home.text))
    if (plan.json().get("zone_week_notes") or {}).get("1") != INCOMPLETE:
        raise AssertionError(plan.json().get("zone_week_notes"))
    if (home.json().get("zone_week_notes") or {}).get("1") != INCOMPLETE:
        raise AssertionError(home.json().get("zone_week_notes"))
    if plan.json().get("zone_weeks"):
        raise AssertionError(plan.json().get("zone_weeks"))

    client2, directory2, user_id2, easy2, seed2, pack2 = _signed_client_other()
    hilly = [
        {
            "t_s": index,
            "hr": 140,
            "cadence_spm": 168,
            "speed_mps": 3.1,
            "alt_m": 100.0 + (120.0 * index / 199.0),
        }
        for index in range(200)
    ]
    _seed_run(client2, directory2, user_id2, easy2["date"], hilly, seed2, pack2, 8000)
    plan2 = client2.get("/plan")
    home2 = client2.get("/home")
    if (plan2.json().get("zone_week_notes") or {}).get("1") != LOWER_CONFIDENCE:
        raise AssertionError(plan2.json())
    if (home2.json().get("zone_week_notes") or {}).get("1") != LOWER_CONFIDENCE:
        raise AssertionError(home2.json())
    if not plan2.json().get("zone_weeks"):
        raise AssertionError(plan2.json())


def _signed_client_other():
    from datetime import date, timedelta

    from fastapi.testclient import TestClient

    from api.hr_consent import seed_stream_for_tests
    from api.main import create_app
    from engines.hr_stream import pack_samples
    from ui.cloud_store import MemoryDirectory

    directory = MemoryDirectory()
    app = create_app(directory=directory, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    directory.sign_up("bea@example.com", "correct-horse", "Bea")
    signed = client.post("/auth/sign-in", json={"email": "bea@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    user_id = directory.by_email["bea@example.com"]
    client.put("/heart-rate", json={"resting_hr": 60, "max_hr": 180})
    client.put("/hr-consent", json={"streams_opt_in": True})
    start = date.today()
    made = client.post(
        "/seasons",
        json={
            "current_time": "2:05.0",
            "start_date": start.isoformat(),
            "goal_time": "1:55.0",
            "goal_date": (start + timedelta(days=140)).isoformat(),
        },
    )
    if made.status_code != 200:
        raise AssertionError(made.text)
    plan = client.get("/plan")
    easy = next(
        row
        for row in plan.json().get("sessions") or []
        if isinstance(row, dict) and row.get("week_number") == 1 and str(row.get("template_id") or "").startswith("aer_")
    )
    return client, directory, user_id, easy, seed_stream_for_tests, pack_samples
