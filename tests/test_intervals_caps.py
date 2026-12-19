# test_intervals_caps.py — shared daily caps for the Intervals.icu hub.

"""No network and no real sleep. Caps come from the environment or the defaults.

The total lives on the shared stored budget. Two clients share that row.
A store failure does not call the hub. Fake ids only.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.intervals_backfill import DAY_CAP, RUN_CAP, Backfill
from api.intervals_client import (
    DEFAULT_BACKFILL_DAILY_CAP,
    DEFAULT_DAILY_CAP,
    ENV_BACKFILL_DAILY_CAP,
    ENV_DAILY_CAP,
    MSG_SPENT,
    IntervalsClient,
    MemoryBudget,
    backfill_daily_cap,
    daily_cap,
)
from api.intervals_config import CREDENTIAL_NAMES, ENV_CLIENT_SECRET, ENV_FLAG
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    ENV_TOKEN_KEY,
    TABLE_ACTIVITIES,
    TABLE_BACKFILL,
    TABLE_BUDGET,
    TABLE_CONNECTIONS,
    TABLE_OAUTH,
    get_budget,
    put_budget,
    put_connection,
)

TOKEN = "x-access-token"
SECRET = "x-client-secret"
OWNER = "athlete-1"
ATHLETE = "icu-1"
PATH = "/api/v1/athlete/icu-1"
START = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
SPENT = {"ok": False, "refused": True, "detail": MSG_SPENT}


class Clock:
    def __init__(self, moment: datetime = START) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment

    def sleep(self, seconds: int | float) -> None:
        self.moment += timedelta(seconds=seconds)


class Transport:
    def __init__(self) -> None:
        self.n = 0

    def __call__(self, method, url, headers):
        self.n += 1
        if TOKEN in url:
            raise AssertionError("url")
        return 200, {}, {"id": "act-1"}


class MemoryClient:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            TABLE_OAUTH: [],
            TABLE_CONNECTIONS: [],
            TABLE_ACTIVITIES: [],
            TABLE_BACKFILL: [],
            TABLE_BUDGET: [],
        }
        self.fail_budget = False

    def table(self, name: str):
        if self.fail_budget and name == TABLE_BUDGET:
            raise RuntimeError("budget")
        return _Query(self, name)


class BoomBudget:
    def table(self, _name: str):
        raise RuntimeError("budget")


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
        matched = [item for item in rows if all(item.get(key) == value for key, value in self.filters)]
        if self.op == "delete":
            self.client.tables[self.name] = [item for item in rows if item not in matched]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


def _same(table: str, item: dict, row: dict) -> bool:
    if table == TABLE_ACTIVITIES:
        return item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id")
    if table == TABLE_BUDGET:
        return item.get("id") == row.get("id")
    return item.get("user_id") == row.get("user_id")


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv(ENV_CLIENT_SECRET, SECRET)
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")
    monkeypatch.delenv(ENV_DAILY_CAP, raising=False)
    monkeypatch.delenv(ENV_BACKFILL_DAILY_CAP, raising=False)


def _store() -> MemoryClient:
    store = MemoryClient()
    put_connection(store, OWNER, access_token=TOKEN, athlete_id=ATHLETE, scope=INTERVALS_SCOPE)
    return store


def _client(clock: Clock, transport: Transport) -> IntervalsClient:
    return IntervalsClient(transport, clock, clock.sleep, MemoryBudget())


def test_defaults_are_4000_and_1500_when_the_env_is_unset(monkeypatch) -> None:
    _env(monkeypatch)
    if DEFAULT_DAILY_CAP != 4000 or DEFAULT_BACKFILL_DAILY_CAP != 1500:
        raise AssertionError((DEFAULT_DAILY_CAP, DEFAULT_BACKFILL_DAILY_CAP))
    if daily_cap() != 4000 or backfill_daily_cap() != 1500:
        raise AssertionError((daily_cap(), backfill_daily_cap()))
    if DAY_CAP != 1500 or RUN_CAP != 1500:
        raise AssertionError((DAY_CAP, RUN_CAP))
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    if "RIO_INTERVALS_DAILY_CAP=\n" not in example or "RIO_INTERVALS_BACKFILL_DAILY_CAP=\n" not in example:
        raise AssertionError("the cap names are missing from .env.example")
    for line in example.splitlines():
        if line.startswith("RIO_INTERVALS_DAILY_CAP=") and line != "RIO_INTERVALS_DAILY_CAP=":
            raise AssertionError(line)
        if line.startswith("RIO_INTERVALS_BACKFILL_DAILY_CAP=") and line != "RIO_INTERVALS_BACKFILL_DAILY_CAP=":
            raise AssertionError(line)


def test_env_overrides_and_invalid_values_fall_back(monkeypatch) -> None:
    _env(monkeypatch)
    monkeypatch.setenv(ENV_DAILY_CAP, "2500")
    monkeypatch.setenv(ENV_BACKFILL_DAILY_CAP, "800")
    if daily_cap() != 2500 or backfill_daily_cap() != 800:
        raise AssertionError((daily_cap(), backfill_daily_cap()))
    for bad in ("", "0", "-3", "1.5", "abc", "4000x", "  "):
        monkeypatch.setenv(ENV_DAILY_CAP, bad)
        monkeypatch.setenv(ENV_BACKFILL_DAILY_CAP, bad)
        if daily_cap() != 4000 or backfill_daily_cap() != 1500:
            raise AssertionError((bad, daily_cap(), backfill_daily_cap()))
    monkeypatch.delenv(ENV_DAILY_CAP, raising=False)
    monkeypatch.delenv(ENV_BACKFILL_DAILY_CAP, raising=False)
    if daily_cap() != 4000 or backfill_daily_cap() != 1500:
        raise AssertionError((daily_cap(), backfill_daily_cap()))


def test_backfill_cap_is_clamped_to_the_total_cap(monkeypatch) -> None:
    _env(monkeypatch)
    monkeypatch.setenv(ENV_DAILY_CAP, "900")
    monkeypatch.setenv(ENV_BACKFILL_DAILY_CAP, "1500")
    if daily_cap() != 900 or backfill_daily_cap() != 900:
        raise AssertionError((daily_cap(), backfill_daily_cap()))
    monkeypatch.setenv(ENV_DAILY_CAP, "4000")
    monkeypatch.setenv(ENV_BACKFILL_DAILY_CAP, "4000")
    if backfill_daily_cap() != 4000:
        raise AssertionError(backfill_daily_cap())


def test_two_clients_share_one_stored_counter_and_stop_at_the_cap(monkeypatch) -> None:
    _env(monkeypatch)
    monkeypatch.setenv(ENV_DAILY_CAP, "5")
    store = _store()
    clock = Clock()
    first_hub = Transport()
    second_hub = Transport()
    first = _client(clock, first_hub)
    second = _client(clock, second_hub)
    for _ in range(3):
        if first.call(store, OWNER, "GET", PATH).get("ok") is not True:
            raise AssertionError("the first client stopped early")
    for _ in range(2):
        if second.call(store, OWNER, "GET", PATH).get("ok") is not True:
            raise AssertionError("the second client stopped early")
    if first_hub.n != 3 or second_hub.n != 2:
        raise AssertionError((first_hub.n, second_hub.n))
    if get_budget(store)["calls"] != 5:
        raise AssertionError(get_budget(store))
    if first.call(store, OWNER, "GET", PATH) != SPENT or second.call(store, OWNER, "GET", PATH) != SPENT:
        raise AssertionError("a shared cap still called the hub")
    if first_hub.n != 3 or second_hub.n != 2:
        raise AssertionError((first_hub.n, second_hub.n))


def test_backfill_stops_at_its_own_daily_cap(monkeypatch) -> None:
    _env(monkeypatch)
    monkeypatch.setenv(ENV_DAILY_CAP, "20")
    monkeypatch.setenv(ENV_BACKFILL_DAILY_CAP, "4")
    store = _store()
    clock = Clock()
    hub = Transport()
    client = _client(clock, hub)
    job = Backfill(client, store, clock)
    put_budget(store, calls=0, calls_day="2026-06-01", backfill_calls=4)
    if not job.capped():
        raise AssertionError("the backfill cap was ignored")
    stopped = job.step(OWNER)
    if stopped["reason_code"] != "activity_intervals_budget" or stopped["calls"] != 0 or hub.n:
        raise AssertionError(stopped)
    put_budget(store, calls=0, calls_day="2026-06-01", backfill_calls=0)

    class ListHub:
        def __init__(self) -> None:
            self.n = 0

        def __call__(self, method, url, headers):
            self.n += 1
            if TOKEN in url:
                raise AssertionError("url")
            if "/activities" in url:
                return 200, {}, []
            return 200, {}, {"id": "act-1", "type": "Run"}

    listing = ListHub()
    walker = Backfill(_client(clock, listing), store, clock)
    for _ in range(20):
        walker.step(OWNER)
        if walker.capped():
            break
    row = get_budget(store)
    if row["backfill_calls"] != 4 or listing.n != 4:
        raise AssertionError((row, listing.n))
    held = listing.n
    again = walker.step(OWNER)
    if again["calls"] != 0 or listing.n != held:
        raise AssertionError((again, listing.n))
    if client.call(store, OWNER, "GET", PATH).get("ok") is not True:
        raise AssertionError("a call under the total cap was refused")
    if get_budget(store)["calls"] != 5:
        raise AssertionError(get_budget(store))


def test_the_utc_day_rollover_resets_the_shared_count(monkeypatch) -> None:
    _env(monkeypatch)
    monkeypatch.setenv(ENV_DAILY_CAP, "2")
    store = _store()
    clock = Clock()
    hub = Transport()
    client = _client(clock, hub)
    if client.call(store, OWNER, "GET", PATH).get("ok") is not True:
        raise AssertionError("the first call failed")
    if client.call(store, OWNER, "GET", PATH).get("ok") is not True:
        raise AssertionError("the second call failed")
    if client.call(store, OWNER, "GET", PATH) != SPENT or hub.n != 2:
        raise AssertionError(hub.n)
    clock.moment = datetime(2026, 6, 1, 23, 59, tzinfo=timezone.utc)
    if client.call(store, OWNER, "GET", PATH) != SPENT or hub.n != 2:
        raise AssertionError("the same UTC day called again")
    clock.moment = datetime(2026, 6, 2, 0, 0, tzinfo=timezone.utc)
    nxt = client.call(store, OWNER, "GET", PATH)
    if nxt.get("ok") is not True or hub.n != 3:
        raise AssertionError((nxt, hub.n))
    row = get_budget(store)
    if row["calls"] != 1 or row["calls_day"] != "2026-06-02":
        raise AssertionError(row)


def test_a_store_failure_does_not_call_the_hub(monkeypatch) -> None:
    _env(monkeypatch)
    clock = Clock()
    hub = Transport()
    client = _client(clock, hub)
    store = _store()
    store.fail_budget = True
    refused = client.call(store, OWNER, "GET", PATH)
    if refused != SPENT or hub.n:
        raise AssertionError((refused, hub.n))
    bare = BoomBudget()
    refused = client.call(bare, OWNER, "GET", PATH)
    if refused != SPENT or hub.n:
        raise AssertionError((refused, hub.n))
    store.fail_budget = False
    if client.call(store, OWNER, "GET", PATH).get("ok") is not True or hub.n != 1:
        raise AssertionError(hub.n)


def test_migration_052_raises_the_budget_constraint_and_writes_no_rows() -> None:
    sql = (ROOT / "supabase" / "migrations" / "052_intervals_budget.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "add column if not exists backfill_calls",
        "drop constraint if exists intervals_backfill_budget_calls",
        "calls >= 0",
        "backfill_calls >= 0",
        "enable row level security",
        "revoke all on table public.intervals_backfill_budget from public",
        "revoke all on table public.intervals_backfill_budget from anon",
        "revoke all on table public.intervals_backfill_budget from authenticated",
        "grant all on table public.intervals_backfill_budget to service_role",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered or "update public." in lowered:
        raise AssertionError("052 writes a row")
    if "team_notices" in lowered.split("does not update team_notices", 1)[-1]:
        raise AssertionError("team_notices")
    for banned in ("score", "probability", "readiness"):
        if banned in lowered:
            raise AssertionError(banned)
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if "052_intervals_budget.sql" not in names:
        raise AssertionError(names)
