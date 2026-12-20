# test_coach_locks.py — allowed workouts, pick, unlock, and adapt holds.

"""No network. Fixture accounts use example.com. No health rows.

A template outside the allowed list is 422 workout_not_allowed.
A done day is 409. An athlete cannot pick. Unlock restores rio's
session. adapt() leaves a locked day, a race day, and a typed-result
day as written, and still updates an unlocked day. A watchless Done
and a Strava row are not a typed result. An unconfirmed fill is not
one either, and it is not a done day. The mark is not rewritten.
replay_stored_season and keep_replay_fields keep the lock, rio_picks,
and the locked session.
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

from api.team_store import CONSENT_VERSION
from engines.season import (
    ADAPT_LOCKED_DAY,
    ADAPT_RACE_DAY,
    ADAPT_TYPED_RESULT,
    LOCK_REASON,
    adapt,
    day_is_done,
    keep_replay_fields,
    replay_stored_season,
    sequence,
    typed_result_dates,
    typed_result_day,
)

ORIGIN = "http://localhost:3000"
PASSWORD = "correct-horse"
START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
OUTSIDE = "se_400_r90_x6"
INPUTS = ("2:02.9", START, "1:55.0", GOAL)


def _teams_on():
    previous = {
        "RIO_FEATURE_TEAMS": os.environ.get("RIO_FEATURE_TEAMS"),
        "RIO_FEATURE_TEAMS_USERS": os.environ.get("RIO_FEATURE_TEAMS_USERS"),
    }
    os.environ["RIO_FEATURE_TEAMS"] = "true"
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)
    return previous


def _teams_off(previous: dict) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _client(directory) -> TestClient:
    from api.main import create_app
    from ui.cloud_store import MemoryDirectory

    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    if not isinstance(directory, MemoryDirectory):
        raise AssertionError("fixture directory")
    return TestClient(app, base_url="https://testserver")


def _sign_in(directory, email: str, name: str) -> TestClient:
    if email not in directory.by_email:
        directory.sign_up(email, PASSWORD, name)
    client = _client(directory)
    response = client.post("/auth/sign-in", json={"email": email, "password": PASSWORD})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def _coach(directory) -> TestClient:
    client = _sign_in(directory, "coach@example.com", "Coach")
    directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
    return client


def _athlete(directory) -> TestClient:
    return _sign_in(directory, "ada@example.com", "Ada")


def _join(directory):
    coach = _coach(directory)
    opened = coach.post("/teams", json={"adult": True})
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    team_id = opened.json()["team_id"]
    invited = coach.post(f"/teams/{team_id}/invites")
    if invited.status_code != 200:
        raise AssertionError(invited.text)
    athlete = _athlete(directory)
    joined = athlete.post(
        "/teams/join",
        json={
            "code": invited.json()["code"],
            "adult": True,
            "consent_version": CONSENT_VERSION,
        },
    )
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    return coach, athlete, team_id


def _built() -> dict:
    return sequence(*INPUTS)


def _seed(directory, athlete_id: str, plan: dict) -> None:
    directory.plans[athlete_id] = [
        {
            "goal_time": "1:55.0",
            "goal_date": plan["goal_date"],
            "start_date": plan["start_date"],
            "current_time": "2:02.9",
            "marks": {"1": "on_track"},
            "actuals": {},
            "plan": plan,
        }
    ]
    goals = directory.goals.get(athlete_id)
    if isinstance(goals, dict):
        goals["goal_date"] = plan["goal_date"]
        goals["goal_time"] = "1:55.0"


def _row(directory, athlete_id: str) -> dict:
    return directory.plans[athlete_id][-1]


def _session(plan: dict, day: str) -> dict:
    for session in plan["sessions"]:
        if session["date"] == day:
            return session
    raise AssertionError(day)


def _phase_thursday(plan: dict) -> dict:
    for session in plan["sessions"]:
        if session["day_of_week"] != "Thursday":
            continue
        if "phase_3" in session["reason_codes"] and session["template_id"].startswith("thr_"):
            return session
    raise AssertionError("no phase 3 Thursday")


def _path(team_id: str, athlete_id: str, day: str, leaf: str) -> str:
    return f"/teams/{team_id}/athletes/{athlete_id}/days/{day}/{leaf}"


def _no_score(payload) -> None:
    text = json.dumps(payload)
    for key in ("score", "probability", "readiness", "strava", "@example.com"):
        if key in text:
            raise AssertionError(key)


def _slide_pair(plan: dict):
    """A judged week whose slide changes two quality days."""
    before = {session["date"]: session["template_id"] for session in plan["sessions"]}
    for week in range(1, plan["season_length_weeks"]):
        moved = adapt(plan, week, "smashing")
        changed = [
            session
            for session in moved["sessions"]
            if session["template_id"] != before[session["date"]]
            and session["day_of_week"] in ("Tuesday", "Thursday")
        ]
        if len(changed) < 2:
            continue
        locked = json.loads(json.dumps(plan))
        held = next(session for session in locked["sessions"] if session["date"] == changed[1]["date"])
        held["reason_codes"] = list(held["reason_codes"]) + [LOCK_REASON]
        kept = adapt(locked, week, "smashing")
        if kept["sessions"] != locked["sessions"]:
            return week, changed[0], changed[1]
    raise AssertionError("no slide changed two quality days")


def test_migration_040_derives_the_pace_and_checks_the_day() -> None:
    text = (ROOT / "supabase" / "migrations" / "040_coach_session_pick.sql").read_text(encoding="utf-8")
    lowered = text.lower()
    for needle in (
        "coach_apply_session",
        "coach_session_unlocked",
        "day is done",
        "workout is not allowed",
        "rio_picks",
        "coach_day_allows",
        "coach_session_outcome",
        "coach.role = 'coach'",
        "t.coach_id = auth.uid()",
        "->> 'unconfirmed'",
        "revoke all on function public.coach_apply_session(uuid, date, text, boolean) from anon",
    ):
        if needle not in lowered and needle not in text:
            raise AssertionError(needle)
    if "p_outcome" in lowered:
        raise AssertionError("the caller supplies the pace")
    for banned in ("probability", "readiness", '"score"', "strava_activities", "for insert", "for update", "for delete", "for all"):
        if banned in lowered:
            raise AssertionError(banned)
    if "update public.marks" in lowered or "actuals =" in lowered:
        raise AssertionError("the pick writes a mark or an actual")


def test_typed_result_is_a_saved_time_or_distance() -> None:
    typed = {"template_id": "thr_1000_r60_x5", "numbers": [180], "mark": "on_track", "text": "3:00"}
    distance = {"template_id": "thr_1000_r60_x5", "distance": 1000, "numbers": []}
    done = {"template_id": "thr_1000_r60_x5", "completed": True, "numbers": [180], "mark": "on_track"}
    missed = {"template_id": "thr_1000_r60_x5", "missed": True, "numbers": []}
    imported = {"template_id": "thr_1000_r60_x5", "numbers": [180], "source": "strava", "mark": "on_track"}
    waiting = {
        "template_id": "thr_1000_r60_x5",
        "numbers": [180],
        "mark": "on_track",
        "text": "3:00",
        "unconfirmed": True,
    }
    if not typed_result_day(typed) or not typed_result_day(distance):
        raise AssertionError("a saved time or distance was not a typed result")
    if typed_result_day(done) or typed_result_day(missed) or typed_result_day(imported) or typed_result_day(waiting):
        raise AssertionError("a watchless Done, a miss, a Strava row, or an unconfirmed fill counted")
    if day_is_done(waiting) or not day_is_done(done) or not day_is_done(typed):
        raise AssertionError("done did not follow a saved result, or an unconfirmed fill closed the day")
    dates = typed_result_dates(
        {"2026-05-07": typed, "2026-05-08": done, "2026-05-09": imported, "2026-05-10": waiting}
    )
    if dates != ["2026-05-07"]:
        raise AssertionError(dates)


def test_outside_template_done_day_and_athlete_are_refused() -> None:
    from ui.cloud_store import MemoryDirectory

    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, athlete, team_id = _join(directory)
        athlete_id = directory.by_email["ada@example.com"]
        plan = _built()
        _seed(directory, athlete_id, plan)
        thursday = _phase_thursday(plan)
        day = thursday["date"]
        listed = coach.get(_path(team_id, athlete_id, day, "allowed-workouts"))
        if listed.status_code != 200:
            raise AssertionError(listed.text)
        body = listed.json()
        _no_score(body)
        if body.get("reason_code") != "workout_allowed" or thursday["template_id"] not in body.get("workouts", []):
            raise AssertionError(body)
        if OUTSIDE in body["workouts"]:
            raise AssertionError(body["workouts"])
        refused = coach.post(_path(team_id, athlete_id, day, "session"), json={"template_id": OUTSIDE})
        if refused.status_code != 422 or refused.json().get("reason_code") != "workout_not_allowed":
            raise AssertionError(refused.text)
        if _session(_row(directory, athlete_id)["plan"], day)["template_id"] != thursday["template_id"]:
            raise AssertionError("a refused pick changed the session")
        athlete_pick = athlete.post(
            _path(team_id, athlete_id, day, "session"),
            json={"template_id": body["workouts"][0]},
        )
        if athlete_pick.status_code != 403:
            raise AssertionError(athlete_pick.text)
        other = next(
            session
            for session in plan["sessions"]
            if session["day_of_week"] == "Tuesday" and session["date"] != day
        )
        _row(directory, athlete_id)["actuals"][other["date"]] = {
            "template_id": other["template_id"],
            "completed": True,
            "numbers": [],
            "text": "",
        }
        done = coach.post(
            _path(team_id, athlete_id, other["date"], "session"),
            json={"template_id": other["template_id"]},
        )
        if done.status_code != 409 or done.json().get("reason_code") != "day_done":
            raise AssertionError(done.text)
        typed_day = next(
            session
            for session in plan["sessions"]
            if session["date"] not in (day, other["date"]) and session["day_of_week"] == "Thursday"
        )
        _row(directory, athlete_id)["actuals"][typed_day["date"]] = {
            "template_id": typed_day["template_id"],
            "numbers": [90],
            "mark": "on_track",
            "text": "1:30",
        }
        typed = coach.post(
            _path(team_id, athlete_id, typed_day["date"], "session"),
            json={"template_id": typed_day["template_id"]},
        )
        if typed.status_code != 409 or typed.json().get("reason_code") != "day_done":
            raise AssertionError(typed.text)
        scored = coach.post(
            _path(team_id, athlete_id, day, "session"),
            json={"template_id": body["workouts"][0], "score": 1},
        )
        if scored.status_code != 400:
            raise AssertionError(scored.text)
    finally:
        _teams_off(previous)


def test_pick_sets_rio_pace_and_unlock_restores_the_session() -> None:
    from ui.cloud_store import MemoryDirectory

    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, _athlete_client, team_id = _join(directory)
        athlete_id = directory.by_email["ada@example.com"]
        plan = _built()
        _seed(directory, athlete_id, plan)
        thursday = _phase_thursday(plan)
        day = thursday["date"]
        rio_template = thursday["template_id"]
        rio_outcome = thursday["target_outcome"]
        listed = coach.get(_path(team_id, athlete_id, day, "allowed-workouts"))
        if listed.status_code != 200:
            raise AssertionError(listed.text)
        pick = next(item for item in listed.json()["workouts"] if item != rio_template)
        marks = dict(_row(directory, athlete_id)["marks"])
        locked = coach.post(
            _path(team_id, athlete_id, day, "session"),
            json={"template_id": pick, "target_outcome": "Hit: the coach's pace"},
        )
        if locked.status_code != 200 or locked.json().get("reason_code") != "coach_session_locked":
            raise AssertionError(locked.text)
        payload = locked.json()
        _no_score(payload)
        if payload.get("locked") is not True or payload.get("template_id") != pick:
            raise AssertionError(payload)
        if not str(payload.get("target_outcome") or "").startswith("Hit:"):
            raise AssertionError(payload)
        if payload["target_outcome"] == "Hit: the coach's pace" or payload["target_outcome"] == rio_outcome:
            raise AssertionError(payload["target_outcome"])
        if not isinstance(payload.get("paces"), dict) or not payload["paces"].get("line"):
            raise AssertionError(payload)
        session = _session(_row(directory, athlete_id)["plan"], day)
        if session["template_id"] != pick or "coach_session_locked" not in session["reason_codes"]:
            raise AssertionError(session)
        if session["target_outcome"] != payload["target_outcome"]:
            raise AssertionError(session["target_outcome"])
        if _row(directory, athlete_id)["marks"] != marks:
            raise AssertionError("the pick changed a mark")
        opened = coach.delete(_path(team_id, athlete_id, day, "session"))
        if opened.status_code != 200 or opened.json().get("reason_code") != "coach_session_unlocked":
            raise AssertionError(opened.text)
        if opened.json().get("template_id") != rio_template or opened.json().get("locked") is not False:
            raise AssertionError(opened.json())
        restored = _session(_row(directory, athlete_id)["plan"], day)
        if restored["template_id"] != rio_template or restored["target_outcome"] != rio_outcome:
            raise AssertionError(restored)
        if "coach_session_locked" in restored["reason_codes"]:
            raise AssertionError(restored["reason_codes"])
        if _row(directory, athlete_id)["plan"].get("rio_picks"):
            raise AssertionError("unlock left rio's saved session")
        if _row(directory, athlete_id)["marks"] != marks:
            raise AssertionError("unlock changed a mark")
        locks = [
            row
            for row in getattr(directory, "api_teams", {}).get("locks", [])
            if row.get("athlete_id") == athlete_id
        ]
        if locks:
            raise AssertionError(locks)
    finally:
        _teams_off(previous)


def test_adapt_keeps_locked_race_and_typed_days_and_updates_the_rest() -> None:
    plan = _built()
    week, first, second = _slide_pair(plan)
    locked_day = second["date"]
    open_day = first["date"]
    original = {session["date"]: session["template_id"] for session in plan["sessions"]}
    moved = adapt(plan, week, "smashing")
    if moved["sessions"] == plan["sessions"]:
        raise AssertionError("the slide did not change an unlocked plan")
    if any(session["template_id"] != original[session["date"]] for session in plan["sessions"]):
        raise AssertionError("adapt edited the caller's plan")

    locked = json.loads(json.dumps(plan))
    held = _session(locked, locked_day)
    held["reason_codes"] = list(held["reason_codes"]) + [LOCK_REASON]
    updated = adapt(locked, week, "smashing")
    kept = _session(updated, locked_day)
    opened = _session(updated, open_day)
    if kept["template_id"] != original[locked_day]:
        raise AssertionError(kept)
    if ADAPT_LOCKED_DAY not in kept["reason_codes"] or LOCK_REASON not in kept["reason_codes"]:
        raise AssertionError(kept["reason_codes"])
    if opened["template_id"] == original[open_day]:
        raise AssertionError("an unlocked day did not change")
    if opened["template_id"] != _session(moved, open_day)["template_id"]:
        raise AssertionError(opened)
    if ADAPT_LOCKED_DAY in opened["reason_codes"]:
        raise AssertionError(opened["reason_codes"])

    raced = adapt(plan, week, "smashing", race_dates=[locked_day])
    race_kept = _session(raced, locked_day)
    if race_kept["template_id"] != original[locked_day] or ADAPT_RACE_DAY not in race_kept["reason_codes"]:
        raise AssertionError(race_kept)
    if _session(raced, open_day)["template_id"] == original[open_day]:
        raise AssertionError("a race hold stopped the unlocked day")
    readiness = next(
        session
        for session in plan["sessions"]
        if str(session["template_id"]).startswith("rr_")
        and session["template_id"] != "rr_800_r0_x1"
        and session["date"] != locked_day
    )
    if ADAPT_RACE_DAY in _session(raced, readiness["date"])["reason_codes"]:
        raise AssertionError("a race-readiness workout was treated as the race")

    typed = adapt(plan, week, "smashing", typed_dates=[locked_day])
    typed_kept = _session(typed, locked_day)
    if typed_kept["template_id"] != original[locked_day] or ADAPT_TYPED_RESULT not in typed_kept["reason_codes"]:
        raise AssertionError(typed_kept)
    if _session(typed, open_day)["template_id"] == original[open_day]:
        raise AssertionError("a typed result stopped the unlocked day")

    done_dates = typed_result_dates(
        {
            locked_day: {
                "template_id": original[locked_day],
                "completed": True,
                "numbers": [70],
                "mark": "on_track",
            }
        }
    )
    watchless = adapt(plan, week, "smashing", typed_dates=done_dates)
    if _session(watchless, locked_day)["template_id"] == original[locked_day]:
        raise AssertionError("a watchless Done was left in place")


def test_replay_keeps_coach_locks_rio_picks_and_the_locked_session() -> None:
    """A rebuilt season keeps the coach lock, rio's saved session, and that day."""
    plan = _built()
    week, first, _second = _slide_pair(plan)
    open_day = first["date"]
    locked_session = next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == "Thursday"
        and session["week_number"] not in (week, week + 1)
        and "phase_3" in session["reason_codes"]
    )
    day = locked_session["date"]
    original_template = locked_session["template_id"]
    original_outcome = locked_session["target_outcome"]
    original_codes = list(locked_session["reason_codes"])
    locked_session["reason_codes"] = original_codes + [LOCK_REASON]
    plan["rio_picks"] = {
        day: {
            "template_id": original_template,
            "reason_codes": original_codes,
            "target_outcome": original_outcome,
        }
    }
    plan["coach_race_dates"] = ["2026-08-01"]
    fresh = _built()
    replaced = _session(fresh, day)
    replaced["template_id"] = "aer_5000_r0_x1"
    replaced["target_outcome"] = "Hit: replaced"
    keep_replay_fields(plan, fresh)
    restored = _session(fresh, day)
    if restored["template_id"] != original_template or restored["target_outcome"] != original_outcome:
        raise AssertionError(restored)
    if LOCK_REASON not in restored["reason_codes"] or ADAPT_LOCKED_DAY not in restored["reason_codes"]:
        raise AssertionError(restored["reason_codes"])
    if fresh.get("rio_picks", {}).get(day, {}).get("template_id") != original_template:
        raise AssertionError(fresh.get("rio_picks"))
    if fresh.get("coach_race_dates") != ["2026-08-01"]:
        raise AssertionError(fresh.get("coach_race_dates"))
    if ADAPT_LOCKED_DAY in locked_session["reason_codes"]:
        raise AssertionError("keep_replay_fields edited the source session")

    replayed = replay_stored_season(
        plan,
        INPUTS,
        {week: "smashing"},
        ignored=None,
        today=date(2026, 6, 1),
        stamp_collapse=False,
    )
    kept = _session(replayed, day)
    if kept["template_id"] != original_template or kept["target_outcome"] != original_outcome:
        raise AssertionError(kept)
    if LOCK_REASON not in kept["reason_codes"]:
        raise AssertionError(kept["reason_codes"])
    saved = replayed.get("rio_picks", {}).get(day)
    if not isinstance(saved, dict) or saved.get("template_id") != original_template:
        raise AssertionError(replayed.get("rio_picks"))
    if replayed.get("coach_race_dates") != ["2026-08-01"]:
        raise AssertionError(replayed.get("coach_race_dates"))
    if _session(replayed, open_day)["template_id"] == _session(plan, open_day)["template_id"]:
        raise AssertionError("replay left an unlocked day in the slid week unchanged")
    if LOCK_REASON in _session(plan, open_day)["reason_codes"]:
        raise AssertionError("the source open day was locked")
