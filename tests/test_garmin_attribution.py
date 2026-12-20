# test_garmin_attribution.py — Garmin label, and the ACTIVITY:READ sentences stay in lockstep.

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.garmin_attribution import (
    GARMIN_ATTRIBUTED,
    attribution_for_rows,
    chart_attribution,
    garmin_attribution,
    keep_garmin_fields,
    label_fields,
)
from ui.intervals_permission import (
    INTERVALS_DISCONNECT,
    INTERVALS_NOT_OFFERED,
    INTERVALS_PERMISSION,
    INTERVALS_SCOPE,
)
from ui.plan_store import dump_record, load_record
from ui.stored_runs import to_stored_activity


def test_scope_is_activity_read_only() -> None:
    if INTERVALS_SCOPE != "ACTIVITY:READ":
        raise AssertionError(INTERVALS_SCOPE)
    if "ACTIVITY:WRITE" in INTERVALS_PERMISSION or "WELLNESS:READ" in INTERVALS_PERMISSION:
        raise AssertionError(INTERVALS_PERMISSION)
    if "ACTIVITY:READ" not in INTERVALS_PERMISSION:
        raise AssertionError(INTERVALS_PERMISSION)
    web = (ROOT / "web" / "lib" / "intervals-permission.ts").read_text(encoding="utf-8")
    for sentence in (INTERVALS_PERMISSION, INTERVALS_DISCONNECT, INTERVALS_NOT_OFFERED, INTERVALS_SCOPE):
        if sentence not in web:
            raise AssertionError(sentence)
    page = (ROOT / "web" / "lib" / "legal-copy.ts").read_text(encoding="utf-8")
    if "LEGAL_INTERVALS_PERMISSION" not in page or "INTERVALS_DISCONNECT" not in page:
        raise AssertionError("the privacy page does not use the shared permission sentences")
    if "ACTIVITY:READ" in page or "Supabase" in page or "heart_rate" in page:
        raise AssertionError("legal copy still shows a jargon token")
    settings = (ROOT / "web" / "components" / "SettingsView.tsx").read_text(encoding="utf-8")
    if "INTERVALS_PERMISSION" not in settings or "Connect Intervals" in settings:
        raise AssertionError("Settings permission wording drifted, or a connect button was added")


def test_garmin_model_is_labeled_and_other_devices_are_not() -> None:
    watch = {"source": "strava", "device_name": "Garmin Forerunner 265", "name": "Easy"}
    if garmin_attribution(watch) != "Garmin Forerunner 265":
        raise AssertionError(garmin_attribution(watch))
    model_only = {"source": "garmin_connect", "device": "Forerunner 265"}
    if garmin_attribution(model_only) != "Garmin Forerunner 265":
        raise AssertionError(garmin_attribution(model_only))
    brand_only = {"origin": "garmin"}
    if garmin_attribution(brand_only) != "Garmin":
        raise AssertionError(garmin_attribution(brand_only))
    doubled = {"device_name": "Garmin Garmin Forerunner 265"}
    if garmin_attribution(doubled) != "Garmin Forerunner 265":
        raise AssertionError(garmin_attribution(doubled))
    named = {"source": "strava", "name": "Garmin shakeout"}
    if garmin_attribution(named) is not None:
        raise AssertionError(named)
    apple = {"source": "strava", "device_name": "Apple Watch"}
    if garmin_attribution(apple) is not None:
        raise AssertionError(apple)
    if label_fields(watch).get("origin") != "garmin":
        raise AssertionError(label_fields(watch))
    if "device_name" in label_fields(named):
        raise AssertionError(label_fields(named))


def test_a_chart_collapses_several_models_and_skips_a_row_that_does_not_count() -> None:
    cards = [
        {"attribution": "Garmin Forerunner 265", "counts": True, "meters": 5000, "heart_rate": 140},
        {"attribution": "Garmin fenix 7", "counts": True, "meters": 8000, "heart_rate": 0},
        {"attribution": "Garmin Forerunner 265", "counts": False, "meters": 1000, "heart_rate": 150},
    ]
    if chart_attribution(cards, kind="meters") != "Garmin":
        raise AssertionError(chart_attribution(cards, kind="meters"))
    if chart_attribution(cards, kind="heart") != "Garmin Forerunner 265":
        raise AssertionError(chart_attribution(cards, kind="heart"))
    rows = [
        {"source": "strava", "id": "strava-1", "device_name": "Garmin Forerunner 265", "distance": 5000},
        {"source": "confirmed", "device_name": "Garmin fenix 7", "work_m": 4000, "heart_rate": 150},
    ]
    if attribution_for_rows(rows, "meters") != "Garmin fenix 7":
        raise AssertionError(attribution_for_rows(rows, "meters"))
    if attribution_for_rows(rows, "heart") != "Garmin fenix 7":
        raise AssertionError(attribution_for_rows(rows, "heart"))


def test_device_name_survives_the_season_record_and_a_row_that_dropped_it() -> None:
    parsed = {
        "id": "strava-11",
        "name": "Easy",
        "sport_type": "Run",
        "date": "2026-11-04",
        "start_local": "2026-11-04T07:00:00",
        "distance_m": 5000,
        "moving_seconds": 1800,
        "device_name": "Garmin Forerunner 265",
        "matched": False,
        "template_id": "",
    }
    stored = to_stored_activity(parsed)
    if stored.get("device_name") != "Garmin Forerunner 265" or stored.get("origin") != "garmin":
        raise AssertionError(stored)
    if stored.get("source") != "strava":
        raise AssertionError(stored)
    raw = dump_record({}, {}, [stored])
    _marks, _actuals, activities = load_record(raw)
    if activities[0].get("device_name") != "Garmin Forerunner 265" or activities[0].get("origin") != "garmin":
        raise AssertionError(activities)
    if garmin_attribution(activities[0]) != "Garmin Forerunner 265":
        raise AssertionError(activities[0])
    kept = keep_garmin_fields(activities[0], {"id": "strava-11", "source": "strava", "name": "Easy"})
    if garmin_attribution(kept) != "Garmin Forerunner 265" or kept.get("attribution_reason") == "score":
        raise AssertionError(kept)
    replaced = keep_garmin_fields(activities[0], {"id": "strava-11", "device_name": "Apple Watch", "source": "strava"})
    if garmin_attribution(replaced) is not None or replaced.get("origin") == "garmin":
        raise AssertionError(replaced)
    flow = (ROOT / "api" / "activity_merge.py").read_text(encoding="utf-8")
    body = flow[flow.index("def attach_activities(") : flow.index("\ndef commit_manual_marks(")]
    if "keep_garmin_fields(" not in body:
        raise AssertionError("attach drops the Garmin label")
    if GARMIN_ATTRIBUTED != "garmin_attributed":
        raise AssertionError(GARMIN_ATTRIBUTED)


def main() -> None:
    test_scope_is_activity_read_only()
    test_garmin_model_is_labeled_and_other_devices_are_not()
    test_a_chart_collapses_several_models_and_skips_a_row_that_does_not_count()
    test_device_name_survives_the_season_record_and_a_row_that_dropped_it()
    print("garmin attribution ok")


if __name__ == "__main__":
    main()
