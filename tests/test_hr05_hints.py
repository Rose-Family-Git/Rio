# test_hr05_hints.py — easy, drift, fatigue, and optional resting HR. Synthetic data only.

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.hr_consent import delete_hr_data, delete_intervals_streams, save_resting, seed_resting_for_tests
from api.identity import Principal
from api.main import create_app
from engines import hr_config
from engines.hr_hints import (
    DRIFT_COPY,
    EASY_COPY,
    FATIGUE_COPY,
    display_hint,
    evaluate_case,
    evaluate_drift,
    evaluate_interval,
    fatigue_from_runs,
    kind_from_template,
    summarize_stream,
)
from engines.hr_stream import pack_samples, unpack_samples, zone_payload
from engines.hr_quality import HINT_SHARE, SPIKE_NEIGHBOUR_BPM, TIZ_SHARE
from engines.hr_suggest import COOLDOWN_DAYS, FLOOR_BPM, LTHR_FACTOR
from ui.cloud_store import MemoryDirectory

ORIGIN = "http://localhost:3000"
MIGRATIONS = ROOT / "supabase" / "migrations"
BANNED = ("LT1", "readiness", "overtraining", "WELLNESS:READ")


def _client(directory=None) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _signup(client: TestClient) -> None:
    created = client.post(
        "/auth/sign-up",
        json={
            "email": "ada@example.com",
            "password": "correct-horse",
            "name": "Ada",
            "legal_accepted": True,
            "legal_version": "2026-12-v2",
            "age_confirmed_13_plus": True,
        },
    )
    if created.status_code != 200:
        raise AssertionError(created.text)
    accepted = client.post("/legal/accept", json={"legal_version": "2026-12-v2", "age_confirmed_13_plus": True})
    if accepted.status_code != 200:
        raise AssertionError(accepted.text)


def _who(user_id: str) -> Principal:
    return Principal(
        kind="hosted",
        email="ada@example.com",
        display_name="Ada",
        user_id=user_id,
        role="athlete",
        token="token",
        refresh=None,
        seal=None,
        accounts_path=None,
        issued_at=0,
        sid="",
    )


def _flat(seconds: int, hr: int, speed: float = 3.0) -> dict:
    times = list(range(seconds + 1))
    return {
        "time": {"data": times},
        "heartrate": {"data": [hr] * len(times)},
        "speed": {"data": [speed] * len(times)},
        "cadence_unit": "none",
    }


def _rise(seconds: int, early: int, late: int, speed: float = 3.0) -> dict:
    times = list(range(seconds + 1))
    rates = [early if moment < seconds * 0.65 else late for moment in times]
    return {
        "time": {"data": times},
        "heartrate": {"data": rates},
        "speed": {"data": [speed] * len(times)},
        "cadence_unit": "none",
    }


def test_golden_cases_match_expected() -> None:
    import json

    payload = json.loads((ROOT / "tests" / "fixtures" / "hr_golden" / "hr05_hints.json").read_text(encoding="utf-8"))
    for case in payload["cases"]:
        got = evaluate_case(case)
        if got != case["expected"]:
            raise AssertionError((case["id"], got, case["expected"]))


def test_thresholds_come_from_hr_config() -> None:
    if SPIKE_NEIGHBOUR_BPM != hr_config.SPIKE_NEIGHBOUR_BPM:
        raise AssertionError("spike")
    if TIZ_SHARE != hr_config.CLEAN_SHARE_TIZ or HINT_SHARE != hr_config.CLEAN_SHARE_HINTS:
        raise AssertionError("clean share")
    if FLOOR_BPM != hr_config.SUGGESTION_FLOOR_BPM or COOLDOWN_DAYS != hr_config.SUGGESTION_COOLDOWN_DAYS:
        raise AssertionError("suggestion")
    if LTHR_FACTOR != hr_config.LTHR_FACTOR:
        raise AssertionError(LTHR_FACTOR)
    quality = (ROOT / "engines" / "hr_quality.py").read_text(encoding="utf-8")
    suggest = (ROOT / "engines" / "hr_suggest.py").read_text(encoding="utf-8")
    if "SPIKE_NEIGHBOUR_BPM = 12" in quality or "FLOOR_BPM = 5" in suggest:
        raise AssertionError("threshold copied beside hr_config")
    for name in ("hr_hints.py", "hr_config.py"):
        text = (ROOT / "engines" / name).read_text(encoding="utf-8")
        for banned in BANNED:
            if banned in text:
                raise AssertionError((name, banned))


def test_short_reps_stay_on_pace() -> None:
    if kind_from_template("se_200_r60_x8") != "interval":
        raise AssertionError("interval")
    if kind_from_template("aer_8000_r0_x1") != "easy":
        raise AssertionError("easy")
    if evaluate_interval({"session_kind": "interval"}) != {
        "show_hint": False,
        "hr_grades_reps": False,
        "pace_king": True,
    }:
        raise AssertionError("pace king")
    hinted = display_hint([], today=date(2026, 12, 21), session_kind="interval")
    if hinted is not None:
        raise AssertionError(hinted)


