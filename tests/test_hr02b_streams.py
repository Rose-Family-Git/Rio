# test_hr02b_streams.py — opt-in packed HR streams. Synthetic data only.

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.hr_consent import seed_stream_for_tests
from api.hr_ingest import ingest_intervals_run, ingest_upload_records, streams_from_rows
from api.intervals_client import IntervalsClient, MemoryBudget
from api.main import create_app
from engines.hr_stream import fit_cadence_spm, normalize_record, pack_samples, unpack_samples
from engines.zone_time import parse_hr_stream, zone_report
from ui.activity_files import parse_activity_file, parse_activity_records
from ui.cloud_store import MemoryDirectory
from ui.intervals_store import TABLE_ACTIVITIES, TABLE_BUDGET, TABLE_CONNECTIONS, list_activities, put_connection

OWNER = "athlete-1"
ORIGIN = "http://localhost:3000"
MIGRATION = ROOT / "supabase" / "migrations" / "057_run_hr_samples.sql"
START = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)
RAW_START = int((START - FIT_EPOCH).total_seconds())


class MemoryClient:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            TABLE_ACTIVITIES: [],
            TABLE_CONNECTIONS: [],
            TABLE_BUDGET: [],
            "run_hr_samples": [],
            "hr_data_consent": [],
        }
        self.writes = 0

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

    def lt(self, key: str, value: object) -> "_Query":
        self.filters.append((key, ("lt", value)))
        return self

    def execute(self):
        from types import SimpleNamespace

        rows = self.client.tables.setdefault(self.name, [])
        if self.op == "upsert":
            row = dict(self.payload or {})
            self.client.writes += 1
            if self.name == TABLE_BUDGET:
                rows[:] = [item for item in rows if item.get("id") != row.get("id")]
            elif self.name == TABLE_ACTIVITIES:
                rows[:] = [
                    item
                    for item in rows
                    if not (item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id"))
                ]
            else:
                rows[:] = [item for item in rows if item.get("user_id") != row.get("user_id")]
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = []
        for item in rows:
            ok = True
            for key, value in self.filters:
                if isinstance(value, tuple) and value and value[0] == "lt":
                    if not (item.get(key) < value[1]):
                        ok = False
                elif item.get(key) != value:
                    ok = False
            if ok:
                matched.append(item)
        if self.op == "delete":
            self.client.tables[self.name] = [item for item in rows if item not in matched]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


class Hub:
    def __init__(self, streams=None, status=200) -> None:
        self.streams = streams
        self.status = status
        self.calls: list[str] = []

    def __call__(self, method, url, headers):
        self.calls.append(url)
        if "/streams.json" in url:
            if self.status != 200:
                return self.status, {}, {}
            return 200, {}, self.streams
        return 200, {}, {"id": "hr1"}


def _env(monkeypatch) -> None:
    monkeypatch.setenv("RIO_FEATURE_INTERVALS", "1")
    monkeypatch.setenv("RIO_INTERVALS_CLIENT_ID", "x")
    monkeypatch.setenv("RIO_INTERVALS_CLIENT_SECRET", "x")
    monkeypatch.setenv("RIO_INTERVALS_WEBHOOK_SECRET", "x")
    monkeypatch.setenv("RIO_INTERVALS_REDIRECT_URI", "x")
    monkeypatch.setenv("RIO_INTERVALS_TOKEN_KEY", "x")


def _clock():
    moment = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)

    def clock():
        return moment

    def sleep(_seconds):
        return None

    return clock, sleep


def _record(seconds: int = 8) -> dict:
    times = list(range(seconds))
    hr = [140 + (i % 5) for i in times]
    cadence = [87] * seconds
    speed = [3.2] * seconds
    found = normalize_record(
        source="intervals",
        activity_id="hr1",
        start_time=START.isoformat(),
        times=times,
        hr=hr,
        cadence=cadence,
        speed=speed,
        cadence_kind="intervals",
        avg_hr=142,
        max_hr=144,
    )
    if found is None:
        raise AssertionError("record")
    return found


def test_fit_and_intervals_cadence_to_spm() -> None:
    if fit_cadence_spm(88, 0.5) != 177:
        raise AssertionError(fit_cadence_spm(88, 0.5))
    record = _record()
    if record["samples"][0]["cadence_spm"] != 174:
        raise AssertionError(record["samples"][0])
    if record["cadence_unit"] != "spm":
        raise AssertionError(record)


