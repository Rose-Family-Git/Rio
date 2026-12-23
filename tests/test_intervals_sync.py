# test_intervals_sync.py — test sync stays inside the rate gate.

"""No network. The hub transport, clock, and sleep are injected.

T12 partial: repeated taps never pass the 5-a-second gate, the shared
day cap, or the in-memory daily budget. A pause of 8 seconds is the
button wait, and that tap does not call the hub.
"""

from __future__ import annotations

import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.errors import ApiError
from api.intervals_client import MSG_BUSY, MSG_NOT, MSG_SPENT, IntervalsClient, MemoryBudget, daily_cap
from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG, INTERVALS_USER_AGENT
from api.intervals_sync import _live_transport
from api.intervals_flow import attempt_sync, status
from api.main import create_app
from ui.accounts import create_account
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    ENV_TOKEN_KEY,
    PREFS_KEYS,
    TABLE_ACTIVITIES,
    TABLE_BACKFILL,
    TABLE_BUDGET,
    TABLE_CONNECTIONS,
    TABLE_OAUTH,
    get_budget,
    put_backfill,
    put_budget,
    put_connection,
)

TOKEN = "x-access-token"
OWNER = "ada@example.com"
START = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
STAMP = "2026-06-01T12:00:00+00:00"


class Clock:
    def __init__(self) -> None:
        self.moment = START
        self.slept: list[int | float] = []

    def __call__(self) -> datetime:
        return self.moment

    def sleep(self, seconds: int | float) -> None:
        self.slept.append(seconds)
        self.moment += timedelta(seconds=seconds)


class Transport:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.n = 0
        self.urls: list[str] = []

    def __call__(self, method, url, headers):
        self.n += 1
        self.urls.append(url)
        if TOKEN in url or TOKEN in str(headers.get("Accept", "")):
            raise AssertionError("token")
        return 200, {}, {"id": "icu-1"}


class MemoryClient:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            TABLE_OAUTH: [],
            TABLE_CONNECTIONS: [],
            TABLE_ACTIVITIES: [],
            TABLE_BACKFILL: [],
            TABLE_BUDGET: [],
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
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")


