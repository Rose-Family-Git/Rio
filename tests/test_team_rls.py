# test_team_rls.py — coach-mode row level security across callers.

"""Two-user and three-user checks against the policies in migrations
023, 024, 033, 034, 041, and the later files on this branch.

RIO_STAGING_DATABASE_URL unset skips the staging test. That test only
reads the policy catalog. It does not insert rows and does not replace
auth.uid(). The URL is not printed.

The local tests apply the migrations on a database named rio_team_rls.
They stub auth.uid() and the Supabase roles the way the other migration
tests do, then SET ROLE authenticated so the policies apply. They skip
when psql cannot open Postgres.

Nothing here is a secret, a real athlete, or a health row.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "supabase" / "migrations"
DB = "rio_team_rls"
STAGING_ENV = "RIO_STAGING_DATABASE_URL"

COACH = "11111111-1111-4111-8111-111111111111"
ATHLETE = "22222222-2222-4222-8222-222222222222"
COACH_B = "33333333-3333-4333-8333-333333333333"
ATHLETE_B = "44444444-4444-4444-8444-444444444444"
STRANGER = "55555555-5555-4555-8555-555555555555"
TEAM_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
TEAM_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"

POLICY_TABLES = (
    "teams",
    "team_members",
    "team_invites",
    "team_consent_log",
    "team_join_attempts",
    "coach_exercises",
    "coach_exercise_logs",
    "team_events",
    "coach_session_locks",
    "coach_edit_log",
    "team_notices",
)


def test_coach_rls_migrations_are_present() -> None:
    names = {path.name for path in MIGRATIONS.glob("*.sql")}
    required = (
        "023_teams.sql",
        "024_coach_writes.sql",
        "033_coach_read_runs.sql",
        "034_coach_write_routes.sql",
        "041_team_notices.sql",
    )
    missing = [name for name in required if name not in names]
    if missing:
        raise AssertionError(missing)
    for name in required:
        text = (MIGRATIONS / name).read_text(encoding="utf-8").lower()
        if "revoke all" not in text or " from anon" not in text:
            raise AssertionError(name)
        for banned in ("probability", "readiness", '"score"', "access_token"):
            if banned in text:
                raise AssertionError(name + " " + banned)
    notices = (MIGRATIONS / "041_team_notices.sql").read_text(encoding="utf-8").lower()
    if "recipient_id = auth.uid()" not in notices:
        raise AssertionError("041 select policy")
    if "enable row level security" not in notices:
        raise AssertionError("041 rls")
    writes = (MIGRATIONS / "024_coach_writes.sql").read_text(encoding="utf-8").lower()
    if "for insert" in writes or "for update" in writes or "for delete" in writes:
        raise AssertionError("024 write policy")


def test_staging_rls_skips_without_env() -> None:
    url = os.environ.get(STAGING_ENV, "").strip()
    if not url:
        pytest.skip("staging database env is not set")
    if shutil.which("psql") is None:
        pytest.skip("psql is not installed")
    _expect_catalog(url)


def test_two_user_coach_and_own_athlete_rls() -> None:
    _skip_without_database()
    _prepare()

    gates = _psql(
        _as(
            COACH,
            f"""
            select concat_ws('|',
              public.coach_can_read('{ATHLETE}', 'plan')::text,
              public.coach_can_read('{ATHLETE}', 'results')::text,
              public.coach_can_read('{ATHLETE}', 'health')::text,
              public.coach_can_read('{ATHLETE}', 'strava')::text,
              public.coach_can_write('{ATHLETE}')::text,
              (public.coach_read_plan('{ATHLETE}') is null)::text,
              (public.coach_read_results('{ATHLETE}') is null)::text,
              (public.coach_read_health('{ATHLETE}') is null)::text,
              (public.coach_read_runs('{ATHLETE}') is null)::text,
              (public.coach_read_member('{ATHLETE}') ->> 'display_name'),
              (public.coach_read_member('{ATHLETE}') ? 'email')::text
            );
            """,
        )
    )
    if gates != "true|true|false|false|true|false|false|true|false|Athlete A|false":
        raise AssertionError(gates)

    plan = _psql(_as(COACH, f"select public.coach_read_plan('{ATHLETE}')::text;"))
    results = _psql(_as(COACH, f"select public.coach_read_results('{ATHLETE}')::text;"))
    runs = _psql(_as(COACH, f"select public.coach_read_runs('{ATHLETE}')::text;"))
    blob = plan + results + runs
    for banned in ("act-strava", "Imported run", "athlete-a@example.com", "run-rio-1"):
        if banned in blob:
            raise AssertionError(banned)
    if "5000" not in runs or "activity_manual_run" not in runs:
        raise AssertionError(runs)
    if "120" not in results or "on_track" not in results:
        raise AssertionError(results)

    own_rows = _psql(
        _as(
            ATHLETE,
            f"""
            select concat_ws('|',
              (select count(*) from public.plans where user_id = '{ATHLETE}')::text,
              (select count(*) from public.team_members where athlete_id = '{ATHLETE}')::text,
              (select count(*) from public.strava_activities where user_id = '{ATHLETE}')::text,
              (select count(*) from public.manual_activities where user_id = '{ATHLETE}')::text,
              public.coach_can_read('{ATHLETE}', 'plan')::text,
              public.coach_can_write('{ATHLETE}')::text
            );
            """,
        )
    )
    if own_rows != "1|1|1|1|false|false":
        raise AssertionError(own_rows)

    coach_hidden = _psql(
        _as(
            COACH,
            f"""
            select concat_ws('|',
              (select count(*) from public.plans where user_id = '{ATHLETE}')::text,
              (select count(*) from public.results where user_id = '{ATHLETE}')::text,
              (select count(*) from public.strava_activities where user_id = '{ATHLETE}')::text,
              (select count(*) from public.manual_activities where user_id = '{ATHLETE}')::text,
              (select count(*) from public.profiles where id = '{ATHLETE}')::text
            );
            """,
        )
    )
    if coach_hidden != "0|0|0|0|0":
        raise AssertionError(coach_hidden)

    _denied(_as(COACH, "select count(*) from public.strava_tokens;"), "permission denied")
    _denied(_as(ATHLETE, "select count(*) from public.strava_tokens;"), "permission denied")
    _denied(_anon("select count(*) from public.team_members;"), "permission denied")
    _denied(_anon("select count(*) from public.team_notices;"), "permission denied")
    _denied(_anon(f"select public.coach_can_read('{ATHLETE}', 'plan');"), "permission denied")

    _denied(
        _as(ATHLETE, f"update public.profiles set role = 'coach' where id = '{ATHLETE}';"),
        "permission denied",
    )
    role = _psql(f"select role from public.profiles where id = '{ATHLETE}';")
    if role != "athlete":
        raise AssertionError(role)

    before = _psql(
        f"select plan::text || marks::text from public.plans where user_id = '{ATHLETE}';"
    )
    placed = _psql(
        _as(
            COACH,
            f"select public.coach_place_exercise('{ATHLETE}', current_date, 'se_400_r90_x6')::text;",
        )
    )
    if len(placed) < 32:
        raise AssertionError(placed)
    after = _psql(
        f"select plan::text || marks::text from public.plans where user_id = '{ATHLETE}';"
    )
    if after != before:
        raise AssertionError("plan or marks changed")

    seen = _psql(
        _as(
            ATHLETE,
            f"select count(*)::text from public.coach_exercises where id = '{placed}';",
        )
    )
    if seen != "1":
        raise AssertionError(seen)
    _denied(
        _as(COACH, f"select public.coach_log_exercise('{placed}');"),
        "not allowed",
    )
    logged = _psql(_as(ATHLETE, f"select public.coach_log_exercise('{placed}')::text;"))
    if len(logged) < 32:
        raise AssertionError(logged)

    _denied(
        _as(
            COACH,
            f"""
            insert into public.coach_exercises (
              team_id, athlete_id, coach_id, placed_on, exercise_id, reason_code, ontology_version
            ) values (
              '{TEAM_A}', '{ATHLETE}', '{COACH}', current_date, 'se_400_r90_x6',
              'coach_exercise_placed', 'rio/v0.3'
            );
            """,
        ),
        "permission denied",
    )
    _denied(
        _as(
            COACH,
            f"""
            update public.team_members
            set share = '{{"plan": true, "results": false, "health": false}}'::jsonb
            where athlete_id = '{ATHLETE}';
            """,
        ),
        "not allowed",
    )
    shared = _psql(
        _as(
            ATHLETE,
            f"""
            update public.team_members
            set share = '{{"plan": true, "results": false, "health": false}}'::jsonb
            where athlete_id = '{ATHLETE}'
            returning (share ->> 'results');
            """,
        )
    )
    if shared != "false":
        raise AssertionError(shared)
    results_off = _psql(
        _as(COACH, f"select (public.coach_read_results('{ATHLETE}') is null)::text;")
    )
    if results_off != "true":
        raise AssertionError(results_off)

    invite = _psql(
        _as(COACH, f"select public.issue_team_invite('{TEAM_A}', 'TESTC0DE');")
    )
    if not invite:
        raise AssertionError("invite")
    invite_rows = _psql(
        _as(
            COACH,
            f"select count(*)::text from public.team_invites where team_id = '{TEAM_A}';",
        )
    )
    athlete_invites = _psql(
        _as(ATHLETE, "select count(*)::text from public.team_invites;")
    )
    if invite_rows != "1" or athlete_invites != "0":
        raise AssertionError(invite_rows + "|" + athlete_invites)

    notice = _psql(
        f"""
        select body
        from public.team_notices
        where recipient_id = '{ATHLETE}';
        """
    )
    if notice != "Your coach assigned an exercise.":
        raise AssertionError(notice)
    athlete_notes = _psql(
        _as(
            ATHLETE,
            f"""
            select string_agg(body, ',' order by body)
            from public.team_notices;
            """,
        )
    )
    coach_notes = _psql(
        _as(
            COACH,
            """
            select string_agg(body, ',' order by body)
            from public.team_notices;
            """,
        )
    )
    if athlete_notes != "Your coach assigned an exercise.":
        raise AssertionError(athlete_notes)
    if coach_notes != "An athlete missed a hard day.":
        raise AssertionError(coach_notes)
    _denied(
        _as(
            ATHLETE,
            """
            update public.team_notices
            set body = 'Your coach changed an exercise.';
            """,
        ),
        "permission denied",
    )
    notice_id = _psql(
        f"select id::text from public.team_notices where recipient_id = '{COACH}';"
    )
    _denied(
        f"""
        begin;
        set local rio.coach_write to 'off';
        update public.team_notices
        set body = 'Your coach changed an exercise.'
        where id = '{notice_id}';
        commit;
        """,
        "not allowed",
    )

    future = _psql(
        _as(
            COACH,
            f"select public.coach_place_exercise('{ATHLETE}', current_date + 7, 'aer_5000_r0_x1')::text;",
        )
    )
    if len(future) < 32:
        raise AssertionError(future)
    removed = _psql(
        _as(
            COACH,
            f"""
            update public.team_members
            set status = 'removed'
            where athlete_id = '{ATHLETE}'
            returning status;
            """,
        )
    )
    if removed != "removed":
        raise AssertionError(removed)
    still_plan = _psql(
        _as(ATHLETE, f"select count(*)::text from public.plans where user_id = '{ATHLETE}';")
    )
    still_profile = _psql(
        f"select count(*)::text from public.profiles where id = '{ATHLETE}';"
    )
    future_left = _psql(
        f"select count(*)::text from public.coach_exercises where id = '{future}';"
    )
    today_left = _psql(
        f"select count(*)::text from public.coach_exercises where id = '{placed}';"
    )
    closed = _psql(
        _as(COACH, f"select public.coach_can_read('{ATHLETE}', 'plan')::text;")
    )
    if still_plan != "1" or still_profile != "1" or future_left != "0" or today_left != "1":
        raise AssertionError("|".join((still_plan, still_profile, future_left, today_left)))
    if closed != "false":
        raise AssertionError(closed)


def test_three_user_other_team_and_stranger_rls() -> None:
    _skip_without_database()
    _prepare()
    _expect_catalog(DB)

    placed = _psql(
        _as(
            COACH,
            f"select public.coach_place_exercise('{ATHLETE}', current_date, 'se_400_r90_x6')::text;",
        )
    )
    if len(placed) < 32:
        raise AssertionError(placed)
    for uid, label in (
        (COACH_B, "other coach"),
        (ATHLETE_B, "other athlete"),
        (STRANGER, "stranger"),
        (ATHLETE, "own athlete"),
    ):
        _denied(
            _as(uid, f"select public.coach_place_exercise('{ATHLETE}', current_date, 'aer_5000_r0_x1');"),
            "not allowed",
            label,
        )
    _denied(
        _as(COACH, f"select public.coach_place_exercise('{ATHLETE_B}', current_date, 'se_400_r90_x6');"),
        "not allowed",
        "coach of the other team",
    )
    for uid, label in ((COACH_B, "other coach"), (ATHLETE_B, "other athlete"), (STRANGER, "stranger")):
        _denied(
            _as(uid, f"select public.coach_log_exercise('{placed}');"),
            "not allowed",
            label,
        )

    matrix = _psql(
        _as(
            COACH,
            f"""
            select concat_ws('|',
              (select count(*) from public.team_members where team_id = '{TEAM_A}')::text,
              (select count(*) from public.team_members where team_id = '{TEAM_B}')::text,
              (select count(*) from public.teams where id = '{TEAM_B}')::text,
              (select count(*) from public.coach_exercises where athlete_id = '{ATHLETE}')::text,
              (select count(*) from public.plans where user_id = '{ATHLETE_B}')::text,
              public.coach_can_read('{ATHLETE_B}', 'plan')::text,
              public.coach_can_write('{ATHLETE_B}')::text,
              (public.coach_read_plan('{ATHLETE_B}') is null)::text,
              (public.coach_read_runs('{ATHLETE_B}') is null)::text,
              (select count(*) from public.team_notices)::text
            );
            """,
        )
    )
    if matrix != "1|0|0|1|0|false|false|true|true|1":
        raise AssertionError("coach A " + matrix)

    other = _psql(
        _as(
            ATHLETE_B,
            f"""
            select concat_ws('|',
              (select count(*) from public.team_members where team_id = '{TEAM_A}')::text,
              (select count(*) from public.team_members where athlete_id = '{ATHLETE_B}')::text,
              (select count(*) from public.teams where id = '{TEAM_A}')::text,
              (select count(*) from public.coach_exercises)::text,
              (select count(*) from public.plans where user_id = '{ATHLETE}')::text,
              (select count(*) from public.strava_activities)::text,
              (select count(*) from public.manual_activities where user_id = '{ATHLETE}')::text,
              (select count(*) from public.team_notices)::text,
              (select coalesce(string_agg(body, ','), '') from public.team_notices)
            );
            """,
        )
    )
    if other != "0|1|0|0|0|0|0|1|Your coach picked a workout.":
        raise AssertionError("athlete B " + other)

    stranger = _psql(
        _as(
            STRANGER,
            f"""
            select concat_ws('|',
              (select count(*) from public.teams)::text,
              (select count(*) from public.team_members)::text,
              (select count(*) from public.coach_exercises)::text,
              (select count(*) from public.team_events)::text,
              (select count(*) from public.coach_session_locks)::text,
              (select count(*) from public.team_notices)::text,
              (select count(*) from public.team_invites)::text,
              (select count(*) from public.team_consent_log)::text,
              (select count(*) from public.plans)::text,
              (select count(*) from public.results)::text,
              (select count(*) from public.strava_activities)::text,
              (select count(*) from public.manual_activities)::text,
              public.coach_can_read('{ATHLETE}', 'plan')::text,
              public.coach_can_write('{ATHLETE}')::text,
              (public.coach_read_member('{ATHLETE}') is null)::text
            );
            """,
        )
    )
    if stranger != "0|0|0|0|0|0|0|0|0|0|0|0|false|false|true":
        raise AssertionError("stranger " + stranger)

    _denied(_as(STRANGER, "select count(*) from public.strava_tokens;"), "permission denied", "stranger tokens")
    hidden = _psql(
        _as(
            STRANGER,
            f"""
            update public.team_members
            set status = 'removed'
            where athlete_id = '{ATHLETE}'
            returning status;
            """,
        )
    )
    hidden_b = _psql(
        _as(
            ATHLETE_B,
            f"""
            update public.team_members
            set status = 'removed'
            where athlete_id = '{ATHLETE}'
            returning status;
            """,
        )
    )
    if hidden != "" or hidden_b != "":
        raise AssertionError(hidden + "|" + hidden_b)
    untouched = _psql(
        f"select status from public.team_members where athlete_id = '{ATHLETE}';"
    )
    if untouched != "active":
        raise AssertionError(untouched)

    other_coach = _psql(
        _as(
            COACH_B,
            f"""
            select concat_ws('|',
              (select count(*) from public.team_members where team_id = '{TEAM_A}')::text,
              (select count(*) from public.team_members where athlete_id = '{ATHLETE_B}')::text,
              public.coach_can_read('{ATHLETE}', 'results')::text,
              public.coach_can_write('{ATHLETE}')::text,
              (public.coach_read_runs('{ATHLETE}') is null)::text,
              (select count(*) from public.team_notices)::text
            );
            """,
        )
    )
    if other_coach != "0|1|false|false|true|1":
        raise AssertionError("coach B " + other_coach)
    coach_b_note = _psql(
        _as(COACH_B, "select coalesce(string_agg(body, ','), '') from public.team_notices;")
    )
    if coach_b_note != "An athlete left the team.":
        raise AssertionError(coach_b_note)


CATALOG_SQL = """
select string_agg(relname || ':' || relrowsecurity::text, ',' order by relname)
from pg_class
where relnamespace = 'public'::regnamespace
  and relname in (
    'teams', 'team_members', 'team_invites', 'team_consent_log', 'team_join_attempts',
    'coach_exercises', 'coach_exercise_logs', 'team_events', 'coach_session_locks',
    'coach_edit_log', 'team_notices'
  );
