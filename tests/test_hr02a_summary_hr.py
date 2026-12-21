# test_hr02a_summary_hr.py — summary average and max HR stay on synced and uploaded runs.

"""Synthetic hub bodies and fake FIT/TCX bytes only. No athlete file."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.activity_dedupe import dedupe_rows
from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG
from api.intervals_import import import_activities, summary_bpm
from api.main import create_app
from api.screens import _match_block, logged_activities
from api.upload_routes import _hub_from_row
from ui.activity_data import activity_view
from ui.activity_files import parse_activity_file
from ui.cloud_store import MemoryDirectory
from ui.intervals_store import TABLE_ACTIVITIES, list_activities, put_activities

OWNER = "athlete-1"
ORIGIN = "http://localhost:3000"
MIGRATION = ROOT / "supabase" / "migrations" / "056_intervals_summary_hr.sql"
START = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)
RAW_START = int((START - FIT_EPOCH).total_seconds())
_SESSION = (
    (2, 4, 0x86),
    (5, 1, 0x00),
    (7, 4, 0x86),
    (8, 4, 0x86),
    (9, 4, 0x86),
    (16, 1, 0x02),
    (17, 1, 0x02),
    (25, 2, 0x84),
    (26, 2, 0x84),
)
_LAP = ((7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86), (15, 1, 0x02), (16, 1, 0x02))
_SESSION_PLAIN = (
    (2, 4, 0x86),
    (5, 1, 0x00),
    (7, 4, 0x86),
    (8, 4, 0x86),
    (9, 4, 0x86),
    (25, 2, 0x84),
    (26, 2, 0x84),
)
_LAP_PLAIN = ((7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86))


class MemoryClient:
    def __init__(self, *, missing_hr: bool = False) -> None:
        self.tables: dict[str, list[dict]] = {TABLE_ACTIVITIES: []}
        self.missing_hr = missing_hr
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

    def execute(self):
        rows = self.client.tables.setdefault(self.name, [])
        if self.op == "upsert":
            row = dict(self.payload or {})
            self.client.writes += 1
            if self.client.missing_hr and any(key in row for key in ("average_hr", "max_hr", "hr_stream_status")):
                raise RuntimeError("Could not find the 'average_hr' column of 'intervals_activities' in the schema cache")
            rows[:] = [
                item
                for item in rows
                if not (item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id"))
            ]
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = [item for item in rows if all(item.get(key) == value for key, value in self.filters)]
        if self.op == "delete":
            self.client.tables[self.name] = [
                item for item in rows if not all(item.get(key) == value for key, value in self.filters)
            ]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "1")
    monkeypatch.setenv("RIO_INTERVALS_CLIENT_ID", "x")
    monkeypatch.setenv("RIO_INTERVALS_CLIENT_SECRET", "x")
    monkeypatch.setenv("RIO_INTERVALS_WEBHOOK_SECRET", "x")
    monkeypatch.setenv("RIO_INTERVALS_REDIRECT_URI", "x")
    for name in CREDENTIAL_NAMES:
        if not monkeypatch:
            raise AssertionError(name)


def _athlete() -> dict:
    return {"profile_mark": "2:10.0"}


def _hub(**extra) -> dict:
    body = {
        "id": "hr1",
        "start_date_local": "2026-06-02T07:00:00",
        "distance": 5600,
        "moving_time": 2000,
        "elapsed_time": 2100,
        "type": "Run",
        "icu_intervals": [
            {"type": "WARMUP", "distance": 1600, "elapsed_time": 600},
            {"type": "WORK", "distance": 400, "elapsed_time": 62},
            {"type": "RECOVERY", "distance": 0, "elapsed_time": 90},
            {"type": "WORK", "distance": 400, "elapsed_time": 62},
        ],
    }
    body.update(extra)
    return body


def test_intervals_summary_hr_is_stored_without_an_extra_call(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    payload = _hub(average_heartrate=152, max_heartrate=181)
    source = (ROOT / "api" / "intervals_import.py").read_text(encoding="utf-8")
    if "intervals_client" in source or "urlopen" in source:
        raise AssertionError("import grew a hub call")
    done = import_activities(store, OWNER, [payload], athlete=_athlete())
    stored = list_activities(store, OWNER)
    if len(done) != 1 or len(stored) != 1:
        raise AssertionError((done, stored))
    if stored[0]["average_hr"] != 152 or stored[0]["max_hr"] != 181:
        raise AssertionError(stored[0])
    if stored[0].get("hr_stream_status") is not None:
        raise AssertionError(stored[0])
    if done[0].get("average_hr") != 152 or done[0].get("max_hr") != 181:
        raise AssertionError(done[0])


def test_zero_and_out_of_range_summary_hr_store_null(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    for average, maximum in ((0, 181), (250, 181), (152, 0), (152, 250), (29, 180), (152, 231)):
        store.tables[TABLE_ACTIVITIES] = []
        payload = _hub(id="hrz", average_heartrate=average, max_heartrate=maximum)
        import_activities(store, OWNER, [payload], athlete=_athlete())
        stored = list_activities(store, OWNER)[0]
        if average in (0, 250, 29) and stored["average_hr"] is not None:
            raise AssertionError(stored)
        if maximum in (0, 250, 231) and stored["max_hr"] is not None:
            raise AssertionError(stored)
        if stored["average_hr"] == 0 or stored["max_hr"] == 0:
            raise AssertionError(stored)
    if summary_bpm(0) is not None or summary_bpm(250) is not None:
        raise AssertionError("out of range kept")
    if summary_bpm(30) != 30 or summary_bpm(230) != 230:
        raise AssertionError("edge bpm dropped")


def test_strava_stub_stores_null_hr(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    payload = _hub(average_heartrate=152, max_heartrate=181, source="STRAVA")
    import_activities(store, OWNER, [payload], athlete=_athlete())
    stored = list_activities(store, OWNER)[0]
    if stored["average_hr"] is not None or stored["max_hr"] is not None:
        raise AssertionError(stored)
    if stored.get("strava_stub") is not True:
        raise AssertionError(stored)


def test_missing_hr_columns_still_store_the_run(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient(missing_hr=True)
    payload = _hub(average_heartrate=152, max_heartrate=181)
    done = import_activities(store, OWNER, [payload], athlete=_athlete())
    stored = list_activities(store, OWNER)
    if len(done) != 1 or len(stored) != 1:
        raise AssertionError((done, stored))
    if stored[0]["activity_id"] != "hr1":
        raise AssertionError(stored[0])
    if stored[0].get("average_hr") is not None or stored[0].get("max_hr") is not None:
        raise AssertionError(stored[0])
    if store.writes < 2:
        raise AssertionError(store.writes)


def test_classifier_laps_and_plan_stay_the_same_apart_from_hr(monkeypatch) -> None:
    _env(monkeypatch)
    plain = MemoryClient()
    heart = MemoryClient()
    base = _hub()
    with_hr = _hub(average_heartrate=152, max_heartrate=181)
    first = import_activities(plain, OWNER, [base], athlete=_athlete())[0]
    second = import_activities(heart, OWNER, [with_hr], athlete=_athlete())[0]
    for key in ("classification", "splits", "reference", "distance_m", "moving_seconds", "pace_anchor", "counts"):
        if first.get(key) != second.get(key):
            raise AssertionError((key, first.get(key), second.get(key)))
    if second.get("average_hr") != 152:
        raise AssertionError(second)


def test_fit_session_hr_is_kept() -> None:
    row = parse_activity_file(_fit_session_hr(152, 181), "run.fit")[0]
    if row.get("average_hr") != 152 or row.get("max_hr") != 181:
        raise AssertionError(row)


def test_fit_without_session_hr_falls_back_to_laps() -> None:
    row = parse_activity_file(_fit_lap_hr(), "run.fit")[0]
    # 400 s at 140 and 1100 s at 160 -> (400*140 + 1100*160) / 1500 = 154.666 -> 155
    if row.get("average_hr") != 155 or row.get("max_hr") != 178:
        raise AssertionError(row)


def test_fit_without_any_hr_stores_null() -> None:
    row = parse_activity_file(_fit_plain(), "run.fit")[0]
    if row.get("average_hr") is not None or row.get("max_hr") is not None:
        raise AssertionError(row)


def test_tcx_lap_hr_is_time_weighted() -> None:
    row = parse_activity_file(_tcx_hr(), "run.tcx")[0]
    # 400 s at 140 and 500 s at 160 -> (400*140 + 500*160) / 900 = 151.111 -> 151
    if row.get("average_hr") != 151 or row.get("max_hr") != 176:
        raise AssertionError(row)


def test_upload_carries_hr_through_hub_shape_and_store(monkeypatch) -> None:
    parsed = parse_activity_file(_fit_session_hr(152, 181), "run.fit")[0]
    hub = _hub_from_row(parsed)
    if hub.get("average_hr") != 152 or hub.get("max_hr") != 181:
        raise AssertionError(hub)
    if "secret-name" in str(hub) or hub.get("name") != "Run":
        raise AssertionError(hub)
    client, store, directory = _upload_client(monkeypatch)
    user_id = _sign(directory, client, "ada@example.com")
    posted = _post(client, _fit_session_hr(152, 181), "secret-name.fit")
    if posted.status_code != 200:
        raise AssertionError(posted.text)
    stored = list_activities(store, user_id)
    if len(stored) != 1 or stored[0]["average_hr"] != 152 or stored[0]["max_hr"] != 181:
        raise AssertionError(stored)
    if stored[0].get("hr_stream_status") not in (None, "not_opted_in", "no_hr", "unavailable"):
        raise AssertionError(stored[0])
    tcx = _post(client, _tcx_hr(), "run.tcx")
    if tcx.status_code != 200:
        raise AssertionError(tcx.text)
    rows = {row["activity_id"]: row for row in list_activities(store, user_id)}
    tcx_row = [row for row in rows.values() if row.get("average_hr") == 151]
    if not tcx_row or tcx_row[0]["max_hr"] != 176:
        raise AssertionError(rows)


def test_upload_still_succeeds_when_hr_columns_are_missing(monkeypatch) -> None:
    client, store, directory = _upload_client(monkeypatch, missing_hr=True)
    user_id = _sign(directory, client, "ada@example.com")
    posted = _post(client, _fit_session_hr(152, 181), "run.fit")
    if posted.status_code != 200 or posted.json().get("stored") != 1:
        raise AssertionError(posted.text)
    stored = list_activities(store, user_id)
    if len(stored) != 1:
        raise AssertionError(stored)
    if stored[0].get("average_hr") is not None:
        raise AssertionError(stored[0])


def test_display_reads_stored_average_hr() -> None:
    shown = activity_view({"average_hr": 152, "name": "Run", "date": "2026-06-02"})
    header = {label: value for label, value in shown["header"]}
    if header.get("Avg HR") != "152 bpm":
        raise AssertionError(shown)
    blank = activity_view({"name": "Run", "date": "2026-06-02"})
    blank_header = {label: value for label, value in blank["header"]}
    if blank_header.get("Avg HR") != "—":
        raise AssertionError(blank)
    block = _match_block({"average_hr": 152, "work_m": 800, "reps": []}, "km")
    if not block or block.get("heart_rate") != "152 bpm":
        raise AssertionError(block)
    logged = logged_activities(
        [{"id": "intervals-hr1", "date": "2026-06-02", "name": "Run", "average_hr": 152, "work_m": 800}],
        "km",
    )
    if not logged or logged[0].get("heart_rate") != "152 bpm":
        raise AssertionError(logged)
    hub = dedupe_rows([], [{"activity_id": "hr1", "start_local": "2026-06-02", "average_hr": 152, "max_hr": 181}])
    if not hub or hub[0].get("heart_rate") != 152 or hub[0].get("average_hr") != 152:
        raise AssertionError(hub)


def test_migration_056_is_idempotent_and_service_role_only() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "add column if not exists average_hr smallint",
        "add column if not exists max_hr smallint",
        "add column if not exists hr_stream_status text",
        "average_hr >= 30 and average_hr <= 230",
        "max_hr >= 30 and max_hr <= 230",
        "not_opted_in",
        "unavailable",
        "no_hr",
        "budget",
        "enable row level security",
        "revoke all on table public.intervals_activities from public",
        "revoke all on table public.intervals_activities from anon",
        "grant all on table public.intervals_activities to service_role",
        "safe to run more than once",
        "do $$",
        "intervals_activities",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered:
        raise AssertionError("056 writes a row")
    if "grant" in lowered and " to public" in lowered:
        raise AssertionError("public grant")
    if "grant" in lowered and " to anon" in lowered:
        raise AssertionError("anon grant")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if names[-1] != "058_lthr_and_hr_suggestions.sql":
        raise AssertionError(names[-1])
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "056_intervals_summary_hr.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")


def test_store_refuses_to_keep_zero() -> None:
    store = MemoryClient()
    put_activities(
        store,
        OWNER,
        [
            {
                "activity_id": "z1",
                "name": "Run",
                "sport_type": "Run",
                "start_local": "2026-06-02",
                "average_hr": 0,
                "max_hr": 0,
            }
        ],
    )
    stored = list_activities(store, OWNER)[0]
    if stored["average_hr"] is not None or stored["max_hr"] is not None:
        raise AssertionError(stored)


def _upload_client(monkeypatch, *, missing_hr: bool = False):
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)
    directory = MemoryDirectory()
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    store = MemoryClient(missing_hr=missing_hr)
    app.state.intervals_client = store
    return TestClient(app, base_url="https://testserver"), store, directory


def _sign(directory: MemoryDirectory, client: TestClient, email: str) -> str:
    directory.sign_up(email, "correct-horse", "Ada")
    signed = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    user_id = directory.by_email[email]
    directory.plans[user_id] = [
        {
            "user_id": user_id,
            "goal_date": "2027-12-01",
            "current_time": "2:10.0",
            "goal_time": "1:40.0",
            "plan": {"sessions": [{"date": "2026-06-01", "template_id": "aer_8000_r0_x1"}]},
            "actuals": {},
        }
    ]
    return user_id


def _post(client: TestClient, payload: bytes, name: str):
    return client.post(
        "/activities/upload",
        content=payload,
        headers={"X-RIO-Filename": name, "Content-Type": "application/octet-stream", "Origin": ORIGIN},
    )


def _fit_session_hr(average: int, maximum: int) -> bytes:
    parts = _definition(1, 19, _LAP_PLAIN)
    parts += _lap_plain(1, 400, 2000)
    parts += _lap_plain(1, 1100, 3000)
    parts += _definition(2, 18, _SESSION)
    parts += _session_payload(2, average=average, maximum=maximum, laps=2)
    return _wrap(parts)


def _fit_lap_hr() -> bytes:
    parts = _definition(1, 19, _LAP)
    parts += _lap_hr_payload(1, 400, 2000, 140, 160)
    parts += _lap_hr_payload(1, 1100, 3000, 160, 178)
    parts += _definition(2, 18, _SESSION_PLAIN)
    parts += _session_plain(2, laps=2)
    return _wrap(parts)


def _fit_plain() -> bytes:
    parts = _definition(1, 19, _LAP_PLAIN)
    parts += _lap_plain(1, 400, 2000)
    parts += _lap_plain(1, 1100, 3000)
    parts += _definition(2, 18, _SESSION_PLAIN)
    parts += _session_plain(2, laps=2)
    return _wrap(parts)


def _definition(local: int, global_num: int, fields: tuple) -> bytes:
    body = bytes([0, 0]) + global_num.to_bytes(2, "little") + bytes([len(fields)])
    for number, size, base in fields:
        body += bytes([number, size, base])
    return bytes([0x40 | local]) + body


def _session_payload(local: int, *, average: int, maximum: int, laps: int) -> bytes:
    payload = RAW_START.to_bytes(4, "little")
    payload += bytes([1])
    payload += (1500 * 1000).to_bytes(4, "little")
    payload += (1500 * 1000).to_bytes(4, "little")
    payload += (5000 * 100).to_bytes(4, "little")
    payload += bytes([average, maximum])
    payload += (0).to_bytes(2, "little")
    payload += laps.to_bytes(2, "little")
    return bytes([local]) + payload


def _session_plain(local: int, *, laps: int) -> bytes:
    payload = RAW_START.to_bytes(4, "little")
    payload += bytes([1])
    payload += (1500 * 1000).to_bytes(4, "little")
    payload += (1500 * 1000).to_bytes(4, "little")
    payload += (5000 * 100).to_bytes(4, "little")
    payload += (0).to_bytes(2, "little")
    payload += laps.to_bytes(2, "little")
    return bytes([local]) + payload


def _lap_plain(local: int, seconds: int, distance: int) -> bytes:
    ms = (seconds * 1000).to_bytes(4, "little")
    dist = (distance * 100).to_bytes(4, "little")
    return bytes([local]) + ms + ms + dist


def _lap_hr_payload(local: int, seconds: int, distance: int, average: int, maximum: int) -> bytes:
    return _lap_plain(local, seconds, distance) + bytes([average, maximum])


def _wrap(data: bytes) -> bytes:
    head = bytes([12, 0x20]) + (2132).to_bytes(2, "little") + len(data).to_bytes(4, "little") + b".FIT"
    return head + data


def _tcx_hr() -> bytes:
    return (
        '<?xml version="1.0"?>'
        '<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
        "<Activities><Activity Sport=\"Running\">"
        "<Id>2026-06-01T12:00:00Z</Id>"
        '<Lap StartTime="2026-06-01T12:00:00Z">'
        "<TotalTimeSeconds>400</TotalTimeSeconds>"
        "<DistanceMeters>2000</DistanceMeters>"
        "<AverageHeartRateBpm><Value>140</Value></AverageHeartRateBpm>"
        "<MaximumHeartRateBpm><Value>168</Value></MaximumHeartRateBpm>"
        "</Lap>"
        '<Lap StartTime="2026-06-01T12:06:40Z">'
        "<TotalTimeSeconds>500</TotalTimeSeconds>"
        "<DistanceMeters>2500</DistanceMeters>"
        "<AverageHeartRateBpm><Value>160</Value></AverageHeartRateBpm>"
        "<MaximumHeartRateBpm><Value>176</Value></MaximumHeartRateBpm>"
        "</Lap>"
        "</Activity></Activities></TrainingCenterDatabase>"
    ).encode()
