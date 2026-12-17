# test_upload_routes.py — an uploaded file is stored once and does not count.

"""Synthetic bytes only. No athlete file, no network, and no temp file.

T9 posts the same run twice and stores one row. The idempotency key is
the INT-09 run match: start within 60 seconds, distance within 1 percent,
duration within 2 percent, and the activity id from the file bytes.
"""

from __future__ import annotations

import asyncio
import gzip
import logging
import math
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.activity_dedupe import dedupe_rows
from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG
from api.intervals_import import import_activities
from api.main import create_app
from api.upload_routes import SOURCE_LABEL, UploadGate, read_upload
from engines.activity_source import counts_toward_number
from ui.activity_files import MAX_UPLOAD_BYTES, ActivityFileError
from ui.cloud_store import MemoryDirectory
from ui.intervals_store import TABLE_ACTIVITIES, activity_counts, list_activities

ORIGIN = "http://localhost:3000"
PATH = "/activities/upload"
SECRET = "SECRETFILE"
NAME = "secret-name.gpx"

_LAT = 1000 / 6_371_000 * 180 / math.pi


class MemoryClient:
    """In-memory stand-in. It does not open a socket."""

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

    def execute(self) -> SimpleNamespace:
        rows = self.client.tables.setdefault(self.name, [])
        if self.op == "upsert":
            row = dict(self.payload or {})
            rows[:] = [item for item in rows if not _same(item, row)]
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = [item for item in rows if _match(item, self.filters)]
        if self.op == "delete":
            self.client.tables[self.name] = [item for item in rows if not _match(item, self.filters)]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


class _Body:
    def __init__(self, length: int, chunks: list[bytes]) -> None:
        self.headers = {"content-length": str(length)}
        self._chunks = chunks
        self.read = False

    async def stream(self):
        self.read = True
        for chunk in self._chunks:
            yield chunk


def _same(item: dict, row: dict) -> bool:
    return item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id")


def _match(item: dict, filters: list[tuple[str, object]]) -> bool:
    return all(item.get(key) == value for key, value in filters)


def _clear(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)


def _gpx(comment: str = "") -> bytes:
    note = f"<!-- {comment} -->" if comment else ""
    return (
        '<?xml version="1.0"?>'
        f"{note}"
        "<gpx>"
        "<trk><trkseg>"
        '<trkpt lat="0" lon="0"><time>2026-06-01T12:00:00Z</time></trkpt>'
        f'<trkpt lat="{_LAT:.8f}" lon="0"><time>2026-06-01T12:10:00Z</time></trkpt>'
        "</trkseg></trk></gpx>"
    ).encode()


def _client(monkeypatch, directory: MemoryDirectory | None = None) -> tuple[TestClient, MemoryClient, MemoryDirectory]:
    _clear(monkeypatch)
    directory = directory or MemoryDirectory()
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    store = MemoryClient()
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


def _post(client: TestClient, payload: bytes, name: str, origin: str | None = ORIGIN):
    headers = {"X-RIO-Filename": name, "Content-Type": "application/octet-stream"}
    if origin is not None:
        headers["Origin"] = origin
    return client.post(PATH, content=payload, headers=headers)


def _hidden(text: str) -> None:
    for banned in (SECRET, NAME, "goal_time", "1:40", "score", "probability", "readiness"):
        if banned in text:
            raise AssertionError(banned)


