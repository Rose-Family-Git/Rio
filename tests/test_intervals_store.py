# test_intervals_store.py — sealed Intervals tokens stay on the server.

"""No network. The client is injected. Test values are the single letter x.

A prefs read, an oauth read, and an activity list do not carry a token.
A client error does not either. Strava is untouched.
A closed flag keeps /intervals/* missing. An open webhook without the secret is 401.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG, configured
from api.main import create_app
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    ENV_TOKEN_KEY,
    PREFS_KEYS,
    TABLE_ACTIVITIES,
    TABLE_CONNECTIONS,
    TABLE_OAUTH,
    IntervalsStoreError,
    activity_counts,
    connection_prefs,
    disconnect,
    get_oauth,
    list_activities,
    open_secret,
    put_activities,
    put_connection,
    put_oauth,
    seal_secret,
    server_tokens,
)

ACCESS = "x-access"
REFRESH = "x-refresh"
OWNER = "athlete-1"
OTHER = "athlete-2"
MIGRATION = ROOT / "supabase" / "migrations" / "043_intervals.sql"


class MemoryClient:
    """In-memory stand-in. It does not open a socket."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            TABLE_OAUTH: [],
            TABLE_CONNECTIONS: [],
            TABLE_ACTIVITIES: [],
        }

    def table(self, name: str) -> "_Query":
        return _Query(self, name)


class _Query:
    def __init__(self, client: MemoryClient, name: str) -> None:
        self.client = client
        self.name = name
        self.op = "select"
        self.payload: dict | None = None
        self.filters: list[tuple[str, object]] = []

    def select(self, _columns: str) -> "_Query":
        self.op = "select"
        return self

    def upsert(self, row: dict, **_kwargs) -> "_Query":
        self.op = "upsert"
        self.payload = row
        return self

    def delete(self) -> "_Query":
        self.op = "delete"
        return self

    def eq(self, key: str, value: object) -> "_Query":
        self.filters.append((key, value))
        return self

    def execute(self) -> SimpleNamespace:
        rows = self.client.tables.setdefault(self.name, [])
        if self.op == "upsert":
            row = dict(self.payload or {})
            rows[:] = [item for item in rows if not _same(self.name, item, row)]
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = [item for item in rows if _match(item, self.filters)]
        if self.op == "delete":
            self.client.tables[self.name] = [item for item in rows if not _match(item, self.filters)]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


def _same(table: str, item: dict, row: dict) -> bool:
    if table == TABLE_ACTIVITIES:
        return item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id")
    return item.get("user_id") == row.get("user_id")


def _match(item: dict, filters: list[tuple[str, object]]) -> bool:
    return all(item.get(key) == value for key, value in filters)


def _key(monkeypatch) -> None:
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")


def _clear_key(monkeypatch) -> None:
    monkeypatch.delenv(ENV_TOKEN_KEY, raising=False)


def _response(client: MemoryClient, user_id: str) -> dict:
    """The only shape a later route may return."""
    return {
        "prefs": connection_prefs(client, user_id),
        "oauth": get_oauth(client, user_id),
        "activities": list_activities(client, user_id),
    }


def _assert_absent(blob: object, secret: str) -> None:
    text = json.dumps(blob, default=str)
    if secret in text:
        raise AssertionError("a token left the server")


def test_tokens_are_sealed_and_prefs_omit_them(monkeypatch) -> None:
    _key(monkeypatch)
    client = MemoryClient()
    put_oauth(
        client,
        OWNER,
        {
            "nonce": "nonce-1",
            "state": "state-1",
            "redirect_uri": "https://example.test/cb",
            "expires_at": "2026-12-31T00:00:00Z",
        },
    )
    returned = put_connection(
        client,
        OWNER,
        access_token=ACCESS,
        refresh_token=REFRESH,
        athlete_id="icu-1",
        scope=INTERVALS_SCOPE,
        expires_at="2026-12-31T00:00:00Z",
    )
    if returned is not None:
        raise AssertionError("put_connection returned a value")
    stored = client.tables[TABLE_CONNECTIONS][0]
    if stored["access_token"] == ACCESS or stored["refresh_token"] == REFRESH:
        raise AssertionError("plaintext was stored")
    if not stored["access_token"].startswith("f2.") or not stored["refresh_token"].startswith("f2."):
        raise AssertionError(stored["access_token"][:3])
    if ACCESS in stored["access_token"] or REFRESH in stored["refresh_token"]:
        raise AssertionError("plaintext sat inside the ciphertext")
    prefs = connection_prefs(client, OWNER)
    if tuple(prefs) != PREFS_KEYS:
        raise AssertionError(tuple(prefs))
    if prefs != {
        "connected": True,
        "athlete_id": "icu-1",
        "scope": "ACTIVITY:READ",
        "status": "connected",
    }:
        raise AssertionError(prefs)
    body = _response(client, OWNER)
    _assert_absent(body, ACCESS)
    _assert_absent(body, REFRESH)
    opened = server_tokens(client, OWNER)
    if opened != {"access_token": ACCESS, "refresh_token": REFRESH}:
        raise AssertionError("the server could not open its own seal")
    _assert_absent(body, ACCESS)
    again = seal_secret(ACCESS)
    if again == stored["access_token"]:
        raise AssertionError("a second seal matched the first")
    if open_secret(stored["access_token"]) != ACCESS:
        raise AssertionError("the stored seal did not open")


