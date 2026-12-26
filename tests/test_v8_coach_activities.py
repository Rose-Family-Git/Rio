# test_v8_coach_activities.py — coach targets follow uploaded and synced 800s.

"""No network. Fixture tokens are synthetic. No athlete, no health measurement."""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.coach_view import project_athlete
from api.main import create_app
from ui.cloud_store import MemoryDirectory
from ui.result import day_targets

ORIGIN = "http://localhost:3000"
PASSWORD = "correct-horse"
THRESHOLD = "thr_1000_r60_x5"
GOAL = 115.0
TODAY = date(2026, 12, 29)
TT_DAY = "2026-12-20"
REP_DAY = "2026-12-29"


def _activity(day: str, *, source: str, confirmed: bool = True) -> dict:
    return {
        "id": f"{source}-800",
        "date": day,
        "distance_m": 800,
        "elapsed_seconds": 116.0,
        "source": source,
        "confirmed": confirmed,
        "reason_code": "activity_manual_run" if source == "rio" else "activity_runner_confirmed",
        "ontology_version": "rio/v0.3",
    }


def _source(*, activities=None, actuals=None, share_results=True) -> dict:
    body = {
        "athlete_id": "athlete-1",
        "display_name": "Ada",
        "share": {"plan": True, "results": share_results, "health": False},
        "goal_time": "1:55.0",
        "current_time": "2:02.9",
        "start_date": "2026-11-01",
        "goal_date": "2027-03-19",
        "ontology_version": "rio/v0.3",
        "sessions": [
            {
                "date": REP_DAY,
                "weekday": "Tuesday",
                "template_id": THRESHOLD,
                "reason_codes": [],
                "target_outcome": None,
            }
        ],
        "actuals": actuals
        or {
            REP_DAY: {
                "text": "192",
                "numbers": [192.0],
                "mark": "on_track",
                "template_id": THRESHOLD,
            }
        },
        "marks": {},
        "manual_activities": [],
    }
    if activities is not None:
        body["activities"] = activities
    return body


def _athlete_target(activities) -> float:
    shown = day_targets(
        THRESHOLD,
        GOAL,
        goal_mark="1:55.0",
        on=REP_DAY,
        current="2:02.9",
        start="2026-11-01",
        goal_date="2027-03-19",
        actuals={},
        activities=activities,
    )
    if not shown:
        raise AssertionError("athlete target missing")
    return float(shown[0])


def test_uploaded_800_matches_athlete_target_and_mark() -> None:
    activities = [_activity(TT_DAY, source="rio")]
    athlete = _athlete_target(activities)
    detail = project_athlete(_source(activities=activities), team_id="team-1", today=TODAY)
    if "activities" in detail:
        raise AssertionError("activity rows must stay off the coach payload")
    reps = detail["reps"]
    if len(reps) != 1:
        raise AssertionError(reps)
    if abs(float(reps[0]["target"]) - athlete) > 0.05:
        raise AssertionError((reps[0]["target"], athlete))
    if abs(athlete - 192.4) > 0.15:
        raise AssertionError(athlete)
    if reps[0]["mark"] != "on_track":
        raise AssertionError(reps[0])


def test_synced_800_matches_athlete_target() -> None:
    activities = [_activity(TT_DAY, source="intervals")]
    athlete = _athlete_target(activities)
    detail = project_athlete(_source(activities=activities), team_id="team-1", today=TODAY)
    if abs(float(detail["reps"][0]["target"]) - athlete) > 0.05:
        raise AssertionError((detail["reps"][0], athlete))


def test_typed_time_trial_still_matches() -> None:
    actuals = {
        TT_DAY: {"text": "1:56.0", "numbers": [116.0], "mark": "on_track", "template_id": "rr_800_r0_x1"},
        REP_DAY: {"text": "192", "numbers": [192.0], "mark": "on_track", "template_id": THRESHOLD},
    }
    source = _source(actuals=actuals)
    source["sessions"].insert(
        0,
        {
            "date": TT_DAY,
            "weekday": "Sunday",
            "template_id": "rr_800_r0_x1",
            "reason_codes": [],
            "target_outcome": None,
        },
    )
    athlete = day_targets(
        THRESHOLD,
        GOAL,
        goal_mark="1:55.0",
        on=REP_DAY,
        current="2:02.9",
        start="2026-11-01",
        goal_date="2027-03-19",
        actuals=actuals,
    )
    detail = project_athlete(source, team_id="team-1", today=TODAY)
    coach = next(row for row in detail["reps"] if row["date"] == REP_DAY)
    if abs(float(coach["target"]) - float(athlete[0])) > 0.05:
        raise AssertionError((coach, athlete))


