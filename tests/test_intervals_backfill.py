# test_intervals_backfill.py — 12 weeks with splits, then a capped poll.

"""No network and no real sleep. The hub, clock, and store are injected.

A new runner's 12 weeks finish inside a few minutes of the fake clock.
One burst stops at the backfill cap, including after a restart.
A closed flag does not call the hub. Rows stay unconfirmed.
"""

from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import urllib.request
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.intervals_backfill import (
    CATCH_UP_SECONDS,
    DAY_CAP,
    OLDER_DAYS,
    REASON_BUDGET,
    REASON_DONE,
    REASON_FLAG_OFF,
    REASON_OFFLINE,
    REASON_UNCONFIGURED,
    REASON_WAIT,
    RECENT_DAYS,
    RUN_CAP,
    STEP_CAP,
    Backfill,
)
from api.intervals_client import DAILY_BUDGET, IntervalsClient, MemoryBudget
from api.intervals_config import CREDENTIAL_NAMES, ENV_CLIENT_SECRET, ENV_FLAG, INTERVALS_USER_AGENT
from api.main import create_app
from api.sync_cooldown import RECENT_COOLDOWN_SECONDS, recent_sync_due
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    ENV_TOKEN_KEY,
    TABLE_ACTIVITIES,
    TABLE_BACKFILL,
    TABLE_BUDGET,
    TABLE_CONNECTIONS,
    TABLE_OAUTH,
    activity_counts,
    get_backfill,
    list_activities,
    list_connected,
    put_activities,
    put_connection,
)

import scripts.intervals_backfill as backfill_job

TOKEN = "x-access-token"
SECRET = "x-client-secret"
OWNER = "athlete-1"
ATHLETE = "icu-1"
START = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
TODAY = START.date()
_BANNED = ("score", "probability", "readiness")


class Clock:
    def __init__(self, moment: datetime = START) -> None:
        self.moment = moment
        self.slept: list[int | float] = []

    def __call__(self) -> datetime:
        return self.moment

    def sleep(self, seconds: int | float) -> None:
        self.slept.append(seconds)
        self.moment += timedelta(seconds=seconds)


class MemoryClient:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            TABLE_OAUTH: [],
            TABLE_CONNECTIONS: [],
            TABLE_ACTIVITIES: [],
            TABLE_BACKFILL: [],
            TABLE_BUDGET: [],
        }

    def table(self, name: str):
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


class Hub:
    """One synthetic run per day, plus a ride that must be ignored."""

    def __init__(self, today: date = TODAY, per_day: int = 1, fail: set | None = None) -> None:
        self.today = today
        self.per_day = per_day
        self.fail = set(fail or ())
        self.urls: list[str] = []
        self.times: list[datetime] = []
        self.n = 0
        self.clock = None

    def __call__(self, method, url, headers):
        self.n += 1
        if self.clock is not None:
            self.times.append(self.clock())
        auth = headers.get("Authorization", "")
        if not isinstance(auth, str) or not auth.startswith("Bearer ") or TOKEN not in auth:
            raise AssertionError("bearer")
        if TOKEN in url or SECRET in url:
            raise AssertionError("url")
        self.urls.append(url)
        if "/api/v1/activity/" in url:
            ident = url.rsplit("/", 1)[-1]
            if ident in self.fail:
                self.fail.remove(ident)
                return (500, {}, {})
            return (200, {}, _detail(ident))
        oldest, newest = _range(url)
        return (200, {}, _listed(oldest, newest, self.today, self.per_day))


def _same(table: str, item: dict, row: dict) -> bool:
    if table == TABLE_ACTIVITIES:
        return item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id")
    if table == TABLE_BUDGET:
        return item.get("id") == row.get("id")
    return item.get("user_id") == row.get("user_id")


def _match(item: dict, filters: list[tuple[str, object]]) -> bool:
    return all(item.get(key) == value for key, value in filters)


def _day_id(day: date, index: int) -> str:
    stem = "d" + day.strftime("%Y%m%d")
    if index:
        return stem + "n" + str(index)
    return stem


def _listed(oldest: date, newest: date, today: date, per_day: int) -> list:
    floor = today - timedelta(days=OLDER_DAYS - 1)
    rows = []
    if newest == today:
        rows.append({"id": "ride1", "type": "Ride", "name": "Spin", "start_date_local": today.isoformat() + "T08:00:00", "distance": 10000, "moving_time": 1200, "elapsed_time": 1300})
    day = oldest
    while day <= newest:
        if floor <= day <= today:
            for index in range(per_day):
                rows.append(
                    {
                        "id": _day_id(day, index),
                        "type": "Run",
                        "name": "Easy",
                        "start_date_local": day.isoformat() + "T07:00:00",
                        "distance": 5000,
                        "moving_time": 1800,
                        "elapsed_time": 1900,
                    }
                )
        day += timedelta(days=1)
    return rows