def test_a_missing_key_stores_nothing_and_the_error_hides_the_token(monkeypatch) -> None:
    _clear_key(monkeypatch)
    client = MemoryClient()
    try:
        put_connection(
            client,
            OWNER,
            access_token=ACCESS,
            refresh_token=REFRESH,
            athlete_id="icu-1",
            scope=INTERVALS_SCOPE,
        )
    except IntervalsStoreError as exc:
        if exc.code != "key":
            raise AssertionError(exc.code)
        if ACCESS in str(exc) or REFRESH in str(exc):
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a missing key stored a token")
    if client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("a row was written without a key")


def test_a_client_error_does_not_repeat_the_token(monkeypatch) -> None:
    _key(monkeypatch)

    class Boom(MemoryClient):
        def table(self, name: str):
            query = super().table(name)

            def upsert(row: dict, **kwargs):
                raise RuntimeError(ACCESS + " " + REFRESH)

            query.upsert = upsert
            return query

    try:
        put_connection(
            Boom(),
            OWNER,
            access_token=ACCESS,
            refresh_token=REFRESH,
            athlete_id="icu-1",
            scope=INTERVALS_SCOPE,
        )
    except IntervalsStoreError as exc:
        if exc.code != "io":
            raise AssertionError(exc.code)
        if ACCESS in str(exc) or REFRESH in str(exc):
            raise AssertionError(str(exc))
    else:
        raise AssertionError("the client error was returned")


def test_the_wrong_key_does_not_open_and_hides_the_token(monkeypatch) -> None:
    _key(monkeypatch)
    sealed = seal_secret(ACCESS)
    monkeypatch.setenv(ENV_TOKEN_KEY, "y")
    try:
        open_secret(sealed)
    except IntervalsStoreError as exc:
        if exc.code != "open":
            raise AssertionError(exc.code)
        if ACCESS in str(exc) or sealed in str(exc):
            raise AssertionError("the error carried the token or the seal")
    else:
        raise AssertionError("a different key opened the seal")


def test_scope_athlete_and_other_account_stay_apart(monkeypatch) -> None:
    _key(monkeypatch)
    client = MemoryClient()
    put_connection(
        client,
        OWNER,
        access_token=ACCESS,
        athlete_id="icu-1",
        scope=INTERVALS_SCOPE,
    )
    try:
        put_connection(
            client,
            OWNER,
            access_token=ACCESS,
            athlete_id="icu-1",
            scope="ACTIVITY:WRITE",
        )
    except IntervalsStoreError as exc:
        if exc.code != "scope" or "WRITE" in str(exc):
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a wider scope was stored")
    if client.tables[TABLE_CONNECTIONS][0]["scope"] != INTERVALS_SCOPE:
        raise AssertionError("the refused scope replaced the row")
    other = connection_prefs(client, OTHER)
    if other["connected"] or other["athlete_id"]:
        raise AssertionError(other)
    if server_tokens(client, OTHER) is not None:
        raise AssertionError("another account received the token")
    try:
        put_connection(
            client,
            OWNER,
            access_token=ACCESS,
            athlete_id=ACCESS,
            scope=INTERVALS_SCOPE,
        )
    except IntervalsStoreError as exc:
        if exc.code != "athlete" or ACCESS in str(exc):
            raise AssertionError(str(exc))
    else:
        raise AssertionError("the token was stored as the athlete id")


