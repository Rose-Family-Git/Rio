# test_team_notices.py — one in-app note per coach-mode trigger.

"""The sentence is fixed. Mail is not sent. A caller cannot send the text.

Fixture accounts use example.com. No health data is stored on a note.
"""

from __future__ import annotations

import inspect
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from api.team_store import CONSENT_VERSION, NOTICE_TEXT
from engines.season import sequence
from services.missed import hard_day, move_missed
from ui.cloud_store import MemoryDirectory

ORIGIN = "http://localhost:3000"
PASSWORD = "correct-horse"
MIGRATION = ROOT / "supabase" / "migrations" / "041_team_notices.sql"
MIGRATIONS = ROOT / "supabase" / "migrations"
DB = "rio_notices_041"
START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
EXERCISE = "se_400_r90_x6"
CHANGED = "se_500_r120_x4"
COACH = "11111111-1111-4111-8111-111111111111"
ATHLETE = "22222222-2222-4222-8222-222222222222"
TEAM = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
BANNED = (
    "readiness",
    "medical",
    "injury",
    "pain",
    "sore",
    "diagnosis",
    "symptom",
    "treatment",
    "rehab",
    "clinical",
    "doctor",
    "illness",
    "ache",
    "tendon",
    "score",
    "probability",
    "@",
)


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


def _client(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign(directory: MemoryDirectory, email: str, name: str) -> TestClient:
    if email not in directory.by_email:
        directory.sign_up(email, PASSWORD, name)
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": email, "password": PASSWORD})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    return client


def _notes(directory: MemoryDirectory, user_id: str, reason: str | None = None) -> list:
    rows = []
    for row in directory.api_teams["notices"]:
        recipient = row.get("recipient_id") or row.get("athlete_id")
        if recipient != user_id:
            continue
        if reason is not None and row.get("reason_code") != reason:
            continue
        rows.append(row)
    return rows


def _expect(directory: MemoryDirectory, user_id: str, reason: str, count: int) -> None:
    rows = _notes(directory, user_id, reason)
    if len(rows) != count:
        raise AssertionError((reason, count, directory.api_teams["notices"]))
    for row in rows:
        if row.get("body") != NOTICE_TEXT[reason]:
            raise AssertionError(row)
        text = str(row)
        for banned in BANNED:
            if banned in text:
                raise AssertionError((banned, row))


def test_copy_is_fixed_and_bans_readiness_and_medical_words() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    sentences = set(NOTICE_TEXT.values())
    listed = set(re.findall(r"'((?:Your coach|An athlete)[^']*)'", sql))
    if listed != sentences:
        raise AssertionError(sorted(listed ^ sentences))
    for sentence in sentences:
        low = sentence.lower()
        for banned in BANNED:
            if banned in low or banned in sentence:
                raise AssertionError((banned, sentence))
    for banned in ("readiness", "probability", '"score"', "smtp", "resend"):
        if banned in lowered:
            raise AssertionError(banned)
    if "mail is not sent" not in lowered:
        raise AssertionError("mail")
    for phrase in ("for insert", "for update", "for delete", "for all"):
        if phrase in lowered:
            raise AssertionError(phrase)
    for required in (
        "enable row level security",
        "revoke all on table public.team_notices from anon",
        "using (recipient_id = auth.uid())",
        "team_notice_send",
        "p_reason text",
    ):
        if required not in sql and required not in lowered:
            raise AssertionError(required)
    if "p_body" in lowered or "p_text" in lowered:
        raise AssertionError("the caller can send text")
    move = inspect.getsource(move_missed)
    if "notice" in move or "team_" in move:
        raise AssertionError("the miss rules grew a note")
    names = sorted(path.name for path in MIGRATIONS.glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)) or 4 in numbers:
        raise AssertionError(names)
    if not names[-1].startswith("051_"):
        raise AssertionError(names[-1])


def test_backfill_sets_the_guard_before_every_update() -> None:
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    updates = [match.start() for match in re.finditer(r"update\s+public\.team_notices\b", sql)]
    if len(updates) != 2:
        raise AssertionError(updates)
    needle = "select set_config('rio.coach_write', 'on', true)"
    if needle not in sql:
        raise AssertionError("missing set_config")
    for pos in updates:
        if sql.rfind(needle, 0, pos) < 0:
            raise AssertionError("an update of team_notices is not preceded by set_config")


