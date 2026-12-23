# test_intervals_webhook.py — the Intervals webhook, against a stub hub.

"""No network. The hub, the clock, and the store are injected.

T4 stores an analyzed activity once, unconfirmed. T5 waits 180 seconds
after an upload, then the backfill step fetches it. The payload is the
Intervals.icu cookbook shape: secret, then events with a nested activity.
A wrong or missing body secret is 401 and does not write.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.intervals_backfill import REASON_WAIT, REASON_WORK, Backfill
from api.intervals_client import IntervalsClient
from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG, ENV_WEBHOOK_SECRET, INTERVALS_USER_AGENT
from api.intervals_webhook import (
    BODY_CAP,
    CSRF_EXEMPT,
    DEFER_SECONDS,
    HEADER_SECRET,
    LOGGER_NAME,
    SESSION_EXEMPT,
    WEBHOOK_PATH,
    _capped_body,
    _live_transport,
)
from api.main import create_app
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    ENV_TOKEN_KEY,
    TABLE_ACTIVITIES,
    TABLE_BUDGET,
    TABLE_CONNECTIONS,
    TABLE_OAUTH,
    TABLE_WEBHOOK_EVENTS,
    TABLE_WEBHOOK_PENDING,
    activity_counts,
    list_activities,
    list_webhook_pending,
    put_activities,
    put_backfill,
    put_connection,
)

TOKEN = "x-access-token"
OWNER = "athlete-1"
ATHLETE = "icu-1"
ACTIVITY = "act-1"
LATER = "act-2"
START = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
NOTE = "note-do-not-store"
ORIGIN = "https://example.test"


class Clock:
    def __init__(self, moment: datetime = START) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment

    def sleep(self, seconds: int | float) -> None:
        self.moment += timedelta(seconds=seconds)


class MemoryClient:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            TABLE_OAUTH: [],
            TABLE_CONNECTIONS: [],
            TABLE_ACTIVITIES: [],
            TABLE_BUDGET: [],
            TABLE_WEBHOOK_EVENTS: [],
            TABLE_WEBHOOK_PENDING: [],
        }

    def table(self, name: str):
        return _Query(self, name)


class Boom:
    """Any store call is a failure. The secret check must not reach it."""

    def table(self, _name: str):
        raise AssertionError("store")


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


class Hub:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, method, url, headers):
        self.urls.append(url)
        auth = headers.get("Authorization", "")
        if not isinstance(auth, str) or TOKEN not in auth:
            raise AssertionError("bearer")
        if TOKEN in url:
            raise AssertionError("url")
        ident = url.rsplit("/", 1)[-1]
        if "/api/v1/activity/" not in url:
            return (200, {}, [])
        return (200, {}, _activity(ident))


def _same(table: str, item: dict, row: dict) -> bool:
    if table == TABLE_ACTIVITIES or table == TABLE_WEBHOOK_PENDING:
        return item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id")
    if table == TABLE_WEBHOOK_EVENTS:
        return item.get("event_key") == row.get("event_key")
    if table == TABLE_BUDGET:
        return item.get("id") == row.get("id")
    return item.get("user_id") == row.get("user_id")


def _match(item: dict, filters: list[tuple[str, object]]) -> bool:
    return all(item.get(key) == value for key, value in filters)


def _activity(ident: str) -> dict:
    return {
        "id": ident,
        "type": "Run",
        "name": "Easy",
        "start_date_local": "2026-06-01T07:00:00",
        "distance": 5000,
        "moving_time": 1800,
        "elapsed_time": 1900,
        "icu_intervals": [{"type": "work", "distance": 400, "elapsed_time": 80}],
        "note": NOTE,
    }


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")


def _connect(store: MemoryClient) -> None:
    put_connection(store, OWNER, access_token=TOKEN, athlete_id=ATHLETE, scope=INTERVALS_SCOPE)


def _wire(store, hub: Hub, clock: Clock):
    app = create_app(directory=None, frontend_origin="http://localhost:3000", load_env=False)
    client_hub = IntervalsClient(hub, clock, clock.sleep)
    app.state.intervals_client = store
    app.state.intervals_hub = client_hub
    app.state.intervals_clock = clock
    web = TestClient(app, base_url="https://testserver")
    job = Backfill(client_hub, store, clock)
    return web, job


def _post(web: TestClient, body: dict, secret: str = "x", header: str | None = None):
    payload = dict(body)
    payload["secret"] = secret
    headers = {"origin": ORIGIN}
    if header is not None:
        headers[HEADER_SECRET] = header
    return web.post(WEBHOOK_PATH, json=payload, headers=headers)


def _sized_body(size: int) -> bytes:
    prefix = b'{"secret":"x","events":[]'
    suffix = b"}"
    pad = size - len(prefix) - len(suffix)
    if pad < 0:
        raise AssertionError(size)
    return prefix + (b" " * pad) + suffix


def _event(event_type: str, activity_id: str, athlete_id: object = ATHLETE) -> dict:
    """Cookbook delivery, without the secret. The secret is added by _post."""
    return {
        "events": [
            {
                "athlete_id": athlete_id,
                "type": event_type,
                "timestamp": "2026-06-01T12:00:00.000+00:00",
                "activity": {"id": activity_id},
            }
        ]
    }


def _capture():
    found: list[str] = []
    log = logging.getLogger(LOGGER_NAME)
    previous = log.level
    propagate = log.propagate

    class _Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            found.append(record.getMessage())

    handler = _Handler()
    log.setLevel(logging.INFO)
    log.propagate = False
    log.addHandler(handler)
    return log, handler, previous, propagate, found


def _release(log, handler, previous, propagate) -> None:
    log.removeHandler(handler)
    log.setLevel(previous)
    log.propagate = propagate


def _hidden(text: str) -> None:
    for banned in (TOKEN, NOTE, "Easy", "5000", "readiness", "probability", "score"):
        if banned in text:
            raise AssertionError(banned)


def test_t4_activity_analyzed_stores_an_unconfirmed_row(monkeypatch) -> None:
    """T4. One cookbook analyzed event is fetched once and does not count."""
    _env(monkeypatch)
    if SESSION_EXEMPT is not True or CSRF_EXEMPT is not True:
        raise AssertionError("the webhook path is not exempt")
    store = MemoryClient()
    _connect(store)
    clock = Clock()
    hub = Hub()
    web, _job = _wire(store, hub, clock)
    log, handler, previous, propagate, lines = _capture()
    try:
        guest = web.get("/intervals/status")
        if guest.status_code != 401 or guest.json() != {"detail": "Sign in again."}:
            raise AssertionError(guest.text)
        missing = web.get(WEBHOOK_PATH)
        if missing.status_code != 404 or missing.json() != {"detail": "Not Found"}:
            raise AssertionError(missing.text)
        first = _post(web, _event("ACTIVITY_ANALYZED", ACTIVITY))
        if first.status_code != 200 or first.json() != {"ok": True}:
            raise AssertionError(first.text)
        _hidden(first.text)
        if "rio_hosted" in first.headers.get("set-cookie", ""):
            raise AssertionError("a session cookie was set")
        rows = list_activities(store, OWNER)
        if len(rows) != 1 or rows[0]["activity_id"] != ACTIVITY:
            raise AssertionError(rows)
        row = rows[0]
        if row["confirmed"] is not False or row["reason_code"] != "activity_intervals_hub":
            raise AssertionError(row)
        if activity_counts(row) or row["source"] != "intervals":
            raise AssertionError(row)
        if row.get("splits") != [{"role": "work", "distance_m": 400, "seconds": 80}]:
            raise AssertionError(row.get("splits"))
        if row.get("started_at") != "2026-06-01T07:00:00":
            raise AssertionError(row.get("started_at"))
        if row.get("strava_stub") is True:
            raise AssertionError(row.get("strava_stub"))
        if hub.urls != ["https://intervals.icu/api/v1/activity/" + ACTIVITY]:
            raise AssertionError(hub.urls)
        second = _post(web, _event("ACTIVITY_ANALYZED", ACTIVITY), header="x")
        if second.status_code != 200 or second.json() != {"ok": True}:
            raise AssertionError(second.text)
        if hub.urls != ["https://intervals.icu/api/v1/activity/" + ACTIVITY]:
            raise AssertionError(hub.urls)
        if len(list_activities(store, OWNER)) != 1:
            raise AssertionError("a second delivery wrote again")
        keys = [item.get("event_key") for item in store.tables[TABLE_WEBHOOK_EVENTS]]
        if keys != ["ACTIVITY_ANALYZED:" + ATHLETE + ":" + ACTIVITY]:
            raise AssertionError(keys)
        if lines != [
            "import " + ACTIVITY,
            "webhook ACTIVITY_ANALYZED " + ATHLETE + " " + ACTIVITY,
        ]:
            raise AssertionError(lines)
        for line in lines:
            _hidden(line)
            if "x" in line:
                raise AssertionError(line)
    finally:
        _release(log, handler, previous, propagate)


def test_t5_uploaded_fetches_after_three_minutes(monkeypatch) -> None:
    """T5. A cookbook upload waits 180 seconds. The backfill step fetches it then."""
    _env(monkeypatch)
    if DEFER_SECONDS != 180:
        raise AssertionError(DEFER_SECONDS)
    store = MemoryClient()
    _connect(store)
    clock = Clock()
    put_backfill(
        store,
        OWNER,
        {
            "cursor_day": "2024-01-01",
            "mode": "poll",
            "last_polled_at": "2026-06-01T12:00:00+00:00",
        },
    )
    hub = Hub()
    web, job = _wire(store, hub, clock)
    posted = _post(web, _event("ACTIVITY_UPLOADED", ACTIVITY))
    if posted.status_code != 200 or posted.json() != {"ok": True}:
        raise AssertionError(posted.text)
    if hub.urls or list_activities(store, OWNER):
        raise AssertionError("an upload fetched immediately")
    pending = list_webhook_pending(store, OWNER)
    if len(pending) != 1 or pending[0]["uploaded_at"] != "2026-06-01T12:00:00+00:00":
        raise AssertionError(pending)
    clock.moment += timedelta(seconds=100)
    again = _post(web, _event("ACTIVITY_UPLOADED", ACTIVITY))
    if again.status_code != 200 or hub.urls:
        raise AssertionError(again.text)
    if list_webhook_pending(store, OWNER)[0]["uploaded_at"] != "2026-06-01T12:00:00+00:00":
        raise AssertionError("a repeat upload moved the clock")
    clock.moment = START + timedelta(seconds=179)
    early = job.step(OWNER)
    if early["reason_code"] != REASON_WAIT or early["calls"] != 0 or hub.urls:
        raise AssertionError((early, hub.urls))
    clock.moment = START + timedelta(seconds=180)
    due = job.step(OWNER)
    if due["reason_code"] != REASON_WORK or due["calls"] != 1:
        raise AssertionError(due)
    if hub.urls != ["https://intervals.icu/api/v1/activity/" + ACTIVITY]:
        raise AssertionError(hub.urls)
    rows = list_activities(store, OWNER)
    if len(rows) != 1 or rows[0]["confirmed"] is not False or activity_counts(rows[0]):
        raise AssertionError(rows)
    if rows[0]["reason_code"] != "activity_intervals_hub":
        raise AssertionError(rows[0])
    if list_webhook_pending(store, OWNER):
        raise AssertionError("the deferred row was kept")
    repeat = job.step(OWNER)
    if repeat["calls"] != 0 or hub.urls != ["https://intervals.icu/api/v1/activity/" + ACTIVITY]:
        raise AssertionError((repeat, hub.urls))

    other = MemoryClient()
    _connect(other)
    clock = Clock()
    put_backfill(
        other,
        OWNER,
        {
            "cursor_day": "2024-01-01",
            "mode": "poll",
            "last_polled_at": "2026-06-01T12:00:00+00:00",
        },
    )
    hub = Hub()
    web, job = _wire(other, hub, clock)
    uploaded = _post(web, _event("ACTIVITY_UPLOADED", LATER))
    if uploaded.status_code != 200 or hub.urls:
        raise AssertionError(uploaded.text)
    clock.moment += timedelta(seconds=60)
    analyzed = _post(web, _event("ACTIVITY_ANALYZED", LATER))
    if analyzed.status_code != 200:
        raise AssertionError(analyzed.text)
    if hub.urls != ["https://intervals.icu/api/v1/activity/" + LATER]:
        raise AssertionError(hub.urls)
    if list_webhook_pending(other, OWNER):
        raise AssertionError("analyzed left the deferred fetch")
    clock.moment = START + timedelta(seconds=180)
    later = job.step(OWNER)
    if later["calls"] != 0 or len(hub.urls) != 1:
        raise AssertionError((later, hub.urls))
    kept = list_activities(other, OWNER)
    if len(kept) != 1 or activity_counts(kept[0]):
        raise AssertionError(kept)


def test_wrong_secret_is_401_and_writes_nothing(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    _connect(store)
    clock = Clock()
    hub = Hub()
    web, _job = _wire(store, hub, clock)
    before = json.dumps(store.tables, sort_keys=True, default=str)
    refused = _post(web, _event("ACTIVITY_ANALYZED", ACTIVITY), secret="y")
    if refused.status_code != 401 or refused.json() != {"detail": "Unauthorized"}:
        raise AssertionError(refused.text)
    if json.dumps(store.tables, sort_keys=True, default=str) != before or hub.urls:
        raise AssertionError("a wrong secret wrote")
    header_only = web.post(
        WEBHOOK_PATH,
        json=_event("ACTIVITY_ANALYZED", ACTIVITY),
        headers={HEADER_SECRET: "x", "origin": ORIGIN},
    )
    if header_only.status_code != 401 or header_only.json() != {"detail": "Unauthorized"}:
        raise AssertionError(header_only.text)
    if json.dumps(store.tables, sort_keys=True, default=str) != before or hub.urls:
        raise AssertionError("a header without a body secret wrote")
    both = _post(web, _event("ACTIVITY_ANALYZED", ACTIVITY), secret="y", header="x")
    if both.status_code != 401 or both.json() != {"detail": "Unauthorized"}:
        raise AssertionError(both.text)
    if json.dumps(store.tables, sort_keys=True, default=str) != before or hub.urls:
        raise AssertionError("a wrong body secret wrote")
    wrong_header = _post(web, _event("ACTIVITY_ANALYZED", ACTIVITY), secret="x", header="y")
    if wrong_header.status_code != 401 or wrong_header.json() != {"detail": "Unauthorized"}:
        raise AssertionError(wrong_header.text)
    if json.dumps(store.tables, sort_keys=True, default=str) != before or hub.urls:
        raise AssertionError("a wrong header wrote")
    missing = web.post(WEBHOOK_PATH, content=b"{", headers={"content-type": "application/json", "origin": ORIGIN})
    if missing.status_code != 401 or missing.json() != {"detail": "Unauthorized"}:
        raise AssertionError(missing.text)
    if json.dumps(store.tables, sort_keys=True, default=str) != before:
        raise AssertionError("a missing secret wrote")
    padded = _sized_body(BODY_CAP + 1)
    over = web.post(
        WEBHOOK_PATH,
        content=padded,
        headers={"content-type": "application/json", "origin": ORIGIN},
    )
    if over.status_code != 401 or over.json() != {"detail": "Unauthorized"}:
        raise AssertionError(over.text)
    if json.dumps(store.tables, sort_keys=True, default=str) != before or hub.urls:
        raise AssertionError("an oversize body wrote")
    exact = web.post(
        WEBHOOK_PATH,
        content=_sized_body(BODY_CAP),
        headers={"content-type": "application/json", "origin": ORIGIN},
    )
    if exact.status_code != 200 or exact.json() != {"ok": True} or hub.urls:
        raise AssertionError(exact.text)
    if json.dumps(store.tables, sort_keys=True, default=str) != before:
        raise AssertionError("an empty capped body wrote")
    monkeypatch.setenv(ENV_WEBHOOK_SECRET, "   ")
    closed = web.post(WEBHOOK_PATH, json=_event("ACTIVITY_ANALYZED", ACTIVITY), headers={HEADER_SECRET: "x"})
    if closed.status_code != 404 or closed.json() != {"detail": "Not Found"}:
        raise AssertionError(closed.text)
    if "interval" in closed.text.casefold() or "secret" in closed.text.casefold():
        raise AssertionError(closed.text)
    monkeypatch.setenv(ENV_WEBHOOK_SECRET, "x")
    blank = _post(web, {})
    if blank.status_code != 200 or blank.json() != {"ok": True} or hub.urls:
        raise AssertionError(blank.text)
    if json.dumps(store.tables, sort_keys=True, default=str) != before:
        raise AssertionError("an empty event wrote")


def test_secret_is_compared_before_the_store(monkeypatch) -> None:
    _env(monkeypatch)
    app = create_app(directory=None, frontend_origin="http://localhost:3000", load_env=False)
    app.state.intervals_client = Boom()
    web = TestClient(app, base_url="https://testserver")
    refused = web.post(
        WEBHOOK_PATH,
        content=b'{"secret":"y","events":[]}',
        headers={"content-type": "application/json", HEADER_SECRET: "x", "origin": ORIGIN},
    )
    if refused.status_code != 401 or refused.json() != {"detail": "Unauthorized"}:
        raise AssertionError(refused.text)
    broken = web.post(
        WEBHOOK_PATH,
        content=b"{",
        headers={"content-type": "application/json", HEADER_SECRET: "y", "origin": ORIGIN},
    )
    if broken.status_code != 401 or broken.json() != {"detail": "Unauthorized"}:
        raise AssertionError(broken.text)
    monkeypatch.delenv(ENV_FLAG, raising=False)
    hidden = web.post(WEBHOOK_PATH, json={"secret": "x"}, headers={HEADER_SECRET: "x"})
    if hidden.status_code != 404 or hidden.json() != {"detail": "Not Found"}:
        raise AssertionError(hidden.text)
    source = (ROOT / "api" / "intervals_webhook.py").read_text(encoding="utf-8")
    if "hmac.compare_digest" not in source:
        raise AssertionError("compare_digest")
    fn = source.split("async def accept", 1)[1].split("\ndef ", 1)[0]
    if fn.index("_capped_body(") > fn.index("_matches("):
        raise AssertionError("the secret was compared before the body")
    if fn.index("_matches(") > fn.index("store_for("):
        raise AssertionError("the store was touched first")
    if "store_for(" in fn.split("_matches(", 1)[0]:
        raise AssertionError("the store was touched first")
    route = (ROOT / "api" / "intervals_routes.py").read_text(encoding="utf-8")
    handler = route.split("async def intervals_webhook", 1)[1].split("@router.", 1)[0]
    if "_resolved" in handler or "_open(" in handler:
        raise AssertionError("the webhook requires a session")
    if "intervals_backfill" in route or "api.intervals_client" in route or "intervals_store" in route:
        raise AssertionError("the route reached past the webhook module")


def test_stream_over_the_cap_is_empty() -> None:
    """A body with no Content-Length is still stopped at BODY_CAP."""

    class _Stream:
        headers: dict[str, str] = {}

        async def stream(self):
            yield b"{" + (b"x" * BODY_CAP)

    raw = asyncio.run(_capped_body(_Stream()))
    if raw != b"":
        raise AssertionError(len(raw))


def test_flat_activity_id_is_the_fallback(monkeypatch) -> None:
    """A flat activity_id is used only when activity.id is missing. The nested id wins."""
    _env(monkeypatch)
    store = MemoryClient()
    _connect(store)
    clock = Clock()
    hub = Hub()
    web, _job = _wire(store, hub, clock)
    flat = {
        "events": [
            {
                "athlete_id": ATHLETE,
                "type": "ACTIVITY_ANALYZED",
                "timestamp": "2026-06-01T12:00:00.000+00:00",
                "activity_id": ACTIVITY,
            }
        ]
    }
    posted = _post(web, flat)
    if posted.status_code != 200 or posted.json() != {"ok": True}:
        raise AssertionError(posted.text)
    if hub.urls != ["https://intervals.icu/api/v1/activity/" + ACTIVITY]:
        raise AssertionError(hub.urls)
    both = {
        "events": [
            {
                "athlete_id": ATHLETE,
                "type": "ACTIVITY_ANALYZED",
                "activity_id": ACTIVITY,
                "activity": {"id": LATER},
            }
        ]
    }
    nested = _post(web, both)
    if nested.status_code != 200:
        raise AssertionError(nested.text)
    if hub.urls != [
        "https://intervals.icu/api/v1/activity/" + ACTIVITY,
        "https://intervals.icu/api/v1/activity/" + LATER,
    ]:
        raise AssertionError(hub.urls)
    rows = {row["activity_id"] for row in list_activities(store, OWNER)}
    if rows != {ACTIVITY, LATER}:
        raise AssertionError(rows)


def test_analyzed_leaves_a_confirmed_row(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    _connect(store)
    put_activities(
        store,
        OWNER,
        [
            {
                "activity_id": ACTIVITY,
                "name": "Kept",
                "confirmed": True,
                "reason_code": "activity_runner_confirmed",
                "ontology_version": "rio/v0.3",
            }
        ],
    )
    clock = Clock()
    hub = Hub()
    web, _job = _wire(store, hub, clock)
    done = _post(web, _event("ACTIVITY_ANALYZED", ACTIVITY))
    if done.status_code != 200:
        raise AssertionError(done.text)
    rows = list_activities(store, OWNER)
    if len(rows) != 1 or rows[0]["confirmed"] is not True or rows[0]["name"] != "Kept":
        raise AssertionError(rows)
    if not activity_counts(rows[0]):
        raise AssertionError(rows[0])


def test_migration_048_is_service_role_only() -> None:
    sql = (ROOT / "supabase" / "migrations" / "048_intervals_webhook.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "create table if not exists public.intervals_webhook_events",
        "create table if not exists public.intervals_webhook_pending",
        "enable row level security",
        "revoke all on table public.intervals_webhook_events from public",
        "revoke all on table public.intervals_webhook_events from anon",
        "revoke all on table public.intervals_webhook_events from authenticated",
        "grant all on table public.intervals_webhook_events to service_role",
        "revoke all on table public.intervals_webhook_pending from public",
        "revoke all on table public.intervals_webhook_pending from anon",
        "revoke all on table public.intervals_webhook_pending from authenticated",
        "grant all on table public.intervals_webhook_pending to service_role",
        "activity_uploaded",
        "activity_analyzed",
        "046 and 047 are reserved",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered:
        raise AssertionError("048 writes a row")
    rest = lowered.split("does not update team_notices", 1)[-1]
    if "team_notices" in rest:
        raise AssertionError("team_notices")
    for banned in ("score", "probability", "readiness"):
        if banned in lowered:
            raise AssertionError(banned)
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "048_intervals_webhook.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if not names[-1].startswith("059_"):
        raise AssertionError(names[-1])
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)) or 4 in numbers:
        raise AssertionError(names)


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
        "https://intervals.icu/api/v1/activity/act-1",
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
        "https://intervals.icu/api/v1/activity/act-1",
        {"User-Agent": "RIO-Override/1.0"},
    )
    if seen[-1].get_header("User-agent") != "RIO-Override/1.0":
        raise AssertionError(seen[-1].get_header("User-agent"))