def _detail(ident: str) -> dict:
    text = ident[1:9]
    day = text[0:4] + "-" + text[4:6] + "-" + text[6:8]
    return {
        "id": ident,
        "type": "Run",
        "name": "Easy",
        "start_date_local": day + "T07:00:00",
        "distance": 5000,
        "moving_time": 1800,
        "elapsed_time": 1900,
        "icu_intervals": [{"type": "WORK", "distance": 400, "elapsed_time": 90}, {"type": "RECOVERY", "distance": 200, "elapsed_time": 60}],
    }


def _range(url: str) -> tuple[date, date]:
    query = parse_qs(urlsplit(url).query)
    oldest = date.fromisoformat(query["oldest"][0])
    newest = date.fromisoformat(query["newest"][0])
    return oldest, newest


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv(ENV_CLIENT_SECRET, SECRET)
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")


def _store() -> MemoryClient:
    store = MemoryClient()
    put_connection(store, OWNER, access_token=TOKEN, athlete_id=ATHLETE, scope=INTERVALS_SCOPE)
    return store


def _job(store, hub, clock, budget=None):
    hub.clock = clock
    client = IntervalsClient(hub, clock, clock.sleep, budget or MemoryBudget())
    return Backfill(client, store, clock), client


def _hidden(value: object) -> None:
    text = json.dumps(value, default=str)
    if TOKEN in text or SECRET in text:
        raise AssertionError("a token left the result")
    for word in _BANNED:
        if word in text:
            raise AssertionError(word)


def _by_day(store) -> dict:
    found: dict[str, list] = {}
    for row in list_activities(store, OWNER):
        found.setdefault(row["start_local"], []).append(row)
    return found


def test_twelve_weeks_finish_within_minutes_and_do_not_count(monkeypatch) -> None:
    _env(monkeypatch)
    store = _store()
    clock = Clock()
    hub = Hub()
    job, client = _job(store, hub, clock)
    started = clock.moment
    done = job.catch_up(OWNER)
    elapsed = clock.moment - started
    _hidden(done)
    if done["reason_code"] != REASON_DONE or done["mode"] != "poll":
        raise AssertionError(done)
    if elapsed >= timedelta(minutes=3) or elapsed.total_seconds() > CATCH_UP_SECONDS:
        raise AssertionError(elapsed)
    if client.budget.count > DAY_CAP or client.budget.count >= DAILY_BUDGET:
        raise AssertionError(client.budget.count)
    if not clock.slept:
        raise AssertionError("the calls were not spread")
    _within_five(hub)
    recent = TODAY - timedelta(days=RECENT_DAYS - 1)
    older = TODAY - timedelta(days=OLDER_DAYS - 1)
    grouped = _by_day(store)
    day = older
    while day <= TODAY:
        rows = grouped.get(day.isoformat())
        if rows is None or len(rows) != 1:
            raise AssertionError((day, None if rows is None else len(rows)))
        row = rows[0]
        if activity_counts(row) or row["confirmed"] is not False or row["reason_code"] != "activity_intervals_hub":
            raise AssertionError(row)
        if day >= recent:
            if row["splits"] != [{"role": "work", "distance_m": 400, "seconds": 90}, {"role": "rest", "distance_m": 200, "seconds": 60}]:
                raise AssertionError(row["splits"])
        elif row["splits"] is not None:
            raise AssertionError(row["splits"])
        day += timedelta(days=1)
    if (TODAY + timedelta(days=1)).isoformat() in grouped:
        raise AssertionError("a day past today was stored")
    if (older - timedelta(days=1)).isoformat() in grouped:
        raise AssertionError("a day before the year was stored")
    if any(row["activity_id"] == "ride1" for row in list_activities(store, OWNER)):
        raise AssertionError("a ride was stored")