def test_each_trigger_writes_one_note_and_the_text_has_no_health_data() -> None:
    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach = _sign(directory, "coach@example.com", "Coach")
        directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
        coach_id = directory.by_email["coach@example.com"]
        opened = coach.post("/teams", json={"adult": True})
        if opened.status_code != 200:
            raise AssertionError(opened.text)
        team_id = opened.json()["team_id"]
        code = coach.post(f"/teams/{team_id}/invites").json()["code"]
        athlete = _sign(directory, "ada@example.com", "Ada")
        athlete_id = directory.by_email["ada@example.com"]
        joined = athlete.post(
            "/teams/join",
            json={"code": code, "adult": True, "consent_version": CONSENT_VERSION},
        )
        if joined.status_code != 200:
            raise AssertionError(joined.text)
        season = athlete.post(
            "/seasons",
            json={
                "current_time": "2:02.9",
                "start_date": START.isoformat(),
                "goal_time": "1:55.0",
                "goal_date": GOAL.isoformat(),
            },
        )
        if season.status_code != 200:
            raise AssertionError(season.text)
        plan = season.json()["plan"]
        placed = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if placed.status_code != 200:
            raise AssertionError(placed.text)
        _expect(directory, athlete_id, "coach_exercise_assigned", 1)
        _expect(directory, coach_id, "coach_exercise_assigned", 0)
        again = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if again.status_code != 200:
            raise AssertionError(again.text)
        _expect(directory, athlete_id, "coach_exercise_assigned", 1)
        assignment = placed.json()["exercises"][0]["id"]
        changed = coach.patch(
            f"/teams/{team_id}/exercises/{assignment}",
            json={"exercise_id": CHANGED},
        )
        if changed.status_code != 200:
            raise AssertionError(changed.text)
        _expect(directory, athlete_id, "coach_exercise_changed", 1)
        same = coach.patch(
            f"/teams/{team_id}/exercises/{assignment}",
            json={"exercise_id": CHANGED},
        )
        if same.status_code != 200:
            raise AssertionError(same.text)
        _expect(directory, athlete_id, "coach_exercise_changed", 1)

        race = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": "2026-05-16",
                "kind": "race",
                "name": "Mid season",
                "main": False,
            },
        )
        if race.status_code != 200 or race.json()["event"]["notified"] is not True:
            raise AssertionError(race.text)
        _expect(directory, athlete_id, "coach_athlete_notified", 1)

        thursday = next(
            session
            for session in plan["sessions"]
            if session["day_of_week"] == "Thursday" and "phase_3" in session["reason_codes"]
        )
        listed = coach.get(
            f"/teams/{team_id}/athletes/{athlete_id}/days/{thursday['date']}/allowed-workouts"
        )
        if listed.status_code != 200:
            raise AssertionError(listed.text)
        pick = next(item for item in listed.json()["workouts"] if item != thursday["template_id"])
        locked = coach.post(
            f"/teams/{team_id}/athletes/{athlete_id}/days/{thursday['date']}/session",
            json={"template_id": pick},
        )
        if locked.status_code != 200:
            raise AssertionError(locked.text)
        _expect(directory, athlete_id, "coach_session_picked", 1)
        opened_day = coach.delete(
            f"/teams/{team_id}/athletes/{athlete_id}/days/{thursday['date']}/session"
        )
        if opened_day.status_code != 200:
            raise AssertionError(opened_day.text)
        _expect(directory, athlete_id, "coach_session_unlocked", 1)

        proposed = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": "2026-06-20",
                "kind": "race",
                "name": "Goal race",
                "main": True,
            },
        )
        if proposed.status_code != 200 or proposed.json()["event"]["notified"] is not False:
            raise AssertionError(proposed.text)
        _expect(directory, athlete_id, "coach_proposal_opened", 1)
        _expect(directory, athlete_id, "coach_athlete_notified", 1)

        area = athlete.post("/injury/areas", json={"area_id": "achilles"})
        if area.status_code != 200:
            raise AssertionError(area.text)
        _expect(directory, coach_id, "coach_note_added", 1)
        if "achilles" in str(_notes(directory, coach_id, "coach_note_added")):
            raise AssertionError("the note carried the area")
        repeat = athlete.post("/injury/areas", json={"area_id": "achilles"})
        if repeat.status_code != 200:
            raise AssertionError(repeat.text)
        _expect(directory, coach_id, "coach_note_added", 1)

        tuesday = next(
            session
            for session in plan["sessions"]
            if session["day_of_week"] == "Tuesday" and hard_day(plan, session["date"])
        )
        missed = athlete.post("/seasons/current/watchless", json={"date": tuesday["date"], "missed": True})
        if missed.status_code != 200:
            raise AssertionError(missed.text)
        _expect(directory, coach_id, "coach_hard_day_missed", 1)
        _expect(directory, athlete_id, "coach_hard_day_missed", 0)
        easy = next(session for session in plan["sessions"] if not hard_day(plan, session["date"]))
        easy_miss = athlete.post("/seasons/current/watchless", json={"date": easy["date"], "missed": True})
        if easy_miss.status_code != 200:
            raise AssertionError(easy_miss.text)
        _expect(directory, coach_id, "coach_hard_day_missed", 1)

        declined = athlete.post(f"/teams/mine/events/{proposed.json()['event']['id']}/decline", json={})
        if declined.status_code != 200:
            raise AssertionError(declined.text)
        _expect(directory, coach_id, "coach_proposal_declined", 1)
        _expect(directory, athlete_id, "coach_proposal_declined", 0)
        again_main = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": "2026-06-27",
                "kind": "race",
                "name": "Goal race",
                "main": True,
            },
        )
        if again_main.status_code != 200:
            raise AssertionError(again_main.text)
        _expect(directory, athlete_id, "coach_proposal_opened", 2)
        accepted = athlete.post(f"/teams/mine/events/{again_main.json()['event']['id']}/accept", json={})
        if accepted.status_code != 200:
            raise AssertionError(accepted.text)
        _expect(directory, coach_id, "coach_proposal_accepted", 1)
        held = athlete.post(f"/teams/mine/events/{again_main.json()['event']['id']}/accept", json={})
        if held.status_code != 200:
            raise AssertionError(held.text)
        _expect(directory, coach_id, "coach_proposal_accepted", 1)

        left = athlete.post("/teams/mine/leave")
        if left.status_code != 200:
            raise AssertionError(left.text)
        _expect(directory, coach_id, "coach_member_left", 1)
        _expect(directory, athlete_id, "coach_member_left", 0)

        home = athlete.get("/teams/mine")
        if home.status_code != 200:
            raise AssertionError(home.text)
        shown = home.json().get("notices") or []
        if any(item.get("reason_code") == "coach_note_added" for item in shown):
            raise AssertionError(shown)
        if not any(item.get("body") == NOTICE_TEXT["coach_exercise_assigned"] for item in shown):
            raise AssertionError(shown)
        coach_home = coach.get("/teams/mine")
        coach_notes = coach_home.json().get("notices") or []
        if not any(item.get("body") == NOTICE_TEXT["coach_member_left"] for item in coach_notes):
            raise AssertionError(coach_notes)
        for item in shown + coach_notes:
            for banned in BANNED:
                if banned in str(item).lower():
                    raise AssertionError((banned, item))
    finally:
        _teams_off(previous)


