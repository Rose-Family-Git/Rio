# test_screen_optional_reads.py — optional HR, bike, and device reads fail loud.

"""Synthetic accounts only. Optional reads keep the page up, except a 401."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.errors import ApiError
from api.hr_consent import read_resting, read_streams
from api.identity import Principal
from api.main import create_app
from api.optional_reads import optional_read, reset_optional_warnings
from ui.cloud_store import CloudAuthError, MemoryDirectory

ORIGIN = "http://localhost:3000"
INPUTS = {
    "current_time": "2:02.9",
    "start_date": "2026-04-19",
    "goal_time": "1:55.0",
    "goal_date": "2027-03-19",
}
BIKE_503 = "Bike swaps could not be loaded. Run migration 020."
HR_503 = "Heart-rate details could not be loaded."
LOGGER = "rio.screens"


def _client(directory=None) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _signup(client: TestClient) -> None:
    created = client.post(
        "/auth/sign-up",
        json={
            "email": "ada@example.com",
            "password": "correct-horse",
            "name": "Ada",
            "legal_accepted": True,
            "legal_version": "2026-12-v1",
        },
    )
    if created.status_code != 200:
        raise AssertionError(created.text)


def _season(client: TestClient) -> dict:
    generated = client.post("/seasons", json=INPUTS)
    if generated.status_code != 200:
        raise AssertionError(generated.text)
    return generated.json()


def _ready() -> tuple[MemoryDirectory, TestClient, dict]:
    reset_optional_warnings()
    directory = MemoryDirectory()
    client = _client(directory)
    _signup(client)
    plan = _season(client)
    return directory, client, plan


def _session_day(plan: dict) -> str:
    sessions = plan["plan"]["sessions"]
    return str(sessions[0]["date"])


def _who(user_id: str = "athlete-1") -> Principal:
    return Principal(
        kind="hosted",
        email="ada@example.com",
        display_name="Ada",
        user_id=user_id,
        role="athlete",
        token="token-ada",
        refresh=None,
        seal=None,
        accounts_path=None,
        issued_at=0,
        sid="",
    )


def _log_text(caplog) -> str:
    return "\n".join(record.getMessage() for record in caplog.records) + "\n" + caplog.text


def _assert_no_secrets(caplog, *needles: str) -> None:
    blob = _log_text(caplog).lower()
    for needle in needles:
        if needle and needle.lower() in blob:
            raise AssertionError(f"log contained {needle!r}")


def _warnings(caplog, feature: str) -> list:
    found = []
    for record in caplog.records:
        if record.levelno == logging.WARNING and f"optional feature unavailable: {feature}:" in record.getMessage():
            found.append(record)
    return found


def _errors(caplog, feature: str) -> list:
    found = []
    for record in caplog.records:
        if record.levelno >= logging.ERROR and f"optional read failed: {feature}" in record.getMessage():
            found.append(record)
    return found


class _FailingQuery:
    def __init__(self, raiser) -> None:
        self.raiser = raiser
        self.op = "select"

    def select(self, *_args, **_kwargs):
        self.op = "select"
        return self

    def insert(self, *_args, **_kwargs):
        self.op = "insert"
        return self

    def upsert(self, *_args, **_kwargs):
        self.op = "upsert"
        return self

    def delete(self, *_args, **_kwargs):
        self.op = "delete"
        return self

    def eq(self, *_args, **_kwargs):
        return self

    def lt(self, *_args, **_kwargs):
        return self

    def gte(self, *_args, **_kwargs):
        return self

    def order(self, *_args, **_kwargs):
        return self

    def execute(self):
        from types import SimpleNamespace

        if self.op == "delete":
            return SimpleNamespace(data=[])
        raise self.raiser()


class _HostedHr:
    """Hosted stand-in. Fake ids only. Consent can succeed while a later table fails."""

    rio_hosted_tables = True

    def __init__(self, *, fail: str, error) -> None:
        self.fail = fail
        self.error = error
        self.sessions: dict[str, dict] = {}
        self.consent = {
            "streams_opt_in": True,
            "opt_in_at": "2026-12-01T00:00:00+00:00",
            "opt_in_version": "2026-12-v1",
            "updated_at": "2026-12-01T00:00:00+00:00",
        }

    def sign_in(self, email: object, password: object) -> dict:
        if password != "correct-horse":
            raise CloudAuthError("Email or password does not match.")
        return {
            "access_token": "token-ada",
            "refresh_token": "refresh-ada",
            "user_id": "athlete-1",
            "email": str(email),
            "display_name": "Ada",
            "role": "athlete",
        }

    def save_hosted_session(self, record: object) -> str:
        from ui.cloud_session import new_hosted_sid

        sid = new_hosted_sid()
        self.sessions[sid] = dict(record) if isinstance(record, dict) else {}
        return sid

    def load_hosted_session(self, sid: object) -> dict | None:
        row = self.sessions.get(sid) if isinstance(sid, str) else None
        return dict(row) if isinstance(row, dict) else None

    def user_id(self, access_token: object) -> str:
        if access_token != "token-ada":
            raise CloudAuthError("Sign in again.")
        return "athlete-1"

    def load_bundle(self, access_token: object) -> dict:
        self.user_id(access_token)
        return {"profile": {"timezone": "America/Los_Angeles", "display_name": "Ada", "email": "ada@example.com"}}

    def _user_client(self, token: object):
        self.user_id(token)
        directory = self

        class _Client:
            def table(self, name: str):
                if name == directory.fail:
                    return _FailingQuery(directory.error)
                if name == "hr_data_consent":
                    return _ConsentQuery(directory.consent)
                return _FailingQuery(lambda: RuntimeError('relation "other" does not exist'))

        return _Client()

    def _token_user(self, _client, access_token: str) -> str:
        return self.user_id(access_token)


class _ConsentQuery:
    def __init__(self, row: dict) -> None:
        self.row = row

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, *_args, **_kwargs):
        return self

    def execute(self):
        from types import SimpleNamespace

        return SimpleNamespace(data=[dict(self.row)])


def test_optional_read_warns_once_for_known_503() -> None:
    reset_optional_warnings()
    calls = {"n": 0}

    def boom():
        calls["n"] += 1
        raise ApiError(503, BIKE_503)

    if optional_read("bike_rows", boom, []) != []:
        raise AssertionError("fallback")
    if optional_read("bike_rows", boom, []) != []:
        raise AssertionError("second fallback")
    if calls["n"] != 2:
        raise AssertionError(calls)


def test_bike_503_keeps_plan_and_warns(monkeypatch, caplog) -> None:
    _directory, client, _plan = _ready()
    caplog.set_level(logging.WARNING, logger=LOGGER)

    def fail(_who, _directory):
        raise ApiError(503, BIKE_503)

    monkeypatch.setattr("api.bike_store.load_rows", fail)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    body = plan.json()
    if body.get("bikes"):
        raise AssertionError(body.get("bikes"))
    if "degraded" in body:
        raise AssertionError(body)
    warns = _warnings(caplog, "bike_rows")
    if len(warns) != 1:
        raise AssertionError(caplog.text)
    if _errors(caplog, "bike_rows"):
        raise AssertionError(caplog.text)
    _assert_no_secrets(caplog, "ada@example.com", "token-ada", "correct-horse")


def test_resting_503_keeps_home_and_warns(monkeypatch, caplog) -> None:
    _directory, client, _plan = _ready()
    caplog.set_level(logging.WARNING, logger=LOGGER)

    def fail(_who, _directory):
        raise ApiError(503, HR_503)

    monkeypatch.setattr("api.hr_consent.read_resting", fail)
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    if "degraded" in home.json():
        raise AssertionError(home.json())
    warns = _warnings(caplog, "resting_hr")
    if len(warns) != 1:
        raise AssertionError(caplog.text)
    _assert_no_secrets(caplog, "ada@example.com", "correct-horse")


def test_store_keyerror_keeps_page_and_logs_error(monkeypatch, caplog) -> None:
    _directory, client, plan = _ready()
    caplog.set_level(logging.ERROR, logger=LOGGER)
    day = _session_day(plan)

    def boom_rows(_who, _directory):
        raise KeyError("shape")

    def boom_resting(_who, _directory):
        raise TypeError("shape")

    def boom_streams(_who, _directory):
        raise KeyError("shape")

    monkeypatch.setattr("api.bike_store.load_rows", boom_rows)
    plan_page = client.get("/plan")
    if plan_page.status_code != 200:
        raise AssertionError(plan_page.text)
    if not _errors(caplog, "bike_rows"):
        raise AssertionError(caplog.text)
    if not any(record.exc_info for record in _errors(caplog, "bike_rows")):
        raise AssertionError("bike_rows error missed the traceback")

    monkeypatch.setattr("api.hr_consent.read_resting", boom_resting)
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    if not _errors(caplog, "resting_hr"):
        raise AssertionError(caplog.text)

    monkeypatch.setattr("api.hr_consent.read_streams", boom_streams)
    session = client.get(f"/sessions/{day}")
    if session.status_code != 200:
        raise AssertionError(session.text)
    if not _errors(caplog, "hr_streams"):
        raise AssertionError(caplog.text)
    _assert_no_secrets(caplog, "ada@example.com", "correct-horse")


def test_store_401_reaches_the_page(monkeypatch) -> None:
    _directory, client, plan = _ready()
    day = _session_day(plan)

    def unauthorized(*_args, **_kwargs):
        raise ApiError(401, "Sign in again.")

    monkeypatch.setattr("api.bike_store.load_rows", unauthorized)
    plan_page = client.get("/plan")
    if plan_page.status_code != 401:
        raise AssertionError(plan_page.text)

    monkeypatch.undo()
    monkeypatch.setattr("api.hr_consent.read_resting", unauthorized)
    home = client.get("/home")
    if home.status_code != 401:
        raise AssertionError(home.text)

    monkeypatch.undo()
    monkeypatch.setattr("api.hr_consent.read_streams", unauthorized)
    for path in ("/home", "/plan", f"/sessions/{day}"):
        opened = client.get(path)
        if opened.status_code != 401:
            raise AssertionError((path, opened.status_code, opened.text))


def test_device_laps_keyerror_keeps_session(monkeypatch, caplog) -> None:
    _directory, client, plan = _ready()
    caplog.set_level(logging.ERROR, logger=LOGGER)
    day = _session_day(plan)

    def boom(*_args, **_kwargs):
        raise KeyError("shape")

    client.app.state.intervals_client = object()
    monkeypatch.setattr("api.intervals_import.stored_read_for_day", boom)
    session = client.get(f"/sessions/{day}")
    if session.status_code != 200:
        raise AssertionError(session.text)
    if not _errors(caplog, "device_laps"):
        raise AssertionError(caplog.text)


def test_read_streams_and_resting_turn_cloud_auth_into_401() -> None:
    who = _who()

    def auth():
        raise CloudAuthError("Sign in again.")

    streams = _HostedHr(fail="run_hr_samples", error=auth)
    try:
        read_streams(who, streams)
    except ApiError as exc:
        if exc.status != 401:
            raise AssertionError(exc.status)
    else:
        raise AssertionError("read_streams swallowed CloudAuthError")

    resting = _HostedHr(fail="resting_hr_log", error=auth)
    try:
        read_resting(who, resting)
    except ApiError as exc:
        if exc.status != 401:
            raise AssertionError(exc.status)
    else:
        raise AssertionError("read_resting swallowed CloudAuthError")


def test_read_streams_and_resting_missing_table_is_empty_and_other_failure_is_503() -> None:
    who = _who()

    missing_streams = _HostedHr(
        fail="run_hr_samples",
        error=lambda: RuntimeError('relation "run_hr_samples" does not exist'),
    )
    if read_streams(who, missing_streams) != []:
        raise AssertionError("missing stream table")

    missing_resting = _HostedHr(
        fail="resting_hr_log",
        error=lambda: RuntimeError('relation "resting_hr_log" does not exist'),
    )
    if read_resting(who, missing_resting) != []:
        raise AssertionError("missing resting table")

    broken_streams = _HostedHr(fail="run_hr_samples", error=lambda: RuntimeError("connection refused"))
    try:
        read_streams(who, broken_streams)
    except ApiError as exc:
        if exc.status != 503 or "could not be loaded" not in exc.message:
            raise AssertionError((exc.status, exc.message))
    else:
        raise AssertionError("stream failure was not 503")

    broken_resting = _HostedHr(fail="resting_hr_log", error=lambda: RuntimeError("connection refused"))
    try:
        read_resting(who, broken_resting)
    except ApiError as exc:
        if exc.status != 503 or "could not be loaded" not in exc.message:
            raise AssertionError((exc.status, exc.message))
    else:
        raise AssertionError("resting failure was not 503")


def test_missing_resting_table_is_not_an_error(caplog) -> None:
    reset_optional_warnings()
    caplog.set_level(logging.WARNING, logger=LOGGER)
    directory = _HostedHr(
        fail="resting_hr_log",
        error=lambda: RuntimeError('relation "resting_hr_log" does not exist'),
    )
    rows = optional_read("resting_hr", lambda: read_resting(_who(), directory), [])
    if rows != []:
        raise AssertionError(rows)
    if _errors(caplog, "resting_hr"):
        raise AssertionError(caplog.text)
    home_errors = [record for record in caplog.records if record.levelno >= logging.ERROR]
    if home_errors:
        raise AssertionError(caplog.text)


def test_normal_pages_keep_the_same_shape() -> None:
    _directory, client, plan = _ready()
    day = _session_day(plan)
    home = client.get("/home")
    plan_page = client.get("/plan")
    session = client.get(f"/sessions/{day}")
    if home.status_code != 200 or plan_page.status_code != 200 or session.status_code != 200:
        raise AssertionError((home.status_code, plan_page.status_code, session.status_code))
    for body in (home.json(), plan_page.json(), session.json()):
        if "degraded" in body:
            raise AssertionError(body)
        encoded = json.dumps(body, sort_keys=True, separators=(",", ":"))
        again = json.dumps(body, sort_keys=True, separators=(",", ":"))
        if encoded != again:
            raise AssertionError("unstable json")
    if client.get("/home").content != home.content:
        raise AssertionError("home changed between reads")
    if client.get("/plan").content != plan_page.content:
        raise AssertionError("plan changed between reads")
    if client.get(f"/sessions/{day}").content != session.content:
        raise AssertionError("session changed between reads")