def test_pack_round_trip_keeps_native_samples() -> None:
    record = _record(12)
    packed = pack_samples(record)
    opened = unpack_samples(packed)
    if opened is None or opened["sample_count"] != 12:
        raise AssertionError(opened)
    for before, after in zip(record["samples"], opened["samples"]):
        if before["t_s"] != after["t_s"] or before["hr"] != after["hr"]:
            raise AssertionError((before, after))
        if before["cadence_spm"] != after["cadence_spm"]:
            raise AssertionError((before, after))
        if abs((before["speed_mps"] or 0) - (after["speed_mps"] or 0)) > 0.011:
            raise AssertionError((before, after))
    if b"json" in packed:
        raise AssertionError("jsonb")


def test_tcx_cadence_unit_unknown() -> None:
    tcx = _tcx_points()
    rows = parse_activity_file(tcx, "run.tcx")
    records = parse_activity_records(tcx, "run.tcx")
    ident = rows[0]["activity_id"]
    record = records[ident]
    if record.get("cadence_unit") != "unknown":
        raise AssertionError(record)
    if "heart_rate" in rows[0] or "samples" in rows[0] or "heartrate" in rows[0]:
        raise AssertionError(rows[0])


def test_smart_recording_keeps_uneven_timestamps() -> None:
    fit = _fit_records([0, 3, 11, 12], [140, 141, 142, 143], cadence=88, fractional=64)
    records = parse_activity_records(fit, "run.fit")
    record = next(iter(records.values()))
    times = [sample["t_s"] for sample in record["samples"]]
    if times != [0, 3, 11, 12]:
        raise AssertionError(times)
    if record["samples"][0]["cadence_spm"] != 177:
        raise AssertionError(record["samples"][0])


def _ready_store() -> MemoryClient:
    store = MemoryClient()
    store.tables[TABLE_ACTIVITIES].append(_activity_row())
    put_connection(store, OWNER, access_token="x-access-token", athlete_id="icu-1", scope="ACTIVITY:READ")
    store.tables[TABLE_BUDGET] = [{"id": "global", "calls": 0, "calls_day": "2026-12-11", "backfill_calls": 0}]
    return store


def test_opted_out_sync_makes_no_streams_call(monkeypatch) -> None:
    _env(monkeypatch)
    store = _ready_store()
    directory = MemoryDirectory()
    hub = Hub(streams=_streams_body())
    clock, sleep = _clock()
    client = IntervalsClient(hub, clock, sleep, MemoryBudget())
    status = ingest_intervals_run(
        store=store,
        user_id=OWNER,
        activity=_hub_activity(),
        directory=directory,
        hub=client,
    )
    if status != "not_opted_in":
        raise AssertionError(status)
    if any("/streams.json" in url for url in hub.calls):
        raise AssertionError(hub.calls)
    if store.tables.get("run_hr_samples"):
        raise AssertionError(store.tables["run_hr_samples"])
    stored = list_activities(store, OWNER)
    if stored[0].get("hr_stream_status") != "not_opted_in":
        raise AssertionError(stored[0])
    if stored[0].get("average_hr") != 152:
        raise AssertionError(stored[0])


def test_opted_in_intervals_run_stores_packed_row(monkeypatch) -> None:
    _env(monkeypatch)
    store = _ready_store()
    directory = MemoryDirectory()
    directory.api_hr_consent = {OWNER: {"streams_opt_in": True}}
    hub = Hub(streams=_streams_body())
    clock, sleep = _clock()
    client = IntervalsClient(hub, clock, sleep, MemoryBudget())
    status = ingest_intervals_run(
        store=store,
        user_id=OWNER,
        activity=_hub_activity(),
        directory=directory,
        hub=client,
    )
    if status != "stored":
        raise AssertionError(status)
    rows = directory.api_run_hr_samples[OWNER]
    if len(rows) != 1:
        raise AssertionError(rows)
    opened = unpack_samples(rows[0]["samples"])
    if opened is None or opened["samples"][0]["hr"] != 140:
        raise AssertionError(opened)
    if opened["samples"][0]["cadence_spm"] != 174:
        raise AssertionError(opened["samples"][0])
    if list_activities(store, OWNER)[0].get("hr_stream_status") != "stored":
        raise AssertionError(list_activities(store, OWNER)[0])


