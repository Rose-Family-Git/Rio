# test_coach_notices.py — one in-app note per coach-mode trigger.

"""No network. Fixture accounts use example.com. No health detail is stored
on a note. Mail is not sent. A missed hard day is decided by services.missed.
"""

from __future__ import annotations

import os
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.notices import TEXT
from api.team_store import CONSENT_VERSION
from engines.season import sequence
from services.missed import MOVED, hard_day, move_missed
from ui.cloud_store import MemoryDirectory

ORIGIN = "http://localhost:3000"
PASSWORD = "correct-horse"
EXERCISE = "se_400_r90_x6"
START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
BANNED = (
    "readiness",
    "probability",
    "score",
    "medical",
    "injury",
    "injuries",
    "pain",
    "sore",
    "heart",
    "recovery",
    "diagnosis",
    "treatment",
    "symptom",
    "rehab",
    "ache",
    "clinic",
    "doctor",
    "illness",
    "therapy",
    "strain",
    "sprain",
)
_WORD = re.compile(r"\b(" + "|".join(BANNED) + r")\b", re.I)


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

    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign(directory: MemoryDirectory, email: str, name: str) -> TestClient:
    if email not in directory.by_email:
        directory.sign_up(email, PASSWORD, name)
    client = _client(directory)
    response = client.post("/auth/sign-in", json={"email": email, "password": PASSWORD})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def _join(directory: MemoryDirectory):
    coach = _sign(directory, "coach@example.com", "Coach")
    directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
    opened = coach.post("/teams", json={"adult": True})
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    team_id = opened.json()["team_id"]
    invited = coach.post(f"/teams/{team_id}/invites")
    if invited.status_code != 200:
        raise AssertionError(invited.text)
    athlete = _sign(directory, "ada@example.com", "Ada")
    joined = athlete.post(
        "/teams/join",
        json={"code": invited.json()["code"], "adult": True, "consent_version": CONSENT_VERSION},
    )
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    return coach, athlete, team_id


def _codes(directory, reason: str) -> list:
    return [row for row in directory.api_teams["notices"] if row.get("reason_code") == reason]


def _mine_bodies(client: TestClient) -> list:
    body = client.get("/teams/mine")
    if body.status_code != 200:
        raise AssertionError(body.text)
    notes = body.json().get("notices")
    if not isinstance(notes, list):
        raise AssertionError(body.text)
    return notes


def test_copy_is_fixed_and_the_migration_keeps_reads_private() -> None:
    sql_path = ROOT / "supabase" / "migrations" / "041_coach_notices.sql"
    sql = sql_path.read_text(encoding="utf-8")
    lowered = sql.lower()
    for sentence in TEXT.values():
        if sentence not in sql:
            raise AssertionError(sentence)
        if _WORD.search(sentence):
            raise AssertionError(sentence)
    for reason in TEXT:
        if _WORD.search(reason):
            raise AssertionError(reason)
    required = (
        "enable row level security",
        "revoke all on table public.team_notices from anon",
        "using (recipient_id = auth.uid())",
        "grant select on table public.team_notices to authenticated",
        "team_notice_send",
        "coach_athlete_notified",
    )
    missing = [item for item in required if item not in sql and item not in lowered]
    if missing:
        raise AssertionError(missing)
    for phrase in ("for insert", "for update", "for delete", "for all"):
        if phrase in lowered:
            raise AssertionError(phrase)
    for banned in ("probability", "readiness", "smtp", "resend", "sendgrid"):
        if banned in lowered:
            raise AssertionError(banned)
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)) or 4 in numbers:
        raise AssertionError(names)
    if "041_coach_notices.sql" not in names:
        raise AssertionError(names)
    module = (ROOT / "api" / "notices.py").read_text(encoding="utf-8").lower()
    for banned in ("smtp", "resend", "sendgrid", "send_mail"):
        if banned in module:
            raise AssertionError(banned)
    missed = (ROOT / "services" / "missed.py").read_text(encoding="utf-8")
    if "def hard_day(" not in missed or "def move_missed(" not in missed:
        raise AssertionError("missed.py lost the miss rule")
    if "team_notices" in missed or "notify_coach" in missed:
        raise AssertionError("missed.py grew a side effect")
    season = (ROOT / "api" / "season_service.py").read_text(encoding="utf-8")
    if "note_hard_miss(" not in season or "move_missed(" not in season:
        raise AssertionError("the miss route does not call missed.py")
    for label in ("Notes", "No notes yet."):
        if label not in (ROOT / "web" / "components" / "YourTeam.tsx").read_text(encoding="utf-8"):
            raise AssertionError(label)
        if label not in (ROOT / "web" / "components" / "TeamView.tsx").read_text(encoding="utf-8"):
            raise AssertionError(label)
        if _WORD.search(label):
            raise AssertionError(label)


