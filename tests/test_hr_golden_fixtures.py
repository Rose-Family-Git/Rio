# test_hr_golden_fixtures.py — PRE-C golden fixtures for HR-03, HR-04, HR-05.

"""Self-tests that pass on main before the HR quality, LTHR, and hint
modules exist. Fixture schema and spec invariants only. Contract helpers
are not collected. Guarded contract checks return while a module or
symbol is absent.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.heart_rate import zones_for
from engines.zone_time import zone_report

FIXTURES = ROOT / "tests" / "fixtures" / "hr_golden"
REQUIRED = ("id", "spec", "description", "inputs", "expected", "synthetic", "label")
HR03_FLAGS = {"clean", "out_of_range", "spike", "cadence_lock", "gap"}
BANNED_COPY = ("LT1", "readiness", "overtraining")
ZONE_NAMES = ("Recovery", "Easy / long", "Tempo", "Threshold", "VO2max / race")


def _load(name: str) -> dict:
    path = FIXTURES / name
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise AssertionError(name)
    return payload


def _cases() -> list[dict]:
    rows: list[dict] = []
    for name in ("hr03_quality.json", "hr04_lthr.json", "hr05_hints.json"):
        payload = _load(name)
        if payload.get("synthetic") is not True or payload.get("label") != "synthetic":
            raise AssertionError(name)
        cases = payload.get("cases")
        if not isinstance(cases, list) or not cases:
            raise AssertionError(name)
        rows.extend(cases)
    return rows


def _by_id() -> dict[str, dict]:
    found = {}
    for case in _cases():
        found[case["id"]] = case
    return found


def round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def lthr_zones_from_rule(lthr: object) -> list[dict]:
    """Contiguous Friel-to-Rio edges. Pure math; does not call an unbuilt engine."""
    number = Decimal(str(lthr))
    c1 = round_half_up(number * Decimal(85) / Decimal(100))
    c2 = round_half_up(number * Decimal(90) / Decimal(100))
    c3 = round_half_up(number * Decimal(95) / Decimal(100))
    c4 = round_half_up(number)
    edges = (
        (1, ZONE_NAMES[0], 30, c1 - 1),
        (2, ZONE_NAMES[1], c1, c2 - 1),
        (3, ZONE_NAMES[2], c2, c3 - 1),
        (4, ZONE_NAMES[3], c3, c4 - 1),
        (5, ZONE_NAMES[4], c4, 230),
    )
    return [
        {"zone": zone, "name": name, "low_bpm": low, "high_bpm": high}
        for zone, name, low, high in edges
    ]


def slot_for(bpm: int, zones: list[dict]) -> int | None:
    for row in zones:
        if row["low_bpm"] <= bpm <= row["high_bpm"]:
            return row["zone"]
    return None


def clean_share_trust(share: float) -> dict:
    show_tiz = share >= 0.70
    use_hints = share >= 0.85
    message = "" if show_tiz else "Heart rate incomplete for this run."
    return {
        "show_tiz": show_tiz,
        "use_for_drift": use_hints,
        "use_for_easy": use_hints,
        "use_for_fatigue": use_hints,
        "message": message,
        "zone_breakdown": show_tiz,
    }


def suggestion_shown(current_bpm: int, candidate_bpm: int, kind: str, sessions: int | None = None) -> bool:
    if candidate_bpm < current_bpm + 5:
        return False
    if kind == "max_hr" and (sessions is None or sessions < 2):
        return False
    return True


def resting_threshold(baseline: float) -> float:
    ten_percent = baseline * 10 / 100
    return 6.0 if ten_percent < 6.0 else ten_percent


def _walk_copy(value: object) -> None:
    if isinstance(value, str):
        lowered = value.casefold()
        for banned in BANNED_COPY:
            if banned.casefold() in lowered:
                raise AssertionError(value)
        return
    if isinstance(value, dict):
        for item in value.values():
            _walk_copy(item)
        return
    if isinstance(value, list):
        for item in value:
            _walk_copy(item)


def test_fixture_files_load_and_cases_have_the_required_schema() -> None:
    manifest = _load("manifest.json")
    if manifest.get("synthetic") is not True or manifest.get("label") != "synthetic":
        raise AssertionError(manifest)
    cases = _cases()
    ids = []
    for case in cases:
        missing = [field for field in REQUIRED if field not in case]
        if missing:
            raise AssertionError((case.get("id"), missing))
        if case["synthetic"] is not True or case["label"] != "synthetic":
            raise AssertionError(case["id"])
        if case["spec"] not in {"HR-03", "HR-04", "HR-05"}:
            raise AssertionError(case["id"])
        if not isinstance(case["inputs"], dict) or not isinstance(case["expected"], dict):
            raise AssertionError(case["id"])
        if not str(case["description"]).strip():
            raise AssertionError(case["id"])
        ids.append(case["id"])
        _walk_copy(case)
    if len(ids) != len(set(ids)):
        raise AssertionError(ids)
    if ids != manifest.get("case_ids"):
        raise AssertionError((ids, manifest.get("case_ids")))
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    if "synthetic" not in readme or "flag_samples" not in readme:
        raise AssertionError("README must tell builders how to wire the contract")


def test_hr03_expected_flags_and_clean_share_invariants() -> None:
    payload = _load("hr03_quality.json")
    allowed = set(payload["allowed_flags"])
    if allowed != HR03_FLAGS:
        raise AssertionError(allowed)
    cases = {case["id"]: case for case in payload["cases"]}
    needed = {
        "hr03-bounds-20-250",
        "hr03-single-point-spike",
        "hr03-sprint-start-kept",
        "hr03-multisecond-spike-returns",
        "hr03-gap-45s",
        "hr03-cadence-lock-decoupled",
        "hr03-no-cadence-fallback-sd1",
        "hr03-threshold-not-flagged",
        "hr03-tempo-not-flagged",
        "hr03-clean-share-60",
        "hr03-clean-share-75",
        "hr03-hilly-lower-confidence",
        "hr03-interval-lower-confidence",
        "hr03-stored-samples-unchanged",
    }
    missing = needed - set(cases)
    if missing:
        raise AssertionError(missing)

    bounds = cases["hr03-bounds-20-250"]
    hr = bounds["inputs"]["hr_bpm"]
    flags = bounds["expected"]["flags"]
    if 20 not in hr or 250 not in hr:
        raise AssertionError(hr)
    if flags[hr.index(20)] != "out_of_range" or flags[hr.index(250)] != "out_of_range":
        raise AssertionError(flags)
    if bounds["expected"]["stored_hr_bpm"] != hr or bounds["expected"]["rewritten"] is not False:
        raise AssertionError(bounds["expected"])

    spike = cases["hr03-single-point-spike"]
    series = spike["inputs"]["hr_bpm"]
    index = spike["expected"]["marked_indices"][0]
    left, mid, right = series[index - 1], series[index], series[index + 1]
    if not (mid - left > 12 and mid - right > 12):
        raise AssertionError(series)
    if spike["expected"]["flags"][index] != "spike":
        raise AssertionError(spike["expected"]["flags"])

    sprint = cases["hr03-sprint-start-kept"]
    sprint_hr = sprint["inputs"]["hr_bpm"]
    rise_at = sprint_hr.index(160)
    if sprint_hr[rise_at] - sprint_hr[rise_at - 1] < 18:
        raise AssertionError(sprint_hr)
    if sprint_hr[rise_at + 1] < sprint_hr[rise_at]:
        raise AssertionError(sprint_hr)
    if any(flag != "clean" for flag in sprint["expected"]["flags"]):
        raise AssertionError(sprint["expected"]["flags"])

    multi = cases["hr03-multisecond-spike-returns"]
    multi_hr = multi["inputs"]["hr_bpm"]
    if multi_hr[10] - multi_hr[9] <= 10:
        raise AssertionError(multi_hr)
    if abs(multi_hr[16] - multi["expected"]["pre_jump_bpm"]) > 8:
        raise AssertionError(multi_hr)
    if multi["expected"]["flags"][10] != "spike":
        raise AssertionError(multi["expected"]["flags"])

    gap = cases["hr03-gap-45s"]
    times = gap["inputs"]["time_s"]
    after = gap["expected"]["gap_after_index"]
    if times[after + 1] - times[after] != 45:
        raise AssertionError(times)
    if gap["expected"]["counted_s"] != 30 or gap["expected"]["interpolated"] is not False:
        raise AssertionError(gap["expected"])
    if gap["expected"]["flags"][after + 1] != "gap":
        raise AssertionError(gap["expected"]["flags"])
    zones = zones_for(60, 180)["zones"]
    report = zone_report({"time": times, "hr": gap["inputs"]["hr_bpm"]}, zones, None)
    if report is None:
        raise AssertionError("gap stream")
    counted = sum(row["seconds"] for row in report["zones"])
    # Nine 1 s steps, then a 45 s gap capped at 30 s, then three 1 s steps.
    if counted != 9 + 30 + 3:
        raise AssertionError(counted)

    lock = cases["hr03-cadence-lock-decoupled"]
    start, end = lock["expected"]["lock_start_index"], lock["expected"]["lock_end_index"]
    stretch_hr = lock["inputs"]["hr_bpm"][start : end + 1]
    stretch_cad = lock["inputs"]["cadence_spm"][start : end + 1]
    share = sum(1 for h, c in zip(stretch_hr, stretch_cad) if abs(h - c) <= 5) / len(stretch_hr)
    if share < 0.80 or (end - start + 1) < 60:
        raise AssertionError((share, end - start + 1))
    if max(stretch_hr) - min(stretch_hr) > 4:
        raise AssertionError(stretch_hr)
    speeds = lock["inputs"]["speed_mps"]
    change = abs(speeds[-1] - speeds[start]) / speeds[start]
    if change < 0.08:
        raise AssertionError(change)
    if any(flag != "cadence_lock" for flag in lock["expected"]["flags"][start : end + 1]):
        raise AssertionError(lock["expected"]["flags"])

    fallback = cases["hr03-no-cadence-fallback-sd1"]
    if fallback["inputs"]["cadence_spm"] is not None or fallback["inputs"]["noise_sd"] != 1.0:
        raise AssertionError(fallback["inputs"])
    if fallback["expected"]["confidence"] != "low":
        raise AssertionError(fallback["expected"])
    fb_start = fallback["expected"]["lock_start_index"]
    fb_end = fallback["expected"]["lock_end_index"]
    if fb_end - fb_start + 1 < 90:
        raise AssertionError(fallback["expected"])
    if fallback["expected"]["lock_hr_sd"] > 1.5 or fallback["expected"]["rise_bpm"] < 15:
        raise AssertionError(fallback["expected"])

    for case_id in ("hr03-threshold-not-flagged", "hr03-tempo-not-flagged"):
        case = cases[case_id]
        if case["expected"]["cadence_lock"] is not False:
            raise AssertionError(case_id)
        if any(flag == "cadence_lock" for flag in case["expected"]["flags"]):
            raise AssertionError(case_id)
    threshold = cases["hr03-threshold-not-flagged"]["inputs"]
    if set(threshold["cadence_spm"]) != {176}:
        raise AssertionError(threshold["cadence_spm"])
    if threshold["hr_bpm"][0] != 150 or 180 not in threshold["hr_bpm"]:
        raise AssertionError(threshold["hr_bpm"])
    tempo = cases["hr03-tempo-not-flagged"]["inputs"]["cadence_spm"]
    if tempo[0] != 168 or tempo[-1] != 178:
        raise AssertionError(tempo)

    for case_id, share in (
        ("hr03-clean-share-60", 0.60),
        ("hr03-clean-share-75", 0.75),
        ("hr03-clean-share-85", 0.85),
    ):
        case = cases[case_id]
        computed = case["inputs"]["clean_moving_s"] / case["inputs"]["moving_s"]
        if computed != share or case["expected"]["clean_share"] != share:
            raise AssertionError(case_id)
        trust = clean_share_trust(share)
        for key, value in trust.items():
            if case["expected"][key] != value:
                raise AssertionError((case_id, key, case["expected"][key], value))

    hilly = cases["hr03-hilly-lower-confidence"]
    gain = hilly["inputs"]["elevation_gain_m"] / hilly["inputs"]["distance_km"]
    if gain <= 10 or hilly["expected"]["tiz_confidence"] != "Lower confidence":
        raise AssertionError(hilly)
    interval = cases["hr03-interval-lower-confidence"]
    if interval["expected"]["tiz_confidence"] != "Lower confidence":
        raise AssertionError(interval)

    stored = cases["hr03-stored-samples-unchanged"]
    if stored["expected"]["stored_hr_bpm"] != stored["inputs"]["hr_bpm"]:
        raise AssertionError(stored)
    if stored["expected"]["stored_samples_unchanged"] is not True:
        raise AssertionError(stored)

    for case in payload["cases"]:
        flags = case["expected"].get("flags")
        if flags is None:
            continue
        if any(flag not in HR03_FLAGS for flag in flags):
            raise AssertionError((case["id"], flags))
        hr_bpm = case["inputs"].get("hr_bpm")
        if hr_bpm is not None and len(flags) != len(hr_bpm):
            raise AssertionError(case["id"])
        stored_hr = case["expected"].get("stored_hr_bpm")
        if stored_hr is not None and stored_hr != hr_bpm:
            raise AssertionError(case["id"])


def test_hr04_lthr_edges_suggestions_and_cooldown() -> None:
    payload = _load("hr04_lthr.json")
    cases = {case["id"]: case for case in payload["cases"]}
    for lthr in (150, 160, 165, 170, 175, 180):
        case = cases[f"hr04-lthr-{lthr}-edges"]
        zones = lthr_zones_from_rule(lthr)
        if case["expected"]["zones"] != zones:
            raise AssertionError((lthr, case["expected"]["zones"], zones))
        if zones[0]["low_bpm"] != 30 or zones[-1]["high_bpm"] != 230:
            raise AssertionError(zones)
        for index in range(4):
            if zones[index + 1]["low_bpm"] != zones[index]["high_bpm"] + 1:
                raise AssertionError(zones)

    worked_170 = cases["hr04-lthr-170-edges"]["expected"]["zones"]
    if [(row["low_bpm"], row["high_bpm"]) for row in worked_170] != [
        (30, 144),
        (145, 152),
        (153, 161),
        (162, 169),
        (170, 230),
    ]:
        raise AssertionError(worked_170)
    worked_165 = cases["hr04-lthr-165-edges"]["expected"]["zones"]
    if [(row["low_bpm"], row["high_bpm"]) for row in worked_165] != [
        (30, 139),
        (140, 148),
        (149, 156),
        (157, 164),
        (165, 230),
    ]:
        raise AssertionError(worked_165)

    for lthr in range(100, 221):
        zones = lthr_zones_from_rule(lthr)
        if zones[0]["low_bpm"] != 30 or zones[4]["high_bpm"] != 230:
            raise AssertionError(lthr)
        for index in range(4):
            if zones[index + 1]["low_bpm"] != zones[index]["high_bpm"] + 1:
                raise AssertionError((lthr, zones))
            if zones[index]["low_bpm"] > zones[index]["high_bpm"]:
                raise AssertionError((lthr, zones))
        for bpm in range(30, 231):
            slot = slot_for(bpm, zones)
            if slot is None:
                raise AssertionError((lthr, bpm))
            hits = [row["zone"] for row in zones if row["low_bpm"] <= bpm <= row["high_bpm"]]
            if hits != [slot]:
                raise AssertionError((lthr, bpm, hits))

    only = cases["hr04-lthr-only-profile"]
    if only["inputs"]["resting_hr"] is not None or only["inputs"]["max_hr"] is not None:
        raise AssertionError(only["inputs"])
    if only["expected"]["error"] is not None or only["expected"]["saved"] is not True:
        raise AssertionError(only["expected"])
    if only["expected"]["zones"] != lthr_zones_from_rule(170):
        raise AssertionError(only["expected"]["zones"])
    if "Enter a resting heart rate" not in only["expected"]["forbidden_error"]:
        raise AssertionError(only["expected"])

    karvonen = cases["hr04-karvonen-default-unchanged"]
    live = zones_for(60, 180)
    live_zones = [
        {
            "zone": row["zone"],
            "name": row["name"],
            "low_bpm": row["low_bpm"],
            "high_bpm": row["high_bpm"],
        }
        for row in live["zones"]
    ]
    if karvonen["expected"]["zones"] != live_zones or live["method"] != "karvonen":
        raise AssertionError((karvonen["expected"]["zones"], live_zones))

    plus4 = cases["hr04-suggestion-plus-4"]
    plus5 = cases["hr04-suggestion-plus-5"]
    lower = cases["hr04-suggestion-lower"]
    one = cases["hr04-max-hr-one-session"]
    two = cases["hr04-max-hr-two-sessions"]
    if suggestion_shown(plus4["inputs"]["current_bpm"], plus4["inputs"]["candidate_bpm"], "lthr"):
        raise AssertionError(plus4)
    if plus4["expected"]["show_card"] is not False:
        raise AssertionError(plus4)
    if not suggestion_shown(plus5["inputs"]["current_bpm"], plus5["inputs"]["candidate_bpm"], "lthr"):
        raise AssertionError(plus5)
    if plus5["expected"]["show_card"] is not True:
        raise AssertionError(plus5)
    if suggestion_shown(lower["inputs"]["current_bpm"], lower["inputs"]["candidate_bpm"], "lthr"):
        raise AssertionError(lower)
    if lower["expected"]["show_card"] is not False:
        raise AssertionError(lower)
    if suggestion_shown(
        one["inputs"]["current_bpm"],
        one["inputs"]["candidate_bpm"],
        "max_hr",
        one["inputs"]["sessions_within_60_days"],
    ):
        raise AssertionError(one)
    if one["expected"]["show_card"] is not False:
        raise AssertionError(one)
    if not suggestion_shown(
        two["inputs"]["current_bpm"],
        two["inputs"]["candidate_bpm"],
        "max_hr",
        two["inputs"]["sessions_within_60_days"],
    ):
        raise AssertionError(two)

    for status in ("accepted", "kept", "dismissed"):
        case = cases[f"hr04-cooldown-{status}"]
        decided = datetime.fromisoformat(case["inputs"]["decided_at"].replace("Z", "+00:00"))
        until = datetime.fromisoformat(case["expected"]["cooldown_until"].replace("Z", "+00:00"))
        if until != decided + timedelta(days=42):
            raise AssertionError(case["id"])
        if case["expected"]["cooldown_days"] != 42:
            raise AssertionError(case["id"])
        if case["expected"]["new_card_before_cooldown"] is not False:
            raise AssertionError(case["id"])
        if decided.tzinfo is None:
            decided = decided.replace(tzinfo=timezone.utc)


def test_hr05_hint_rules_match_thresholds() -> None:
    payload = _load("hr05_hints.json")
    cases = {case["id"]: case for case in payload["cases"]}

    def qualifying_count(runs: list[dict]) -> int:
        count = 0
        for run in runs[-3:]:
            stretches = run.get("above_z2_minutes_in_stretches_ge_3", 0)
            hills = run.get("hill_stretches_min") or []
            if hills and all(item < 3 for item in hills) and stretches == 0:
                continue
            qualifies = (
                run["duration_min"] >= 20
                and run["clean_share"] >= 0.85
                and run["above_z2_share"] > 0.25
                and stretches >= 5
            )
            if qualifies:
                count += 1
        return count

    one = cases["hr05-easy-one-of-three"]
    two = cases["hr05-easy-two-of-three"]
    hills = cases["hr05-easy-hills-under-3min"]
    if qualifying_count(one["inputs"]["runs"]) != 1 or one["expected"]["show_hint"] is not False:
        raise AssertionError(one)
    if qualifying_count(two["inputs"]["runs"]) != 2 or two["expected"]["show_hint"] is not True:
        raise AssertionError(two)
    if "above Zone 2" not in two["expected"]["copy"]:
        raise AssertionError(two["expected"]["copy"])
    if qualifying_count(hills["inputs"]["runs"]) != 0 or hills["expected"]["show_hint"] is not False:
        raise AssertionError(hills)
    if hills["expected"]["short_hills_count"] is not False:
        raise AssertionError(hills)

    short = cases["hr05-drift-25min"]
    if short["inputs"]["duration_min"] >= 30 or short["expected"]["computed"] is not False:
        raise AssertionError(short)
    mild = cases["hr05-drift-40min-3pct"]
    if mild["inputs"]["drift_pct"] >= 5 or mild["expected"]["note"] is not None:
        raise AssertionError(mild)
    mid = cases["hr05-drift-6pct-two-of-three"]
    history = mid["inputs"]["eligible_history_drift_pct"][-3:]
    in_band = sum(1 for value in history if 5 <= value <= 8)
    if in_band != 2 or mid["expected"]["note"] != "gentle":
        raise AssertionError(mid)
    high = cases["hr05-drift-9pct"]
    if high["inputs"]["drift_pct"] <= 8 or high["expected"]["note"] != "heat_hills_caveat":
        raise AssertionError(high)
    if "Heat, hills or tiredness" not in high["expected"]["copy"]:
        raise AssertionError(high["expected"]["copy"])
    cv = cases["hr05-drift-cv-12"]
    if cv["inputs"]["speed_cv_pct"] <= 10 or cv["expected"]["eligible"] is not False:
        raise AssertionError(cv)
    hilly = cases["hr05-drift-hilly"]
    if hilly["inputs"]["elevation_m_per_km"] <= 10 or hilly["expected"]["eligible"] is not False:
        raise AssertionError(hilly)

    hint = cases["hr05-fatigue-plus6-plus3-5"]
    base = hint["inputs"]["baseline_hr"]
    recent = hint["inputs"]["recent_hr"]
    if recent < base + 5 or recent < base * 103 / 100 or hint["expected"]["show_hint"] is not True:
        raise AssertionError(hint)
    no_pct = cases["hr05-fatigue-plus6-plus2-5"]
    base = no_pct["inputs"]["baseline_hr"]
    recent = no_pct["inputs"]["recent_hr"]
    if recent < base + 5:
        raise AssertionError(no_pct)
    if recent >= base * 103 / 100 or no_pct["expected"]["show_hint"] is not False:
        raise AssertionError(no_pct)
    few = cases["hr05-fatigue-baseline-under-4"]
    if few["inputs"]["baseline_runs"] >= 4 or few["expected"]["show_hint"] is not False:
        raise AssertionError(few)

    threshold = cases["hr05-resting-baseline-60-threshold"]
    if resting_threshold(threshold["inputs"]["baseline_median"]) != 6:
        raise AssertionError(threshold)
    if threshold["expected"]["threshold_bpm"] != 6:
        raise AssertionError(threshold)
    one_eval = cases["hr05-resting-one-evaluation"]
    if len(one_eval["inputs"]["evaluations"]) != 1 or one_eval["expected"]["show_note"] is not False:
        raise AssertionError(one_eval)
    two_eval = cases["hr05-resting-two-consecutive"]
    flags = [row["meets_threshold"] for row in two_eval["inputs"]["evaluations"]]
    if flags != [True, True] or two_eval["expected"]["show_note"] is not True:
        raise AssertionError(two_eval)
    readings = cases["hr05-resting-under-14-readings"]
    if readings["inputs"]["baseline_readings"] >= 14 or readings["expected"]["show_note"] is not False:
        raise AssertionError(readings)
    opt = cases["hr05-resting-opt-in-off"]
    if opt["inputs"]["opt_in"] is not False or opt["expected"]["saved"] is not False:
        raise AssertionError(opt)
    interval = cases["hr05-interval-no-hint"]
    if interval["expected"]["show_hint"] is not False or interval["expected"]["pace_king"] is not True:
        raise AssertionError(interval)


def contract_hr03_cases() -> list[dict]:
    """HR-03 builders: compare flag_samples output with these expected flags."""
    return list(_load("hr03_quality.json")["cases"])


def contract_hr04_cases() -> list[dict]:
    """HR-04 builders: compare lthr_zones_for output with these expected zones."""
    return list(_load("hr04_lthr.json")["cases"])


def contract_hr05_cases() -> list[dict]:
    """HR-05 builders: compare hint helpers with these expected notes."""
    return list(_load("hr05_hints.json")["cases"])


def test_hr03_contract_when_present() -> None:
    if importlib.util.find_spec("engines.hr_quality") is None:
        return
    module = __import__("engines.hr_quality", fromlist=["flag_samples"])
    flag_samples = getattr(module, "flag_samples", None)
    if flag_samples is None:
        raise AssertionError("engines.hr_quality landed without flag_samples; see tests/fixtures/hr_golden/README.md")
    for case in contract_hr03_cases():
        inputs = case["inputs"]
        if "hr_bpm" not in inputs:
            continue
        flags = flag_samples(
            inputs["time_s"],
            inputs["hr_bpm"],
            cadence_spm=inputs.get("cadence_spm"),
            speed_mps=inputs.get("speed_mps"),
            cadence_unit=inputs.get("cadence_unit", "spm"),
        )
        if list(flags) != case["expected"]["flags"]:
            raise AssertionError((case["id"], flags, case["expected"]["flags"]))
        if inputs["hr_bpm"] != case["expected"].get("stored_hr_bpm", inputs["hr_bpm"]):
            raise AssertionError(case["id"])


def test_hr04_contract_when_present() -> None:
    import engines.heart_rate as heart_rate

    lthr_zones_for = getattr(heart_rate, "lthr_zones_for", None)
    if lthr_zones_for is None:
        return
    for case in contract_hr04_cases():
        if not str(case["id"]).startswith("hr04-lthr-") or not str(case["id"]).endswith("-edges"):
            continue
        body = lthr_zones_for(case["inputs"]["lthr"])
        zones = body["zones"] if isinstance(body, dict) else body
        got = [
            {"zone": row["zone"], "name": row["name"], "low_bpm": row["low_bpm"], "high_bpm": row["high_bpm"]}
            for row in zones
        ]
        if got != case["expected"]["zones"]:
            raise AssertionError((case["id"], got, case["expected"]["zones"]))


def test_hr05_contract_when_present() -> None:
    if importlib.util.find_spec("engines.hr_hints") is None:
        return
    module = __import__("engines.hr_hints", fromlist=["evaluate_case"])
    evaluate_case = getattr(module, "evaluate_case", None)
    if evaluate_case is None:
        raise AssertionError("engines.hr_hints landed without evaluate_case; see tests/fixtures/hr_golden/README.md")
    for case in contract_hr05_cases():
        got = evaluate_case(case)
        if got != case["expected"]:
            raise AssertionError((case["id"], got, case["expected"]))
