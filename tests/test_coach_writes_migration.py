# test_coach_writes_migration.py — migration 024 coach write functions.

"""Applies the Supabase migrations to a local database named rio_coach_024
and checks the write tables, the edit history, and the clear on leave.

The file checks always run. The database checks skip when psql cannot open
that database. Nothing here is a secret, a real athlete, or a health row.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "supabase" / "migrations"
MIGRATION = MIGRATIONS / "024_coach_writes.sql"
MENU = ROOT / "rio" / "templates" / "800m"
DB = "rio_coach_024"

COACH = "11111111-1111-4111-8111-111111111111"
ATHLETE = "22222222-2222-4222-8222-222222222222"
SECOND = "33333333-3333-4333-8333-333333333333"
OTHER = "44444444-4444-4444-8444-444444444444"
BARE = "55555555-5555-4555-8555-555555555555"
TEAM = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
WRITE_TABLES = (
    "coach_exercises",
    "coach_exercise_logs",
    "team_events",
    "coach_session_locks",
    "coach_edit_log",
)


def test_migration_file_states_the_write_gates() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    lowered = text.lower()
    required = (
        "create table if not exists public.coach_exercises",
        "create table if not exists public.coach_exercise_logs",
        "create table if not exists public.team_events",
        "create table if not exists public.coach_session_locks",
        "create table if not exists public.coach_edit_log",
        "before_row jsonb not null",
        "after_row jsonb not null",
        "status in ('pending', 'accepted')",
        "coach_main_race_proposed",
        "coach_exercise_logged",
        "template is not on the menu",
        "coach_future_cleared",
        "enable row level security",
        "revoke all on table public.coach_exercises from anon",
        "security definer",
        "function public.coach_place_exercise",
        "function public.coach_log_exercise",
        "function public.coach_place_event",
        "function public.coach_accept_main_race",
        "function public.coach_lock_session",
        "function public.coach_clear_future_assignments",
        "for select to authenticated",
    )
    missing = [item for item in required if item not in text and item not in lowered]
    if missing:
        raise AssertionError(missing)
    for banned in ("probability", "readiness", '"score"', "access_token"):
        if banned in lowered:
            raise AssertionError(banned)
    for phrase in ("for insert", "for update", "for delete", "for all"):
        if phrase in lowered:
            raise AssertionError(phrase)
    for statement in (
        "update public.plans",
        "update public.results",
        "insert into public.plans",
        "strava_activities",
        "strava_tokens",
    ):
        if statement in lowered:
            raise AssertionError(statement)
    names = sorted(path.name for path in MIGRATIONS.glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)) or 4 in numbers:
        raise AssertionError(names)
    if "024_coach_writes.sql" not in names:
        raise AssertionError(names)
    listed = set(re.findall(r"\('([a-z0-9_]+)'\)", text))
    stems = {path.stem for path in MENU.glob("*.yml")}
    if not stems or listed != stems:
        raise AssertionError(sorted(listed ^ stems))


def _psql(sql: str, database: str = DB) -> str:
    completed = subprocess.run(
        ["psql", "-d", database, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-tA"],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stderr.strip() or completed.stdout)
    return completed.stdout.strip()


def _psql_fails(sql: str) -> str:
    completed = subprocess.run(
        ["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-tA"],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode == 0:
        raise AssertionError(completed.stdout.strip() or "expected failure")
    return (completed.stderr + completed.stdout).strip()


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
    import pytest

    pytest.skip("local database rio_coach_024 is not available")


def _psql_file(path: Path) -> None:
    completed = subprocess.run(
        ["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-f", str(path)],
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(f"{path.name}\n{completed.stderr.strip() or completed.stdout}")


def _reset_and_apply() -> None:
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
        _psql_file(path)
    _psql_file(MIGRATION)


def _install_auth_uid() -> None:
    _psql(
        """
        create or replace function auth.uid() returns uuid
        language sql stable as $$
          select nullif(current_setting('rio.test_uid', true), '')::uuid
        $$;
        """
    )


def _load_fixture() -> None:
    _psql(
        f"""
        insert into auth.users (id) values
          ('{COACH}'), ('{ATHLETE}'), ('{SECOND}'), ('{OTHER}'), ('{BARE}');
        set role postgres;
        insert into public.profiles (id, email, display_name, role) values
          ('{COACH}', 'coach-024@example.com', 'Coach', 'coach'),
          ('{ATHLETE}', 'athlete-024@example.com', 'Athlete', 'athlete'),
          ('{SECOND}', 'second-024@example.com', 'Second', 'athlete'),
          ('{OTHER}', 'other-024@example.com', 'Other', 'coach'),
          ('{BARE}', 'bare-024@example.com', 'Bare', 'athlete');
        reset role;
        insert into public.teams (id, coach_id, coach_adult_confirmed_at) values
          ('{TEAM}', '{COACH}', now());
        insert into public.team_members (team_id, athlete_id, adult_confirmed_at) values
          ('{TEAM}', '{ATHLETE}', now()),
          ('{TEAM}', '{SECOND}', now()),
          ('{TEAM}', '{BARE}', now());
        insert into public.plans (
          user_id, "current_time", start_date, goal_time, goal_date, plan, marks, actuals
        ) values
          (
            '{ATHLETE}', '2:05', '2026-01-04', '1:55', '2026-06-01',
            '{{"ontology_version":"v0.1","sessions":[{{"date":"2026-01-06","template_id":"aer_5000_r0_x1"}}]}}'::jsonb,
            '{{"1":"on_track"}}'::jsonb,
            '{{}}'::jsonb
          ),
          (
            '{SECOND}', '2:10', '2026-01-04', '1:55', '2026-06-01',
            '{{"ontology_version":"v0.1","sessions":[]}}'::jsonb,
            '{{}}'::jsonb,
            '{{}}'::jsonb
          );
        insert into public.strava_activities (user_id, activity_id) values
          ('{ATHLETE}', 'act-024-excluded');
        """
    )


def _as(uid: str) -> str:
    return f"select set_config('rio.test_uid', '{uid}', false);\n"


def _id(sql: str) -> str:
    lines = [line.strip() for line in _psql(sql).splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _plan_stamp() -> str:
    return _psql(
        f"""
        select md5(plan::text || marks::text || actuals::text || goal_date || goal_time)
          || '|' || (select count(*)::text from public.strava_activities)
          || '|' || (select count(*)::text from public.profiles)
        from public.plans
        where user_id = '{ATHLETE}';
        """
    )


def test_catalog_has_rls_and_no_write_policies() -> None:
    _skip_without_database()
    _reset_and_apply()
    flags = _psql(
        """
        select string_agg(relname || ':' || relrowsecurity::text, ',' order by relname)
        from pg_class
        where relnamespace = 'public'::regnamespace
          and relname in (
            'coach_exercises', 'coach_exercise_logs', 'team_events',
            'coach_session_locks', 'coach_edit_log', 'coach_allowed_templates'
          );
        """
    )
    expected = ",".join(
        f"{name}:true"
        for name in (
            "coach_allowed_templates",
            "coach_edit_log",
            "coach_exercise_logs",
            "coach_exercises",
            "coach_session_locks",
            "team_events",
        )
    )
    if flags != expected:
        raise AssertionError(flags)

    policies = _psql(
        """
        select string_agg(tablename || ':' || cmd, ',' order by tablename)
        from pg_policies
        where schemaname = 'public'
          and tablename in (
            'coach_exercises', 'coach_exercise_logs', 'team_events',
            'coach_session_locks', 'coach_edit_log', 'coach_allowed_templates'
          );
        """
    )
    if policies != "coach_edit_log:SELECT,coach_exercise_logs:SELECT,coach_exercises:SELECT,coach_session_locks:SELECT,team_events:SELECT":
        raise AssertionError(policies)

    anon = _psql(
        """
        select string_agg(name || ':' || ok, ',' order by name)
        from (
          select rel.relname as name,
            (
              has_table_privilege('anon', rel.oid, 'SELECT')
              or has_table_privilege('anon', rel.oid, 'INSERT')
              or has_table_privilege('anon', rel.oid, 'UPDATE')
              or has_table_privilege('anon', rel.oid, 'DELETE')
            )::text as ok
          from pg_class rel
          where rel.relnamespace = 'public'::regnamespace
            and rel.relname in (
              'coach_exercises', 'coach_exercise_logs', 'team_events',
              'coach_session_locks', 'coach_edit_log', 'coach_allowed_templates'
            )
        ) rows;
        """
    )
    if "true" in anon:
        raise AssertionError(anon)

    writes = _psql(
        """
        select string_agg(
          relname || ':' || has_table_privilege('authenticated', oid, 'INSERT')::text
            || has_table_privilege('authenticated', oid, 'UPDATE')::text
            || has_table_privilege('authenticated', oid, 'DELETE')::text
            || '/' || has_table_privilege('authenticated', oid, 'SELECT')::text,
          ',' order by relname
        )
        from pg_class
        where relnamespace = 'public'::regnamespace
          and relname in (
            'coach_exercises', 'coach_exercise_logs', 'team_events',
            'coach_session_locks', 'coach_edit_log'
          );
        """
    )
    if writes != (
        "coach_edit_log:falsefalsefalse/true,"
        "coach_exercise_logs:falsefalsefalse/true,"
        "coach_exercises:falsefalsefalse/true,"
        "coach_session_locks:falsefalsefalse/true,"
        "team_events:falsefalsefalse/true"
    ):
        raise AssertionError(writes)

    execute = _psql(
        """
        select string_agg(sig || ':' || has_function_privilege('anon', sig, 'EXECUTE')::text, ',' order by sig)
        from (values
          ('public.coach_place_exercise(uuid,date,text)'),
          ('public.coach_log_exercise(uuid)'),
          ('public.coach_place_event(uuid,date,text,text,boolean)'),
          ('public.coach_accept_main_race(uuid)'),
          ('public.coach_lock_session(uuid,date,text)')
        ) as rows(sig);
        """
    )
    if "true" in execute:
        raise AssertionError(execute)

    helper = _psql(
        "select has_function_privilege('authenticated', 'public.coach_edit_record(uuid,uuid,uuid,text,uuid,text,jsonb,jsonb,text)', 'EXECUTE')::text;"
    )
    if helper != "false":
        raise AssertionError(helper)

    menu = _psql("select count(*)::text from public.coach_allowed_templates;")
    stems = str(len(list(MENU.glob("*.yml"))))
    if menu != stems:
        raise AssertionError((menu, stems))


def test_writes_log_before_and_after_and_leave_clears_the_future() -> None:
    _skip_without_database()
    _reset_and_apply()
    _install_auth_uid()
    _load_fixture()
    _psql("grant authenticated to current_user;")

    denied = _psql_fails(
        _as(ATHLETE)
        + f"select public.coach_place_exercise('{ATHLETE}', current_date, 'aer_5000_r0_x1');"
    )
    if "not allowed" not in denied:
        raise AssertionError(denied)
    other = _psql_fails(
        _as(OTHER)
        + f"select public.coach_lock_session('{ATHLETE}', current_date, 'aer_5000_r0_x1');"
    )
    if "not allowed" not in other:
        raise AssertionError(other)
    bare = _psql_fails(
        _as(COACH)
        + f"select public.coach_place_exercise('{BARE}', current_date, 'aer_5000_r0_x1');"
    )
    if "no plan" not in bare:
        raise AssertionError(bare)

    before = _plan_stamp()
    past = _id(
        _as(COACH)
        + f"select public.coach_place_exercise('{ATHLETE}', current_date - 1, 'se_400_r90_x6');"
    )
    again = _id(
        _as(COACH)
        + f"select public.coach_place_exercise('{ATHLETE}', current_date - 1, 'se_400_r90_x6');"
    )
    if not past or again != past:
        raise AssertionError((past, again))
    _psql(
        _as(COACH)
        + f"""
        select public.coach_place_exercise('{ATHLETE}', current_date, 'aer_5000_r0_x1');
        select public.coach_place_exercise('{ATHLETE}', current_date + 1, 'aer_8000_r0_x1');
        select public.coach_lock_session('{ATHLETE}', current_date - 1, 'aer_5000_r0_x1');
        select public.coach_lock_session('{ATHLETE}', current_date, 'aer_5000_r0_x1');
        select public.coach_lock_session('{ATHLETE}', current_date, 'aer_8000_r0_x1');
        select public.coach_lock_session('{ATHLETE}', current_date + 1, 'se_400_r90_x6');
        select public.coach_lock_session('{SECOND}', current_date + 1, 'aer_5000_r0_x1');
        select public.coach_place_event('{ATHLETE}', current_date - 1, 'event', 'City open', false);
        select public.coach_place_event('{ATHLETE}', current_date + 3, 'race', 'Tune-up', false);
        """
    )
    main = _id(
        _as(COACH)
        + f"select public.coach_place_event('{ATHLETE}', current_date, 'race', 'Main 800', true);"
    )
    pending = _psql(
        f"""
        select status || '|' || reason_code || '|' || is_main::text
        from public.team_events
        where id = '{main}';
        """
    )
    if pending != "pending|coach_main_race_proposed|true":
        raise AssertionError(pending)
    second_main = _psql_fails(
        _as(COACH)
        + f"select public.coach_place_event('{ATHLETE}', current_date + 5, 'race', 'Later main', true);"
    )
    if "main race is already pending" not in second_main:
        raise AssertionError(second_main)
    coach_accept = _psql_fails(
        _as(COACH) + f"select public.coach_accept_main_race('{main}');"
    )
    if "not allowed" not in coach_accept:
        raise AssertionError(coach_accept)
    accepted = _id(_as(ATHLETE) + f"select public.coach_accept_main_race('{main}');")
    if accepted != main:
        raise AssertionError(accepted)
    accepted_row = _psql(
        f"""
        select status || '|' || reason_code
        from public.team_events
        where id = '{main}';
        """
    )
    if accepted_row != "accepted|coach_main_race_accepted":
        raise AssertionError(accepted_row)
    _psql(
        _as(COACH)
        + f"select public.coach_place_event('{ATHLETE}', current_date + 5, 'race', 'Later main', true);"
    )

    if _plan_stamp() != before:
        raise AssertionError(_plan_stamp())
    version = _psql(
        f"""
        select string_agg(distinct ontology_version, ',')
        from (
          select ontology_version from public.coach_exercises where athlete_id = '{ATHLETE}'
          union all
          select ontology_version from public.coach_session_locks where athlete_id = '{ATHLETE}'
          union all
          select ontology_version from public.team_events where athlete_id = '{ATHLETE}'
        ) rows;
        """
    )
    if version != "v0.1":
        raise AssertionError(version)

    history = _psql(
        """
        select count(*)::text
          || '|' || count(*) filter (where before_row is null or after_row is null)::text
          || '|' || count(*) filter (
            where action = 'insert' and before_row = 'null'::jsonb and jsonb_typeof(after_row) = 'object'
          )::text
          || '|' || count(*) filter (
            where action = 'update'
              and jsonb_typeof(before_row) = 'object'
              and jsonb_typeof(after_row) = 'object'
          )::text
        from public.coach_edit_log;
        """
    )
    total, missing, inserts, updates = history.split("|")
    if missing != "0" or int(inserts) < 1 or int(updates) < 2 or int(total) != int(inserts) + int(updates):
        raise AssertionError(history)
    lock_change = _psql(
        f"""
        select (before_row ->> 'template_id') || '|' || (after_row ->> 'template_id')
        from public.coach_edit_log
        where table_name = 'coach_session_locks'
          and action = 'update'
          and athlete_id = '{ATHLETE}';
        """
    )
    if lock_change != "aer_5000_r0_x1|aer_8000_r0_x1":
        raise AssertionError(lock_change)
    accept_log = _psql(
        f"""
        select (before_row ->> 'status') || '|' || (after_row ->> 'status')
          || '|' || (after_row ->> 'reason_code')
        from public.coach_edit_log
        where reason_code = 'coach_main_race_accepted';
        """
    )
    if accept_log != "pending|accepted|coach_main_race_accepted":
        raise AssertionError(accept_log)

    logged = _id(_as(ATHLETE) + f"select public.coach_log_exercise('{past}');")
    logged_again = _id(_as(ATHLETE) + f"select public.coach_log_exercise('{past}');")
    if not logged or logged_again != logged:
        raise AssertionError((logged, logged_again))
    coach_log = _psql_fails(_as(COACH) + f"select public.coach_log_exercise('{past}');")
    if "not allowed" not in coach_log:
        raise AssertionError(coach_log)
    log_row = _psql(
        f"""
        select count(*)::text || '|' || min(reason_code)
        from public.coach_exercise_logs
        where assignment_id = '{past}';
        """
    )
    if log_row != "1|coach_exercise_logged":
        raise AssertionError(log_row)
    log_history = _psql(
        """
        select count(*)::text
        from public.coach_edit_log
        where table_name = 'coach_exercise_logs'
          and action = 'insert'
          and before_row = 'null'::jsonb
          and jsonb_typeof(after_row) = 'object';
        """
    )
    if log_history != "1":
        raise AssertionError(log_history)

    exercises_before = _psql("select count(*)::text from public.coach_exercises;")
    logs_before = _psql("select count(*)::text from public.coach_edit_log;")
    bad = _psql_fails(
        _as(COACH)
        + f"select public.coach_lock_session('{ATHLETE}', current_date + 2, 'not_on_the_menu');"
    )
    if "template is not on the menu" not in bad:
        raise AssertionError(bad)
    bad_exercise = _psql_fails(
        _as(COACH)
        + f"select public.coach_place_exercise('{ATHLETE}', current_date + 2, 'not_on_the_menu');"
    )
    if "template is not on the menu" not in bad_exercise:
        raise AssertionError(bad_exercise)
    if _psql("select count(*)::text from public.coach_exercises;") != exercises_before:
        raise AssertionError("rejected template stored an exercise")
    if _psql("select count(*)::text from public.coach_session_locks where locked_on = current_date + 2;") != "0":
        raise AssertionError("rejected template stored a lock")
    if _psql("select count(*)::text from public.coach_edit_log;") != logs_before:
        raise AssertionError("rejected template wrote history")

    owner_insert = _psql_fails(
        f"""
        insert into public.coach_exercises (
          team_id, athlete_id, coach_id, placed_on, exercise_id, reason_code, ontology_version
        ) values (
          '{TEAM}', '{ATHLETE}', '{COACH}', current_date, 'aer_6500_r0_x1',
          'coach_exercise_placed', 'v0.1'
        );
        """
    )
    if "not allowed" not in owner_insert:
        raise AssertionError(owner_insert)
    role_insert = _psql_fails(
        f"""
        {_as(COACH)}
        set role authenticated;
        update public.coach_exercises set exercise_id = 'aer_6500_r0_x1' where athlete_id = '{ATHLETE}';
        """
    )
    if "permission denied" not in role_insert and "not allowed" not in role_insert:
        raise AssertionError(role_insert)

    _psql(
        f"""
        {_as(ATHLETE)}
        set role authenticated;
        update public.team_members set status = 'left' where athlete_id = '{ATHLETE}';
        reset role;
        """
    )
    left = _psql(
        f"""
        select
          (select status from public.team_members where athlete_id = '{ATHLETE}')
          || '|' || (select count(*) from public.coach_exercises where athlete_id = '{ATHLETE}' and placed_on > current_date)::text
          || '|' || (select count(*) from public.coach_exercises where athlete_id = '{ATHLETE}' and placed_on <= current_date)::text
          || '|' || (select count(*) from public.coach_session_locks where athlete_id = '{ATHLETE}' and locked_on > current_date)::text
          || '|' || (select count(*) from public.coach_session_locks where athlete_id = '{ATHLETE}' and locked_on <= current_date)::text
          || '|' || (select count(*) from public.team_events where athlete_id = '{ATHLETE}' and event_on > current_date)::text
          || '|' || (select count(*) from public.team_events where athlete_id = '{ATHLETE}' and event_on <= current_date)::text
          || '|' || (select count(*) from public.coach_session_locks where athlete_id = '{SECOND}')::text
          || '|' || (select count(*) from public.coach_exercise_logs where athlete_id = '{ATHLETE}')::text;
        """
    )
    if left != "left|0|2|0|2|0|2|1|1":
        raise AssertionError(left)
    cleared = _psql(
        f"""
        select count(*)::text
        from public.coach_edit_log
        where athlete_id = '{ATHLETE}'
          and reason_code = 'coach_future_cleared'
          and action = 'delete'
          and jsonb_typeof(before_row) = 'object'
          and after_row = 'null'::jsonb;
        """
    )
    if cleared != "4":
        raise AssertionError(cleared)
    leaked = _psql(
        """
        select count(*)::text
        from public.coach_edit_log
        where before_row::text like '%act-024-excluded%'
           or after_row::text like '%act-024-excluded%'
           or before_row::text like '%athlete-024@example.com%'
           or after_row::text like '%athlete-024@example.com%';
        """
    )
    if leaked != "0":
        raise AssertionError(leaked)
    if _plan_stamp() != before:
        raise AssertionError("leave changed the plan")

    visible = _psql(
        f"""
        {_as(ATHLETE)}
        set role authenticated;
        select count(*)::text from public.coach_exercises;
        """
    )
    hidden = _psql(
        f"""
        {_as(OTHER)}
        set role authenticated;
        select count(*)::text from public.coach_exercises;
        """
    )
    if visible.splitlines()[-1] != "2" or hidden.splitlines()[-1] != "0":
        raise AssertionError((visible, hidden))

    _psql(
        f"""
        {_as(COACH)}
        set role authenticated;
        update public.team_members set status = 'removed' where athlete_id = '{SECOND}';
        reset role;
        """
    )
    removed = _psql(
        f"""
        select status || '|' || (select count(*) from public.coach_session_locks where athlete_id = '{SECOND}')::text
        from public.team_members
        where athlete_id = '{SECOND}';
        """
    )
    if removed != "removed|0":
        raise AssertionError(removed)
    second_clear = _psql(
        f"""
        select count(*)::text
        from public.coach_edit_log
        where athlete_id = '{SECOND}'
          and reason_code = 'coach_future_cleared'
          and action = 'delete'
          and after_row = 'null'::jsonb
          and jsonb_typeof(before_row) = 'object';
        """
    )
    if second_clear != "1":
        raise AssertionError(second_clear)
    if _psql(f"select count(*)::text from public.plans where user_id = '{ATHLETE}';") != "1":
        raise AssertionError("plan row was removed")

    _psql_file(MIGRATION)
    still = _psql(
        f"""
        select
          (select status from public.team_members where athlete_id = '{ATHLETE}')
          || '|' || (select count(*) from public.coach_exercises where athlete_id = '{ATHLETE}')::text
          || '|' || (select count(*) from public.coach_allowed_templates)::text;
        """
    )
    stems = str(len(list(MENU.glob("*.yml"))))
    if still != f"left|2|{stems}":
        raise AssertionError(still)
    _psql("revoke authenticated from current_user;")