def test_t9_uploading_the_same_file_twice_never_duplicates(monkeypatch) -> None:
    """T9. The same file, and a second file of the same run, store one row."""
    client, store, directory = _client(monkeypatch)
    status = client.get("/intervals/status")
    if status.status_code != 404 or status.json() != {"detail": "Not Found"}:
        raise AssertionError(status.text)
    user_id = _sign(directory, client, "ada@example.com")
    blob = _gpx()
    log, handler, previous, propagate, lines = _capture()
    try:
        first = _post(client, blob, NAME)
        if first.status_code != 200:
            raise AssertionError(first.text)
        _hidden(first.text)
        body = first.json()
        if body["source_label"] != SOURCE_LABEL or body["stored"] != 1 or body["duplicate"] != 0:
            raise AssertionError(body)
        row = body["activities"][0]
        if row["confirmed"] is not False or row["counts"] is not False or row["pace_anchor"] is not False:
            raise AssertionError(row)
        if row["unconfirmed"] is not True or row["source_label"] != "Upload" or row["matched"] is not True:
            raise AssertionError(row)
        if row["reason_code"] != "activity_intervals_hub":
            raise AssertionError(row)
        again = _post(client, blob, NAME)
        if again.status_code != 200 or again.json()["stored"] != 0 or again.json()["duplicate"] != 1:
            raise AssertionError(again.text)
        _hidden(again.text)
        other = _post(client, _gpx(SECRET), "other-name.gpx")
        if other.status_code != 200 or other.json()["stored"] != 0 or other.json()["duplicate"] != 1:
            raise AssertionError(other.text)
        _hidden(other.text)
    finally:
        _release(log, handler, previous, propagate)
    rows = list_activities(store, user_id)
    if len(rows) != 1:
        raise AssertionError(rows)
    stored = rows[0]
    if stored["hub_source"] != "upload" or stored["confirmed"] is not False or stored["strava_stub"] is True:
        raise AssertionError(stored)
    if activity_counts(stored) or counts_toward_number(stored):
        raise AssertionError(stored)
    if stored.get("pace_anchor") is True or "goal_time" in stored or SECRET in str(stored) or NAME in str(stored):
        raise AssertionError(stored)
    shown = dedupe_rows([], [stored])
    if len(shown) != 1 or shown[0].get("source_label") != "Upload":
        raise AssertionError(shown)
    if any(NAME in line or SECRET in line or not line.startswith("upload ") for line in lines):
        raise AssertionError(lines)
    if lines != ["upload " + stored["activity_id"]]:
        raise AssertionError(lines)
    if directory.plans[user_id][0]["actuals"] != {}:
        raise AssertionError("the upload changed the season")
    source = (ROOT / "api" / "upload_routes.py").read_text(encoding="utf-8")
    for banned in ("NamedTemporaryFile", "mkstemp", "write_bytes", "write_text"):
        if banned in source:
            raise AssertionError(banned)


def test_oversize_is_refused_before_the_body_is_read(monkeypatch) -> None:
    declared = _Body(MAX_UPLOAD_BYTES + 1, [b"x" * 32])

    async def _check() -> None:
        try:
            await read_upload(declared)
        except ActivityFileError as exc:
            if exc.code != "oversize" or str(exc) != "activity file was too large":
                raise AssertionError((exc.code, str(exc))) from None
        else:
            raise AssertionError("an oversize body was accepted")

    asyncio.run(_check())
    if declared.read:
        raise AssertionError("the body was read")
    client, store, directory = _client(monkeypatch)
    user_id = _sign(directory, client, "ada@example.com")
    huge = _post(client, b"x" * (MAX_UPLOAD_BYTES + 1), "run.fit")
    if huge.status_code != 413 or huge.json()["detail"] != "activity file was too large":
        raise AssertionError(huge.text)
    if list_activities(store, user_id):
        raise AssertionError("an oversize file was stored")


def test_bomb_is_refused(monkeypatch) -> None:
    client, store, directory = _client(monkeypatch)
    user_id = _sign(directory, client, "ada@example.com")
    blob = gzip.compress(b"\0" * 200_000)
    if len(blob) * 100 >= 200_000:
        raise AssertionError((len(blob), 200_000))
    refused = _post(client, blob, "run.gpx.gz")
    if refused.status_code != 400 or refused.json()["detail"] != "activity file compression was refused":
        raise AssertionError(refused.text)
    if NAME in refused.text or list_activities(store, user_id):
        raise AssertionError(refused.text)


def test_wrong_type_is_refused(monkeypatch) -> None:
    client, store, directory = _client(monkeypatch)
    user_id = _sign(directory, client, "ada@example.com")
    refused = _post(client, b"not-a-run", "notes.txt")
    if refused.status_code != 400 or refused.json()["detail"] != "activity file type was refused":
        raise AssertionError(refused.text)
    missing = _post(client, _gpx(), "file.bin")
    if missing.status_code != 400 or missing.json()["detail"] != "activity file type was refused":
        raise AssertionError(missing.text)
    if list_activities(store, user_id):
        raise AssertionError("a refused file was stored")


def test_unauthenticated_upload_is_401(monkeypatch) -> None:
    client, store, _directory = _client(monkeypatch)
    guest = _post(client, _gpx(), NAME)
    if guest.status_code != 401 or guest.json() != {"detail": "Sign in again."}:
        raise AssertionError(guest.text)
    if store.tables[TABLE_ACTIVITIES]:
        raise AssertionError("a signed-out upload was stored")


