# test_intervals_client.py — rate gate, backoff, and the daily budget.

"""No network and no real sleep. The transport, clock, and sleep are injected.

T6 is the rate gate: 5 calls a second, a pause under 10% remaining,
Retry-After and 429, and the daily budget. Tokens stay off the result
and off the exception text. The client is not mounted on a route.
"""

from __future__ import annotations

import json
import socket
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.errors import ApiError
from api.intervals_client import (
    BACKOFF_STEPS,
    HEADER_LIMIT,
    HEADER_REMAINING,
    HEADER_RESET,
    MAX_ATTEMPTS,
    MSG_BUSY,
    MSG_DOWN,
    MSG_NOT,
    MSG_OFF,
    MSG_REFUSED,
    MSG_SCORE,
    MSG_SPENT,
    RETRY_CAP_SECONDS,
    IntervalsClient,
    IntervalsClientError,
    MemoryBudget,
    _request_headers,
    daily_cap,
)
from api.intervals_config import CREDENTIAL_NAMES, ENV_CLIENT_SECRET, ENV_FLAG, INTERVALS_USER_AGENT
from api.main import create_app
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    ENV_TOKEN_KEY,
    TABLE_ACTIVITIES,
    TABLE_BUDGET,
    TABLE_CONNECTIONS,
    TABLE_OAUTH,
    activity_counts,
    put_activities,
    put_connection,
    server_tokens,
)

TOKEN = "x-access-token"
SECRET = "x-client-secret"
OWNER = "athlete-1"
PATH = "/api/v1/athlete/0/activities"
START = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
_ROOTS = (
    ROOT / "api" / "intervals_routes.py",
    ROOT / "api" / "intervals_flow.py",
    ROOT / "api" / "main.py",
    ROOT / "api" / "routes.py",
    ROOT / "api" / "season_service.py",
)


class Clock:
    """A clock that moves only when the test asks, or when sleep is called."""

    def __init__(self, moment: datetime = START) -> None:
        self.moment = moment
        self.slept: list[int | float] = []
        self.advance = True

    def __call__(self) -> datetime:
        return self.moment

    def sleep(self, seconds: int | float) -> None:
        self.slept.append(seconds)
        if self.advance:
            self.moment += timedelta(seconds=seconds)


class Transport:
    """Records calls. responses(n) is the nth hub reply, starting at 1."""

    def __init__(self, clock: Clock, responses) -> None:
        self.clock = clock
        self.responses = responses
        self.n = 0
        self.times: list[datetime] = []
        self.seen: list[dict] = []

    def __call__(self, method, url, headers):
        self.n += 1
        self.times.append(self.clock())
        self.seen.append({"method": method, "url": url, "headers": dict(headers)})
        return self.responses(self.n)