def test_one_easy_run_above_zone_2_does_not_hint_and_two_do() -> None:
    high = summarize_stream(_flat(20 * 60, 160), kind="easy", zone_high=144, distance_m=4000, day="2026-12-20")
    if high is None or not high["above_z2_minutes_in_stretches_ge_3"] >= 5:
        raise AssertionError(high)
    quiet = display_hint([high], today=date(2026, 12, 21), session_kind="easy", focus_day="2026-12-20")
    if quiet is not None:
        raise AssertionError(quiet)
    second = dict(high)
    second["day"] = "2026-12-18"
    shown = display_hint([second, high], today=date(2026, 12, 21), session_kind="easy", focus_day="2026-12-20")
    if shown is None or shown["copy"] != EASY_COPY or shown["alarm_colour"] is not False:
        raise AssertionError(shown)


def test_drift_over_8_percent_uses_the_heat_hills_sentence() -> None:
    run = summarize_stream(_rise(40 * 60, 140, 160), kind="easy", zone_high=150, distance_m=8000, day="2026-12-20")
    if run is None or run.get("drift_pct") is None or run["drift_pct"] <= 8:
        raise AssertionError(run)
    shown = display_hint([run], today=date(2026, 12, 21), session_kind="easy", focus_day="2026-12-20")
    if shown is None or shown["copy"] != DRIFT_COPY or shown["alarm_colour"] is not False:
        raise AssertionError((shown, run.get("drift_pct")))


def test_fatigue_needs_both_the_bpm_and_the_percent() -> None:
    today = date(2026, 12, 21)
    runs = []
    for back, hr in (
        (40, 140),
        (32, 140),
        (24, 140),
        (16, 140),
        (9, 146),
        (4, 146),
        (1, 146),
    ):
        runs.append(
            {
                "day": (today - timedelta(days=back)).isoformat(),
                "kind": "easy",
                "duration_min": 40,
                "clean_share": 0.9,
                "hr_at_pace": hr,
                "mean_pace": 0.33,
                "drift_excluded": None,
            }
        )
    shown = display_hint(runs, today=today, session_kind="easy")
    if shown is None or shown["copy"] != FATIGUE_COPY:
        raise AssertionError(shown)
    mild = [dict(run) for run in runs]
    for run in mild:
        if run["hr_at_pace"] == 146:
            run["hr_at_pace"] = 144
    quiet = display_hint(mild, today=today, session_kind="easy")
    if quiet is not None:
        raise AssertionError(quiet)


def test_opt_in_off_does_not_save_resting_history_and_delete_clears_it() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    _signup(client)
    user_id = next(iter(directory.users))
    who = _who(user_id)
    # MemoryDirectory accounts are not hosted. The signed-in test client is local.
    refused = client.put("/heart-rate/resting", json={"resting_hr": 58, "day": "2026-12-20"})
    if refused.status_code != 200 or refused.json().get("saved") is not False:
        raise AssertionError(refused.text)
    if getattr(directory, "api_resting_hr_log", {}).get(user_id):
        raise AssertionError(directory.api_resting_hr_log)
    client.put("/hr-consent", json={"streams_opt_in": True})
    saved = client.put("/heart-rate/resting", json={"resting_hr": 58, "day": "2026-12-20"})
    if saved.status_code != 200 or saved.json().get("history_written") is not True:
        raise AssertionError(saved.text)
    anchor = client.put("/heart-rate", json={"resting_hr": 60, "max_hr": 180, "no_monitor": False})
    if anchor.status_code != 200 or anchor.json().get("resting_hr") != 60:
        raise AssertionError(anchor.text)
    again = client.put("/heart-rate/resting", json={"resting_hr": 62, "day": "2026-12-20"})
    if again.status_code != 200 or again.json().get("resting_hr") != 62:
        raise AssertionError(again.text)
    rows = directory.api_resting_hr_log.get(user_id) or []
    if len(rows) != 1 or rows[0]["resting_hr"] != 62:
        raise AssertionError(rows)
    if client.get("/heart-rate").json().get("resting_hr") != 60:
        raise AssertionError("anchor changed")
    seed_resting_for_tests(directory, user_id, {"day": "2026-12-19", "resting_hr": 57})
    delete_intervals_streams(who, directory)
    if len(directory.api_resting_hr_log.get(user_id) or []) < 2:
        raise AssertionError("disconnect removed resting history")
    client.put("/hr-consent", json={"streams_opt_in": False})
    if directory.api_resting_hr_log.get(user_id):
        raise AssertionError(directory.api_resting_hr_log)
    client.put("/hr-consent", json={"streams_opt_in": True})
    save_resting(who, directory, day="2026-12-18", resting_hr=55)
    # save_resting on a hosted-shaped principal against MemoryDirectory still stores.
    if not any(row.get("day") == "2026-12-18" for row in directory.api_resting_hr_log.get(user_id) or []):
        # Local session principal is what the route uses. The direct call above uses kind hosted,
        # and MemoryDirectory is not hosted, so save_resting stores on the memory bag.
        raise AssertionError(directory.api_resting_hr_log)
    delete_hr_data(who, directory)
    if directory.api_resting_hr_log.get(user_id):
        raise AssertionError(directory.api_resting_hr_log)