def test_streams_403_keeps_sync_and_marks_unavailable(monkeypatch) -> None:
    _env(monkeypatch)
    store = _ready_store()
    directory = MemoryDirectory()
    directory.api_hr_consent = {OWNER: {"streams_opt_in": True}}
    hub = Hub(status=403)
    clock, sleep = _clock()
    client = IntervalsClient(hub, clock, sleep, MemoryBudget())
    status = ingest_intervals_run(
        store=store,
        user_id=OWNER,
        activity=_hub_activity(),
        directory=directory,
        hub=client,
    )
    if status != "unavailable":
        raise AssertionError(status)
    stream_calls = [url for url in hub.calls if "/streams.json" in url]
    if len(stream_calls) != 1:
        raise AssertionError(hub.calls)
    if list_activities(store, OWNER)[0].get("average_hr") != 152:
        raise AssertionError(list_activities(store, OWNER)[0])
    if list_activities(store, OWNER)[0].get("hr_stream_status") != "unavailable":
        raise AssertionError(list_activities(store, OWNER)[0])


def test_streams_call_counts_budget_and_spent_skips(monkeypatch) -> None:
    _env(monkeypatch)
    store = _ready_store()
    directory = MemoryDirectory()
    directory.api_hr_consent = {OWNER: {"streams_opt_in": True}}
    hub = Hub(streams=_streams_body())
    clock, sleep = _clock()
    client = IntervalsClient(hub, clock, sleep, MemoryBudget())
    from ui.intervals_store import get_budget

    before = get_budget(store)["calls"]
    ingest_intervals_run(store=store, user_id=OWNER, activity=_hub_activity(), directory=directory, hub=client)
    after = get_budget(store)["calls"]
    if after != before + 1:
        raise AssertionError((before, after, hub.calls))
    monkeypatch.setenv("RIO_INTERVALS_DAILY_CAP", "1")
    hub.calls.clear()
    status = ingest_intervals_run(store=store, user_id=OWNER, activity=_hub_activity(), directory=directory, hub=client)
    if status != "budget":
        raise AssertionError(status)
    if hub.calls:
        raise AssertionError(hub.calls)


def test_old_streams_are_not_returned() -> None:
    record = _record()
    packed = pack_samples(record)
    old = (datetime.now(timezone.utc) - timedelta(days=91)).isoformat()
    fresh = datetime.now(timezone.utc).isoformat()
    found = streams_from_rows(
        [
            {"activity_id": "old", "started_at": old, "samples": packed, "cadence_unit": "spm"},
            {"activity_id": "new", "started_at": fresh, "samples": packed, "cadence_unit": "spm"},
        ]
    )
    if "old" in found or "new" not in found:
        raise AssertionError(found)
    parsed = parse_hr_stream(found["new"])
    if parsed is None:
        raise AssertionError(found["new"])
    report = zone_report(parsed, _zones(), None)
    if not report or not any(row["seconds"] > 0 for row in report["zones"]):
        raise AssertionError(report)


def test_ranges_for_activities_stays_empty_on_three_views(monkeypatch) -> None:
    directory = MemoryDirectory()
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    client = TestClient(app, base_url="https://testserver")
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    user_id = directory.by_email["ada@example.com"]
    client.put("/heart-rate", json={"resting_hr": 60, "max_hr": 180})
    client.put("/hr-consent", json={"streams_opt_in": True})
    start = date.today() - timedelta(days=2)
    made = client.post(
        "/seasons",
        json={
            "current_time": "2:05.0",
            "start_date": start.isoformat(),
            "goal_time": "1:55.0",
            "goal_date": (start + timedelta(days=140)).isoformat(),
        },
    )
    if made.status_code != 200:
        raise AssertionError(made.text)
    record = _record(20)
    packed = pack_samples(record)
    seed_stream_for_tests(
        directory,
        user_id,
        {
            "activity_id": "hr1",
            "source": "intervals",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "samples": packed,
            "cadence_unit": "spm",
            "sample_count": 20,
            "encoding": "packed-v1-gzip",
        },
    )
    seen: list = []
    import engines.pace_learn as pace_learn

    original = pace_learn.ranges_for_activities

    def spy(activities, streams, zones, unit):
        seen.append(streams)
        return original(activities, streams, zones, unit)

    monkeypatch.setattr(pace_learn, "ranges_for_activities", spy)
    monkeypatch.setattr("api.screen_routes.ranges_for_activities", spy, raising=False)
    home = client.get("/home")
    plan = client.get("/plan")
    session = client.get(f"/sessions/{start.isoformat()}")
    for response in (home, plan, session):
        if response.status_code != 200:
            raise AssertionError(response.text)
        text = response.text
        if "still creating" in text or "of 6 runs" in text:
            raise AssertionError(text)
        if "learned" in text and "zone pace" in text:
            raise AssertionError(text)
    if len(seen) < 3:
        raise AssertionError(seen)
    for streams in seen:
        if streams != {}:
            raise AssertionError(seen)