def test_each_trigger_writes_one_note_and_the_other_person_cannot_read_it() -> None:
    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, athlete, team_id = _join(directory)
        athlete_id = directory.by_email["ada@example.com"]
        coach_id = directory.by_email["coach@example.com"]
        plan = sequence("2:02.9", START, "1:55.0", GOAL)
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
        refused = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": EXERCISE, "score": 1},
        )
        if refused.status_code != 400 or directory.api_teams["notices"]:
            raise AssertionError(refused.text)
        placed = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if placed.status_code != 200:
            raise AssertionError(placed.text)
        assignment = placed.json()["exercises"][0]["id"]
        again = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if again.status_code != 200 or len(_codes(directory, "coach_exercise_assigned")) != 1:
            raise AssertionError(again.text)
        changed = coach.patch(
            f"/teams/{team_id}/exercises/{assignment}",
            json={"placed_on": "2026-06-03"},
        )
        if changed.status_code != 200 or len(_codes(directory, "coach_exercise_changed")) != 1:
            raise AssertionError(changed.text)
        same = coach.patch(
            f"/teams/{team_id}/exercises/{assignment}",
            json={"placed_on": "2026-06-03"},
        )
        if same.status_code != 200 or len(_codes(directory, "coach_exercise_changed")) != 1:
            raise AssertionError(same.text)
        removed = coach.delete(f"/teams/{team_id}/exercises/{assignment}")
        if removed.status_code != 200 or len(_codes(directory, "coach_exercise_changed")) != 2:
            raise AssertionError(removed.text)

        thursday = next(
            session
            for session in plan["sessions"]
            if session["day_of_week"] == "Thursday" and "phase_3" in session["reason_codes"] and session["template_id"].startswith("thr_")
        )
        day = thursday["date"]
        blocked = coach.post(
            f"/teams/{team_id}/athletes/{athlete_id}/days/{day}/session",
            json={"template_id": "not_on_the_menu"},
        )
        if blocked.status_code != 422 or _codes(directory, "coach_session_picked"):
            raise AssertionError(blocked.text)
        listed = coach.get(f"/teams/{team_id}/athletes/{athlete_id}/days/{day}/allowed-workouts")
        if listed.status_code != 200:
            raise AssertionError(listed.text)
        pick = next(item for item in listed.json()["workouts"] if item != thursday["template_id"])
        locked = coach.post(
            f"/teams/{team_id}/athletes/{athlete_id}/days/{day}/session",
            json={"template_id": pick},
        )
        if locked.status_code != 200 or len(_codes(directory, "coach_session_picked")) != 1:
            raise AssertionError(locked.text)
        repeat = coach.post(
            f"/teams/{team_id}/athletes/{athlete_id}/days/{day}/session",
            json={"template_id": pick},
        )
        if repeat.status_code != 200 or len(_codes(directory, "coach_session_picked")) != 1:
            raise AssertionError(repeat.text)
        opened = coach.delete(f"/teams/{team_id}/athletes/{athlete_id}/days/{day}/session")
        if opened.status_code != 200 or len(_codes(directory, "coach_session_unlocked")) != 1:
            raise AssertionError(opened.text)

        race = coach.post(
            f"/teams/{team_id}/events",
            json={"athlete_id": athlete_id, "event_on": "2026-05-16", "kind": "race", "name": "Mid season", "main": False},
        )
        if race.status_code != 200 or race.json()["event"]["notified"] is not True:
            raise AssertionError(race.text)
        if len(_codes(directory, "coach_athlete_notified")) != 1:
            raise AssertionError(directory.api_teams["notices"])
        proposed = coach.post(
            f"/teams/{team_id}/events",
            json={"athlete_id": athlete_id, "event_on": "2026-06-20", "kind": "race", "name": "Goal race", "main": True},
        )
        if proposed.status_code != 200 or proposed.json()["event"]["notified"] is not False:
            raise AssertionError(proposed.text)
        if len(_codes(directory, "coach_proposal_opened")) != 1 or len(_codes(directory, "coach_athlete_notified")) != 1:
            raise AssertionError(directory.api_teams["notices"])
        event_id = proposed.json()["event"]["id"]
        declined = athlete.post(f"/teams/mine/events/{event_id}/decline", json={})
        if declined.status_code != 200 or len(_codes(directory, "coach_proposal_declined")) != 1:
            raise AssertionError(declined.text)
        again_race = coach.post(
            f"/teams/{team_id}/events",
            json={"athlete_id": athlete_id, "event_on": "2026-06-20", "kind": "race", "name": "Goal race", "main": True},
        )
        if again_race.status_code != 200:
            raise AssertionError(again_race.text)
        accepted = athlete.post(f"/teams/mine/events/{again_race.json()['event']['id']}/accept", json={})
        if accepted.status_code != 200 or len(_codes(directory, "coach_proposal_accepted")) != 1:
            raise AssertionError(accepted.text)
        if len(_codes(directory, "coach_proposal_opened")) != 2:
            raise AssertionError(directory.api_teams["notices"])

        athlete_notes = _mine_bodies(athlete)
        coach_notes = _mine_bodies(coach)
        athlete_reasons = {row["reason_code"] for row in athlete_notes}
        coach_reasons = {row["reason_code"] for row in coach_notes}
        if "coach_exercise_assigned" not in athlete_reasons or "coach_exercise_assigned" in coach_reasons:
            raise AssertionError((athlete_notes, coach_notes))
        if "coach_proposal_accepted" not in coach_reasons or "coach_proposal_accepted" in athlete_reasons:
            raise AssertionError((athlete_notes, coach_notes))
        for row in athlete_notes + coach_notes:
            if row.get("body") != TEXT[row["reason_code"]] or _WORD.search(row["body"]):
                raise AssertionError(row)
            if athlete_id in row["body"] or "shins" in row["body"]:
                raise AssertionError(row)
        for row in directory.api_teams["notices"]:
            if row["reason_code"] in ("coach_proposal_accepted", "coach_proposal_declined"):
                if row.get("recipient_id") != coach_id:
                    raise AssertionError(row)
            if row["reason_code"] == "coach_exercise_assigned" and row.get("recipient_id") != athlete_id:
                raise AssertionError(row)

        dropped = coach.delete(f"/teams/{team_id}/athletes/{athlete_id}")
        if dropped.status_code != 200 or _codes(directory, "coach_member_left"):
            raise AssertionError(dropped.text)
    finally:
        _teams_off(previous)


