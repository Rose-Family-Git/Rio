# test_cls02_persist.py — imported runs keep the classification Rio already computed.

"""Synthetic hub bodies and upload bytes only. No athlete file."""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG
from api.intervals_import import confirm_read, import_activities, save_day_laps
from api.main import create_app
from engines.classify import classify
from ui.activity_board import build_cards
from ui.cloud_store import MemoryDirectory
from ui.intervals_store import TABLE_ACTIVITIES, list_activities, put_activities

OWNER = "athlete-1"
OTHER = "athlete-2"
ORIGIN = "http://localhost:3000"
MIGRATION = ROOT / "supabase" / "migrations" / "054_intervals_classification.sql"
_LAT = 1000 / 6_371_000 * 180 / math.pi


class MemoryClient:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {TABLE_ACTIVITIES: []}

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
        from types import SimpleNamespace

        rows = self.client.tables.setdefault(self.name, [])
        if self.op == "upsert":
            row = dict(self.payload or {})
            rows[:] = [
                item
                for item in rows
                if not (item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id"))
            ]
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = [item for item in rows if all(item.get(key) == value for key, value in self.filters)]
        if self.op == "delete":
            self.client.tables[self.name] = [item for item in rows if not all(item.get(key) == value for key, value in self.filters)]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "1")
    monkeypatch.setenv("RIO_INTERVALS_CLIENT_ID", "x")
    monkeypatch.setenv("RIO_INTERVALS_CLIENT_SECRET", "x")
    monkeypatch.setenv("RIO_INTERVALS_WEBHOOK_SECRET", "x")
    monkeypatch.setenv("RIO_INTERVALS_REDIRECT_URI", "http://localhost:3000/intervals/callback")
    for name in CREDENTIAL_NAMES:
        if not monkeypatch:
            raise AssertionError(name)


def _athlete() -> dict:
    return {"profile_mark": "2:10.0"}


def _reps() -> dict:
    return {
        "id": "reps1",
        "start_date_local": "2026-06-02T07:00:00",
        "distance": 5600,
        "moving_time": 2000,
        "elapsed_time": 2100,
        "name": "Reps",
        "type": "Run",
        "icu_intervals": [
            {"type": "WARMUP", "distance": 1600, "elapsed_time": 600},
            {"type": "WORK", "distance": 400, "elapsed_time": 62},
            {"type": "RECOVERY", "distance": 0, "elapsed_time": 90},
            {"type": "WORK", "distance": 400, "elapsed_time": 62},
        ],
    }


def test_import_stores_the_classify_family(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    payload = _reps()
    done = import_activities(store, OWNER, [payload], athlete=_athlete())
    stored = list_activities(store, OWNER)
    if len(done) != 1 or len(stored) != 1:
        raise AssertionError((done, stored))
    expected = classify(
        {"intervals": done[0]["splits"], "date": done[0]["date"]},
        _athlete(),
        done[0]["date"],
    )
    if stored[0]["classification"]["family"] != expected["family"]:
        raise AssertionError((stored[0]["classification"], expected))
    if stored[0]["classification"]["family"] != done[0]["classification"]["family"]:
        raise AssertionError(stored[0]["classification"])
    if list_activities(store, OTHER):
        raise AssertionError("another user read the classification")


def test_a_legacy_null_classification_is_left_alone() -> None:
    store = MemoryClient()
    put_activities(
        store,
        OWNER,
        [
            {
                "activity_id": "old1",
                "name": "Run",
                "sport_type": "Run",
                "start_local": "2026-06-01",
                "distance_m": 8000,
                "moving_seconds": 3600,
            }
        ],
    )
    row = list_activities(store, OWNER)[0]
    if row.get("classification") is not None:
        raise AssertionError(row)
    cards = build_cards(
        [],
        [
            {
                "id": "intervals-old1",
                "date": "2026-06-01",
                "name": "Run",
                "distance_m": 8000,
                "moving_seconds": 3600,
                "source": "intervals",
            }
        ],
        [],
        current="2:10.0",
        goal="1:55.0",
        start=__import__("datetime").date(2026, 4, 19),
        goal_day=__import__("datetime").date(2027, 3, 19),
    )
    if cards and cards[0].get("classification"):
        raise AssertionError(cards[0])


def test_looks_right_and_lap_edit_recompute(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    import_activities(store, OWNER, [_reps()], athlete=_athlete())
    confirmed = confirm_read(store, OWNER, "reps1")
    if not isinstance(confirmed, dict) or confirmed.get("read_confirmed") is not True:
        raise AssertionError(confirmed)
    stored = list_activities(store, OWNER)[0]
    if stored["confirmed"] is True:
        raise AssertionError("looking right confirmed the activity")
    edited = [
        {"role": "work", "distance_m": 8000, "seconds": 3600},
    ]
    view = save_day_laps(store, OWNER, "2026-06-02", edited, _athlete())
    if not isinstance(view, dict):
        raise AssertionError(view)
    again = list_activities(store, OWNER)[0]
    expected = classify({"intervals": edited, "date": "2026-06-02"}, _athlete(), "2026-06-02")
    if again["classification"]["family"] != expected["family"]:
        raise AssertionError((again["classification"], expected))
    if again["splits"][0]["distance_m"] != 8000:
        raise AssertionError(again["splits"])


def _gpx() -> bytes:
    return (
        '<?xml version="1.0"?>'
        "<gpx>"
        "<trk><trkseg>"
        '<trkpt lat="0" lon="0"><time>2026-06-01T12:00:00Z</time></trkpt>'
        f'<trkpt lat="{_LAT:.8f}" lon="0"><time>2026-06-01T12:10:00Z</time></trkpt>'
        "</trkseg></trk></gpx>"
    ).encode()


def test_upload_reply_includes_classification(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)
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
    posted = client.post(
        "/activities/upload",
        content=_gpx(),
        headers={"Origin": ORIGIN, "X-RIO-Filename": "run.gpx", "Content-Type": "application/octet-stream"},
    )
    if posted.status_code != 200:
        raise AssertionError(posted.text)
    body = posted.json()
    if body.get("stored") != 1:
        raise AssertionError(body)
    labeled = body["activities"][0].get("classification")
    if not isinstance(labeled, dict) or not labeled.get("family"):
        raise AssertionError(body)
    stored = list_activities(store, user_id)[0]
    if stored["classification"]["family"] != labeled["family"]:
        raise AssertionError((stored, labeled))
    other = TestClient(app, base_url="https://testserver")
    directory.sign_up("bob@example.com", "correct-horse", "Bob")
    bob = other.post("/auth/sign-in", json={"email": "bob@example.com", "password": "correct-horse"})
    if bob.status_code != 200:
        raise AssertionError(bob.text)
    bob_id = directory.by_email["bob@example.com"]
    if list_activities(store, bob_id):
        raise AssertionError("another user read the classification")
    refused = other.post("/activities/" + stored["activity_id"] + "/looks-right")
    if refused.status_code not in (404, 401):
        raise AssertionError(refused.text)


def test_migration_054_is_idempotent_and_service_role_only() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "add column if not exists classification jsonb",
        "add column if not exists reference jsonb",
        "enable row level security",
        "revoke all on table public.intervals_activities from anon",
        "grant all on table public.intervals_activities to service_role",
        "safe to run more than once",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered:
        raise AssertionError("054 writes a row")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if names[-1] != "054_intervals_classification.sql":
        raise AssertionError(names[-1])
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "054_intervals_classification.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
