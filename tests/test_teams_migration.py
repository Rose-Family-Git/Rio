# test_teams_migration.py — migration 023 coach read gates.

"""Applies the Supabase migrations to a local database named rio_teams_023
and checks membership, consent, and coach reads.

The file checks always run. The database checks skip when psql cannot open
that database. Nothing here is a secret, a real athlete, or a health row.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "supabase" / "migrations"
MIGRATION = MIGRATIONS / "023_teams.sql"
DB = "rio_teams_023"

COACH = "11111111-1111-4111-8111-111111111111"
ATHLETE = "22222222-2222-4222-8222-222222222222"
SECOND = "33333333-3333-4333-8333-333333333333"
OTHER = "44444444-4444-4444-8444-444444444444"
CODE = "TESTC0DE"
CODE_NEXT = "TESTC0D2"


def test_migration_file_states_the_gates() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    lowered = text.lower()
    required = (
        "create table if not exists public.teams",
        "create table if not exists public.team_members",
        "create table if not exists public.team_invites",
        "create table if not exists public.team_consent_log",
        "create table if not exists public.team_join_attempts",
        "adult_confirmed_at timestamptz not null",
        "coach_adult_confirmed_at timestamptz not null",
        '{"plan": true, "results": true, "health": false}',
        "enable row level security",
        "revoke all on table public.teams from anon",
        "security definer",
        "function public.coach_can_read",
        "function public.coach_can_write",
        "function public.coach_read_plan",
        "function public.coach_read_results",
        "function public.coach_read_health",
        "interval '14 days'",
        "^[A-Za-z0-9]{8}$",
        "strava_activities",
        "run_hr_streams",
    )
    missing = [item for item in required if item not in text and item not in lowered]
    if missing:
        raise AssertionError(missing)
    for banned in ("probability", "readiness", "\"score\"", "access_token"):
        if banned in lowered:
            raise AssertionError(banned)
    for table in ("plans", "season_state"):
        if f"on public.{table}" in lowered:
            raise AssertionError(table)
    names = sorted(path.name for path in MIGRATIONS.glob("*.sql"))
    if "004_anything.sql" in names or "023_teams.sql" not in names:
        raise AssertionError(names)
    if any(name.startswith("004_") for name in names):
        raise AssertionError(names)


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
        ["psql", "-d", "postgres", "-X", "-tA", "-c", f"select 1 from pg_database where datname = '{DB}'"],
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

    pytest.skip("local database rio_teams_023 is not available")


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
        grant usage on schema auth to anon, authenticated, service_role;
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
        grant usage on schema public to authenticated, service_role;
        """
    )
    for path in sorted(MIGRATIONS.glob("*.sql")):
        _psql_file(path)
    _psql_file(MIGRATION)