def test_leaving_notifies_the_coach_once() -> None:
    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, athlete, _team_id = _join(directory)
        coach_id = directory.by_email["coach@example.com"]
        left = athlete.post("/teams/mine/leave")
        if left.status_code != 200 or len(_codes(directory, "coach_member_left")) != 1:
            raise AssertionError(left.text)
        note = _codes(directory, "coach_member_left")[0]
        if note.get("recipient_id") != coach_id or note.get("body") != TEXT["coach_member_left"]:
            raise AssertionError(note)
        if any(row["reason_code"] == "coach_member_left" for row in _mine_bodies(athlete)):
            raise AssertionError(_mine_bodies(athlete))
        coach_notes = _mine_bodies(coach)
        if [row["reason_code"] for row in coach_notes] != ["coach_member_left"]:
            raise AssertionError(coach_notes)
    finally:
        _teams_off(previous)


def test_a_new_area_notifies_once_and_keeps_the_detail_off_the_note() -> None:
    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, athlete, _team_id = _join(directory)
        coach_id = directory.by_email["coach@example.com"]
        added = athlete.post("/injury/areas", json={"area_id": "shins"})
        if added.status_code != 200:
            raise AssertionError(added.text)
        repeat = athlete.post("/injury/areas", json={"area_id": "shins"})
        if repeat.status_code != 200 or len(_codes(directory, "coach_note_added")) != 1:
            raise AssertionError(repeat.text)
        note = _codes(directory, "coach_note_added")[0]
        if note.get("body") != TEXT["coach_note_added"] or note.get("recipient_id") != coach_id:
            raise AssertionError(note)
        dumped = str(note)
        if "shins" in dumped or _WORD.search(note["body"]):
            raise AssertionError(note)
        seen = _mine_bodies(coach)
        if len(seen) != 1 or seen[0]["body"] != "An athlete added a note." or "shins" in str(seen):
            raise AssertionError(seen)
        if _mine_bodies(athlete):
            raise AssertionError(_mine_bodies(athlete))
    finally:
        _teams_off(previous)
    alone = MemoryDirectory()
    person = _sign(alone, "bea@example.com", "Bea")
    saved = person.post("/injury/areas", json={"area_id": "shins"})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    notes = getattr(alone, "api_teams", None)
    if isinstance(notes, dict) and notes.get("notices"):
        raise AssertionError(notes["notices"])