def _offline(monkeypatch) -> None:
    def _boom(*_args, **_kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(time, "sleep", _boom)
    monkeypatch.setattr(urllib.request, "urlopen", _boom)


def test_t12_test_sync_respects_the_rate_gate(monkeypatch, tmp_path: Path) -> None:
    """T12 partial. Repeated taps stay inside the gate and both daily budgets."""
    _offline(monkeypatch)
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)
    accounts = tmp_path / "accounts.json"
    create_account(accounts, OWNER, "correct-horse", "Ada")
    app = create_app(directory=None, accounts=accounts, frontend_origin="http://localhost:3000", load_env=False)
    closed = TestClient(app, base_url="https://testserver").post("/intervals/test-sync", json={})
    if closed.status_code != 404 or closed.json() != {"detail": "Not Found"}:
        raise AssertionError(closed.text)
    if "interval" in closed.text.casefold():
        raise AssertionError(closed.text)

    _env(monkeypatch)
    store = MemoryClient()
    clock = Clock()
    transport = Transport(clock)
    hub = IntervalsClient(transport, clock, clock.sleep, MemoryBudget())
    app.state.intervals_client = store
    app.state.intervals_hub = hub
    put_connection(store, OWNER, access_token=TOKEN, athlete_id="icu-1", scope=INTERVALS_SCOPE)
    guest = TestClient(app, base_url="https://testserver").post("/intervals/test-sync", json={})
    if guest.status_code != 401 or transport.n:
        raise AssertionError(guest.text)
    quiet = status(app, OWNER)
    if tuple(quiet) != PREFS_KEYS or quiet["connected"] is not True:
        raise AssertionError(quiet)
    missing = attempt_sync(app, "other@example.com", {})
    if missing["status"] != 409 or missing["content"] != {"detail": MSG_NOT} or transport.n:
        raise AssertionError(missing)
    try:
        attempt_sync(app, OWNER, {"readiness": 1})
    except ApiError as exc:
        if exc.status != 400 or transport.n:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a score key was accepted")

    seen: list[dict] = []
    for _ in range(20):
        seen.append(attempt_sync(app, OWNER, {}))
        if transport.n > 5 or hub.budget.count > 5:
            raise AssertionError((transport.n, hub.budget.count))
    oks = [item for item in seen if item["status"] == 200]
    waits = [item for item in seen if item["status"] != 200]
    if len(oks) != 5 or transport.n != 5 or hub.budget.count != 5:
        raise AssertionError((len(oks), transport.n, hub.budget.count))
    if clock.slept or get_budget(store)["calls"] != 5:
        raise AssertionError((clock.slept, get_budget(store)))
    if any(item["content"].get("wait") != 1 for item in waits):
        raise AssertionError(waits[:1])
    if any(TOKEN in str(item) for item in seen):
        raise AssertionError("a token left the server")

    hub.budget.pause_until = clock.moment + timedelta(seconds=8)
    held = attempt_sync(app, OWNER, {})
    if held["status"] != 429 or held["content"] != {"detail": MSG_BUSY, "wait": 8}:
        raise AssertionError(held)
    if transport.n != 5 or hub.budget.count != 5 or clock.slept:
        raise AssertionError((transport.n, hub.budget.count, clock.slept))
    for _ in range(10):
        again = attempt_sync(app, OWNER, {})
        if again["content"].get("wait") != 8 or transport.n != 5 or hub.budget.count != 5:
            raise AssertionError((again, transport.n, hub.budget.count))
    paused = status(app, OWNER)
    if paused.get("sync") != "paused" or paused.get("wait") != 8 or paused["connected"] is not True:
        raise AssertionError(paused)
    if TOKEN in str(paused):
        raise AssertionError("a token left status")

    signed = TestClient(app, base_url="https://testserver")
    entered = signed.post("/auth/sign-in", json={"email": OWNER, "password": "correct-horse"})
    if entered.status_code != 200:
        raise AssertionError(entered.text)
    routed = signed.post("/intervals/test-sync", json={})
    if routed.status_code != 429 or routed.json() != {"detail": MSG_BUSY, "wait": 8}:
        raise AssertionError(routed.text)
    if transport.n != 5 or TOKEN in routed.text:
        raise AssertionError(routed.text)

    clock.moment += timedelta(seconds=8)
    hub.budget.pause_until = None
    resumed = attempt_sync(app, OWNER, {})
    if resumed["status"] != 200 or resumed["content"] != {"ok": True}:
        raise AssertionError(resumed)
    if transport.n != 6 or hub.budget.count != 6 or get_budget(store)["calls"] != 6:
        raise AssertionError((transport.n, hub.budget.count, get_budget(store)))

    hub.budget.count = daily_cap()
    spent = attempt_sync(app, OWNER, {})
    if spent["status"] != 429 or spent["content"] != {"detail": MSG_SPENT}:
        raise AssertionError(spent)
    if transport.n != 6 or hub.budget.count != daily_cap():
        raise AssertionError((transport.n, hub.budget.count))
    for _ in range(5):
        extra = attempt_sync(app, OWNER, {})
        if extra["content"] != {"detail": MSG_SPENT} or transport.n != 6 or hub.budget.count != daily_cap():
            raise AssertionError((extra, transport.n, hub.budget.count))

    hub.budget.count = 0
    hub.budget.sent = []
    put_budget(store, calls=daily_cap(), calls_day="2026-06-01")
    capped = attempt_sync(app, OWNER, {})
    if capped["content"] != {"detail": MSG_SPENT} or transport.n != 6:
        raise AssertionError((capped, transport.n))
    if get_budget(store)["calls"] != daily_cap():
        raise AssertionError(get_budget(store))

    put_backfill(store, OWNER, {"cursor_day": "2026-06-01", "mode": "poll", "last_polled_at": STAMP})
    hub.budget.pause_until = None
    hub.budget.count = 0
    noted = dict(quiet)
    noted["strava_only"] = True
    noted["warning"] = "Your watch sends runs to Strava, and Strava sends them to Intervals.icu. Rio does not get those runs."
    from api.intervals_sync import describe_status

    synced = describe_status(store, OWNER, noted, None, "")
    if synced.get("sync") != "synced" or synced.get("last_sync") != STAMP:
        raise AssertionError(synced)
    if synced.get("warning") != noted["warning"] or synced.get("strava_only") is not True:
        raise AssertionError(synced)
    if "score" in str(synced) or "readiness" in str(synced) or TOKEN in str(synced):
        raise AssertionError(synced)


class _HubReply:
    status = 200
    headers: dict = {}

    def read(self, _limit: int) -> bytes:
        return b"{}"

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> bool:
        return False


def test_live_transport_sends_rio_user_agent(monkeypatch) -> None:
    seen: list = []

    def _open(request, timeout=None):
        del timeout
        seen.append(request)
        return _HubReply()

    monkeypatch.setattr(urllib.request, "urlopen", _open)
    status, _headers, body = _live_transport(
        "GET",
        "https://intervals.icu/api/v1/athlete/icu-1",
        {"Accept": "application/json", "Authorization": "Bearer x"},
    )
    if status != 200 or body != {}:
        raise AssertionError((status, body))
    if len(seen) != 1:
        raise AssertionError(len(seen))
    found = seen[0].get_header("User-agent")
    if found != INTERVALS_USER_AGENT or INTERVALS_USER_AGENT != "RIO-Running/1.0":
        raise AssertionError(found)
    if str(found).startswith("Python-urllib"):
        raise AssertionError(found)
    _live_transport(
        "GET",
        "https://intervals.icu/api/v1/athlete/icu-1",
        {"user-agent": "RIO-Override/1.0"},
    )
    if seen[-1].get_header("User-agent") != "RIO-Override/1.0":
        raise AssertionError(seen[-1].get_header("User-agent"))
