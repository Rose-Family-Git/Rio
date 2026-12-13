# test_ignore_replay.py — ignore one mark, and repair a collapsed season once.

"""A marked season stays stored until Fix my race date.

An ignored mark is left out of the replay. The plan names the week that moved.
No model, and no score, probability, or readiness key.
"""

from __future__ import annotations

import json
import sys
from copy import deepcopy
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.season import MARK_IGNORED, adapt, moving_week, replay_stored_season, sequence
from ui.cloud_store import MemoryDirectory

INPUTS = {
    "current_time": "2:02.9",
    "start_date": "2026-04-19",
    "goal_time": "1:55.0",
    "goal_date": "2027-03-19",
}
TUPLE = ("2:02.9", "2026-04-19", "1:55.0", "2027-03-19")
ORIGIN = "http://localhost:3000"
TODAY = date(2026, 12, 4)


def _client(directory) -> TestClient:
    app = create_app(
        directory=directory,
        frontend_origin=ORIGIN,
        load_env=False,
    )
    return TestClient(app, base_url="https://testserver")


def _sign_up(directory: MemoryDirectory) -> TestClient:
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = _client(directory)
    response = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def _generate(client: TestClient) -> dict:
    response = client.post("/seasons", json=INPUTS)
    if response.status_code != 200:
        raise AssertionError(response.text)
    return response.json()


def _row(directory: MemoryDirectory) -> dict:
    user_id = next(iter(directory.sessions.values()))
    return directory.plans[user_id][-1]


def _collapse(plan: dict) -> None:
    """The old whole-phase shift left this code on a stored week."""
    stamped = False
    for session in plan["sessions"]:
        if session.get("week_number") != 3:
            continue
        codes = list(session["reason_codes"])
        if "moved_back_one_phase" not in codes:
            codes.append("moved_back_one_phase")
            session["reason_codes"] = codes
        stamped = True
    if not stamped:
        raise AssertionError("week 3 was not on the plan")


def _ids(plan: dict) -> list[tuple]:
    return [
        (session["date"], session["template_id"])
        for session in plan["sessions"]
    ]


def _codes(plan: dict) -> list[tuple]:
    return [
        (session["date"], tuple(session["reason_codes"]))
        for session in plan["sessions"]
    ]


def _forbidden(payload: object) -> None:
    raw = json.dumps(payload)
    for key in ('"probability"', '"readiness"', '"readiness_score"', '"score"'):
        if key in raw:
            raise AssertionError(key)


def test_a_slide_names_the_week_that_moved_it() -> None:
    plan = sequence(*TUPLE)
    updated = adapt(plan, 1, "not_hitting")
    log = updated.get("adapt_log") or []
    if len(log) != 1 or log[0].get("week") != 1 or log[0].get("code") != "moved_back_one_week":
        raise AssertionError(log)
    moved = log[0].get("moved_week")
    if not isinstance(moved, int) or moving_week(updated, moved) != 1:
        raise AssertionError(log)
    named = [
        session
        for session in updated["sessions"]
        if session["week_number"] == moved and "moved_back_one_week" in session["reason_codes"]
    ]
    if not named:
        raise AssertionError("the moved week has no slide code")
    _forbidden(updated)


def test_an_unmarked_collapsed_season_replays_on_open() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    _generate(client)
    plan = _row(directory)["plan"]
    _collapse(plan)
    before = deepcopy(plan)
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    body = home.json()
    stored = _row(directory)["plan"]
    if _ids(stored) != _ids(sequence(*TUPLE)):
        raise AssertionError("an unmarked collapsed season was not rebuilt")
    if any("moved_back_one_phase" in session["reason_codes"] for session in stored["sessions"]):
        raise AssertionError("the old shift stayed")
    if stored.get("collapse_replayed_on") != body["today"]:
        raise AssertionError(stored.get("collapse_replayed_on"))
    notice = body["race_date"]
    if notice["fix"] is not False or notice["fix_label"]:
        raise AssertionError(notice)
    if "Fix my race date" in json.dumps(notice):
        raise AssertionError("an unmarked season asked for a tap")
    again = client.get("/home")
    if again.status_code != 200 or again.json()["season"]["digest"] != body["season"]["digest"]:
        raise AssertionError("a second open wrote the season again")
    if _codes(before) == _codes(stored):
        raise AssertionError("the collapsed plan was left as stored")
    _forbidden(body)