class MemoryClient:
    """In-memory stand-in for the store. It does not open a socket."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            TABLE_OAUTH: [],
            TABLE_CONNECTIONS: [],
            TABLE_ACTIVITIES: [],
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
        matched = [item for item in rows if _match(item, self.filters)]
        if self.op == "delete":
            self.client.tables[self.name] = [item for item in rows if not _match(item, self.filters)]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


def _same(table: str, item: dict, row: dict) -> bool:
    if table == TABLE_ACTIVITIES:
        return item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id")
    if table == TABLE_BUDGET:
        return item.get("id") == row.get("id")
    return item.get("user_id") == row.get("user_id")


def _match(item: dict, filters: list[tuple[str, object]]) -> bool:
    return all(item.get(key) == value for key, value in filters)


def _guard(monkeypatch) -> None:
    def _boom(*_args, **_kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(time, "sleep", _boom)
    monkeypatch.setattr(socket, "socket", _boom)
    monkeypatch.setattr(urllib.request, "urlopen", _boom)


def _env(monkeypatch, secret: str = "x") -> None:
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv(ENV_CLIENT_SECRET, secret)
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")


def _store() -> MemoryClient:
    store = MemoryClient()
    put_connection(
        store,
        OWNER,
        access_token=TOKEN,
        athlete_id="icu-1",
        scope=INTERVALS_SCOPE,
    )
    put_activities(store, OWNER, [{"activity_id": "act-1", "name": "Easy", "confirmed": False}])
    return store


def _ok(_n: int):
    return (200, {}, {"id": "act-1"})


def _within_five(times: list[datetime]) -> None:
    for moment in times:
        inside = [item for item in times if timedelta(0) <= (moment - item) < timedelta(seconds=1)]
        if len(inside) > 5:
            raise AssertionError(len(inside))


def _hidden(value: object, secret: str) -> None:
    if secret and secret in json.dumps(value):
        raise AssertionError("a secret left the client")


def _client(clock: Clock, transport: Transport, budget: MemoryBudget | None = None) -> IntervalsClient:
    return IntervalsClient(transport, clock, clock.sleep, budget or MemoryBudget())


def test_t6_rate_gate_backoff_and_daily_budget(monkeypatch) -> None:
    _guard(monkeypatch)
    _env(monkeypatch)
    store = _store()
    if server_tokens(store, OWNER)["access_token"] != TOKEN:
        raise AssertionError("the seal could not be opened")
    _phase_pace(store)
    _phase_pause(store)
    _phase_retry(store)
    _phase_budget(monkeypatch, store)


def _phase_pace(store) -> None:
    clock = Clock()
    transport = Transport(clock, _ok)
    client = _client(clock, transport)
    for _ in range(12):
        body = client.call(store, OWNER, "GET", PATH)
        if body.get("ok") is not True or body.get("body") != {"id": "act-1"}:
            raise AssertionError(body)
    _within_five(transport.times)
    if transport.times[5] - transport.times[0] < timedelta(seconds=1):
        raise AssertionError(transport.times[5])
    if clock.slept != [1, 1]:
        raise AssertionError(clock.slept)
    if any(call["headers"].get("Authorization") != "Bearer " + TOKEN for call in transport.seen):
        raise AssertionError("the sealed token was not the bearer token")
    if any(SECRET in json.dumps(call) for call in transport.seen):
        raise AssertionError("the client secret was sent")

    clock = Clock()
    transport = Transport(clock, _ok)
    client = _client(clock, transport)
    for index in range(5):
        client.call(store, OWNER, "GET", PATH)
        if index < 4:
            clock.moment += timedelta(seconds=0.2)
    if clock.slept:
        raise AssertionError(clock.slept)
    client.call(store, OWNER, "GET", PATH)
    if clock.slept != [0.2]:
        raise AssertionError(clock.slept)
    _within_five(transport.times)


def _phase_pause(store) -> None:
    def _two(first: dict):
        def respond(n: int):
            if n == 1:
                return (200, first, {"id": "act-1"})
            return (200, {}, {"id": "act-1"})

        return respond

    quiet = _pause_sleeps(store, _two({HEADER_LIMIT: "100", HEADER_REMAINING: "10"}))
    if quiet:
        raise AssertionError(quiet)
    under = _pause_sleeps(store, _two({HEADER_LIMIT: "100", HEADER_REMAINING: "9"}))
    if under != [1]:
        raise AssertionError(under)
    empty = _pause_sleeps(store, _two({HEADER_LIMIT: "10", HEADER_REMAINING: "0"}))
    if empty != [1]:
        raise AssertionError(empty)
    exact = _pause_sleeps(store, _two({HEADER_LIMIT: "10", HEADER_REMAINING: "1"}))
    if exact:
        raise AssertionError(exact)
    reset = _pause_sleeps(
        store,
        _two({"x-ratelimit-limit": "100", "x-ratelimit-remaining": "5", "x-ratelimit-reset": "2"}),
    )
    if reset != [2]:
        raise AssertionError(reset)

    def fifth(n: int):
        if n == 5:
            return (200, {HEADER_LIMIT: "100", HEADER_REMAINING: "9", HEADER_RESET: "2"}, {"id": "act-1"})
        return (200, {}, {"id": "act-1"})

    clock = Clock()
    transport = Transport(clock, fifth)
    client = _client(clock, transport)
    for _ in range(5):
        client.call(store, OWNER, "GET", PATH)
    if clock.slept:
        raise AssertionError(clock.slept)
    client.call(store, OWNER, "GET", PATH)
    if clock.slept != [2]:
        raise AssertionError(clock.slept)


def _pause_sleeps(store, responses) -> list:
    clock = Clock()
    client = _client(clock, Transport(clock, responses))
    client.call(store, OWNER, "GET", PATH)
    client.call(store, OWNER, "GET", PATH)
    return list(clock.slept)


def _phase_retry(store) -> None:
    clock = Clock()

    def once(n: int):
        if n == 1:
            return (429, {"Retry-After": "3"}, {"error": "later"})
        return (200, {}, [{"id": "act-1"}])

    transport = Transport(clock, once)
    result = _client(clock, transport).call(store, OWNER, "GET", PATH)
    if result != {"ok": True, "status": 200, "body": [{"id": "act-1"}]}:
        raise AssertionError(result)
    if clock.slept != [3] or transport.n != 2:
        raise AssertionError((clock.slept, transport.n))
    _hidden(result, TOKEN)

    clock = Clock()

    def steps(_n: int):
        return (429, {}, {"error": TOKEN})

    transport = Transport(clock, steps)
    result = _client(clock, transport).call(store, OWNER, "POST", PATH)
    if result != {"ok": False, "status": 429, "detail": MSG_BUSY}:
        raise AssertionError(result)
    if clock.slept != list(BACKOFF_STEPS) or transport.n != MAX_ATTEMPTS:
        raise AssertionError((clock.slept, transport.n))
    if transport.seen[-1]["method"] != "POST":
        raise AssertionError(transport.seen[-1]["method"])
    _hidden(result, TOKEN)

    clock = Clock()

    def capped(_n: int):
        return (429, {"Retry-After": "100"}, {})

    transport = Transport(clock, capped)
    result = _client(clock, transport).call(store, OWNER, "GET", PATH)
    if result["detail"] != MSG_BUSY or clock.slept != [RETRY_CAP_SECONDS] * (MAX_ATTEMPTS - 1):
        raise AssertionError((result, clock.slept))

    clock = Clock()
    later = format_datetime(clock.moment + timedelta(seconds=5), usegmt=True)

    def dated(n: int):
        if n == 1:
            return (429, {"Retry-After": later}, {})
        return (200, {}, {"id": "act-1"})

    transport = Transport(clock, dated)
    _client(clock, transport).call(store, OWNER, "GET", PATH)
    if clock.slept != [5]:
        raise AssertionError(clock.slept)

    clock = Clock()
    past = format_datetime(clock.moment - timedelta(hours=1), usegmt=True)

    def stale(n: int):
        if n == 1:
            return (429, {"Retry-After": past}, {})
        return (200, {}, {"id": "act-1"})

    transport = Transport(clock, stale)
    _client(clock, transport).call(store, OWNER, "GET", PATH)
    if clock.slept != [BACKOFF_STEPS[0]]:
        raise AssertionError(clock.slept)

    clock = Clock()

    def fraction(n: int):
        if n == 1:
            return (429, {"Retry-After": "3.5"}, {})
        return (200, {}, {"id": "act-1"})

    transport = Transport(clock, fraction)
    _client(clock, transport).call(store, OWNER, "GET", PATH)
    if clock.slept != [3.5]:
        raise AssertionError(clock.slept)


def _phase_budget(monkeypatch, store) -> None:
    store.tables[TABLE_BUDGET] = []
    clock = Clock()
    transport = Transport(clock, _ok)
    budget = MemoryBudget()
    client = _client(clock, transport, budget)
    cap = daily_cap()
    for _ in range(cap):
        result = client.call(store, OWNER, "GET", PATH)
        if result.get("ok") is not True:
            raise AssertionError(result)
    spent_at = transport.n
    if spent_at != cap or budget.count != cap:
        raise AssertionError((spent_at, budget.count))
    refused = client.call(store, OWNER, "GET", PATH)
    if refused != {"ok": False, "refused": True, "detail": MSG_SPENT}:
        raise AssertionError(refused)
    if transport.n != spent_at:
        raise AssertionError("a spent budget still called the hub")

    def _leak(_store, _user_id):
        raise RuntimeError(TOKEN)

    monkeypatch.setattr("api.intervals_client.server_tokens", _leak)
    again = client.call(store, OWNER, "GET", PATH)
    if again != refused or TOKEN in json.dumps(again):
        raise AssertionError(again)
    monkeypatch.setattr("api.intervals_client.server_tokens", server_tokens)

    hour = clock.moment + timedelta(hours=1)
    clock.moment = hour
    if client.call(store, OWNER, "GET", PATH) != refused or transport.n != spent_at:
        raise AssertionError("the same UTC day called the hub again")
    clock.moment = datetime(2026, 6, 2, 0, 0, tzinfo=timezone.utc)
    nxt = client.call(store, OWNER, "GET", PATH)
    if nxt.get("ok") is not True or transport.n != spent_at + 1 or budget.count != 1:
        raise AssertionError((nxt, transport.n, budget.count))

    store.tables[TABLE_BUDGET] = []
    clock = Clock()
    budget = MemoryBudget()

    def wall(n: int):
        if n <= daily_cap() - 2:
            return (200, {}, {"id": "act-1"})
        return (429, {}, {"error": "later"})

    transport = Transport(clock, wall)
    client = _client(clock, transport, budget)
    for _ in range(daily_cap() - 2):
        client.call(store, OWNER, "GET", PATH)
    result = client.call(store, OWNER, "GET", PATH)
    if result != refused or transport.n != daily_cap():
        raise AssertionError((result, transport.n))
    if client.call(store, OWNER, "GET", PATH) != refused or transport.n != daily_cap():
        raise AssertionError("the refusal called the hub")


def test_token_and_client_secret_stay_off_the_exception(monkeypatch) -> None:
    _guard(monkeypatch)
    _env(monkeypatch, SECRET)
    store = _store()
    sealed = store.tables[TABLE_CONNECTIONS][0]["access_token"]
    if TOKEN in sealed or not sealed.startswith("f2."):
        raise AssertionError("the token was stored in plaintext")
    before = json.dumps(store.tables[TABLE_ACTIVITIES], sort_keys=True)

    def _raise(_method, _url, _headers):
        raise RuntimeError(TOKEN + SECRET)

    clock = Clock()
    client = IntervalsClient(_raise, clock, clock.sleep, MemoryBudget())
    _expect_clean(lambda: client.call(store, OWNER, "GET", PATH), MSG_DOWN)

    def _echo(_method, _url, headers):
        if SECRET in headers.get("Authorization", "") or SECRET in headers.get("Accept", ""):
            raise AssertionError("the client secret was sent")
        return (200, {"X-RateLimit-Limit": "100"}, {"echo": TOKEN, "note": SECRET})

    client = IntervalsClient(_echo, clock, clock.sleep, MemoryBudget())
    _expect_clean(lambda: client.call(store, OWNER, "GET", PATH), MSG_DOWN)

    def _status(_method, _url, _headers):
        return (500, {}, {"error": TOKEN})

    client = IntervalsClient(_status, clock, clock.sleep, MemoryBudget())
    result = client.call(store, OWNER, "GET", PATH)
    if result != {"ok": False, "status": 500, "detail": MSG_DOWN}:
        raise AssertionError(result)
    _hidden(result, TOKEN)
    _hidden(result, SECRET)

    def _score(_method, _url, _headers):
        return (200, {}, {"readiness": 1, "note": TOKEN})

    client = IntervalsClient(_score, clock, clock.sleep, MemoryBudget())
    try:
        client.call(store, OWNER, "GET", PATH)
    except ApiError as exc:
        if exc.status != 400 or str(exc) != MSG_SCORE or TOKEN in str(exc):
            raise AssertionError(str(exc))
        if exc.__cause__ is not None or exc.__context__ is not None:
            raise AssertionError("the score error kept a cause")
    else:
        raise AssertionError("a score key was returned")

    def _plain(_method, _url, _headers):
        return (200, {}, {"score": 1})

    client = IntervalsClient(_plain, clock, clock.sleep, MemoryBudget())
    try:
        client.call(store, OWNER, "GET", PATH)
    except ApiError as exc:
        if str(exc) != MSG_SCORE:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a score key was returned")

    if json.dumps(store.tables[TABLE_ACTIVITIES], sort_keys=True) != before:
        raise AssertionError("a hub call wrote an activity")
    if activity_counts(store.tables[TABLE_ACTIVITIES][0]):
        raise AssertionError("an unconfirmed hub row counted")
    if clock.slept and not clock.advance:
        raise AssertionError("sleep ran away")


def _expect_clean(run, message: str) -> None:
    try:
        run()
    except IntervalsClientError as exc:
        if str(exc) != message or TOKEN in str(exc) or SECRET in str(exc):
            raise AssertionError(str(exc))
        if exc.__cause__ is not None or exc.__context__ is not None:
            raise AssertionError("the cause kept a secret")
    else:
        raise AssertionError("the hub error was returned")


def test_a_stuck_clock_does_not_spin(monkeypatch) -> None:
    _guard(monkeypatch)
    _env(monkeypatch)
    store = _store()
    clock = Clock()
    clock.advance = False
    transport = Transport(clock, _ok)
    client = _client(clock, transport)
    for _ in range(5):
        client.call(store, OWNER, "GET", PATH)
    try:
        client.call(store, OWNER, "GET", PATH)
    except IntervalsClientError as exc:
        if str(exc) != MSG_BUSY or TOKEN in str(exc):
            raise AssertionError(str(exc))
        if exc.__cause__ is not None or exc.__context__ is not None:
            raise AssertionError("the cause kept a secret")
    else:
        raise AssertionError("a stuck clock kept calling")
    if transport.n != 5 or len(clock.slept) != 1:
        raise AssertionError((transport.n, clock.slept))


def test_closed_flag_and_a_missing_token_do_not_call(monkeypatch) -> None:
    _guard(monkeypatch)
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)
    clock = Clock()
    transport = Transport(clock, _ok)
    client = _client(clock, transport)
    try:
        client.call(MemoryClient(), OWNER, "GET", PATH)
    except IntervalsClientError as exc:
        if str(exc) != MSG_OFF:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a closed flag called the hub")
    if transport.n:
        raise AssertionError("a closed flag called the hub")

    _env(monkeypatch)
    try:
        client.call(MemoryClient(), OWNER, "GET", PATH)
    except IntervalsClientError as exc:
        if str(exc) != MSG_NOT:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a missing token called the hub")
    if transport.n:
        raise AssertionError("a missing token called the hub")
    for path in ("/api/oauth/token", "/api/v1/oauth/token", "/api/v1/refresh", "https://intervals.icu/api/v1/x"):
        try:
            client.call(_store(), OWNER, "GET", path)
        except IntervalsClientError as exc:
            if str(exc) != MSG_REFUSED:
                raise AssertionError((path, str(exc)))
        else:
            raise AssertionError(path)
    if transport.n:
        raise AssertionError("a refused path called the hub")


def _two_replies(first: dict):
    def respond(n: int):
        if n == 1:
            return (200, first, {"id": "act-1"})
        return (200, {}, {"id": "act-1"})

    return respond


def test_f2_comma_pair_rate_limit_headers(monkeypatch) -> None:
    """Documented Intervals.icu headers are comma pairs. A single integer still pauses."""
    _guard(monkeypatch)
    _env(monkeypatch)
    store = _store()

    healthy = _pause_sleeps(
        store,
        _two_replies({HEADER_LIMIT: "2500,5000", HEADER_REMAINING: "2000,4000"}),
    )
    if healthy:
        raise AssertionError(healthy)

    fifteen = _pause_sleeps(
        store,
        _two_replies({HEADER_LIMIT: "2500,5000", HEADER_REMAINING: "249,4000"}),
    )
    if fifteen != [1]:
        raise AssertionError(fifteen)

    daily = _pause_sleeps(
        store,
        _two_replies({HEADER_LIMIT: "2500,5000", HEADER_REMAINING: "2000,499"}),
    )
    if daily != [1]:
        raise AssertionError(daily)

    both_low = _pause_sleeps(
        store,
        _two_replies({HEADER_LIMIT: "2500,5000", HEADER_REMAINING: "1,1"}),
    )
    if both_low != [1]:
        raise AssertionError(both_low)

    spaced = _pause_sleeps(
        store,
        _two_replies({HEADER_LIMIT: "2500 , 5000", HEADER_REMAINING: " 249 , 4000 "}),
    )
    if spaced != [1]:
        raise AssertionError(spaced)

    spaced_ok = _pause_sleeps(
        store,
        _two_replies({HEADER_LIMIT: "2500, 5000", HEADER_REMAINING: "250, 500"}),
    )
    if spaced_ok:
        raise AssertionError(spaced_ok)

    exact = _pause_sleeps(
        store,
        _two_replies({HEADER_LIMIT: "2500,5000", HEADER_REMAINING: "250,500"}),
    )
    if exact:
        raise AssertionError(exact)

    fallback = _pause_sleeps(store, _two_replies({HEADER_LIMIT: "100", HEADER_REMAINING: "9"}))
    if fallback != [1]:
        raise AssertionError(fallback)

    fallback_ok = _pause_sleeps(store, _two_replies({HEADER_LIMIT: "100", HEADER_REMAINING: "10"}))
    if fallback_ok:
        raise AssertionError(fallback_ok)

    missing = _pause_sleeps(store, _two_replies({}))
    if missing:
        raise AssertionError(missing)

    empty = _pause_sleeps(store, _two_replies({HEADER_LIMIT: "", HEADER_REMAINING: ""}))
    if empty:
        raise AssertionError(empty)

    limit_only = _pause_sleeps(store, _two_replies({HEADER_LIMIT: "2500,5000"}))
    if limit_only:
        raise AssertionError(limit_only)

    remaining_only = _pause_sleeps(store, _two_replies({HEADER_REMAINING: "1,1"}))
    if remaining_only:
        raise AssertionError(remaining_only)

    malformed = (
        {HEADER_LIMIT: "2500,abc", HEADER_REMAINING: "1,1"},
        {HEADER_LIMIT: "2500,5000", HEADER_REMAINING: "249,nope"},
        {HEADER_LIMIT: "2500,", HEADER_REMAINING: "1,1"},
        {HEADER_LIMIT: ",5000", HEADER_REMAINING: "1,1"},
        {HEADER_LIMIT: "2500,5000,9000", HEADER_REMAINING: "1,1,1"},
        {HEADER_LIMIT: "2500.0,5000", HEADER_REMAINING: "1,1"},
        {HEADER_LIMIT: "2500,5000", HEADER_REMAINING: "249"},
        {HEADER_LIMIT: "100", HEADER_REMAINING: "9,9"},
        {HEADER_LIMIT: "not-a-number", HEADER_REMAINING: "9"},
    )
    for headers in malformed:
        slept = _pause_sleeps(store, _two_replies(headers))
        if slept:
            raise AssertionError((headers, slept))

    no_reset = _pause_sleeps(
        store,
        _two_replies({HEADER_LIMIT: "2500,5000", HEADER_REMAINING: "249,4000"}),
    )
    if no_reset != [1]:
        raise AssertionError(no_reset)

    with_reset = _pause_sleeps(
        store,
        _two_replies(
            {
                HEADER_LIMIT: "2500,5000",
                HEADER_REMAINING: "249,4000",
                HEADER_RESET: "2",
            }
        ),
    )
    if with_reset != [2]:
        raise AssertionError(with_reset)

    bad_reset = _pause_sleeps(
        store,
        _two_replies(
            {
                HEADER_LIMIT: "2500,5000",
                HEADER_REMAINING: "2000,499",
                HEADER_RESET: "later",
            }
        ),
    )
    if bad_reset != [1]:
        raise AssertionError(bad_reset)

    clock = Clock()

    def once(n: int):
        if n == 1:
            return (
                429,
                {
                    "Retry-After": "3",
                    HEADER_LIMIT: "2500,5000",
                    HEADER_REMAINING: "0,0",
                },
                {"error": "later"},
            )
        return (200, {}, [{"id": "act-1"}])

    transport = Transport(clock, once)
    result = _client(clock, transport).call(store, OWNER, "GET", PATH)
    if result != {"ok": True, "status": 200, "body": [{"id": "act-1"}]}:
        raise AssertionError(result)
    if clock.slept != [3] or transport.n != 2:
        raise AssertionError((clock.slept, transport.n))
    _hidden(result, TOKEN)

    clock = Clock()

    def capped(_n: int):
        return (
            429,
            {
                "Retry-After": "100",
                HEADER_LIMIT: "2500,5000",
                HEADER_REMAINING: "0,0",
            },
            {},
        )

    transport = Transport(clock, capped)
    result = _client(clock, transport).call(store, OWNER, "GET", PATH)
    if result["detail"] != MSG_BUSY or clock.slept != [RETRY_CAP_SECONDS] * (MAX_ATTEMPTS - 1):
        raise AssertionError((result, clock.slept))
    _hidden(result, TOKEN)


def test_client_is_not_a_route_and_writes_no_mark(monkeypatch) -> None:
    def _boom(*_args, **_kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(time, "sleep", _boom)
    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    _env(monkeypatch)
    source = (ROOT / "api" / "intervals_client.py").read_text(encoding="utf-8")
    for banned in (
        "refresh_token",
        "urllib",
        "requests",
        "httpx",
        "import socket",
        "from socket",
        "time.sleep",
        "import time",
        "print(",
        "logging",
        "strava",
        "apply_activity_marks",
        "put_activities",
        "grant_type",
    ):
        if banned in source:
            raise AssertionError(banned)
    if "server_tokens" not in source:
        raise AssertionError("the token was not read through the store")
    for path in _ROOTS:
        text = path.read_text(encoding="utf-8")
        if "api.intervals_client" in text or "import intervals_client" in text:
            raise AssertionError(path.name)
    flow = (ROOT / "api" / "insight_flow.py").read_text(encoding="utf-8")
    if "def reject_score(" not in flow:
        raise AssertionError("reject_score was removed")
    named = sorted(item.name for item in (ROOT / "supabase" / "migrations").iterdir() if item.name[:3].isdigit())
    backfill = [item for item in named if item.startswith("045")]
    if backfill != ["045_intervals_backfill.sql"]:
        raise AssertionError(backfill)
    app = create_app(directory=None, frontend_origin="http://localhost:3000", load_env=False)
    web = TestClient(app, base_url="https://testserver")
    for flag in ("", "on"):
        if flag:
            monkeypatch.setenv(ENV_FLAG, "on")
        else:
            monkeypatch.delenv(ENV_FLAG, raising=False)
        response = web.get("/intervals/activities")
        if response.status_code != 404 or response.json() != {"detail": "Not Found"}:
            raise AssertionError(response.text)
        if "interval" in response.text.casefold():
            raise AssertionError(response.text)


def test_request_headers_send_rio_user_agent(monkeypatch) -> None:
    _guard(monkeypatch)
    _env(monkeypatch)
    headers = _request_headers(TOKEN)
    if headers.get("Accept") != "application/json":
        raise AssertionError(headers)
    if headers.get("Authorization") != "Bearer " + TOKEN:
        raise AssertionError("the sealed token was not the bearer token")
    if headers.get("User-Agent") != INTERVALS_USER_AGENT or INTERVALS_USER_AGENT != "RIO-Running/1.0":
        raise AssertionError(headers.get("User-Agent"))
    if str(headers.get("User-Agent", "")).startswith("Python-urllib"):
        raise AssertionError(headers.get("User-Agent"))
    store = _store()
    clock = Clock()
    transport = Transport(clock, _ok)
    result = _client(clock, transport).call(store, OWNER, "GET", PATH)
    if result.get("ok") is not True or transport.n != 1:
        raise AssertionError(result)
    sent = transport.seen[0]["headers"]
    if sent.get("User-Agent") != "RIO-Running/1.0":
        raise AssertionError(sent.get("User-Agent"))
    if sent.get("Accept") != "application/json" or sent.get("Authorization") != "Bearer " + TOKEN:
        raise AssertionError("hub headers lost Accept or Authorization")
    _hidden(result, TOKEN)
