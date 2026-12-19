# test_zone_time.py — time in zone from a heart-rate stream. No network.

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.heart_rate import zones_for
from datetime import date

from engines.zone_time import parse_hr_stream, season_week, sum_zone_reports, zone_report
from ui.stored_runs import MemoryStoredRuns


def _zones() -> list:
    return zones_for(60, 180)["zones"]


def test_time_in_zone_ignores_drift_and_warns_when_the_run_is_above_the_target() -> None:
    # Zone 2 for 60/180 is 132–144. 160 is above it. 100 is below zone 1.
    times = list(range(0, 301, 1))
    rates = [140] * 60 + [160] * 180 + [100] * 61
    report = zone_report({"time": times, "hr": rates}, _zones(), 2)
    if report is None:
        raise AssertionError("stream")
    by_zone = {row["zone"]: row["seconds"] for row in report["zones"]}
    if by_zone[2] != 60 or by_zone[4] < 170:
        raise AssertionError(by_zone)
    if "slow down or stop" not in report["warning"] or "Zone 2" not in report["warning"]:
        raise AssertionError(report["warning"])
    inside = zone_report({"time": times, "hr": [138] * len(times)}, _zones(), 2)
    if inside is None or inside["warning"]:
        raise AssertionError(inside)
    if zone_report(None, _zones(), 2) is not None:
        raise AssertionError("missing stream")
    if zone_report({"time": times, "hr": rates}, [], 2) is not None:
        raise AssertionError("missing zones")


def test_a_stream_payload_is_kept_and_a_blank_one_is_not() -> None:
    parsed = parse_hr_stream(
        {"heartrate": {"data": [120, 130, 140]}, "time": {"data": [0, 1, 2]}}
    )
    if parsed != {"time": [0, 1, 2], "hr": [120, 130, 140]}:
        raise AssertionError(parsed)
    if parse_hr_stream({"heartrate": {"data": []}, "time": {"data": []}}) is not None:
        raise AssertionError("empty")
    if parse_hr_stream([{"type": "heartrate"}]) is not None:
        raise AssertionError("list shape is not used")


def test_import_keeps_a_heartrate_stream_and_the_memory_store_scopes_it() -> None:
    runs = [{"id": "strava-42", "hr_stream": {"time": [0, 10, 20, 30], "hr": [140, 142, 141, 143]}}]
    store = MemoryStoredRuns()
    store.put_streams("ada", runs)
    store.put_streams("bea", [{"id": "strava-9", "hr_stream": {"time": [0, 1], "hr": [100, 101]}}])
    ada = store.get_streams("ada")
    if list(ada) != ["strava-42"] or store.get_streams("bea")["strava-9"]["hr"][0] != 100:
        raise AssertionError((ada, store.get_streams("bea")))
    sql = (ROOT / "supabase" / "migrations" / "016_run_hr_streams.sql").read_text(encoding="utf-8").lower()
    if "information_schema.statistics" in sql:
        raise AssertionError("migration note")
    if sql.count("auth.uid() = user_id") < 2:
        raise AssertionError("rls")


def test_week_zones_add_streams_and_skip_a_week_with_none() -> None:
    zones = _zones()
    easy = zone_report({"time": [0, 30, 60], "hr": [140, 140, 140]}, zones, None)
    hard = zone_report({"time": [0, 30], "hr": [170, 170]}, zones, None)
    combined = sum_zone_reports([easy, hard])
    if combined is None:
        raise AssertionError("two streams should count")
    by_zone = {row["zone"]: row["seconds"] for row in combined["zones"]}
    if by_zone[2] != 60 or by_zone[5] != 30 or len(combined["zones"]) != 5:
        raise AssertionError(combined)
    if sum_zone_reports([]) is not None or sum_zone_reports([None]) is not None:
        raise AssertionError("an empty week stays hidden")
    start = date(2026, 11, 10)
    if season_week(start, date(2026, 11, 8), 12) != 1:
        raise AssertionError("week 1 opens on the Sunday")
    if season_week(start, date(2026, 11, 15), 12) != 2:
        raise AssertionError("the next Sunday is week 2")
    if season_week(start, date(2026, 11, 7), 12) is not None:
        raise AssertionError("before the season is not a week")
    if season_week(start, date(2026, 11, 10), 1) != 1:
        raise AssertionError("week 1 is inside a one-week season")
    if season_week(start, date(2026, 11, 16), 1) is not None:
        raise AssertionError("past the season length is hidden")