def _psql_file(path: Path) -> None:
    completed = subprocess.run(
        ["psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-f", str(path)],
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(f"{path.name}\n{completed.stderr.strip() or completed.stdout}")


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
          ('{COACH}'), ('{ATHLETE}'), ('{SECOND}'), ('{OTHER}');
        set role postgres;
        insert into public.profiles (id, email, display_name, role) values
          ('{COACH}', 'coach-023@example.com', 'Coach', 'coach'),
          ('{ATHLETE}', 'athlete-023@example.com', 'Athlete', 'athlete'),
          ('{SECOND}', 'second-023@example.com', 'Second', 'athlete'),
          ('{OTHER}', 'other-023@example.com', 'Other', 'coach');
        reset role;
        insert into public.teams (id, coach_id, coach_adult_confirmed_at) values
          ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', '{COACH}', now());
        insert into public.team_members (team_id, athlete_id, adult_confirmed_at) values
          ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', '{ATHLETE}', now());
        insert into public.plans (
          user_id, "current_time", start_date, goal_time, goal_date, plan, marks, actuals
        ) values (
          '{ATHLETE}',
          'marker-current-time',
          '2026-01-04',
          'marker-goal-time',
          '2026-06-01',
          '{{"ontology_version":"v0.1","activities":[{{"id":"act-strava","name":"Imported run","source":"strava"}}],"sessions":[{{"week_number":1,"day_of_week":"Tuesday","date":"2026-01-06","template_id":"se_400_r90_x6","reason_codes":["speed_endurance"],"target_outcome":"goal pace","laps":[{{"secret":"not-for-coach"}}]}},{{"week_number":2,"day_of_week":"Thursday","date":"2026-01-15","template_id":"aer_5000_r0_x1","reason_codes":["easy"],"target_outcome":"easy"}}]}}'::jsonb,
          '{{"1":"not_hitting","2":"on_track"}}'::jsonb,
          '{{"2026-01-06":{{"template_id":"se_400_r90_x6","numbers":[70,71],"mark":"not_hitting","intervals":"act-strava"}},"2026-01-15":{{"template_id":"aer_5000_r0_x1","numbers":[1800],"mark":"on_track","text":"box-text"}},"2026-01-16":{{"template_id":"spd_200_r180_x4","numbers":[30],"mark":"smashing","intervals":"act-manual"}}}}'::jsonb
        );
        insert into public.results (user_id, logged_on, template_id, payload) values
          ('{ATHLETE}', '2026-01-06', 'se_400_r90_x6', '{{"numbers":[81],"mark":"smashing","intervals":"act-strava"}}'::jsonb),
          ('{ATHLETE}', '2026-01-20', 'rr_800_r0_x1', '{{"numbers":[42],"mark":"on_track"}}'::jsonb);
        insert into public.season_state (
          user_id, "current_time", start_date, goal_time, goal_date, workout_notes
        ) values (
          '{ATHLETE}', 'marker-current-time', '2026-01-04', 'marker-goal-time', '2026-06-01',
          '{{"2026-01-06":"season-note-marker"}}'::jsonb
        );
        insert into public.strava_activities (user_id, activity_id) values ('{ATHLETE}', 'act-strava');
        insert into public.strava_tokens (user_id) values ('{ATHLETE}');
        insert into public.manual_activities (user_id, activity_id, ontology_version, start_local)
        values ('{ATHLETE}', 'act-manual', 'v0.1', '2026-01-16');
        """
    )


def _as(uid: str) -> str:
    return f"set rio.test_uid to '{uid}';\n"


def test_coach_reads_active_members_and_open_scopes_only() -> None:
    _skip_without_database()
    _reset_and_apply()
    _install_auth_uid()
    _load_fixture()

    share = _psql(
        f"""
        select share::text
        from public.team_members
        where athlete_id = '{ATHLETE}';
        """
    )
    if json.loads(share) != {"plan": True, "results": True, "health": False}:
        raise AssertionError(share)

    confirmed = _psql(
        f"""
        select (adult_confirmed_at is not null)::text
        from public.team_members
        where athlete_id = '{ATHLETE}';
        """
    )
    if confirmed != "true":
        raise AssertionError(confirmed)

    gates = _psql(
        _as(COACH)
        + f"""
        select concat_ws('|',
          public.coach_can_read('{ATHLETE}', 'plan')::text,
          public.coach_can_read('{ATHLETE}', 'results')::text,
          public.coach_can_read('{ATHLETE}', 'health')::text,
          public.coach_can_read('{ATHLETE}', 'strava')::text,
          public.coach_can_write('{ATHLETE}')::text,
          (public.coach_read_health('{ATHLETE}') is null)::text,
          public.coach_can_read('{SECOND}', 'plan')::text,
          public.coach_can_write('{COACH}')::text
        );
        """
    )
    if gates != "true|true|false|false|true|true|false|false":
        raise AssertionError(gates)

    plan = json.loads(
        _psql(_as(COACH) + f"select public.coach_read_plan('{ATHLETE}')::text;")
    )
    if plan != [
        {
            "ontology_version": "v0.1",
            "sessions": [
                {
                    "date": "2026-01-06",
                    "weekday": "Tuesday",
                    "template_id": "se_400_r90_x6",
                    "reason_codes": ["speed_endurance"],
                    "target_outcome": "goal pace",
                },
                {
                    "date": "2026-01-15",
                    "weekday": "Thursday",
                    "template_id": "aer_5000_r0_x1",
                    "reason_codes": ["easy"],
                    "target_outcome": "easy",
                },
            ],
        }
    ]:
        raise AssertionError(plan)

    results = json.loads(
        _psql(_as(COACH) + f"select public.coach_read_results('{ATHLETE}')::text;")
    )
    typed = {(row["date"], tuple(row["numbers"]), row["mark"]) for row in results["typed_results"]}
    if typed != {
        ("2026-01-15", (1800,), "on_track"),
        ("2026-01-16", (30,), "smashing"),
        ("2026-01-20", (42,), "on_track"),
    }:
        raise AssertionError(results)
    weeks = {(row["week"], row["mark"]) for row in results["week_marks"]}
    if weeks != {("2", "on_track")}:
        raise AssertionError(results)
    blob = json.dumps(plan) + json.dumps(results)
    for banned in (
        "act-strava",
        "act-manual",
        "Imported run",
        "not-for-coach",
        "box-text",
        "marker-goal-time",
        "marker-current-time",
        "season-note-marker",
        "athlete-023@example.com",
        "not_hitting",
    ):
        if banned in blob:
            raise AssertionError(banned)

    member = json.loads(
        _psql(_as(COACH) + f"select public.coach_read_member('{ATHLETE}')::text;")
    )
    if member["display_name"] != "Athlete" or member["athlete_id"] != ATHLETE:
        raise AssertionError(member)
    if "email" in member:
        raise AssertionError(member)

    _psql(
        f"""
        update public.team_members
        set share = '{{"plan": false, "results": true, "health": false}}'::jsonb
        where athlete_id = '{ATHLETE}';
        """
    )
    off = _psql(
        _as(COACH)
        + f"""
        select concat_ws('|',
          (public.coach_read_plan('{ATHLETE}') is null)::text,
          (public.coach_read_results('{ATHLETE}') is null)::text,
          public.coach_can_write('{ATHLETE}')::text
        );
        """
    )
    if off != "true|false|true":
        raise AssertionError(off)

    _psql(
        f"""
        update public.team_members
        set share = '{{"plan": true, "results": false, "health": true}}'::jsonb
        where athlete_id = '{ATHLETE}';
        """
    )
    health = json.loads(
        _psql(_as(COACH) + f"select public.coach_read_health('{ATHLETE}')::text;")
    )
    if health != {
        "heart_rate": None,
        "injury_areas": [],
        "injury_completions": [],
        "sore_spots": [],
    }:
        raise AssertionError(health)
    results_off = _psql(
        _as(COACH) + f"select (public.coach_read_results('{ATHLETE}') is null)::text;"
    )
    if results_off != "true":
        raise AssertionError(results_off)

    _psql(
        f"""
        update public.team_members
        set status = 'removed', removed_at = now()
        where athlete_id = '{ATHLETE}';
        """
    )
    removed = _psql(
        _as(COACH)
        + f"""
        select concat_ws('|',
          (public.coach_read_plan('{ATHLETE}') is null)::text,
          (public.coach_read_results('{ATHLETE}') is null)::text,
          (public.coach_read_health('{ATHLETE}') is null)::text,
          (public.coach_read_member('{ATHLETE}') is null)::text,
          public.coach_can_read('{ATHLETE}', 'plan')::text,
          public.coach_can_write('{ATHLETE}')::text
        );
        """
    )
    if removed != "true|true|true|true|false|false":
        raise AssertionError(removed)

    other = _psql(
        _as(OTHER)
        + f"select (public.coach_read_member('{ATHLETE}') is null)::text;"
    )
    if other != "true":
        raise AssertionError(other)

    athlete_caller = _psql(
        _as(ATHLETE)
        + f"select public.coach_can_read('{ATHLETE}', 'plan')::text;"
    )
    if athlete_caller != "false":
        raise AssertionError(athlete_caller)

    _psql_file(MIGRATION)
    still = _psql(
        f"select status from public.team_members where athlete_id = '{ATHLETE}';"
    )
    if still != "removed":
        raise AssertionError(still)


def test_catalog_has_rls_and_no_coach_policy_on_athlete_tables() -> None:
    _skip_without_database()
    _reset_and_apply()
    flags = _psql(
        """
        select string_agg(relname || ':' || relrowsecurity::text, ',' order by relname)
        from pg_class
        where relnamespace = 'public'::regnamespace
          and relname in ('teams', 'team_members', 'team_invites', 'team_consent_log', 'team_join_attempts');
        """
    )
    if flags != "team_consent_log:true,team_invites:true,team_join_attempts:true,team_members:true,teams:true":
        raise AssertionError(flags)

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
            and rel.relname in ('teams', 'team_members', 'team_invites', 'team_consent_log', 'team_join_attempts')
        ) rows;
        """
    )
    if anon != "team_consent_log:false,team_invites:false,team_join_attempts:false,team_members:false,teams:false":
        raise AssertionError(anon)

    execute = _psql(
        """
        select string_agg(sig || ':' || has_function_privilege('anon', sig, 'EXECUTE')::text, ',' order by sig)
        from (values
          ('public.coach_can_read(uuid,text)'),
          ('public.coach_can_write(uuid)'),
          ('public.coach_read_plan(uuid)'),
          ('public.coach_read_results(uuid)'),
          ('public.coach_read_health(uuid)'),
          ('public.join_team(text,boolean)'),
          ('public.issue_team_invite(uuid,text)')
        ) as rows(sig);
        """
    )
    if "true" in execute:
        raise AssertionError(execute)

    helper = _psql(
        "select has_function_privilege('authenticated', 'public.coach_active_link(uuid)', 'EXECUTE')::text;"
    )
    if helper != "false":
        raise AssertionError(helper)

    inserts = _psql(
        """
        select has_table_privilege('authenticated', 'public.team_members', 'INSERT')::text
          || '|' || has_table_privilege('authenticated', 'public.team_invites', 'INSERT')::text
          || '|' || has_table_privilege('authenticated', 'public.team_consent_log', 'INSERT')::text
          || '|' || has_table_privilege('authenticated', 'public.team_join_attempts', 'INSERT')::text;
        """
    )
    if inserts != "false|false|false|false":
        raise AssertionError(inserts)

    definers = _psql(
        """
        select string_agg(proname, ',' order by proname)
        from pg_proc p
        join pg_namespace n on n.oid = p.pronamespace
        where n.nspname = 'public'
          and p.proname in (
            'coach_can_read', 'coach_can_write', 'coach_read_plan',
            'coach_read_results', 'coach_read_health', 'coach_read_member'
          )
          and p.prosecdef;
        """
    )
    if definers != "coach_can_read,coach_can_write,coach_read_health,coach_read_member,coach_read_plan,coach_read_results":
        raise AssertionError(definers)

    policies = _psql(
        """
        select coalesce(string_agg(tablename || ':' || policyname, ',' order by tablename, policyname), '')
        from pg_policies
        where schemaname = 'public'
          and tablename in (
            'plans', 'season_state', 'results', 'strava_tokens', 'strava_activities',
            'strava_oauth', 'run_hr_streams', 'heart_rate', 'injury_areas',
            'injury_completions', 'sore_spots', 'bike_sessions', 'manual_activities'
          )
          and (
            policyname not in (
              'plans_own', 'season_state_own', 'results_own', 'strava_activities_own',
              'run_hr_streams_own', 'heart_rate_own', 'injury_areas_own',
              'injury_completions_own', 'sore_spots_own', 'bike_sessions_own',
              'manual_activities_own'
            )
            or coalesce(qual, '') ilike '%team_members%'
            or coalesce(with_check, '') ilike '%coach%'
          );
        """
    )
    if policies != "":
        raise AssertionError(policies)

    bodies = _psql(
        """
        select string_agg(proname, ',' order by proname)
        from pg_proc p
        join pg_namespace n on n.oid = p.pronamespace
        where n.nspname = 'public'
          and p.proname like 'coach_read%'
          and (
            pg_get_functiondef(p.oid) ilike '%strava_tokens%'
            or pg_get_functiondef(p.oid) ilike '%strava_oauth%'
            or pg_get_functiondef(p.oid) ilike '%access_token%'
            or pg_get_functiondef(p.oid) ilike '%season_state%'
            or pg_get_functiondef(p.oid) ilike '%manual_activities%'
            or pg_get_functiondef(p.oid) ilike '%bike_sessions%'
          );
        """
    )
    if bodies:
        raise AssertionError(bodies)


