# test_adjust.py — Too hard, undo, move, and skip.

"""Same-day undo puts the plan back. A later day is refused. Skip writes
no mark. A move does not land on a race or a coach lock. Undo and a
repeat tap do not write a second coach note.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from api.team_store import CONSENT_VERSION, NOTICE_TEXT
from engines.season import LOCK_REASON, sequence
from services.missed import hard_day
from ui.cloud_store import MemoryDirectory
from ui.ease import EASED

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
CURRENT = "2:02.9"
GOAL_TIME = "1:55.0"
_SCORE = ("score", "probability", "readiness", "readiness_score")


def _bytes(plan: object) -> bytes:
    return json.dumps(plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _by_date(plan: dict) -> dict[str, dict]:
    return {session["date"]: session for session in plan["sessions"]}


def _open() -> tuple[MemoryDirectory, TestClient, dict]:
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=directory, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    opened = client.post(
        "/seasons",
        json={
            "current_time": CURRENT,
            "start_date": START.isoformat(),
            "goal_time": GOAL_TIME,
            "goal_date": GOAL.isoformat(),
        },
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    return directory, client, opened.json()["plan"]


def _stored(directory: MemoryDirectory) -> dict:
    user_id = directory.by_email["ada@example.com"]
    return directory.plans[user_id][-1]["plan"]


def _quality(plan: dict, weekday: str, template_id: str | None = None) -> dict:
    return next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == weekday
        and (template_id is None or session["template_id"] == template_id)
        and not str(session["template_id"]).startswith("aer_")
        and session["template_id"] != "rr_800_r0_x1"
    )


def _public_ok(plan: dict) -> None:
    if "session_undo" in plan or "hard_day_noted" in plan:
        raise AssertionError("the response plan carried a private key")
    for key in _SCORE:
        if key in plan:
            raise AssertionError(key)


def _marks_clear(body: dict, week: int) -> None:
    marks = body.get("marks") or {}
    if week in marks or str(week) in marks:
        raise AssertionError(marks)


def _post(client: TestClient, path: str, payload: dict) -> dict:
    response = client.post(path, json=payload)
    if response.status_code != 200:
        raise AssertionError(response.text)
    body = response.json()
    _public_ok(body["plan"])
    return body


def test_same_day_undo_restores_the_plan_after_too_hard_move_and_skip() -> None:
    _directory, client, original = _open()
    before = _bytes(original)
    thursday = _quality(original, "Thursday", "mv_80_r180_x8")
    too_hard = _post(client, "/seasons/current/too-hard", {"date": thursday["date"]})
    if too_hard["reason_code"] != EASED or too_hard["committed"] is not True:
        raise AssertionError(too_hard["reason_code"])
    if _bytes(too_hard["plan"]) == before:
        raise AssertionError("too hard left the plan unchanged")
    eased = [session for session in too_hard["plan"]["sessions"] if EASED in session["reason_codes"]]
    if len(eased) != 1:
        raise AssertionError(eased)
    undone = _post(client, "/seasons/current/undo", {})
    if undone["reason_code"] != "undo_restored" or _bytes(undone["plan"]) != before:
        raise AssertionError("undo after too hard did not restore the plan")

    tuesday = _quality(original, "Tuesday")
    moved = _post(client, "/seasons/current/move", {"date": tuesday["date"]})
    if moved["reason_code"] != "missed_moved" or moved["committed"] is not True:
        raise AssertionError(moved["reason_code"])
    if tuesday["date"] in _by_date(moved["plan"]):
        raise AssertionError("the quality day stayed on its date")
    row = moved["actuals"][tuesday["date"]]
    if row.get("missed") is not True or "mark" in row or row.get("numbers") != []:
        raise AssertionError(row)
    _marks_clear(moved, tuesday["week_number"])
    back = _post(client, "/seasons/current/undo", {})
    if back["reason_code"] != "undo_restored" or _bytes(back["plan"]) != before:
        raise AssertionError("undo after move did not restore the plan")
    if tuesday["date"] in back.get("actuals", {}):
        raise AssertionError("undo left the miss row")

    skipped = _post(client, "/seasons/current/skip", {"date": tuesday["date"]})
    if skipped["reason_code"] != "session_skipped" or skipped["committed"] is not True:
        raise AssertionError(skipped["reason_code"])
    if _bytes(skipped["plan"]) != before:
        raise AssertionError("skip changed the plan")
    skip_row = skipped["actuals"][tuesday["date"]]
    if skip_row.get("skipped") is not True or skip_row.get("missed") is not True or "mark" in skip_row:
        raise AssertionError(skip_row)
    if skip_row.get("numbers") != []:
        raise AssertionError(skip_row)
    _marks_clear(skipped, tuesday["week_number"])
    restored = _post(client, "/seasons/current/undo", {})
    if restored["reason_code"] != "undo_restored" or _bytes(restored["plan"]) != before:
        raise AssertionError("undo after skip did not restore the plan")
    if tuesday["date"] in restored.get("actuals", {}):
        raise AssertionError("undo left the skip row")


def test_undo_after_the_day_has_passed_is_refused() -> None:
    directory, client, original = _open()
    thursday = _quality(original, "Thursday", "mv_80_r180_x8")
    too_hard = _post(client, "/seasons/current/too-hard", {"date": thursday["date"]})
    eased = _bytes(too_hard["plan"])
    stored = _stored(directory)
    stored["session_undo"]["on"] = "1999-01-01"
    refused = client.post("/seasons/current/undo", json={})
    if refused.status_code != 400 or refused.json().get("reason_code") != "undo_refused":
        raise AssertionError(refused.text)
    if "only available the same day" not in refused.json().get("detail", ""):
        raise AssertionError(refused.text)
    kept = client.get("/seasons/current")
    if kept.status_code != 200 or _bytes(kept.json()["plan"]) != eased:
        raise AssertionError("a late undo changed the plan")


def test_a_move_does_not_land_on_a_race_or_a_coach_lock() -> None:
    _directory, client, original = _open()
    race = next(session for session in original["sessions"] if session["template_id"] == "rr_800_r0_x1")
    held = _post(client, "/seasons/current/move", {"date": race["date"]})
    if held["reason_code"] != "adapt_race_day" or held["committed"] is not False:
        raise AssertionError(held["reason_code"])
    if _bytes(held["plan"]) != _bytes(original):
        raise AssertionError("a race day moved")

    directory, client, plan = _open()
    tuesday = _quality(plan, "Tuesday")
    stored = _stored(directory)
    for session in stored["sessions"]:
        if session["date"] == tuesday["date"]:
            session["reason_codes"] = list(session["reason_codes"]) + [LOCK_REASON]
    locked = _post(client, "/seasons/current/move", {"date": tuesday["date"]})
    if locked["reason_code"] != "adapt_locked_day" or locked["committed"] is not False:
        raise AssertionError(locked["reason_code"])
    if _by_date(locked["plan"])[tuesday["date"]]["template_id"] != tuesday["template_id"]:
        raise AssertionError("a coach lock moved")


def test_a_score_on_the_body_is_refused() -> None:
    _directory, client, original = _open()
    day = _quality(original, "Tuesday")["date"]
    for key in _SCORE:
        refused = client.post("/seasons/current/skip", json={"date": day, key: 1})
        if refused.status_code != 400:
            raise AssertionError((key, refused.text))
    kept = client.get("/seasons/current")
    if _bytes(kept.json()["plan"]) != _bytes(original):
        raise AssertionError("a refused score changed the plan")
    if day in (kept.json().get("actuals") or {}):
        raise AssertionError("a refused score stored a skip")


def _teams_on() -> None:
    os.environ["RIO_FEATURE_TEAMS"] = "true"
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)


def _note_count(directory: MemoryDirectory, coach_id: str) -> int:
    rows = [
        row
        for row in directory.api_teams["notices"]
        if (row.get("recipient_id") or row.get("athlete_id")) == coach_id
        and row.get("reason_code") == "coach_hard_day_missed"
    ]
    for row in rows:
        if row.get("body") != NOTICE_TEXT["coach_hard_day_missed"]:
            raise AssertionError(row)
    return len(rows)


def _team() -> tuple[MemoryDirectory, TestClient, TestClient, str, dict]:
    _teams_on()
    directory = MemoryDirectory()
    if "coach@example.com" not in directory.by_email:
        directory.sign_up("coach@example.com", "correct-horse", "Coach")
    directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
    coach_id = directory.by_email["coach@example.com"]
    app = create_app(directory=directory, frontend_origin="http://localhost:3000", load_env=False)
    coach = TestClient(app, base_url="https://testserver")
    signed = coach.post("/auth/sign-in", json={"email": "coach@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    opened = coach.post("/teams", json={"adult": True})
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    code = coach.post(f"/teams/{opened.json()['team_id']}/invites").json()["code"]
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    athlete = TestClient(app, base_url="https://testserver")
    ada = athlete.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if ada.status_code != 200:
        raise AssertionError(ada.text)
    joined = athlete.post(
        "/teams/join",
        json={"code": code, "adult": True, "consent_version": CONSENT_VERSION},
    )
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    season = athlete.post(
        "/seasons",
        json={
            "current_time": CURRENT,
            "start_date": START.isoformat(),
            "goal_time": GOAL_TIME,
            "goal_date": GOAL.isoformat(),
        },
    )
    if season.status_code != 200:
        raise AssertionError(season.text)
    return directory, athlete, coach, coach_id, season.json()["plan"]


def test_undo_and_repeat_taps_do_not_write_a_second_coach_note() -> None:
    directory, athlete, _coach, coach_id, plan = _team()
    tuesday = next(session for session in plan["sessions"] if hard_day(plan, session["date"]))
    easy = next(session for session in plan["sessions"] if not hard_day(plan, session["date"]))
    skipped = athlete.post("/seasons/current/skip", json={"date": tuesday["date"]})
    if skipped.status_code != 200 or skipped.json().get("reason_code") != "session_skipped":
        raise AssertionError(skipped.text)
    if _note_count(directory, coach_id) != 1:
        raise AssertionError(directory.api_teams["notices"])
    opened = next(session for session in plan["sessions"] if session["template_id"] == "mv_80_r180_x8")
    eased = athlete.post("/seasons/current/too-hard", json={"date": opened["date"]})
    if eased.status_code != 200 or eased.json().get("reason_code") != EASED:
        raise AssertionError(eased.text)
    if _note_count(directory, coach_id) != 1:
        raise AssertionError("too hard wrote a coach note")
    again = athlete.post("/seasons/current/skip", json={"date": tuesday["date"]})
    if again.status_code != 200 or again.json().get("committed") is not False:
        raise AssertionError(again.text)
    if _note_count(directory, coach_id) != 1:
        raise AssertionError("a repeat skip wrote another note")
    undone = athlete.post("/seasons/current/undo", json={})
    if undone.status_code != 200 or undone.json().get("reason_code") != "undo_restored":
        raise AssertionError(undone.text)
    if _note_count(directory, coach_id) != 1:
        raise AssertionError("undo wrote another note")
    once_more = athlete.post("/seasons/current/skip", json={"date": tuesday["date"]})
    if once_more.status_code != 200:
        raise AssertionError(once_more.text)
    if _note_count(directory, coach_id) != 1:
        raise AssertionError("skip after undo wrote another note")
    easy_skip = athlete.post("/seasons/current/skip", json={"date": easy["date"]})
    if easy_skip.status_code != 200 or easy_skip.json().get("reason_code") != "session_skipped":
        raise AssertionError(easy_skip.text)
    if _note_count(directory, coach_id) != 1:
        raise AssertionError("an easy day wrote a hard-day note")

    fresh, athlete, _coach, coach_id, plan = _team()
    tuesday = next(session for session in plan["sessions"] if hard_day(plan, session["date"]))
    moved = athlete.post("/seasons/current/move", json={"date": tuesday["date"]})
    if moved.status_code != 200 or moved.json().get("reason_code") != "missed_moved":
        raise AssertionError(moved.text)
    if _note_count(fresh, coach_id) != 1:
        raise AssertionError(fresh.api_teams["notices"])
    landed = next(
        session["date"]
        for session in moved.json()["plan"]["sessions"]
        if session["template_id"] == tuesday["template_id"] and session["week_number"] == tuesday["week_number"]
    )
    repeat = athlete.post("/seasons/current/move", json={"date": landed})
    if repeat.status_code != 200 or repeat.json().get("committed") is not False:
        raise AssertionError(repeat.text)
    if _note_count(fresh, coach_id) != 1:
        raise AssertionError("a repeat move wrote another note")
    undone = athlete.post("/seasons/current/undo", json={})
    if undone.status_code != 200:
        raise AssertionError(undone.text)
    if _note_count(fresh, coach_id) != 1:
        raise AssertionError("undo after move wrote another note")
    again = athlete.post("/seasons/current/move", json={"date": tuesday["date"]})
    if again.status_code != 200 or again.json().get("reason_code") != "missed_moved":
        raise AssertionError(again.text)
    if _note_count(fresh, coach_id) != 1:
        raise AssertionError("move after undo wrote another note")


def test_a_generated_plan_still_checks_without_the_private_keys() -> None:
    plan = sequence(CURRENT, START, GOAL_TIME, GOAL)
    if "session_undo" in plan or "hard_day_noted" in plan:
        raise AssertionError("sequence stored an undo")
    for key in _SCORE:
        if key in plan:
            raise AssertionError(key)