def test_oauth_refuses_a_token_key_and_a_score(monkeypatch) -> None:
    _clear_key(monkeypatch)
    client = MemoryClient()
    try:
        put_oauth(client, OWNER, {"nonce": "n", "state": "s", "expires_at": "2026-01-01T00:00:00Z", "access_token": ACCESS})
    except IntervalsStoreError as exc:
        if exc.code != "token" or ACCESS in str(exc):
            raise AssertionError(str(exc))
    else:
        raise AssertionError("oauth stored a token key")
    try:
        put_oauth(
            client,
            OWNER,
            {"nonce": "n", "state": "s", "expires_at": "2026-01-01T00:00:00Z", "readiness": 1},
        )
    except IntervalsStoreError as exc:
        if exc.code != "score":
            raise AssertionError(exc.code)
    else:
        raise AssertionError("oauth stored a score")
    if client.tables[TABLE_OAUTH]:
        raise AssertionError("a refused oauth row was written")
    put_oauth(client, OWNER, {"nonce": "nonce-1", "state": "state-1", "expires_at": "2026-01-01T00:00:00Z"})
    found = get_oauth(client, OWNER)
    if found is None or "access_token" in found:
        raise AssertionError(found)
    client.tables[TABLE_OAUTH][0]["access_token"] = ACCESS
    cleaned = get_oauth(client, OWNER)
    _assert_absent(cleaned, ACCESS)


def test_activities_wait_until_confirmed_and_carry_no_token(monkeypatch) -> None:
    _clear_key(monkeypatch)
    client = MemoryClient()
    put_activities(
        client,
        OWNER,
        [
            {
                "activity_id": "act-2",
                "name": "Easy",
                "sport_type": "Run",
                "start_local": "2026-01-02",
                "distance_m": 100,
                "moving_seconds": 60,
                "elapsed_seconds": 70,
            },
            {
                "activity_id": "act-1",
                "name": "Shakeout",
                "reason_code": "activity_intervals_flag_off",
            },
        ],
    )
    rows = list_activities(client, OWNER)
    if [row["activity_id"] for row in rows] != ["act-1", "act-2"]:
        raise AssertionError(rows)
    if any(activity_counts(row) for row in rows):
        raise AssertionError("an unconfirmed row counted")
    if rows[1]["reason_code"] != "activity_intervals_hub" or rows[1]["source"] != "intervals":
        raise AssertionError(rows[1])
    _assert_absent(rows, ACCESS)
    put_activities(
        client,
        OWNER,
        [
            {
                "activity_id": "act-3",
                "name": "Confirmed",
                "confirmed": True,
                "reason_code": "activity_runner_confirmed",
                "ontology_version": "rio/v0.3",
            }
        ],
    )
    confirmed = [row for row in list_activities(client, OWNER) if row["activity_id"] == "act-3"][0]
    if not activity_counts(confirmed):
        raise AssertionError(confirmed)
    if activity_counts({"confirmed": True, "reason_code": "activity_intervals_hub"}):
        raise AssertionError("a hub reason counted")
    try:
        put_activities(client, OWNER, [{"activity_id": "act-9", "score": 1}])
    except IntervalsStoreError as exc:
        if exc.code != "score":
            raise AssertionError(exc.code)
    else:
        raise AssertionError("a score was stored")
    try:
        put_activities(client, OWNER, [{"activity_id": "act-9", "mark": "on_track"}])
    except IntervalsStoreError as exc:
        if exc.code != "activity":
            raise AssertionError(exc.code)
    else:
        raise AssertionError("a mark was stored")
    try:
        put_activities(client, OWNER, [{"activity_id": "act-9", "access_token": ACCESS}])
    except IntervalsStoreError as exc:
        if exc.code != "token" or ACCESS in str(exc):
            raise AssertionError(str(exc))
    else:
        raise AssertionError("an activity stored a token")
    if any(row["activity_id"] == "act-9" for row in client.tables[TABLE_ACTIVITIES]):
        raise AssertionError("a refused activity was written")
    client.tables[TABLE_ACTIVITIES][0]["access_token"] = ACCESS
    _assert_absent(list_activities(client, OWNER), ACCESS)
    other = list_activities(client, OTHER)
    if other:
        raise AssertionError(other)


def test_disconnect_removes_the_seal_and_the_activities(monkeypatch) -> None:
    _key(monkeypatch)
    client = MemoryClient()
    put_oauth(client, OWNER, {"nonce": "nonce-1", "state": "state-1", "expires_at": "2026-01-01T00:00:00Z"})
    put_connection(client, OWNER, access_token=ACCESS, athlete_id="icu-1", scope=INTERVALS_SCOPE)
    put_activities(client, OWNER, [{"activity_id": "act-1", "name": "Easy"}])
    disconnect(client, OWNER)
    if client.tables[TABLE_OAUTH] or client.tables[TABLE_CONNECTIONS] or client.tables[TABLE_ACTIVITIES]:
        raise AssertionError("disconnect left a row")
    if connection_prefs(client, OWNER)["connected"]:
        raise AssertionError("prefs still say connected")
    blob = json.dumps(client.tables)
    if ACCESS in blob or "f2." in blob:
        raise AssertionError("a seal survived disconnect")