def test_upload_opt_in_stores_fit_stream(monkeypatch) -> None:
    monkeypatch.delenv("RIO_FEATURE_INTERVALS", raising=False)
    directory = MemoryDirectory()
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    store = MemoryClient()
    app.state.intervals_client = store
    client = TestClient(app, base_url="https://testserver")
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    user_id = directory.by_email["ada@example.com"]
    fit = _fit_records([0, 1, 2, 3], [150, 151, 152, 153], cadence=88, fractional=64)
    refused = client.post(
        "/activities/upload",
        content=fit,
        headers={"X-RIO-Filename": "run.fit", "Content-Type": "application/octet-stream", "Origin": ORIGIN},
    )
    if refused.status_code != 200:
        raise AssertionError(refused.text)
    if getattr(directory, "api_run_hr_samples", {}).get(user_id):
        raise AssertionError(directory.api_run_hr_samples)
    client.put("/hr-consent", json={"streams_opt_in": True})
    posted = client.post(
        "/activities/upload",
        content=_fit_records([0, 2, 5, 9], [148, 149, 150, 151], cadence=88, fractional=64),
        headers={"X-RIO-Filename": "later.fit", "Content-Type": "application/octet-stream", "Origin": ORIGIN},
    )
    if posted.status_code != 200:
        raise AssertionError(posted.text)
    rows = getattr(directory, "api_run_hr_samples", {}).get(user_id) or []
    if not rows:
        raise AssertionError("opted-in upload stored no stream")
    opened = unpack_samples(rows[0]["samples"])
    if opened is None or [sample["t_s"] for sample in opened["samples"]] != [0, 2, 5, 9]:
        raise AssertionError(opened)


def test_migration_057_is_idempotent_and_own_row() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "create table if not exists public.run_hr_samples",
        "samples bytea not null",
        "packed-v1-gzip",
        "enable row level security",
        "revoke all on table public.run_hr_samples from public",
        "revoke all on table public.run_hr_samples from anon",
        "auth.uid() = user_id",
        "safe to run more than once",
        "primary key (user_id, activity_id)",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "samples jsonb" in lowered or "samples json" in lowered:
        raise AssertionError("jsonb")
    if "insert into" in lowered:
        raise AssertionError("057 writes a row")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if names[-1] != "058_lthr_and_hr_suggestions.sql":
        raise AssertionError(names[-1])
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "057_run_hr_samples.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")


def test_measured_packed_size_for_a_45_minute_run() -> None:
    seconds = 45 * 60
    times = list(range(seconds))
    record = normalize_record(
        source="fit",
        activity_id="size1",
        start_time=START.isoformat(),
        times=times,
        hr=[140] * seconds,
        cadence=[170] * seconds,
        speed=[3.1] * seconds,
        altitude=[12] * seconds,
        cadence_kind="spm",
    )
    packed = pack_samples(record)
    size = len(packed)
    estimate = size * 5 * 13 * 1000
    Path("/tmp/hr02b-size.txt").write_text(f"packed={size} estimate_1000={estimate}\n", encoding="utf-8")
    if size <= 0:
        raise AssertionError(size)
    if estimate >= 400 * 1024 * 1024:
        raise AssertionError(estimate)


def _zones() -> list[dict]:
    return [
        {"zone": 1, "name": "Recovery", "low_bpm": 100, "high_bpm": 120},
        {"zone": 2, "name": "Easy / long", "low_bpm": 121, "high_bpm": 144},
        {"zone": 3, "name": "Tempo", "low_bpm": 145, "high_bpm": 160},
        {"zone": 4, "name": "Threshold", "low_bpm": 161, "high_bpm": 175},
        {"zone": 5, "name": "VO2max / race", "low_bpm": 176, "high_bpm": 190},
    ]