"""


def _expect_catalog(database: str) -> None:
    flags = _psql(CATALOG_SQL, database=database)
    expected = ",".join(name + ":true" for name in sorted(POLICY_TABLES))
    if flags != expected:
        raise AssertionError(flags)
    policy = _psql(
        """
        select coalesce(qual, '')
        from pg_policies
        where schemaname = 'public'
          and tablename = 'team_notices'
          and policyname = 'team_notices_select';
        """,
        database=database,
    )
    if "recipient_id" not in policy or "auth.uid()" not in policy:
        raise AssertionError(policy)


def _psql(sql: str, database: str = DB) -> str:
    completed = subprocess.run(
        ["psql", database, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-tA"],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise AssertionError(_redact(detail))
    return completed.stdout.strip()


def _psql_fails(sql: str) -> str:
    completed = subprocess.run(
        ["psql", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-tA"],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode == 0:
        raise AssertionError(completed.stdout.strip() or "expected failure")
    return _redact((completed.stderr + completed.stdout).strip())


def _denied(sql: str, phrase: str, label: str = "") -> None:
    text = _psql_fails(sql)
    if phrase.lower() not in text.lower():
        prefix = (label + ": ") if label else ""
        raise AssertionError(prefix + text)


def _redact(text: str) -> str:
    url = os.environ.get(STAGING_ENV, "").strip()
    if url and url in text:
        return text.replace(url, STAGING_ENV)
    return text


def _as(uid: str, sql: str) -> str:
    return (
        f"set rio.test_uid to '{uid}';\n"
        "set role authenticated;\n"
        + sql
        + "\nreset role;\n"
    )


def _anon(sql: str) -> str:
    return "set role anon;\n" + sql + "\nreset role;\n"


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
        [
            "psql",
            "-d",
            "postgres",
            "-X",
            "-tA",
            "-c",
            f"select 1 from pg_database where datname = '{DB}'",
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    if exists.returncode != 0:
        return False
    if exists.stdout.strip() != "1":
        created = subprocess.run(
            ["createdb", DB],
            text=True,
            capture_output=True,
            check=False,
        )
        if created.returncode != 0:
            return False
    return True


def _skip_without_database() -> None:
    if _database_ready():
        return
    pytest.skip("local database rio_team_rls is not available")


def _psql_file(path: Path) -> None:
    completed = subprocess.run(
        ["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-f", str(path)],
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(f"{path.name}\n{completed.stderr.strip() or completed.stdout}")


def _prepare() -> None:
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
        alter role anon nologin nosuperuser nobypassrls;
        alter role authenticated nologin nosuperuser nobypassrls;
        grant usage on schema auth to anon, authenticated, service_role;
        grant usage on schema public to authenticated, service_role;
        """
    )
    for path in sorted(MIGRATIONS.glob("*.sql")):
        _psql_file(path)
    _psql(
        """
        create or replace function auth.uid() returns uuid
        language sql stable as $$
          select nullif(current_setting('rio.test_uid', true), '')::uuid
        $$;
        """
    )
    _load_fixture()