def test_cross_user_isolation(monkeypatch) -> None:
    directory = MemoryDirectory()
    client, store, _directory = _client(monkeypatch, directory)
    ada = _sign(directory, client, "ada@example.com")
    saved = _post(client, _gpx(), NAME)
    if saved.status_code != 200 or saved.json()["stored"] != 1:
        raise AssertionError(saved.text)
    ada_id = saved.json()["activities"][0]["activity_id"]
    bob_client = TestClient(client.app, base_url="https://testserver")
    bob = _sign(directory, bob_client, "bob@example.com")
    if list_activities(store, bob):
        raise AssertionError("Ada's run was listed for Bob")
    bob_saved = _post(bob_client, _gpx("bob-only"), "bob.gpx")
    if bob_saved.status_code != 200 or bob_saved.json()["stored"] != 1:
        raise AssertionError(bob_saved.text)
    bob_id = bob_saved.json()["activities"][0]["activity_id"]
    ada_rows = list_activities(store, ada)
    bob_rows = list_activities(store, bob)
    if len(ada_rows) != 1 or ada_rows[0]["activity_id"] != ada_id:
        raise AssertionError(ada_rows)
    if len(bob_rows) != 1 or bob_rows[0]["activity_id"] != bob_id or bob_id == ada_id:
        raise AssertionError(bob_rows)
    if any(row.get("user_id") != ada for row in ada_rows):
        raise AssertionError(ada_rows)
    if any(row.get("user_id") != bob for row in bob_rows):
        raise AssertionError(bob_rows)


def test_upload_stores_when_the_intervals_guard_is_closed(monkeypatch) -> None:
    _clear(monkeypatch)
    store = MemoryClient()
    body = {
        "id": "f0123456789abcde",
        "type": "Run",
        "source": "upload",
        "start_date_local": "2026-06-01T12:00:00",
        "distance": 1000,
        "moving_time": 600,
    }
    closed = import_activities(store, "athlete-1", [body], allow_closed=False)
    if closed or list_activities(store, "athlete-1"):
        raise AssertionError(closed)
    saved = import_activities(store, "athlete-1", [body], allow_closed=True)
    if len(saved) != 1 or saved[0]["pace_anchor"] is not False or saved[0]["counts"] is not False:
        raise AssertionError(saved)
    if saved[0]["confirmed"] is not False or saved[0]["hub_source"] != "upload":
        raise AssertionError(saved)
    rows = list_activities(store, "athlete-1")
    if len(rows) != 1 or activity_counts(rows[0]) or counts_toward_number(rows[0]):
        raise AssertionError(rows)


def test_origin_is_required(monkeypatch) -> None:
    client, store, directory = _client(monkeypatch)
    user_id = _sign(directory, client, "ada@example.com")
    missing = _post(client, _gpx(), NAME, origin=None)
    if missing.status_code != 403 or missing.json()["detail"] != "Upload from this page was refused.":
        raise AssertionError(missing.text)
    evil = _post(client, _gpx(), NAME, origin="https://evil.example")
    if evil.status_code != 403 or evil.json()["detail"] != "Upload from this page was refused.":
        raise AssertionError(evil.text)
    if list_activities(store, user_id):
        raise AssertionError("a cross-origin upload was stored")


def test_rate_limit_is_per_user(monkeypatch) -> None:
    directory = MemoryDirectory()
    client, store, _directory = _client(monkeypatch, directory)
    client.app.state.upload_gate = UploadGate(limit=1, window=900)
    ada = _sign(directory, client, "ada@example.com")
    first = _post(client, _gpx(), NAME)
    if first.status_code != 200:
        raise AssertionError(first.text)
    blocked = _post(client, _gpx("later"), "later.gpx")
    if blocked.status_code != 429 or blocked.json()["detail"] != "Too many uploads. Try again later.":
        raise AssertionError(blocked.text)
    bob_client = TestClient(client.app, base_url="https://testserver")
    bob = _sign(directory, bob_client, "bob@example.com")
    allowed = _post(bob_client, _gpx("bob"), "bob.gpx")
    if allowed.status_code != 200 or allowed.json()["stored"] != 1:
        raise AssertionError(allowed.text)
    if len(list_activities(store, ada)) != 1 or len(list_activities(store, bob)) != 1:
        raise AssertionError("the limit stored a second row or blocked the other account")


def _capture():
    found: list[str] = []
    log = logging.getLogger("rio.upload")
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
