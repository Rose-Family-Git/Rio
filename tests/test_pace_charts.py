# test_pace_charts.py — NF-26. Pace-chart facts, the route, and the flag.

"""Flag off is an empty 200 chart. rio_only leaves Strava and a waiting fill out.

all is accepted by the code and is not the default. No personal data.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.insight_flow import reject_score
from api.main import create_app
from engines.activity_source import REASON_STRAVA_EXCLUDED
from engines.season import sequence
from ui.cloud_store import MemoryDirectory
from ui.pace_charts import MODE_ALL, MODE_OFF, MODE_RIO, pace_charts, pace_charts_mode

INPUTS = ("2:02.9", "2026-04-19", "1:55.0", "2027-03-19")
ORIGIN = "http://localhost:3000"
_BANNED = ("score", "grade", "percent", "probability", "readiness")


def _plan() -> dict:
    return {
        "ontology_version": "rio/v0.3",
        "session_undo": {"date": "2026-04-21"},
        "hard_day_noted": ["2026-04-21"],
        "sessions": [
            {
                "week_number": 1,
                "day_of_week": "Tuesday",
                "date": "2026-04-21",
                "template_id": "spd_150_r150_x8",
                "reason_codes": ["phase_1"],
                "target_outcome": "Hit: speed.",
            },
            {
                "week_number": 1,
                "day_of_week": "Wednesday",
                "date": "2026-04-22",
                "template_id": "rr_400_r0_x1",
                "reason_codes": ["smaller_race"],
                "target_outcome": "Hit: race 400 m.",
            },
            {
                "week_number": 1,
                "day_of_week": "Thursday",
                "date": "2026-04-23",
                "template_id": "se_200_r200_x6",
                "reason_codes": ["phase_1"],
                "target_outcome": "Hit: speed endurance.",
            },
            {
                "week_number": 1,
                "day_of_week": "Saturday",
                "date": "2026-04-25",
                "template_id": "rr_800_r0_x1",
                "reason_codes": ["phase_8"],
                "target_outcome": "Hit: the race.",
            },
        ],
    }


def _typed() -> dict:
    return {
        "template_id": "spd_150_r150_x8",
        "numbers": [20],
        "mark": "on_track",
        "probability": 0.2,
    }


def _strava_rows() -> list[dict]:
    return [
        {
            "id": "strava-1",
            "source": "strava",
            "date": "2026-04-21",
            "reps": [999],
            "work_m": 5000,
            "heart_rate": 150,
        },
        {
            "id": "strava-2",
            "source": "strava",
            "date": "2026-04-22",
            "reps": [888],
            "distance": 4000,
        },
    ]


def _actuals() -> dict:
    return {
        "2026-04-21": _typed(),
        "2026-04-22": {
            "template_id": "rr_400_r0_x1",
            "numbers": [55],
            "mark": "smashing",
        },
        "2026-04-23": {
            "template_id": "se_200_r200_x6",
            "numbers": [77],
            "mark": "smashing",
            "unconfirmed": True,
        },
        "2026-04-25": {
            "template_id": "rr_800_r0_x1",
            "numbers": [110],
            "mark": "smashing",
        },
    }


def _series(body: dict) -> dict:
    kept = {
        "mode": body.get("mode"),
        "ontology_version": body.get("ontology_version"),
        "points": body.get("points"),
        "weeks": body.get("weeks"),
    }
    if "targets" in body:
        kept["targets"] = body["targets"]
    return kept


def _bad(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _BANNED):
            return True
        return any(_bad(item) for item in value.values())
    if isinstance(value, list):
        return any(_bad(item) for item in value)
    if isinstance(value, str):
        folded = value.casefold()
        return any(word in folded for word in _BANNED)
    return False


def test_the_flag_defaults_off_and_all_is_only_a_named_value() -> None:
    previous = os.environ.get("RIO_PACE_CHARTS")
    os.environ.pop("RIO_PACE_CHARTS", None)
    try:
        if pace_charts_mode() != MODE_OFF:
            raise AssertionError("unset RIO_PACE_CHARTS must stay off")
        for raw in ("", "off", "0", "false", "no", "maybe", "true", "on"):
            if pace_charts_mode(raw) != MODE_OFF:
                raise AssertionError(raw)
        if pace_charts_mode(" rio_only ") != MODE_RIO or pace_charts_mode("ALL") != MODE_ALL:
            raise AssertionError("rio_only and all were not recognized")
        if pace_charts(plan=_plan(), actuals=_actuals(), activities=_strava_rows(), mode=MODE_OFF) is not None:
            raise AssertionError("off returned a chart")
    finally:
        if previous is None:
            os.environ.pop("RIO_PACE_CHARTS", None)
        else:
            os.environ["RIO_PACE_CHARTS"] = previous


def test_rio_only_ignores_strava_unconfirmed_fills_and_race_days() -> None:
    """Deleting every Strava row leaves the chart. A waiting fill never appears."""
    plan = _plan()
    dirty = pace_charts(
        plan=plan,
        actuals=_actuals(),
        activities=_strava_rows(),
        mode=MODE_RIO,
        inputs=INPUTS,
    )
    clean = pace_charts(
        plan=plan,
        actuals={"2026-04-21": _typed(), "2026-04-25": _actuals()["2026-04-25"]},
        activities=[],
        mode=MODE_RIO,
        inputs=INPUTS,
    )
    if dirty is None or clean is None:
        raise AssertionError("rio_only returned nothing")
    if _series(dirty) != _series(clean):
        raise AssertionError((dirty, clean))
    if "targets" in dirty:
        raise AssertionError("rio_only listed prescribed targets")
    if dirty.get("reason_codes") != [REASON_STRAVA_EXCLUDED]:
        raise AssertionError(dirty.get("reason_codes"))
    if clean.get("reason_codes"):
        raise AssertionError(clean.get("reason_codes"))
    points = dirty["points"]
    if points != [
        {
            "date": "2026-04-21",
            "seconds": 20.0,
            "week": 1,
            "template_id": "spd_150_r150_x8",
            "mark": "on_track",
        }
    ]:
        raise AssertionError(points)
    if dirty["weeks"] != [{"week": 1, "mark": "on_track"}]:
        raise AssertionError(dirty["weeks"])
    dumped = json.dumps(dirty)
    if "55" in dumped or "77" in dumped or "999" in dumped or "888" in dumped or "110" in dumped:
        raise AssertionError(dumped)
    if "2026-04-23" in dumped or "2026-04-25" in dumped or "2026-04-22" in dumped:
        raise AssertionError(dumped)
    if "session_undo" in dumped or "hard_day_noted" in dumped or _bad(dirty):
        raise AssertionError(dumped)
    reject_score(dirty)
    raced = dict(plan)
    raced["coach_race_dates"] = ["2026-04-21"]
    skipped = pace_charts(plan=raced, actuals=_actuals(), activities=[], mode=MODE_RIO)
    if skipped is None or skipped["points"] or skipped["weeks"]:
        raise AssertionError(skipped)


def test_a_confirmed_run_charts_and_a_sourceless_row_does_not() -> None:
    plan = _plan()
    confirmed = {
        "id": "rio-9",
        "source": "confirmed",
        "confirmed": True,
        "date": "2026-04-23",
        "template_id": "se_200_r200_x6",
        "reps": [30, 32],
        "reason_codes": ["activity_runner_confirmed"],
    }
    loose = {
        "date": "2026-04-21",
        "reps": [15],
        "template_id": "spd_150_r150_x8",
    }
    body = pace_charts(plan=plan, actuals={}, activities=[confirmed, loose], mode=MODE_RIO)
    if body is None or [point["date"] for point in body["points"]] != ["2026-04-23"]:
        raise AssertionError(body)
    if body["points"][0]["seconds"] != 31.0 or "mark" in body["points"][0]:
        raise AssertionError(body["points"])
    if body["weeks"]:
        raise AssertionError("an activity with no stored mark marked the week")


def test_all_adds_prescribed_targets_and_still_skips_strava() -> None:
    plan = _plan()
    dirty = pace_charts(
        plan=plan,
        actuals=_actuals(),
        activities=_strava_rows(),
        mode=MODE_ALL,
        inputs=INPUTS,
    )
    clean = pace_charts(
        plan=plan,
        actuals={"2026-04-21": _typed()},
        activities=[],
        mode=MODE_ALL,
        inputs=INPUTS,
    )
    if dirty is None or clean is None or "targets" not in dirty:
        raise AssertionError("all did not list targets")
    if _series(dirty) != _series(clean):
        raise AssertionError((dirty["points"], dirty["targets"], clean["points"], clean["targets"]))
    dates = [row["date"] for row in dirty["targets"]]
    if "2026-04-25" in dates or "2026-04-22" in dates or "2026-04-23" not in dates or "2026-04-21" not in dates:
        raise AssertionError(dates)
    if _bad(dirty):
        raise AssertionError(dirty)
    reject_score(dirty)
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    if "RIO_PACE_CHARTS=" not in example or "RIO_PACE_CHARTS=all" in example or "RIO_PACE_CHARTS=rio_only" in example:
        raise AssertionError("the example enabled a pace-chart mode")


def _client(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def test_the_route_is_empty_until_the_flag_is_on() -> None:
    previous = os.environ.get("RIO_PACE_CHARTS")
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    empty_off = {"mode": MODE_OFF, "points": [], "weeks": []}
    try:
        os.environ.pop("RIO_PACE_CHARTS", None)
        closed = client.get("/pace-charts")
        if closed.status_code != 200 or closed.json() != empty_off:
            raise AssertionError(closed.text)
        os.environ["RIO_PACE_CHARTS"] = "off"
        off = client.get("/pace-charts")
        if off.status_code != 200 or off.json() != empty_off:
            raise AssertionError("off still showed a chart")
        guest = _client(directory)
        guest_off = guest.get("/pace-charts")
        if guest_off.status_code != 200 or guest_off.json() != empty_off:
            raise AssertionError(guest_off.text)
        os.environ["RIO_PACE_CHARTS"] = "rio_only"
        if guest.get("/pace-charts").status_code != 401:
            raise AssertionError(guest.get("/pace-charts").text)
        empty = client.get("/pace-charts")
        if empty.status_code != 200 or empty.json()["points"] or empty.json()["weeks"]:
            raise AssertionError(empty.text)
        made = client.post(
            "/seasons",
            json={
                "current_time": INPUTS[0],
                "start_date": INPUTS[1],
                "goal_time": INPUTS[2],
                "goal_date": INPUTS[3],
            },
        )
        if made.status_code != 200:
            raise AssertionError(made.text)
        plan = made.json()["plan"]
        session = next(
            row
            for row in plan["sessions"]
            if row["week_number"] == 1
            and row["day_of_week"] == "Tuesday"
            and not str(row["template_id"]).startswith("aer_")
            and row["template_id"] != "rr_800_r0_x1"
        )
        from ui.result import day_targets, goal_seconds, judge

        shown = day_targets(
            session["template_id"],
            goal_seconds(INPUTS[2]),
            goal_mark=INPUTS[2],
            current=INPUTS[0],
            start=INPUTS[1],
            goal_date=INPUTS[3],
            on=session["date"],
        )
        text = f"{round(float(shown[0]), 1)}"
        if judge(session["template_id"], text, goal_seconds(INPUTS[2]), shown)["mark"] != "on_track":
            text = f"{round(float(shown[0]) * 1.0, 1)}"
        saved = client.post("/seasons/current/results", json={"date": session["date"], "text": text})
        if saved.status_code != 200:
            raise AssertionError(saved.text)
        body = client.get("/pace-charts").json()
        if body["mode"] != MODE_RIO or body["ontology_version"] != "rio/v0.3":
            raise AssertionError(body)
        if not any(point["date"] == session["date"] and point.get("mark") == "on_track" for point in body["points"]):
            raise AssertionError(body["points"])
        if not any(row["week"] == 1 and row["mark"] == "on_track" for row in body["weeks"]):
            raise AssertionError(body["weeks"])
        if "targets" in body or _bad(body) or "session_undo" in json.dumps(body):
            raise AssertionError(body)
        reject_score(body)
        os.environ["RIO_PACE_CHARTS"] = "all"
        wider = client.get("/pace-charts").json()
        if wider["mode"] != MODE_ALL or not isinstance(wider.get("targets"), list) or not wider["targets"]:
            raise AssertionError(wider)
        if any(row["template_id"] == "rr_800_r0_x1" for row in wider["targets"]):
            raise AssertionError("a race day was a target")
        if _bad(wider):
            raise AssertionError(wider)
        reject_score(wider)
        if client.post("/pace-charts", json={}).status_code != 405:
            raise AssertionError("the chart route accepted a write")
        built = sequence(*INPUTS)
        if pace_charts(plan=built, mode=MODE_RIO)["points"]:
            raise AssertionError("an empty season drew a point")
    finally:
        if previous is None:
            os.environ.pop("RIO_PACE_CHARTS", None)
        else:
            os.environ["RIO_PACE_CHARTS"] = previous