def test_a_marked_collapsed_season_waits_for_the_button() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    _generate(client)
    row = _row(directory)
    _collapse(row["plan"])
    row["marks"] = {1: "not_hitting"}
    before = deepcopy(row["plan"])
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    body = home.json()
    if _ids(_row(directory)["plan"]) != _ids(before):
        raise AssertionError("a marked season changed on open")
    notice = body["race_date"]
    if notice["fix"] is not True or notice["fix_label"] != "Fix my race date":
        raise AssertionError(notice)
    if "whole phase" not in notice["fix_detail"]:
        raise AssertionError(notice["fix_detail"])
    if "Past weeks stay" in notice["fix_detail"]:
        raise AssertionError(notice["fix_detail"])
    saved = client.post(
        "/seasons/current/race-date",
        json={},
        headers={"If-Match": body["season"]["digest"]},
    )
    if saved.status_code != 200 or saved.json().get("committed") is not True:
        raise AssertionError(saved.text)
    plan = saved.json()["plan"]
    expected = adapt(sequence(*TUPLE), 1, "not_hitting")
    if _ids(plan) != _ids(expected):
        raise AssertionError("the button did not replay the marks")
    if any("moved_back_one_phase" in session["reason_codes"] for session in plan["sessions"]):
        raise AssertionError("the old shift stayed after the tap")
    if plan.get("collapse_replayed_on") != body["today"]:
        raise AssertionError(plan.get("collapse_replayed_on"))
    opened = client.get("/home")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    if opened.json()["race_date"]["fix"] is not False:
        raise AssertionError("the button stayed after the replay")
    if opened.json()["season"]["digest"] != saved.json()["digest"]:
        raise AssertionError("the open after the tap wrote the season again")
    _forbidden(saved.json())


def test_a_different_goal_time_does_not_replay_a_collapsed_season() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    _generate(client)
    row = _row(directory)
    _collapse(row["plan"])
    row["marks"] = {1: "on_track"}
    home = client.get("/home")
    refused = client.post(
        "/seasons/current/race-date",
        json={"goal_time": "1:50.0"},
        headers={"If-Match": home.json()["season"]["digest"]},
    )
    if refused.status_code != 200 or refused.json().get("committed") is not True:
        raise AssertionError(refused.text)
    plan = refused.json()["plan"]
    if not any("moved_back_one_phase" in session["reason_codes"] for session in plan["sessions"]):
        raise AssertionError("a refused goal time replayed the season")
    if plan.get("collapse_replayed_on"):
        raise AssertionError(plan.get("collapse_replayed_on"))
    _forbidden(refused.json())


def test_an_ignored_mark_is_left_out_and_the_plan_names_the_moving_week() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    _generate(client)
    row = _row(directory)
    row["marks"] = {1: "not_hitting", 8: "on_track"}
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    digest = home.json()["season"]["digest"]
    saved = client.post(
        "/seasons/current/ignore",
        json={"week": 8},
        headers={"If-Match": digest},
    )
    if saved.status_code != 200 or saved.json().get("committed") is not True:
        raise AssertionError(saved.text)
    plan = saved.json()["plan"]
    expected = adapt(sequence(*TUPLE), 1, "not_hitting")
    if plan.get("ignored_weeks") != [8]:
        raise AssertionError(plan.get("ignored_weeks"))
    if saved.json()["marks"].get("8") != "on_track" or saved.json()["marks"].get("1") != "not_hitting":
        raise AssertionError(saved.json()["marks"])
    ignored = [session for session in plan["sessions"] if session["week_number"] == 8]
    if not ignored or any(MARK_IGNORED not in session["reason_codes"] for session in ignored):
        raise AssertionError(ignored[:1])
    if _ids(plan) != _ids(expected):
        raise AssertionError("the ignored mark was still in the replay")
    moved = (plan.get("adapt_log") or [{}])[0].get("moved_week")
    if moving_week(plan, moved) != 1:
        raise AssertionError(plan.get("adapt_log"))
    shown = client.get("/plan")
    if shown.status_code != 200:
        raise AssertionError(shown.text)
    named = [
        session
        for session in shown.json()["sessions"]
        if session.get("week_number") == moved
    ]
    if not named or any(session.get("moved_by_week") != 1 for session in named):
        raise AssertionError(named[:1])
    if shown.json().get("ignored_weeks") != [8]:
        raise AssertionError(shown.json().get("ignored_weeks"))
    again = client.post(
        "/seasons/current/ignore",
        json={"week": 8},
        headers={"If-Match": saved.json()["digest"]},
    )
    if again.status_code != 200 or again.json().get("committed") is not False:
        raise AssertionError(again.text)
    if again.json()["digest"] != saved.json()["digest"]:
        raise AssertionError("a second ignore wrote the season")
    missing = client.post(
        "/seasons/current/ignore",
        json={"week": 3},
        headers={"If-Match": saved.json()["digest"]},
    )
    if missing.status_code != 400:
        raise AssertionError(missing.text)
    choice = client.post(
        "/seasons/current/ignore",
        json={"week": 8, "choice": "on_track"},
        headers={"If-Match": saved.json()["digest"]},
    )
    if choice.status_code != 422:
        raise AssertionError(choice.text)
    direct = replay_stored_season(
        sequence(*TUPLE),
        TUPLE,
        {1: "not_hitting", 8: "on_track"},
        ignored=[8],
        today=TODAY,
        stamp_collapse=False,
    )
    if direct.get("ignored_weeks") != [8] or moving_week(direct, moved) != 1:
        raise AssertionError(direct.get("adapt_log"))
    _forbidden(saved.json())