def test_a_missed_hard_day_notifies_once_and_an_easy_miss_does_not() -> None:
    built = sequence("2:02.9", START, "1:55.0", GOAL)
    rows = [
        session
        for session in built["sessions"]
        if session["week_number"] > 1
        and {"Tuesday", "Thursday", "Saturday"} <= {item["day_of_week"] for item in built["sessions"] if item["week_number"] == session["week_number"]}
    ]
    week = rows[0]["week_number"]
    week_rows = [session for session in built["sessions"] if session["week_number"] == week]
    tuesday = next(session for session in week_rows if session["day_of_week"] == "Tuesday")
    easy = next(session for session in week_rows if str(session["template_id"]).startswith("aer_"))
    if not hard_day(built, tuesday["date"]) or hard_day(built, easy["date"]):
        raise AssertionError((tuesday, easy))
    moved = move_missed(built, tuesday["date"])
    if moved["reason_code"] != MOVED or moved["changed"] is not True:
        raise AssertionError(moved["reason_code"])
    if hard_day(built, tuesday["date"]) is not True:
        raise AssertionError("classifying the day edited the plan")

    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, athlete, _team_id = _join(directory)
        coach_id = directory.by_email["coach@example.com"]
        opened = athlete.post(
            "/seasons",
            json={
                "current_time": "2:02.9",
                "start_date": START.isoformat(),
                "goal_time": "1:55.0",
                "goal_date": GOAL.isoformat(),
            },
        )
        if opened.status_code != 200:
            raise AssertionError(opened.text)
        plan = opened.json()["plan"]
        live_tuesday = next(
            session
            for session in plan["sessions"]
            if session["day_of_week"] == "Tuesday" and not str(session["template_id"]).startswith("aer_")
        )
        live_easy = next(session for session in plan["sessions"] if str(session["template_id"]).startswith("aer_"))
        missed = athlete.post("/seasons/current/watchless", json={"date": live_tuesday["date"], "missed": True})
        if missed.status_code != 200 or len(_codes(directory, "coach_hard_day_missed")) != 1:
            raise AssertionError(missed.text)
        note = _codes(directory, "coach_hard_day_missed")[0]
        if note.get("body") != TEXT["coach_hard_day_missed"] or note.get("recipient_id") != coach_id:
            raise AssertionError(note)
        if live_tuesday["template_id"] in str(note) or _WORD.search(note["body"]):
            raise AssertionError(note)
        easy_miss = athlete.post("/seasons/current/watchless", json={"date": live_easy["date"], "missed": True})
        if easy_miss.status_code != 200 or len(_codes(directory, "coach_hard_day_missed")) != 1:
            raise AssertionError(easy_miss.text)
        if _mine_bodies(athlete):
            raise AssertionError("the athlete read the coach note")
        if [row["body"] for row in _mine_bodies(coach)] != ["An athlete missed a hard day."]:
            raise AssertionError(_mine_bodies(coach))
    finally:
        _teams_off(previous)