def test_a_restart_continues_and_a_burst_cannot_drain_the_budget(monkeypatch) -> None:
    _env(monkeypatch)
    if not (DAY_CAP < DAILY_BUDGET // 4 and RUN_CAP <= DAY_CAP and STEP_CAP < DAY_CAP):
        raise AssertionError((STEP_CAP, RUN_CAP, DAY_CAP, DAILY_BUDGET))
    store = _store()
    clock = Clock()
    hub = Hub(per_day=30)
    job, client = _job(store, hub, clock)
    for _ in range(500):
        job.step(OWNER)
    _hidden({"count": client.budget.count})
    if client.budget.count > DAY_CAP or client.budget.count >= DAILY_BUDGET:
        raise AssertionError(client.budget.count)
    if client.budget.count < STEP_CAP:
        raise AssertionError(client.budget.count)
    again = Hub(per_day=30)
    clock2 = Clock(clock.moment)
    restarted, fresh = _job(store, again, clock2)
    stopped = restarted.catch_up(OWNER)
    if again.n != 0 or fresh.budget.count != 0:
        raise AssertionError((again.n, fresh.budget.count))
    if stopped["reason_code"] != REASON_BUDGET or stopped["calls"] != 0:
        raise AssertionError(stopped)
    _hidden(stopped)


def test_a_restart_does_not_list_today_again_after_the_cursor_moves(monkeypatch) -> None:
    _env(monkeypatch)
    store = _store()
    clock = Clock()
    hub = Hub()
    job, _client = _job(store, hub, clock)
    job.step(OWNER)
    job.step(OWNER)
    cursor = get_backfill(store, OWNER)
    if cursor is None or cursor["cursor_day"] >= TODAY.isoformat():
        raise AssertionError(cursor)
    first_details = [url for url in hub.urls if "/api/v1/activity/" in url]
    if not first_details:
        raise AssertionError("the first week was not read")
    follow = Hub()
    job2, _fresh = _job(store, follow, clock)
    job2.step(OWNER)
    later = get_backfill(store, OWNER)
    if later is None or later["cursor_day"] > cursor["cursor_day"]:
        raise AssertionError((cursor, later))
    for url in follow.urls:
        if "/api/v1/activity/" in url and url in first_details:
            raise AssertionError("a finished split was fetched again")
        if "/activities?" in url:
            _oldest, newest = _range(url)
            if newest.isoformat() > cursor["cursor_day"]:
                raise AssertionError(url)


def test_a_failed_detail_stays_on_the_same_chunk(monkeypatch) -> None:
    _env(monkeypatch)
    store = _store()
    clock = Clock()
    oldest = TODAY - timedelta(days=CHUNK_WAIT)
    target = _day_id(oldest, 0)
    hub = Hub(fail={target})
    job, _client = _job(store, hub, clock)
    paused = job.step(OWNER)
    _hidden(paused)
    if paused["calls"] == 0:
        raise AssertionError(paused)
    row = _by_day(store).get(oldest.isoformat())
    if row is None or row[0]["splits"] is not None:
        raise AssertionError(row)
    lists = [url for url in hub.urls if "/activities?" in url]
    follow = Hub()
    job2, _fresh = _job(store, follow, clock)
    job2.step(OWNER)
    healed = _by_day(store)[oldest.isoformat()][0]
    if not isinstance(healed["splits"], list) or activity_counts(healed):
        raise AssertionError(healed)
    if len(lists) != 1:
        raise AssertionError(lists)
    if not any("/activities?" in url and _range(url) == _range(lists[0]) for url in follow.urls):
        raise AssertionError("the chunk was skipped")


def test_a_confirmed_row_is_left_as_written(monkeypatch) -> None:
    _env(monkeypatch)
    store = _store()
    put_activities(
        store,
        OWNER,
        [
            {
                "activity_id": _day_id(TODAY, 0),
                "name": "Logged",
                "sport_type": "Run",
                "start_local": TODAY.isoformat(),
                "confirmed": True,
                "reason_code": "activity_runner_confirmed",
                "ontology_version": "rio/v0.3",
                "distance_m": 800,
                "elapsed_seconds": 120,
            }
        ],
    )
    before = [row for row in list_activities(store, OWNER) if row["activity_id"] == _day_id(TODAY, 0)][0]
    clock = Clock()
    job, _client = _job(store, Hub(), clock)
    job.catch_up(OWNER)
    after = [row for row in list_activities(store, OWNER) if row["activity_id"] == _day_id(TODAY, 0)][0]
    if after != before or not activity_counts(after):
        raise AssertionError(after)
    others = [row for row in list_activities(store, OWNER) if row["activity_id"] != _day_id(TODAY, 0)]
    if not others or any(activity_counts(row) for row in others):
        raise AssertionError("a backfilled row counted")


def test_polling_waits_for_the_n40_cooldown(monkeypatch) -> None:
    _env(monkeypatch)
    store = _store()
    clock = Clock()
    hub = Hub()
    job, _client = _job(store, hub, clock)
    done = job.catch_up(OWNER)
    if done["mode"] != "poll":
        raise AssertionError(done)
    held = hub.n
    waiting = job.step(OWNER)
    if waiting["reason_code"] != REASON_WAIT or waiting["calls"] != 0 or hub.n != held:
        raise AssertionError(waiting)
    progress = get_backfill(store, OWNER)
    if progress is None or recent_sync_due(progress["last_polled_at"], int(clock.moment.timestamp())):
        raise AssertionError(progress)
    if RECENT_COOLDOWN_SECONDS != 5 * 60:
        raise AssertionError(RECENT_COOLDOWN_SECONDS)
    clock.moment += timedelta(seconds=RECENT_COOLDOWN_SECONDS)
    polled = job.step(OWNER)
    _hidden(polled)
    fresh = [url for url in hub.urls[held:] if "/activities?" in url]
    if polled["calls"] < 1 or len(fresh) != 1:
        raise AssertionError((polled, fresh))
    oldest, newest = _range(fresh[0])
    if newest != TODAY or oldest != TODAY - timedelta(days=1):
        raise AssertionError(fresh[0])
    again = job.step(OWNER)
    if again["reason_code"] != REASON_WAIT or again["calls"] != 0:
        raise AssertionError(again)


def test_a_closed_flag_and_a_missing_connection_do_not_call(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)

    class Boom:
        def table(self, _name):
            raise AssertionError("store")

    clock = Clock()
    hub = Hub()
    client = IntervalsClient(hub, clock, clock.sleep, MemoryBudget())
    quiet = Backfill(client, Boom(), clock).step(OWNER)
    if quiet["reason_code"] != REASON_FLAG_OFF or hub.n:
        raise AssertionError(quiet)
    _env(monkeypatch)
    store = MemoryClient()
    offline, _client = _job(store, hub, clock)
    missing = offline.step(OWNER)
    if missing["reason_code"] != REASON_OFFLINE or hub.n:
        raise AssertionError(missing)


def test_dates_are_the_only_query_and_routes_stay_missing(monkeypatch) -> None:
    _env(monkeypatch)
    store = _store()
    clock = Clock()
    hub = Hub()
    client = IntervalsClient(hub, clock, clock.sleep, MemoryBudget())
    try:
        client.call(store, OWNER, "GET", "/api/v1/athlete/icu-1/activities", query={"oldest": "2026-06-01", "token": TOKEN})
    except Exception as exc:
        if TOKEN in str(exc):
            raise AssertionError("the refusal repeated the token")
    else:
        raise AssertionError("a token query was sent")
    if hub.n:
        raise AssertionError("a refused query called the hub")
    body = client.call(
        store,
        OWNER,
        "GET",
        "/api/v1/athlete/icu-1/activities",
        query={"oldest": "2026-06-01", "newest": "2026-06-01"},
    )
    if body.get("ok") is not True or hub.urls[-1].endswith("?oldest=2026-06-01&newest=2026-06-01") is False:
        raise AssertionError(hub.urls[-1:])
    if TOKEN in hub.urls[-1]:
        raise AssertionError("url")
    app = create_app(directory=None, frontend_origin="http://localhost:3000", load_env=False)
    web = TestClient(app, base_url="https://testserver")
    for flag in ("", "on"):
        if flag:
            monkeypatch.setenv(ENV_FLAG, "on")
        else:
            monkeypatch.delenv(ENV_FLAG, raising=False)
        for path in ("/intervals/backfill", "/intervals/activities"):
            response = web.get(path)
            if response.status_code != 404 or response.json() != {"detail": "Not Found"}:
                raise AssertionError(response.text)
            if "interval" in response.text.casefold():
                raise AssertionError(response.text)
    for rel in ("api/main.py", "api/intervals_routes.py", "api/intervals_flow.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        if "intervals_backfill" in text or "api.intervals_client" in text:
            raise AssertionError(rel)


def test_the_job_is_a_no_op_when_the_flag_or_the_database_is_off(monkeypatch) -> None:
    def _boom(*_args, **_kwargs):
        raise AssertionError("network")

    monkeypatch.setattr("urllib.request.urlopen", _boom)
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = backfill_job.main([])
    if code != 0 or buf.getvalue().strip() != REASON_FLAG_OFF:
        raise AssertionError(buf.getvalue())
    _env(monkeypatch)
    monkeypatch.delenv("RIO_SUPABASE_URL", raising=False)
    monkeypatch.delenv("RIO_SUPABASE_SERVICE_ROLE_KEY", raising=False)
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = backfill_job.main([])
    if code != 0 or buf.getvalue().strip() != REASON_UNCONFIGURED:
        raise AssertionError(buf.getvalue())


def test_migration_is_service_role_only_and_the_module_stays_on_the_server(monkeypatch) -> None:
    sql = (ROOT / "supabase" / "migrations" / "045_intervals_backfill.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "create table if not exists public.intervals_backfill",
        "create table if not exists public.intervals_backfill_budget",
        "enable row level security",
        "revoke all on table public.intervals_backfill from public",
        "revoke all on table public.intervals_backfill from anon",
        "revoke all on table public.intervals_backfill from authenticated",
        "grant all on table public.intervals_backfill to service_role",
        "revoke all on table public.intervals_backfill_budget from public",
        "revoke all on table public.intervals_backfill_budget from anon",
        "revoke all on table public.intervals_backfill_budget from authenticated",
        "grant all on table public.intervals_backfill_budget to service_role",
        "add column if not exists splits jsonb",
        "calls >= 0 and calls <= 1000",
        "id = 'global'",
        "046 is reserved",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered or "update public.team_notices" in lowered:
        raise AssertionError("045 writes a row")
    rest = lowered.split("does not update team_notices", 1)[-1]
    if "team_notices" in rest:
        raise AssertionError("team_notices")
    for banned in _BANNED:
        if banned in lowered:
            raise AssertionError(banned)
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "045_intervals_backfill.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
    source = (ROOT / "api" / "intervals_backfill.py").read_text(encoding="utf-8")
    for banned in (
        "urllib",
        "requests",
        "httpx",
        "import socket",
        "logging",
        "print(",
        "apply_activity_marks",
        "access_token",
        "refresh_token",
        "server_tokens",
        "import_training",
    ):
        if banned in source:
            raise AssertionError(banned)
    if "recent_sync_due" not in source:
        raise AssertionError("the poll cooldown was rebuilt")
    blueprint = (ROOT / "render.yaml").read_text(encoding="utf-8")
    if "name: rio-intervals-backfill" not in blueprint:
        raise AssertionError("render.yaml is missing the backfill cron")
    if "python scripts/intervals_backfill.py" not in blueprint:
        raise AssertionError("render.yaml is missing the backfill command")
    if "RIO_INTERVALS_TOKEN_KEY\n        value:" in blueprint:
        raise AssertionError("a token key value was written into render.yaml")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)) or 4 in numbers:
        raise AssertionError(names)
    if not names[-1].startswith("059_"):
        raise AssertionError(names[-1])
    _env(monkeypatch)
    store = _store()
    linked = list_connected(store)
    if linked != [{"user_id": OWNER, "athlete_id": ATHLETE}]:
        raise AssertionError(linked)
    _hidden(linked)
    try:
        put_activities(store, OWNER, [{"activity_id": "act-9", "splits": [{"score": 1}]}])
    except Exception as exc:
        if TOKEN in str(exc):
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a score split was stored")


# The first failed detail is the oldest day of the opening chunk.
CHUNK_WAIT = 6


def _within_five(hub: Hub) -> None:
    times = hub.times
    if len(times) < 6:
        raise AssertionError(len(times))
    for moment in times:
        inside = [item for item in times if timedelta(0) <= (moment - item) < timedelta(seconds=1)]
        if len(inside) > 5:
            raise AssertionError(len(inside))
    if times[5] - times[0] < timedelta(seconds=1):
        raise AssertionError(times[5])


class _HubReply:
    status = 200
    headers: dict = {}

    def read(self, _limit: int) -> bytes:
        return b"{}"

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> bool:
        return False


def test_job_transport_sends_rio_user_agent(monkeypatch) -> None:
    seen: list = []

    def _open(request, timeout=None):
        del timeout
        seen.append(request)
        return _HubReply()

    monkeypatch.setattr(urllib.request, "urlopen", _open)
    status, _headers, body = backfill_job._transport(
        "GET",
        "https://intervals.icu/api/v1/athlete/icu-1/activities",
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
    backfill_job._transport(
        "GET",
        "https://intervals.icu/api/v1/athlete/icu-1/activities",
        {"user-agent": "RIO-Override/1.0"},
    )
    if seen[-1].get_header("User-agent") != "RIO-Override/1.0":
        raise AssertionError(seen[-1].get_header("User-agent"))