def _psql(sql: str) -> str:
    completed = subprocess.run(
        ["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-tA"],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stderr.strip() or completed.stdout)
    return completed.stdout.strip()


def _psql_file(path: Path) -> None:
    completed = subprocess.run(
        ["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-f", str(path)],
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(f"{path.name}\n{completed.stderr.strip() or completed.stdout}")


def _database_ready() -> bool:
    if shutil.which("psql") is None or shutil.which("createdb") is None:
        return False
    probe = subprocess.run(
        ["psql", "-d", "postgres", "-X", "-tA", "-c", "select 1"],
        text=True,
        capture_output=True,
        check=False,
    )
    if probe.returncode != 0:
        return False
    exists = subprocess.run(
        ["psql", "-d", "postgres", "-X", "-tA", "-c", f"select 1 from pg_database where datname = '{DB}'"],
        text=True,
        capture_output=True,
        check=False,
    )
    if exists.returncode != 0:
        return False
    if exists.stdout.strip() != "1":
        created = subprocess.run(["createdb", DB], text=True, capture_output=True, check=False)
        if created.returncode != 0:
            return False
    return True


def test_migration_041_backfills_a_legacy_row_and_runs_twice() -> None:
    """Apply 041 on a database that already has a coach_athlete_notified row, twice."""
    if not _database_ready():
        import pytest

        pytest.skip("local database rio_notices_041 is not available")
    _psql(
        """
        drop extension if exists pgcrypto cascade;
        drop schema if exists extensions cascade;
        drop schema if exists public cascade;
        create schema public;
        drop schema if exists auth cascade;
        create schema auth;
        create table auth.users (id uuid primary key);
        create or replace function auth.uid() returns uuid language sql stable as $$ select null::uuid $$;
        create or replace function auth.role() returns text language sql stable as $$ select ''::text $$;
        create or replace function auth.jwt() returns jsonb language sql stable as $$ select '{}'::jsonb $$;
        do $$ begin
          create role anon nologin;
        exception when duplicate_object then null;
        end $$;
        do $$ begin
          create role authenticated nologin;
        exception when duplicate_object then null;
        end $$;
        do $$ begin
          create role service_role nologin;
        exception when duplicate_object then null;
        end $$;
        grant usage on schema auth to anon, authenticated, service_role;
        grant usage on schema public to authenticated, service_role;
        """
    )
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.name.startswith("041_"):
            continue
        _psql_file(path)
    _psql(
        f"""
        insert into auth.users (id) values ('{COACH}'), ('{ATHLETE}');
        insert into public.profiles (id, email, display_name, role) values
          ('{COACH}', 'coach@example.com', 'Coach', 'athlete'),
          ('{ATHLETE}', 'ada@example.com', 'Ada', 'athlete');
        set role postgres;
        update public.profiles set role = 'coach' where id = '{COACH}';
        reset role;
        insert into public.teams (id, coach_id, coach_adult_confirmed_at)
          values ('{TEAM}', '{COACH}', now());
        begin;
        select set_config('rio.coach_write', 'on', true);
        insert into public.team_notices (team_id, athlete_id, reason_code)
          values ('{TEAM}', '{ATHLETE}', 'coach_athlete_notified');
        commit;
        """
    )
    _psql_file(MIGRATION)
    _psql_file(MIGRATION)
    filled = _psql(
        f"""
        select recipient_id::text || '|' || body || '|' || count(*)::text
        from public.team_notices
        group by recipient_id, body;
        """
    )
    if filled != f"{ATHLETE}|Your coach updated a race or an event.|1":
        raise AssertionError(filled)
    _psql(
        f"""
        insert into public.team_members (team_id, athlete_id, adult_confirmed_at, status)
          values ('{TEAM}', '{ATHLETE}', now(), 'active');
        create or replace function auth.uid() returns uuid
        language sql stable as $$
          select nullif(current_setting('rio.test_uid', true), '')::uuid
        $$;
        select set_config('rio.test_uid', '{COACH}', false);
        select public.team_notice_send('{ATHLETE}'::uuid, 'coach_exercise_assigned');
        """
    )
    count = _psql("select count(*)::text from public.team_notices;")
    if count != "2":
        raise AssertionError(count)
    refused = subprocess.run(
        ["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-tA"],
        input="select public.team_notice_send('%s'::uuid, 'a custom sentence');" % ATHLETE,
        text=True,
        capture_output=True,
        check=False,
    )
    if refused.returncode == 0:
        raise AssertionError(refused.stdout)
    custom = subprocess.run(
        ["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-tA"],
        input=f"""
        begin;
        select set_config('rio.coach_write', 'on', true);
        insert into public.team_notices (team_id, athlete_id, recipient_id, reason_code, body)
          values ('{TEAM}', '{ATHLETE}', '{ATHLETE}', 'coach_note_added', 'the knee hurts');
        commit;
        """,
        text=True,
        capture_output=True,
        check=False,
    )
    if custom.returncode == 0:
        raise AssertionError("a custom sentence was stored")
    still = _psql("select count(*)::text from public.team_notices;")
    if still != "2":
        raise AssertionError(still)