def test_results_share_off_does_not_use_activities() -> None:
    activities = [_activity(TT_DAY, source="rio")]
    detail = project_athlete(_source(activities=activities, share_results=False), team_id="team-1", today=TODAY)
    if "reps" in detail:
        raise AssertionError(detail)
    if "activities" in detail:
        raise AssertionError(detail)


def test_store_failure_does_not_crash() -> None:
    from api.coach_view import _hosted_activities

    class Boom:
        intervals_client = None
        service_key = "x"

        def _client(self, key):
            raise RuntimeError("store down")

    assert _hosted_activities(Boom(), "athlete-1") == []
    assert _hosted_activities(None, "athlete-1") == []


def _store_trial(*, confirmed: bool = True) -> dict:
    """A real `list_activities` row: `start_local`, no `date`."""
    return {
        "activity_id": "upload-800",
        "name": "Time trial",
        "sport_type": "Run",
        "start_local": "2026-12-20T07:15:00",
        "distance_m": 800,
        "moving_seconds": 116,
        "elapsed_seconds": 116,
        "confirmed": confirmed,
        "reason_code": "activity_runner_confirmed" if confirmed else "activity_intervals_hub",
        "ontology_version": "rio/v0.3",
    }


def test_raw_store_row_without_date_is_dropped_by_the_clock() -> None:
    from ui.season_efforts import efforts_from_store

    raw = _store_trial()
    if "date" in raw:
        raise AssertionError(raw)
    if efforts_from_store(activities=[raw]):
        raise AssertionError("a store row with start_local and no date must not reach the clock")


def test_hosted_store_shaped_800_surfaces_on_the_coach_clock() -> None:
    import importlib.util

    from api.coach_view import _hosted_activities
    from ui.intervals_store import list_activities, put_activities
    from ui.season_efforts import efforts_from_store

    spec = importlib.util.spec_from_file_location(
        "test_intervals_store",
        Path(__file__).resolve().parent / "test_intervals_store.py",
    )
    if spec is None or spec.loader is None:
        raise AssertionError("intervals store test helper missing")
    store_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(store_mod)
    MemoryClient = store_mod.MemoryClient

    store = MemoryClient()
    put_activities(store, "athlete-1", [_store_trial()])
    listed = list_activities(store, "athlete-1")
    if len(listed) != 1 or "date" in listed[0] or listed[0].get("start_local") in (None, ""):
        raise AssertionError(listed)

    class Directory:
        intervals_client = store

    hosted = _hosted_activities(Directory(), "athlete-1")
    if len(hosted) != 1:
        raise AssertionError(hosted)
    row = hosted[0]
    if row.get("date") != TT_DAY:
        raise AssertionError(row)
    if row.get("distance_m") != 800:
        raise AssertionError(row)
    if row.get("elapsed_seconds") != 116 and row.get("seconds") != 116:
        raise AssertionError(row)
    if row.get("source") != "intervals":
        raise AssertionError(row)
    efforts = efforts_from_store(activities=hosted)
    if not efforts or efforts[0].get("kind") != "time_trial" or efforts[0].get("meters") != 800:
        raise AssertionError(efforts)

    athlete = _athlete_target(hosted)
    detail = project_athlete(_source(activities=hosted), team_id="team-1", today=TODAY)
    if "activities" in detail:
        raise AssertionError("activity rows must stay off the coach payload")
    reps = detail["reps"]
    if len(reps) != 1:
        raise AssertionError(reps)
    if abs(float(reps[0]["target"]) - athlete) > 0.05:
        raise AssertionError((reps[0]["target"], athlete))
    if abs(athlete - 192.4) > 0.15:
        raise AssertionError(athlete)


@contextmanager
def _teams_on():
    previous = os.environ.get("RIO_FEATURE_TEAMS")
    os.environ["RIO_FEATURE_TEAMS"] = "1"
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("RIO_FEATURE_TEAMS", None)
        else:
            os.environ["RIO_FEATURE_TEAMS"] = previous
