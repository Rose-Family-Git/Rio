# test_support.py — a support log stays on the signed-in athlete.

"""No network. No production Supabase. Sets, reps or seconds, and load are per exercise.
Own-row policies are applied on Postgres when psql can open a local database.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.ledger import SUPPORT_REASON
from engines.pace_config import ONTOLOGY_VERSION as PACE_VERSION
from ui.accounts import create_account, last_key
from ui.cloud_session import new_hosted_sid
from ui.cloud_store import CloudAuthError, MemoryDirectory

ORIGIN = "http://localhost:3000"
MIGRATION = ROOT / "supabase" / "migrations" / "027_support_sessions.sql"
DB_NAME = "rio_support_027_test"
USER_A = "00000000-0000-4000-8000-0000000000a1"
USER_B = "00000000-0000-4000-8000-0000000000b2"
LOG = {
    "part": "strength",
    "items": [{"id": "gm-clamshell"}, {"id": "ac-iso"}],
    "result": [
        {"id": "gm-clamshell", "sets": 3, "reps": 12, "load": 0},
        {"id": "ac-iso", "sets": 3, "seconds": 30, "load": 12.5},
    ],
}


def _client(directory=None, accounts: Path | None = None) -> TestClient:
    app = create_app(directory=directory, accounts=accounts, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign_up(directory: MemoryDirectory, email: str = "ada@example.com") -> TestClient:
    directory.sign_up(email, "correct-horse", "Ada")
    client = _client(directory)
    response = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def test_migration_027_scopes_support_rows_to_auth_uid() -> None:
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)):
        raise AssertionError(names)
    if 27 not in numbers or 4 in numbers:
        raise AssertionError(names)
    if not MIGRATION.is_file():
        raise AssertionError("027_support_sessions.sql is missing")
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    if "information_schema.statistics" in sql:
        raise AssertionError("verification must not use information_schema.statistics")
    for needle in (
        "create table if not exists public.support_sessions",
        "user_id uuid not null references public.profiles (id) on delete cascade",
        "day date not null",
        "part text not null",
        "items jsonb not null",
        "result jsonb not null",
        "created_at timestamptz not null default now()",
        "primary key (user_id, day, part)",
        "pace_support_domain",
        "rio/v0.3",
        "enable row level security",
        "revoke all on table public.support_sessions from public",
        "revoke all on table public.support_sessions from anon",
        "grant select, insert, update, delete on table public.support_sessions to authenticated",
        "grant all on table public.support_sessions to service_role",
    ):
        if needle not in sql:
            raise AssertionError(needle)
    if sql.count("auth.uid() = user_id") < 2:
        raise AssertionError("support sessions need using and with check on auth.uid()")
    if "to anon" in sql.split("revoke all on table public.support_sessions from anon", 1)[-1]:
        raise AssertionError("anon is granted the table")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "027_support_sessions.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("the migration note is missing")
    if "023` through `026` stay reserved" not in readme and "023 through 026 stay reserved" not in readme:
        raise AssertionError("023 through 026 stay reserved")
    source = (ROOT / "api" / "support_store.py").read_text(encoding="utf-8")
    routes = (ROOT / "api" / "support_routes.py").read_text(encoding="utf-8")
    for banned in ("engines.progress", "engines.explain", "openai", "anthropic"):
        if banned in source or banned in routes:
            raise AssertionError(banned)


def test_sets_reps_or_seconds_and_load_stay_on_one_athlete() -> None:
    directory = MemoryDirectory()
    anonymous = _client(directory)
    if anonymous.get("/support").status_code != 401:
        raise AssertionError(anonymous.get("/support").text)
    ada = _sign_up(directory)
    opened = ada.get("/support")
    if opened.status_code != 200 or opened.json()["sessions"] != []:
        raise AssertionError(opened.text)
    today = opened.json()["today"]
    saved = ada.post("/support", json=LOG)
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    body = saved.json()
    if body["today"] != today or len(body["sessions"]) != 1:
        raise AssertionError(saved.text)
    row = body["sessions"][0]
    if row["day"] != today or row["part"] != "strength":
        raise AssertionError(row)
    if row["items"] != [{"id": "gm-clamshell"}, {"id": "ac-iso"}]:
        raise AssertionError(row)
    if row["result"] != LOG["result"]:
        raise AssertionError(row)
    if row["reason_code"] != SUPPORT_REASON or row["ontology_version"] != PACE_VERSION:
        raise AssertionError(row)
    if not row.get("created_at"):
        raise AssertionError(row)
    for exercise in row["result"]:
        if "sets" not in exercise or "load" not in exercise:
            raise AssertionError(exercise)
        if ("reps" in exercise) == ("seconds" in exercise):
            raise AssertionError(exercise)
    replaced = ada.post(
        "/support",
        json={
            "part": "strength",
            "items": [{"id": "gm-clamshell"}],
            "result": [{"id": "gm-clamshell", "sets": 4, "reps": 8, "load": 5}],
        },
    )
    if replaced.status_code != 200 or len(replaced.json()["sessions"]) != 1:
        raise AssertionError(replaced.text)
    again = replaced.json()["sessions"][0]
    if again["result"] != [{"id": "gm-clamshell", "sets": 4, "reps": 8, "load": 5}]:
        raise AssertionError(again)
    if again["created_at"] != row["created_at"]:
        raise AssertionError(again)
    other = ada.post(
        "/support",
        json={
            "day": "2026-11-02",
            "part": "plyo",
            "items": ["ac-iso"],
            "result": [{"id": "ac-iso", "sets": 2, "seconds": 20, "load": 0}],
        },
    )
    if other.status_code != 200 or len(other.json()["sessions"]) != 2:
        raise AssertionError(other.text)
    one_day = ada.get("/support", params={"day": "2026-11-02"})
    if one_day.status_code != 200 or [item["part"] for item in one_day.json()["sessions"]] != ["plyo"]:
        raise AssertionError(one_day.text)
    if one_day.json()["sessions"][0]["result"][0]["seconds"] != 20:
        raise AssertionError(one_day.text)
    bob = _sign_up(directory, "bob@example.com")
    if bob.get("/support").json()["sessions"] != []:
        raise AssertionError(bob.get("/support").text)
    if len(ada.get("/support").json()["sessions"]) != 2:
        raise AssertionError(ada.get("/support").text)


def test_a_log_refuses_a_bad_exercise_and_a_score() -> None:
    directory = MemoryDirectory()
    ada = _sign_up(directory)
    both = {
        "part": "strength",
        "items": [{"id": "gm-clamshell"}],
        "result": [{"id": "gm-clamshell", "sets": 3, "reps": 12, "seconds": 30, "load": 0}],
    }
    refused = ada.post("/support", json=both)
    if refused.status_code != 400 or "reps or seconds" not in refused.json()["detail"]:
        raise AssertionError(refused.text)
    neither = {
        "part": "strength",
        "items": [{"id": "gm-clamshell"}],
        "result": [{"id": "gm-clamshell", "sets": 3, "load": 0}],
    }
    missing_mode = ada.post("/support", json=neither)
    if missing_mode.status_code != 400:
        raise AssertionError(missing_mode.text)
    no_load = ada.post(
        "/support",
        json={"part": "strength", "items": [{"id": "gm-clamshell"}], "result": [{"id": "gm-clamshell", "sets": 3, "reps": 12}]},
    )
    if no_load.status_code != 400 or "load" not in no_load.json()["detail"]:
        raise AssertionError(no_load.text)
    no_sets = ada.post(
        "/support",
        json={"part": "strength", "items": [{"id": "gm-clamshell"}], "result": [{"id": "gm-clamshell", "reps": 12, "load": 0}]},
    )
    if no_sets.status_code != 400:
        raise AssertionError(no_sets.text)
    mismatch = ada.post(
        "/support",
        json={"part": "strength", "items": [{"id": "gm-clamshell"}], "result": [{"id": "ac-iso", "sets": 1, "reps": 1, "load": 0}]},
    )
    if mismatch.status_code != 400:
        raise AssertionError(mismatch.text)
    duplicate = ada.post(
        "/support",
        json={
            "part": "strength",
            "items": [{"id": "gm-clamshell"}, {"id": "gm-clamshell"}],
            "result": [
                {"id": "gm-clamshell", "sets": 1, "reps": 1, "load": 0},
                {"id": "gm-clamshell", "sets": 1, "reps": 1, "load": 0},
            ],
        },
    )
    if duplicate.status_code != 400:
        raise AssertionError(duplicate.text)
    scored = ada.post("/support", json={**LOG, "score": 1})
    if scored.status_code != 400:
        raise AssertionError(scored.text)
    probable = ada.post(
        "/support",
        json={
            "part": "strength",
            "items": [{"id": "gm-clamshell"}],
            "result": [{"id": "gm-clamshell", "sets": 1, "reps": 1, "load": 0, "probability": 0.2}],
        },
    )
    if probable.status_code != 400:
        raise AssertionError(probable.text)
    ready = ada.post("/support", json={**LOG, "readiness": 1})
    if ready.status_code != 400:
        raise AssertionError(ready.text)
    bad_part = ada.post("/support", json={**LOG, "part": "Strength"})
    if bad_part.status_code != 400:
        raise AssertionError(bad_part.text)
    bad_day = ada.get("/support", params={"day": "2026-13-40"})
    if bad_day.status_code != 400:
        raise AssertionError(bad_day.text)
    if ada.get("/support").json()["sessions"] != []:
        raise AssertionError("a refused log was stored")


def test_a_local_plan_key_stays_last(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    email, seal = create_account(path, "local@example.com", "correct-horse", "Local")
    client = _client(None, accounts=path)
    signed = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    generated = client.post(
        "/seasons",
        json={
            "current_time": "2:05.0",
            "start_date": "2026-04-19",
            "goal_time": "1:55.0",
            "goal_date": "2027-03-19",
        },
    )
    if generated.status_code != 200:
        raise AssertionError(generated.text)
    before = last_key(path, email, seal)
    if not isinstance(before, str) or not before.startswith("rio.plan.v1"):
        raise AssertionError(before)
    marked = client.post("/support", json=LOG)
    if marked.status_code != 200 or marked.json()["sessions"][0]["result"] != LOG["result"]:
        raise AssertionError(marked.text)
    if last_key(path, email, seal) != before:
        raise AssertionError("the support record became the plan key")
    if client.get("/support").json()["sessions"][0]["part"] != "strength":
        raise AssertionError("the local support log was not saved")


class _Result:
    def __init__(self, data: list) -> None:
        self.data = data


class _Query:
    def __init__(self, table: "_Table", op: str, payload: dict | None = None) -> None:
        self.table = table
        self.op = op
        self.payload = payload
        self.filters: list[tuple[str, object]] = []

    def eq(self, key: str, value: object) -> "_Query":
        self.filters.append((key, value))
        return self

    def execute(self) -> _Result:
        if self.table.missing:
            raise self.table.missing
        if self.op == "select":
            return _Result([dict(row) for row in self.table.rows if self._match(row)])
        if self.op != "upsert":
            raise AssertionError(self.op)
        row = dict(self.payload or {})
        for existing in self.table.rows:
            if (existing.get("user_id"), existing.get("day"), existing.get("part")) == (
                row.get("user_id"),
                row.get("day"),
                row.get("part"),
            ):
                created = existing.get("created_at")
                existing.clear()
                existing.update(row)
                existing["created_at"] = created
                return _Result([dict(existing)])
        row["created_at"] = "2026-12-04T00:00:00Z"
        self.table.rows.append(row)
        return _Result([dict(row)])

    def _match(self, row: dict) -> bool:
        return all(row.get(key) == value for key, value in self.filters)


class _Table:
    def __init__(self, rows: list, missing: Exception | None = None) -> None:
        self.rows = rows
        self.missing = missing

    def select(self, _columns: str) -> _Query:
        return _Query(self, "select")

    def upsert(self, payload: dict, on_conflict: str = "") -> _Query:
        if on_conflict != "user_id,day,part":
            raise AssertionError(on_conflict)
        return _Query(self, "upsert", payload)


class _Missing(Exception):
    def __init__(self) -> None:
        super().__init__("Could not find the table 'public.support_sessions' in the schema cache")
        self.code = "PGRST205"


class _HostedClient:
    def __init__(self, rows: list, missing: Exception | None = None) -> None:
        self.table_impl = _Table(rows, missing)

    def table(self, name: str) -> _Table:
        if name != "support_sessions":
            raise AssertionError(name)
        if self.table_impl.missing:
            raise self.table_impl.missing
        return self.table_impl


class _HostedDirectory:
    """A signed-in directory with a primary key. It never opens a socket."""

    def __init__(self, rows: list | None = None, missing: Exception | None = None) -> None:
        self.rows = [] if rows is None else rows
        self.missing = missing
        self.sessions: dict[str, dict] = {}

    def sign_in(self, email: object, password: object) -> dict:
        if password != "correct-horse":
            raise CloudAuthError("Email or password does not match.")
        if email == "bob@example.com":
            token, user_id, name = "token-bob", "athlete-2", "Bob"
        else:
            token, user_id, name = "token-ada", "athlete-1", "Ada"
        return {
            "access_token": token,
            "refresh_token": "refresh-" + user_id,
            "user_id": user_id,
            "email": str(email),
            "display_name": name,
            "role": "athlete",
        }

    def save_hosted_session(self, record: object) -> str:
        sid = new_hosted_sid()
        self.sessions[sid] = dict(record) if isinstance(record, dict) else {}
        return sid

    def load_hosted_session(self, sid: object) -> dict | None:
        row = self.sessions.get(sid) if isinstance(sid, str) else None
        return dict(row) if isinstance(row, dict) else None

    def user_id(self, access_token: object) -> str:
        if access_token == "token-ada":
            return "athlete-1"
        if access_token == "token-bob":
            return "athlete-2"
        raise CloudAuthError("Sign in again.")

    def load_bundle(self, access_token: object) -> dict:
        self.user_id(access_token)
        return {"profile": {"timezone": "America/Los_Angeles"}}

    def _user_client(self, token: object):
        self.user_id(token)
        return _HostedClient(self.rows, self.missing)

    def _token_user(self, _client, access_token: str) -> str:
        return self.user_id(access_token)


def _hosted_client(directory: _HostedDirectory, email: str) -> TestClient:
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if signed.status_code != 200 or signed.json().get("kind") != "hosted":
        raise AssertionError(signed.text)
    return client


def test_hosted_rows_stay_with_their_athlete_and_a_missing_table_reads_empty() -> None:
    directory = _HostedDirectory()
    ada = _hosted_client(directory, "ada@example.com")
    saved = ada.post("/support", json={**LOG, "day": "2026-12-04"})
    if saved.status_code != 200 or len(saved.json()["sessions"]) != 1:
        raise AssertionError(saved.text)
    logged = saved.json()["sessions"][0]["result"]
    if logged != LOG["result"]:
        raise AssertionError(logged)
    if len(directory.rows) != 1 or directory.rows[0]["user_id"] != "athlete-1":
        raise AssertionError(directory.rows)
    stored = directory.rows[0]["result"]
    if stored["reason_code"] != SUPPORT_REASON or stored["ontology_version"] != PACE_VERSION:
        raise AssertionError(stored)
    if stored["exercises"][0]["reps"] != 12 or stored["exercises"][1]["seconds"] != 30:
        raise AssertionError(stored)
    if stored["exercises"][0]["load"] != 0 or stored["exercises"][1]["load"] != 12.5:
        raise AssertionError(stored)
    created = directory.rows[0]["created_at"]
    again = ada.post(
        "/support",
        json={
            "day": "2026-12-04",
            "part": "strength",
            "items": [{"id": "gm-clamshell"}],
            "result": [{"id": "gm-clamshell", "sets": 5, "reps": 6, "load": 10}],
        },
    )
    if again.status_code != 200 or len(directory.rows) != 1:
        raise AssertionError(again.text)
    if directory.rows[0]["created_at"] != created:
        raise AssertionError(directory.rows)
    if again.json()["sessions"][0]["result"][0]["sets"] != 5:
        raise AssertionError(again.text)
    bob = _hosted_client(directory, "bob@example.com")
    if bob.get("/support").json()["sessions"] != []:
        raise AssertionError(bob.get("/support").text)
    bob.post(
        "/support",
        json={
            "day": "2026-12-04",
            "part": "strength",
            "items": [{"id": "lb-dead-bug"}],
            "result": [{"id": "lb-dead-bug", "sets": 1, "reps": 5, "load": 0}],
        },
    )
    if len(directory.rows) != 2:
        raise AssertionError(directory.rows)
    ada_rows = ada.get("/support").json()["sessions"]
    if len(ada_rows) != 1 or ada_rows[0]["result"][0]["id"] != "gm-clamshell":
        raise AssertionError(ada_rows)
    bob_rows = bob.get("/support").json()["sessions"]
    if len(bob_rows) != 1 or bob_rows[0]["result"][0]["id"] != "lb-dead-bug":
        raise AssertionError(bob_rows)

    missing = _HostedDirectory(missing=_Missing())
    client = _hosted_client(missing, "ada@example.com")
    empty = client.get("/support")
    if empty.status_code != 200 or empty.json()["sessions"] != []:
        raise AssertionError(empty.text)
    refused = client.post("/support", json=LOG)
    if refused.status_code != 503 or "027" not in refused.json()["detail"]:
        raise AssertionError(refused.text)

    down = _HostedDirectory(missing=RuntimeError("connection timed out"))
    blocked = _hosted_client(down, "ada@example.com")
    failed = blocked.get("/support")
    if failed.status_code != 503 or "sessions" in failed.json():
        raise AssertionError(failed.text)


def _psql_prefix() -> list[str] | None:
    psql = shutil.which("psql")
    if psql is None:
        return None
    probe = subprocess.run(
        [psql, "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", "select 1"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0:
        return None
    return [psql]


def _psql(prefix: list[str], database: str, sql: str) -> str:
    result = subprocess.run(
        prefix + ["-d", database, "-v", "ON_ERROR_STOP=1", "-At", "-f", "-"],
        input=sql,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr.strip() or result.stdout)
    return result.stdout.strip()


def _data_lines(text: str) -> list[str]:
    tags = {"ALTER", "CREATE", "DELETE", "DO", "DROP", "GRANT", "INSERT", "REVOKE", "SET", "UPDATE"}
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.split(" ", 1)[0] in tags:
            continue
        kept.append(stripped)
    return kept


def _as_user(prefix: list[str], user: str, sql: str) -> str:
    text = _psql(
        prefix,
        DB_NAME,
        "set role authenticated;\n"
        + "select set_config('request.jwt.claim.sub', '%s', false);\n" % user
        + sql,
    )
    lines = _data_lines(text)
    if not lines or lines[0] != user:
        raise AssertionError(text)
    return "\n".join(lines[1:])


def _expect_fail(prefix: list[str], sql: str, needle: str) -> None:
    result = subprocess.run(
        prefix + ["-d", DB_NAME, "-v", "ON_ERROR_STOP=1", "-f", "-"],
        input=sql,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        raise AssertionError(sql)
    if needle not in (result.stderr + result.stdout).lower():
        raise AssertionError(result.stderr.strip() or result.stdout)


def test_migration_027_own_rows_rls_on_postgres() -> None:
    """Authenticated reads and writes stop at auth.uid(). anon has no grant."""
    prefix = _psql_prefix()
    if prefix is None:
        if os.environ.get("RIO_REQUIRE_PG") == "1":
            raise AssertionError("postgres is required for the own-rows check")
        return
    _psql(prefix, "postgres", "drop database if exists " + DB_NAME + " with (force)")
    _psql(prefix, "postgres", "create database " + DB_NAME)
    try:
        _apply_support(prefix)
    finally:
        _psql(prefix, "postgres", "drop database if exists " + DB_NAME + " with (force)")


def _apply_support(prefix: list[str]) -> None:
    setup = """
    create schema if not exists auth;
    create or replace function auth.uid() returns uuid
    language sql stable
    as $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
    do $$ begin create role anon nologin; exception when duplicate_object then null; end $$;
    do $$ begin create role authenticated nologin; exception when duplicate_object then null; end $$;
    do $$ begin create role service_role nologin; exception when duplicate_object then null; end $$;
    grant usage on schema auth to anon, authenticated, service_role;
    grant execute on function auth.uid() to anon, authenticated, service_role;
    grant usage on schema public to anon, authenticated, service_role;
    create table public.profiles (
      id uuid primary key,
      email text not null default '',
      display_name text not null default '',
      role text not null default 'athlete',
      created_at timestamptz not null default now()
    );
    """
    _psql(prefix, DB_NAME, setup)
    migration = MIGRATION.read_text(encoding="utf-8")
    _psql(prefix, DB_NAME, migration)
    _psql(prefix, DB_NAME, migration)
    if _psql(prefix, DB_NAME, "select count(*) from public.support_sessions") != "0":
        raise AssertionError("running the file wrote a row")
    if _psql(
        prefix,
        DB_NAME,
        "select relrowsecurity from pg_class where oid = 'public.support_sessions'::regclass",
    ) != "t":
        raise AssertionError("row level security is off")
    policy = _psql(
        prefix,
        DB_NAME,
        "select polname || ' ' || polcmd::text || ' ' || pg_get_expr(polqual, polrelid) || ' ' || "
        "pg_get_expr(polwithcheck, polrelid) from pg_policy "
        "where polrelid = 'public.support_sessions'::regclass",
    )
    if "support_sessions_own" not in policy or policy.count("auth.uid()") < 2 or policy.count("user_id") < 2:
        raise AssertionError(policy)
    for role, privilege, expected in (
        ("anon", "SELECT", "f"),
        ("anon", "INSERT", "f"),
        ("anon", "UPDATE", "f"),
        ("anon", "DELETE", "f"),
        ("public", "SELECT", "f"),
        ("authenticated", "SELECT", "t"),
        ("authenticated", "INSERT", "t"),
        ("authenticated", "UPDATE", "t"),
        ("authenticated", "DELETE", "t"),
        ("service_role", "INSERT", "t"),
    ):
        got = _psql(
            prefix,
            DB_NAME,
            "select has_table_privilege('%s', 'public.support_sessions', '%s')" % (role, privilege),
        )
        if got != expected:
            raise AssertionError((role, privilege, got))

    _psql(
        prefix,
        DB_NAME,
        "insert into public.profiles (id, email) values ('%s', 'a@example.com'), ('%s', 'b@example.com')"
        % (USER_A, USER_B),
    )
    _psql(
        prefix,
        DB_NAME,
        "insert into public.support_sessions (user_id, day, part, items, result) values "
        "('%s', '2026-12-04', 'strength', '[{\"id\":\"gm-clamshell\"}]'::jsonb, "
        "'{\"ontology_version\":\"rio/v0.3\",\"reason_code\":\"pace_support_domain\",\"exercises\":"
        "[{\"id\":\"gm-clamshell\",\"sets\":3,\"reps\":12,\"load\":0}]}'::jsonb), "
        "('%s', '2026-12-04', 'plyo', '[{\"id\":\"ac-iso\"}]'::jsonb, "
        "'{\"ontology_version\":\"rio/v0.3\",\"reason_code\":\"pace_support_domain\",\"exercises\":"
        "[{\"id\":\"ac-iso\",\"sets\":2,\"seconds\":30,\"load\":12.5}]}'::jsonb)"
        % (USER_A, USER_B),
    )
    _psql(prefix, DB_NAME, migration)
    if _psql(prefix, DB_NAME, "select count(*) from public.support_sessions") != "2":
        raise AssertionError("running the file again dropped a row")

    ada = _as_user(
        prefix,
        USER_A,
        "select part || ' ' || (result->'exercises'->0->>'sets') || ' ' || "
        "(result->'exercises'->0->>'reps') || ' ' || (result->'exercises'->0->>'load') "
        "from public.support_sessions order by part",
    )
    if ada != "strength 3 12 0":
        raise AssertionError(ada)
    if _as_user(prefix, USER_A, "select count(*) from public.support_sessions where part = 'plyo'") != "0":
        raise AssertionError("athlete A can read athlete B")
    bob = _as_user(
        prefix,
        USER_B,
        "select part || ' ' || (result->'exercises'->0->>'sets') || ' ' || "
        "(result->'exercises'->0->>'seconds') || ' ' || (result->'exercises'->0->>'load') "
        "from public.support_sessions",
    )
    if bob != "plyo 2 30 12.5":
        raise AssertionError(bob)

    _expect_fail(
        prefix,
        "set role authenticated;\n"
        "select set_config('request.jwt.claim.sub', '%s', false);\n" % USER_A
        + "insert into public.support_sessions (user_id, day, part, items, result) values "
        "('%s', '2026-12-05', 'strength', '[{\"id\":\"gm-clamshell\"}]'::jsonb, "
        "'{\"ontology_version\":\"rio/v0.3\",\"reason_code\":\"pace_support_domain\",\"exercises\":"
        "[{\"id\":\"gm-clamshell\",\"sets\":1,\"reps\":1,\"load\":0}]}'::jsonb);\n" % USER_B,
        "row-level security",
    )
    owned = _as_user(
        prefix,
        USER_A,
        "insert into public.support_sessions (user_id, day, part, items, result) values "
        "('%s', '2026-12-05', 'mobility', '[{\"id\":\"lb-dead-bug\"}]'::jsonb, "
        "'{\"ontology_version\":\"rio/v0.3\",\"reason_code\":\"pace_support_domain\",\"exercises\":"
        "[{\"id\":\"lb-dead-bug\",\"sets\":1,\"reps\":8,\"load\":0}]}'::jsonb);\n"
        "select count(*) from public.support_sessions;" % USER_A,
    )
    if owned != "2":
        raise AssertionError(owned)
    if _as_user(prefix, USER_B, "select count(*) from public.support_sessions") != "1":
        raise AssertionError("athlete B can see athlete A's new row")

    updated = _as_user(
        prefix,
        USER_A,
        "update public.support_sessions set part = 'stolen' where user_id = '%s';\n" % USER_B
        + "select count(*) from public.support_sessions where part = 'stolen';",
    )
    if updated != "0":
        raise AssertionError(updated)
    if _psql(prefix, DB_NAME, "select part from public.support_sessions where user_id = '%s'" % USER_B) != "plyo":
        raise AssertionError("athlete A rewrote athlete B")
    _as_user(prefix, USER_A, "delete from public.support_sessions where user_id = '%s';" % USER_B)
    if _psql(prefix, DB_NAME, "select count(*) from public.support_sessions where user_id = '%s'" % USER_B) != "1":
        raise AssertionError("athlete A deleted athlete B")

    _expect_fail(
        prefix,
        "set role anon;\nselect count(*) from public.support_sessions;",
        "permission denied",
    )
    _expect_fail(
        prefix,
        "insert into public.support_sessions (user_id, day, part, items, result) values "
        "('%s', '2026-12-06', 'strength', '{}'::jsonb, "
        "'{\"ontology_version\":\"rio/v0.3\",\"reason_code\":\"pace_support_domain\",\"exercises\":[]}'::jsonb);"
        % USER_A,
        "check",
    )

    _psql(prefix, DB_NAME, "delete from public.profiles where id = '%s'" % USER_A)
    if _psql(prefix, DB_NAME, "select count(*) from public.support_sessions where user_id = '%s'" % USER_A) != "0":
        raise AssertionError("profile delete left a support row")
    if _psql(prefix, DB_NAME, "select count(*) from public.support_sessions where user_id = '%s'" % USER_B) != "1":
        raise AssertionError("profile delete removed the other athlete")