def _activity_row() -> dict:
    return {
        "user_id": OWNER,
        "activity_id": "hr1",
        "name": "Run",
        "sport_type": "Run",
        "start_local": "2026-12-11T07:00:00",
        "confirmed": False,
        "reason_code": "activity_intervals_hub",
        "average_hr": 152,
        "max_hr": 181,
        "hr_stream_status": None,
    }


def _hub_activity() -> dict:
    return {
        "id": "hr1",
        "type": "Run",
        "start_date_local": "2026-12-11T07:00:00",
        "has_heartrate": True,
        "average_heartrate": 152,
        "max_heartrate": 181,
        "stream_types": ["time", "heartrate", "cadence"],
    }


def _streams_body() -> list:
    times = list(range(8))
    return [
        {"type": "time", "data": times},
        {"type": "heartrate", "data": [140, 141, 142, 143, 144, 143, 142, 141]},
        {"type": "cadence", "data": [87] * 8},
        {"type": "velocity_smooth", "data": [3.2] * 8},
        {"type": "altitude", "data": [10] * 8},
    ]


def _tcx_points() -> bytes:
    points = []
    for index, bpm in enumerate((160, 162, 166, 164)):
        stamp = (START + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%SZ")
        points.append(
            "<Trackpoint>"
            f"<Time>{stamp}</Time>"
            f"<HeartRateBpm><Value>{bpm}</Value></HeartRateBpm>"
            "<Cadence>84</Cadence>"
            f"<DistanceMeters>{index * 3}</DistanceMeters>"
            "</Trackpoint>"
        )
    return (
        '<?xml version="1.0"?>'
        '<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
        "<Activities><Activity Sport=\"Running\">"
        "<Id>2026-12-10T12:00:00Z</Id>"
        '<Lap StartTime="2026-12-10T12:00:00Z">'
        "<TotalTimeSeconds>4</TotalTimeSeconds>"
        "<DistanceMeters>12</DistanceMeters>"
        "<AverageHeartRateBpm><Value>163</Value></AverageHeartRateBpm>"
        "<MaximumHeartRateBpm><Value>166</Value></MaximumHeartRateBpm>"
        "<Track>" + "".join(points) + "</Track>"
        "</Lap></Activity></Activities></TrainingCenterDatabase>"
    ).encode()


def _fit_records(offsets: list[int], rates: list[int], *, cadence: int, fractional: int) -> bytes:
    fields = ((253, 4, 0x86), (3, 1, 0x02), (4, 1, 0x02), (53, 1, 0x02), (73, 4, 0x86))
    parts = _definition(0, 20, fields)
    for offset, hr in zip(offsets, rates):
        stamp = RAW_START + offset
        parts += bytes([0]) + stamp.to_bytes(4, "little") + bytes([hr, cadence, fractional]) + (3200).to_bytes(4, "little")
    parts += _definition(1, 19, ((7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86)))
    ms = (max(offsets) * 1000 or 1000).to_bytes(4, "little")
    parts += bytes([1]) + ms + ms + (1000 * 100).to_bytes(4, "little")
    parts += _definition(2, 18, ((2, 4, 0x86), (5, 1, 0x00), (7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86), (16, 1, 0x02), (17, 1, 0x02), (25, 2, 0x84), (26, 2, 0x84)))
    payload = RAW_START.to_bytes(4, "little") + bytes([1])
    payload += (max(offsets) * 1000 or 1000).to_bytes(4, "little")
    payload += (max(offsets) * 1000 or 1000).to_bytes(4, "little")
    payload += (1000 * 100).to_bytes(4, "little")
    payload += bytes([150, 153])
    payload += (0).to_bytes(2, "little") + (1).to_bytes(2, "little")
    parts += bytes([2]) + payload
    head = bytes([12, 0x20]) + (2132).to_bytes(2, "little") + len(parts).to_bytes(4, "little") + b".FIT"
    return head + parts


def _definition(local: int, global_num: int, fields: tuple) -> bytes:
    body = bytes([0, 0]) + global_num.to_bytes(2, "little") + bytes([len(fields)])
    for number, size, base in fields:
        body += bytes([number, size, base])
    return bytes([0x40 | local]) + body