def test_invite_is_one_hashed_code_for_14_days_and_join_needs_an_adult() -> None:
    _skip_without_database()
    _reset_and_apply()
    _install_auth_uid()
    _psql(
        f"""
        insert into auth.users (id) values
          ('{COACH}'), ('{ATHLETE}'), ('{SECOND}');
        set role postgres;
        insert into public.profiles (id, email, display_name, role) values
          ('{COACH}', 'coach-023@example.com', 'Coach', 'coach'),
          ('{ATHLETE}', 'athlete-023@example.com', 'Athlete', 'athlete'),
          ('{SECOND}', 'second-023@example.com', 'Second', 'athlete');
        reset role;
        insert into public.teams (id, coach_id, coach_adult_confirmed_at) values
          ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', '{COACH}', now());
        """
    )
    expires = _psql(
        _as(COACH)
        + f"select public.issue_team_invite('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', '{CODE}');"
    )
    if not expires:
        raise AssertionError(expires)
    stored = _psql(
        """
        select code_hash || '|' || (expires_at = created_at + interval '14 days')::text
          || '|' || (consumed_at is null)::text
        from public.team_invites;
        """
    )
    digest = hashlib.sha256(CODE.encode()).hexdigest()
    if stored != f"{digest}|true|true":
        raise AssertionError(stored)
    leaked = _psql(
        f"""
        select count(*)::text from public.team_invites where code_hash = '{CODE}'
        union all
        select count(*)::text from public.team_consent_log
        where coalesce(share::text, '') like '%{CODE}%'
           or reason_code like '%{CODE}%';
        """
    )
    if leaked != "0\n0":
        raise AssertionError(leaked)

    _psql(
        _as(COACH)
        + f"select public.issue_team_invite('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', '{CODE_NEXT}');"
    )
    live = _psql(
        """
        select count(*)::text || '|' || count(*) filter (where consumed_at is null)::text
        from public.team_invites;
        """
    )
    if live != "2|1":
        raise AssertionError(live)

    short = _psql_fails(
        _as(COACH)
        + "select public.issue_team_invite('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', 'SHORT');"
    )
    if "invite code is not 8 characters" not in short or "SHORT" in short:
        raise AssertionError(short)

    missed = _psql(
        _as(SECOND)
        + """
        select public.join_team('NOPECODE', true)::text;
        """
    )
    if missed != "":
        raise AssertionError(missed)
    young = _psql(
        _as(SECOND)
        + f"select public.join_team('{CODE_NEXT}', false)::text;"
    )
    if young != "":
        raise AssertionError(young)
    joined = _psql(
        _as(SECOND)
        + f"select public.join_team('{CODE_NEXT}', true)::text;"
    )
    if joined != "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa":
        raise AssertionError(joined)
    again = _psql(
        _as(ATHLETE)
        + f"select public.join_team('{CODE_NEXT}', true)::text;"
    )
    if again != joined:
        raise AssertionError(again)
    row = _psql(
        f"""
        select (adult_confirmed_at is not null)::text || '|' || share::text || '|' || status
        from public.team_members
        where athlete_id = '{SECOND}';
        """
    )
    flag, share, status = row.split("|", 2)
    if flag != "true" or status != "active" or json.loads(share) != {
        "plan": True,
        "results": True,
        "health": False,
    }:
        raise AssertionError(row)
    reasons = _psql(
        f"""
        select string_agg(reason_code, ',' order by reason_code)
        from public.team_consent_log
        where user_id = '{SECOND}';
        """
    )
    if reasons != "team_adult_confirmed,team_member_joined":
        raise AssertionError(reasons)
    attempts = _psql(
        f"""
        select string_agg(reason_code, ',' order by created_at, reason_code)
        from public.team_join_attempts
        where user_id = '{SECOND}';
        """
    )
    if attempts != "team_join_rejected,team_adult_required,team_join_accepted":
        raise AssertionError(attempts)
    coach_join = _psql(
        _as(COACH)
        + f"select public.join_team('{CODE_NEXT}', true)::text;"
    )
    if coach_join != "":
        raise AssertionError(coach_join)
    coach_member = _psql(
        f"select count(*)::text from public.team_members where athlete_id = '{COACH}';"
    )
    if coach_member != "0":
        raise AssertionError(coach_member)