def test_migration_is_service_role_only_and_writes_no_rows() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "create table if not exists public.intervals_oauth",
        "create table if not exists public.connections",
        "create table if not exists public.intervals_activities",
        "enable row level security",
        "revoke all on table public.intervals_oauth from public",
        "revoke all on table public.intervals_oauth from anon",
        "revoke all on table public.intervals_oauth from authenticated",
        "grant all on table public.intervals_oauth to service_role",
        "revoke all on table public.connections from public",
        "revoke all on table public.connections from anon",
        "revoke all on table public.connections from authenticated",
        "grant all on table public.connections to service_role",
        "revoke all on table public.intervals_activities from public",
        "revoke all on table public.intervals_activities from anon",
        "revoke all on table public.intervals_activities from authenticated",
        "grant all on table public.intervals_activities to service_role",
        "activity:read",
        "activity_intervals_hub",
        "activity_runner_confirmed",
        "left(access_token, 3) = 'f2.'",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered:
        raise AssertionError("043 writes a row")
    body = lowered.split("does not update team_notices", 1)[-1]
    if "team_notices" in body:
        raise AssertionError("043 touches team_notices")
    for line in lowered.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        if " to anon" in stripped or " to authenticated" in stripped or " to public" in stripped:
            raise AssertionError(stripped)
    if "score" in lowered or "probability" in lowered or "readiness" in lowered:
        raise AssertionError("043 names a score")
    if ACCESS in sql or "sk_" in sql:
        raise AssertionError("043 contains a token")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "043_intervals.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("the migration note is missing")
    if "026_intervals.sql" not in readme:
        raise AssertionError("the note does not say 043 replaces 026")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    if "RIO_INTERVALS_TOKEN_KEY=" not in example:
        raise AssertionError("the token key placeholder is missing")
    for line in example.splitlines():
        if line.startswith("RIO_INTERVALS_TOKEN_KEY=") and line != "RIO_INTERVALS_TOKEN_KEY=":
            raise AssertionError(line)
    web = (ROOT / "web" / ".env.example").read_text(encoding="utf-8")
    if "RIO_INTERVALS_TOKEN_KEY" in web:
        raise AssertionError("the browser env lists the token key")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)) or 4 in numbers:
        raise AssertionError(names)
    if 43 not in numbers or 25 in numbers or 26 in numbers:
        raise AssertionError(names)


def test_routes_stay_missing_and_strava_is_unchanged(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv(ENV_TOKEN_KEY, raising=False)
    if configured():
        raise AssertionError("the flag was on")
    app = create_app(directory=None, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    missing = client.get("/intervals/oauth")
    if missing.status_code != 404 or missing.json() != {"detail": "Not Found"}:
        raise AssertionError(missing.text)
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")
    if not configured():
        raise AssertionError("four credentials and the flag did not open the guard")
    still = client.post("/intervals/webhook", json={"n": "x"})
    if still.status_code != 401 or still.json() != {"detail": "Unauthorized"}:
        raise AssertionError(still.text)
    if "interval" in still.text.casefold():
        raise AssertionError(still.text)
    store = (ROOT / "ui" / "intervals_store.py").read_text(encoding="utf-8")
    for banned in ("urllib", "requests", "httpx", "socket", "supabase", "strava_tokens", "print(", "logging"):
        if banned in store:
            raise AssertionError(banned)
    if "from cryptography.fernet import Fernet" not in store:
        raise AssertionError("Fernet was not used")
    if "cryptography==50.0.0" not in (ROOT / "requirements.txt").read_text(encoding="utf-8"):
        raise AssertionError("the cryptography pin changed")
    main = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
    routes = (ROOT / "api" / "routes.py").read_text(encoding="utf-8")
    season = (ROOT / "api" / "season_service.py").read_text(encoding="utf-8")
    guard = (ROOT / "api" / "intervals_routes.py").read_text(encoding="utf-8")
    strava = (ROOT / "ui" / "strava_store.py").read_text(encoding="utf-8")
    for label, source in (
        ("main", main),
        ("routes", routes),
        ("season", season),
        ("guard", guard),
        ("strava", strava),
    ):
        if "intervals_store" in source or "server_tokens" in source:
            raise AssertionError(label)
    if "def reject_score(" not in (ROOT / "api" / "insight_flow.py").read_text(encoding="utf-8"):
        raise AssertionError("reject_score was removed")