def _load_fixture() -> None:
    _psql(
        f"""
        insert into auth.users (id) values
          ('{COACH}'), ('{ATHLETE}'), ('{COACH_B}'), ('{ATHLETE_B}'), ('{STRANGER}');
        set role postgres;
        insert into public.profiles (id, email, display_name, role) values
          ('{COACH}', 'coach-a@example.com', 'Coach A', 'coach'),
          ('{ATHLETE}', 'athlete-a@example.com', 'Athlete A', 'athlete'),
          ('{COACH_B}', 'coach-b@example.com', 'Coach B', 'coach'),
          ('{ATHLETE_B}', 'athlete-b@example.com', 'Athlete B', 'athlete'),
          ('{STRANGER}', 'stranger@example.com', 'Stranger', 'athlete');
        reset role;
        insert into public.teams (id, coach_id, coach_adult_confirmed_at) values
          ('{TEAM_A}', '{COACH}', now()),
          ('{TEAM_B}', '{COACH_B}', now());
        insert into public.team_members (team_id, athlete_id, adult_confirmed_at) values
          ('{TEAM_A}', '{ATHLETE}', now()),
          ('{TEAM_B}', '{ATHLETE_B}', now());
        insert into public.plans (
          user_id, "current_time", start_date, goal_time, goal_date, plan, marks, actuals
        ) values
          (
            '{ATHLETE}', '2:05.0', '2026-06-01', '1:58.0', '2026-08-01',
            '{{"ontology_version":"rio/v0.3","sessions":[{{"date":"2026-06-02","day_of_week":"Tuesday","template_id":"se_400_r90_x6","reason_codes":["speed_endurance"],"target_outcome":"goal pace"}}]}}'::jsonb,
            '{{"2":"on_track"}}'::jsonb,
            '{{"2026-06-02":{{"template_id":"se_400_r90_x6","numbers":[70],"mark":"on_track"}},"2026-06-03":{{"template_id":"aer_5000_r0_x1","numbers":[1500],"mark":"on_track","intervals":"act-strava"}}}}'::jsonb
          ),
          (
            '{ATHLETE_B}', '2:10.0', '2026-06-01', '2:00.0', '2026-08-01',
            '{{"ontology_version":"rio/v0.3","sessions":[{{"date":"2026-06-02","day_of_week":"Tuesday","template_id":"aer_5000_r0_x1","reason_codes":["easy"],"target_outcome":"easy"}}]}}'::jsonb,
            '{{"2":"on_track"}}'::jsonb,
            '{{}}'::jsonb
          );
        insert into public.results (user_id, logged_on, template_id, payload) values
          ('{ATHLETE}', '2026-06-04', 'rr_800_r0_x1', '{{"numbers":[120],"mark":"on_track"}}'::jsonb),
          ('{ATHLETE}', '2026-06-03', 'aer_5000_r0_x1', '{{"numbers":[1500],"mark":"on_track","intervals":"act-strava"}}'::jsonb);
        insert into public.strava_activities (user_id, activity_id, name) values
          ('{ATHLETE}', 'act-strava', 'Imported run');
        insert into public.strava_tokens (user_id) values ('{ATHLETE}');
        insert into public.manual_activities (
          user_id, activity_id, start_local, distance_m, elapsed_seconds, ontology_version
        ) values
          ('{ATHLETE}', 'run-rio-1', '2026-06-02', 5000, 1500, 'rio/v0.3'),
          ('{ATHLETE_B}', 'run-rio-2', '2026-06-02', 3000, 1200, 'rio/v0.3');
        begin;
        set local rio.coach_write to 'on';
        insert into public.team_notices (team_id, athlete_id, recipient_id, reason_code, body) values
          ('{TEAM_A}', '{ATHLETE}', '{ATHLETE}', 'coach_exercise_assigned', 'Your coach assigned an exercise.'),
          ('{TEAM_A}', '{ATHLETE}', '{COACH}', 'coach_hard_day_missed', 'An athlete missed a hard day.'),
          ('{TEAM_B}', '{ATHLETE_B}', '{ATHLETE_B}', 'coach_session_picked', 'Your coach picked a workout.'),
          ('{TEAM_B}', '{ATHLETE_B}', '{COACH_B}', 'coach_member_left', 'An athlete left the team.');
        commit;
        """
    )