def test_migration_059_is_idempotent_and_own_row() -> None:
    sql = (MIGRATIONS / "059_resting_hr_log.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "create table if not exists public.resting_hr_log",
        "create index if not exists",
        "enable row level security",
        "revoke all on table public.resting_hr_log from anon",
        "auth.uid() = user_id",
        "on delete cascade",
        "resting_hr between 30 and 100",
        "primary key (user_id, day)",
        "drop policy if exists resting_hr_log_own",
        "safe to run more than once",
    ):
        if needle not in lowered:
            raise AssertionError(needle)
    if "insert into" in lowered:
        raise AssertionError("059 writes a row")
    if "team_notices" in lowered and "does not update team_notices" not in lowered:
        raise AssertionError("team_notices")
    if "for all to anon" in lowered or "grant" in lowered and "to anon" in lowered:
        raise AssertionError("anon grant")
    names = sorted(path.name for path in MIGRATIONS.glob("*.sql"))
    if names[-1] != "059_resting_hr_log.sql":
        raise AssertionError(names[-1])
    readme = (MIGRATIONS / "README.md").read_text(encoding="utf-8")
    if "059_resting_hr_log.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")


def _stored_payload(seconds: int, *, moving: float | None, stops: tuple[tuple[int, int], ...] = ()) -> dict:
    """Packed native samples. A 0 m/s sample is what the store writes, and unpack decodes it as None."""
    samples = []
    for moment in range(seconds + 1):
        speed = moving
        for begin, end in stops:
            if begin <= moment < end:
                speed = 0.0
                break
        samples.append({"t_s": moment, "hr": 142, "cadence_spm": 168, "speed_mps": speed})
    opened = unpack_samples(pack_samples({"samples": samples, "cadence_unit": "spm"}))
    if opened is None:
        raise AssertionError("unpack")
    payload = zone_payload(opened)
    if payload is None:
        raise AssertionError("payload")
    return payload


def test_stored_zero_speed_stops_are_excluded_from_drift_and_fatigue() -> None:
    """Two pauses after the opening 10 minutes, stored as 0 m/s and decoded as None."""
    payload = _stored_payload(40 * 60, moving=3.0, stops=((700, 765), (1500, 1565)))
    stopped_sample = unpack_samples(pack_samples({"samples": [{"t_s": 0, "hr": 142, "speed_mps": 0.0}, {"t_s": 1, "hr": 142, "speed_mps": 3.0}], "cadence_unit": "spm"}))
    if stopped_sample is None or stopped_sample["samples"][0]["speed_mps"] is not None:
        raise AssertionError(stopped_sample)
    summary = summarize_stream(payload, kind="easy", zone_high=160, distance_m=9000, day="2026-12-01")
    if summary is None:
        raise AssertionError("summary")
    if summary["longest_stop_s"] < 60 or summary["longest_stop_s"] > 80:
        raise AssertionError(summary["longest_stop_s"])
    if summary["stopped_share"] <= 0.02:
        raise AssertionError(summary["stopped_share"])
    if summary["drift_excluded"] != "stops":
        raise AssertionError(summary["drift_excluded"])
    decision = evaluate_drift(summary)
    if decision.get("excluded_reason") != "stops" or decision.get("eligible") is not False:
        raise AssertionError(decision)
    if summary.get("hr_at_pace") is None or summary.get("mean_pace") in (None, 0):
        raise AssertionError("stop was skipped for a missing pace, not for the pause")

    today = date(2026, 12, 21)
    plains = []
    for back in (16, 24, 32):
        plains.append(
            {
                "day": (today - timedelta(days=back)).isoformat(),
                "kind": "easy",
                "duration_min": 40,
                "clean_share": 0.92,
                "hr_at_pace": summary["hr_at_pace"],
                "mean_pace": summary["mean_pace"],
                "drift_excluded": None,
            }
        )
    paused = dict(summary)
    paused["day"] = (today - timedelta(days=20)).isoformat()
    skipped = fatigue_from_runs(plains + [paused], today)
    if skipped.get("reason") != "fewer_than_4_baseline_runs":
        raise AssertionError(skipped)
    counted = dict(paused)
    counted["drift_excluded"] = None
    kept = fatigue_from_runs(plains + [counted], today)
    if kept.get("reason") == "fewer_than_4_baseline_runs":
        raise AssertionError(kept)

    quiet_payload = _stored_payload(40 * 60, moving=None)
    quiet = summarize_stream(quiet_payload, kind="easy", zone_high=160, distance_m=9000, day="2026-12-02")
    if quiet is None:
        raise AssertionError("no-speed summary")
    if quiet["drift_excluded"] is not None:
        raise AssertionError(quiet["drift_excluded"])
    if (quiet.get("longest_stop_s") or 0) > 0 or (quiet.get("stopped_share") or 0) > 0:
        raise AssertionError((quiet.get("longest_stop_s"), quiet.get("stopped_share")))
    quiet_decision = evaluate_drift(quiet)
    if quiet_decision.get("excluded_reason") == "stops":
        raise AssertionError(quiet_decision)