def test_authenticated_coach_cannot_select_plans_or_change_share() -> None:
    _skip_without_database()
    _reset_and_apply()
    _install_auth_uid()
    _load_fixture()
    _psql("grant authenticated to current_user;")
    _psql(
        f"""
        set rio.test_uid to '{COACH}';
        set role authenticated;
        do $$
        declare
          label text;
          n bigint;
        begin
          foreach label in array array[
            'plans', 'season_state', 'strava_activities', 'manual_activities', 'run_hr_streams'
          ]
          loop
            execute format('select count(*) from public.%I', label) into n;
            if n <> 0 then
              raise exception '% visible %', label, n;
            end if;
          end loop;
          begin
            execute 'select count(*) from public.strava_tokens' into n;
            if n <> 0 then
              raise exception 'strava_tokens visible %', n;
            end if;
          exception
            when insufficient_privilege then
              null;
          end;
        end $$;
        reset role;
        """
    )

    denied = _psql_fails(
        f"""
        select set_config('rio.test_uid', '{COACH}', false);
        set role authenticated;
        update public.team_members
        set share = '{{"plan": true, "results": true, "health": true}}'::jsonb
        where athlete_id = '{ATHLETE}';
        """
    )
    if "not allowed" not in denied:
        raise AssertionError(denied)
    _psql("reset role;")

    _psql(
        f"""
        select set_config('rio.test_uid', '{ATHLETE}', false);
        set role authenticated;
        update public.team_members
        set share = '{{"plan": true, "results": true, "health": true}}'::jsonb
        where athlete_id = '{ATHLETE}';
        reset role;
        """
    )
    turned = _psql(
        f"select (share -> 'health')::text from public.team_members where athlete_id = '{ATHLETE}';"
    )
    if turned != "true":
        raise AssertionError(turned)
    logged = _psql(
        f"""
        select count(*)::text from public.team_consent_log
        where user_id = '{ATHLETE}' and reason_code = 'team_share_set';
        """
    )
    if logged != "1":
        raise AssertionError(logged)

    removed = _psql(
        f"""
        select set_config('rio.test_uid', '{COACH}', false);
        set role authenticated;
        update public.team_members
        set status = 'removed'
        where athlete_id = '{ATHLETE}';
        reset role;
        select status || '|' || (removed_at is not null)::text
        from public.team_members
        where athlete_id = '{ATHLETE}';
        """
    )
    if removed.splitlines()[-1] != "removed|true":
        raise AssertionError(removed)

    _psql("reset role; revoke authenticated from current_user;")
