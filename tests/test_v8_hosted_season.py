# test_v8_hosted_season.py — hosted season_pair feeds classification.

"""Synthetic season rows and hub bodies only. No athlete file."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG
from api.intervals_import import import_activities, persist_day_classification, save_day_laps, session_device_view
from api.intervals_season import season_pair
from engines.pace import workout_recipe, workout_times
from engines.season import sequence
from ui.intervals_store import TABLE_ACTIVITIES, list_activities
from ui.season_efforts import pace_kwargs_for

OWNER = "athlete-hosted-1"
START = date(2026, 12, 13)
GOAL_DATE = date(2027, 3, 19)
CURRENT = "2:02.9"
GOAL = "1:55.0"
TT_DAY = date(2026, 12, 20)
PREFIX = {
    "mv": "max_velocity",
    "spd": "speed",
    "rr": "race_readiness",
    "se": "speed_endurance",
    "an": "anaerobic_capacity",
    "ap": "aerobic_power",
    "thr": "threshold",
}


class MemoryClient:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {TABLE_ACTIVITIES: []}

    def table(self, name: str) -> "_Query":
        return _Query(self, name)


class _Query:
    def __init__(self, client: MemoryClient, name: str) -> None:
        self.client = client
        self.name = name
        self.op = "select"
        self.payload: dict | None = None
        self.filters: list[tuple[str, object]] = []

    def select(self, _columns: str) -> "_Query":
        self.op = "select"
        return self

    def upsert(self, row: dict, **_kwargs) -> "_Query":
        self.op = "upsert"
        self.payload = row
        return self

    def delete(self) -> "_Query":
        self.op = "delete"
        return self

    def eq(self, key: str, value: object) -> "_Query":
        self.filters.append((key, value))
        return self

    def execute(self):
        rows = self.client.tables.setdefault(self.name, [])
        if self.op == "upsert":
            row = dict(self.payload or {})
            rows[:] = [
                item
                for item in rows
                if not (item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id"))
            ]
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = [item for item in rows if all(item.get(key) == value for key, value in self.filters)]
        if self.op == "delete":
            self.client.tables[self.name] = [
                item for item in rows if not all(item.get(key) == value for key, value in self.filters)
            ]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "1")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")


def _plan() -> dict:
    return sequence(CURRENT, START.isoformat(), GOAL, GOAL_DATE.isoformat())


def _quality_sessions(plan: dict) -> list[dict]:
    found = []
    for session in plan["sessions"]:
        template = session["template_id"]
        if template.startswith("aer_") or template == "rr_800_r0_x1":
            continue
        found.append(session)
    return found


def _actuals(after_tt: bool) -> dict:
    if not after_tt:
        return {}
    return {
        TT_DAY.isoformat(): {
            "meters": 800,
            "numbers": [120.0],
            "kind": "time_trial",
            "template_id": "rr_800_r0_x1",
        }
    }


def _directory(after_tt: bool) -> SimpleNamespace:
    plan = _plan()
    return SimpleNamespace(
        plans={
            OWNER: [
                {
                    "user_id": OWNER,
                    "current_time": CURRENT,
                    "start_date": START.isoformat(),
                    "goal_time": GOAL,
                    "goal_date": GOAL_DATE.isoformat(),
                    "plan": plan,
                    "actuals": _actuals(after_tt),
                }
            ]
        }
    )


def _efforts(after_tt: bool, day: date) -> list[dict]:
    if not after_tt or day < TT_DAY:
        return []
    return [
        {
            "on": TT_DAY.isoformat(),
            "seconds": 120.0,
            "distance_m": 800,
            "kind": "time_trial",
            "source": "rio",
        }
    ]


def _printed_laps(template_id: str, day: date, after_tt: bool) -> list[dict]:
    efforts = _efforts(after_tt, day)
    kwargs = pace_kwargs_for(
        start_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DATE,
        on=day,
        efforts=efforts,
    )
    times = workout_times(
        template_id,
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DATE,
        on=day,
        pace_in_use_seconds=kwargs.get("pace_in_use_seconds"),
    )
    if times is None:
        raise AssertionError(template_id)
    recipe = workout_recipe(template_id)
    rest = times["rest_seconds"]
    laps = []
    reps = times["reps"]
    for index, rep in enumerate(reps):
        laps.append(
            {
                "type": "WORK",
                "distance": rep["meters"],
                "elapsed_time": float(rep["seconds"]),
            }
        )
        if index != len(reps) - 1:
            laps.append({"type": "RECOVERY", "distance": 0, "elapsed_time": rest})
    if recipe is None or len(reps) != len(recipe["distances"]):
        raise AssertionError((template_id, laps, recipe))
    return laps


def _activity(session: dict, after_tt: bool) -> dict:
    day = date.fromisoformat(session["date"])
    laps = _printed_laps(session["template_id"], day, after_tt)
    distance = sum(float(lap["distance"]) for lap in laps if lap.get("type") == "WORK")
    moving = sum(float(lap["elapsed_time"]) for lap in laps if lap.get("type") == "WORK")
    ident = "q" + session["date"].replace("-", "") + session["template_id"].replace("_", "")
    return {
        "id": ident[:80],
        "type": "Run",
        "start_date_local": session["date"] + "T07:00:00",
        "distance": distance,
        "moving_time": int(round(moving)),
        "elapsed_time": int(round(moving)),
        "icu_intervals": laps,
    }


def _expected(template_id: str) -> str:
    return PREFIX[template_id.split("_", 1)[0]]


def _hosted_misses(monkeypatch, *, after_tt: bool) -> list[tuple]:
    _env(monkeypatch)
    store = MemoryClient()
    directory = _directory(after_tt)
    sessions, athlete = season_pair(directory, store, OWNER, START)
    if not isinstance(athlete, dict):
        raise AssertionError(athlete)
    for key in ("goal_mark", "start_date", "goal_date", "pace_in_use_seconds"):
        if key not in athlete:
            raise AssertionError(athlete)
    if athlete.get("goal_mark") != GOAL or athlete.get("start_date") != START.isoformat():
        raise AssertionError(athlete)
    quality = _quality_sessions(_plan())
    if len(quality) != 27:
        raise AssertionError(len(quality))
    bodies = [_activity(session, after_tt) for session in quality]
    done = import_activities(store, OWNER, bodies, sessions=sessions, athlete=athlete)
    by_day = {row.get("date"): row for row in done}
    misses = []
    for session in quality:
        row = by_day.get(session["date"])
        labeled = row.get("classification") if isinstance(row, dict) else None
        family = labeled.get("family") if isinstance(labeled, dict) else None
        want = _expected(session["template_id"])
        if family != want:
            misses.append((session["date"], session["template_id"], family, want, labeled))
        if isinstance(labeled, dict) and (
            "score" in labeled or "probability" in labeled or "readiness" in labeled
        ):
            raise AssertionError(labeled)
    return misses


def test_hosted_season_pair_classifies_twenty_seven_before_the_trial(monkeypatch) -> None:
    misses = _hosted_misses(monkeypatch, after_tt=False)
    if misses:
        raise AssertionError(misses)


def test_hosted_season_pair_classifies_twenty_seven_after_the_trial(monkeypatch) -> None:
    misses = _hosted_misses(monkeypatch, after_tt=True)
    if misses:
        raise AssertionError(misses)


def _quality_day() -> dict:
    for session in _quality_sessions(_plan()):
        if session["template_id"] == "spd_150_r150_x8":
            return session
    raise AssertionError("spd_150_r150_x8")


def test_day_view_and_lap_save_keep_matches_planned_session(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    directory = _directory(False)
    sessions, athlete = season_pair(directory, store, OWNER, START)
    session = _quality_day()
    body = _activity(session, False)
    done = import_activities(store, OWNER, [body], sessions=sessions, athlete=athlete)
    if not done:
        raise AssertionError(done)
    stored = list_activities(store, OWNER)[0]
    labeled = stored.get("classification") if isinstance(stored.get("classification"), dict) else {}
    if "matches_planned_session" not in (labeled.get("reason_codes") or []):
        raise AssertionError(labeled)
    view = session_device_view(store, OWNER, session["date"], athlete, sessions=sessions)
    if not isinstance(view, dict):
        raise AssertionError(view)
    shown = view.get("classification") if isinstance(view.get("classification"), dict) else {}
    if "matches_planned_session" not in (shown.get("reason_codes") or []):
        raise AssertionError(shown)
    persisted = persist_day_classification(store, OWNER, session["date"], athlete, sessions=sessions)
    kept = list_activities(store, OWNER)[0].get("classification")
    if not isinstance(kept, dict) or "matches_planned_session" not in (kept.get("reason_codes") or []):
        raise AssertionError((persisted, kept))
    saved = save_day_laps(store, OWNER, session["date"], stored.get("splits"), athlete, sessions)
    again = list_activities(store, OWNER)[0].get("classification")
    if not isinstance(saved, dict) or not isinstance(again, dict):
        raise AssertionError((saved, again))
    if "matches_planned_session" not in (again.get("reason_codes") or []):
        raise AssertionError(again)
    if "matches_planned_session" not in ((saved.get("classification") or {}).get("reason_codes") or []):
        raise AssertionError(saved.get("classification"))
