# test_api_step2b.py — Strava, insights, and the screen routes. No live network.

"""Strava HTTP and the model are stand-ins. Supabase is the in-memory directory.

A bad insight payload returns before the model is asked. A second Strava
sync uses the stored quality base.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from api.strava_flow import redirect_for_api
from engines.explain import insight_inputs_ok
from services.season_commit import apply_activity_marks, plan_for_adapt
from tests.test_api import INPUTS, NOTE, _generate, _golden, _sign_up, _six, log_week_mark
from ui.accounts import create_account, read_local, write_local
from ui.cloud_store import MemoryDirectory
from ui.result import goal_seconds
from ui.strava import StravaError, make_state, redirect_uri

JSON_HEADER = {"x-rio-response": "json"}
INSIGHT = {
    "goal_800": "1:55",
    "race_date": "4 April 2027",
    "days_to_goal": 120,
    "phase": 4,
    "phase_name": "Speed endurance arrives",
    "week_number": 6,
    "session_date": "2026-12-01",
    "session_family": "speed endurance",
    "session_label": "Tuesday",
    "planned_summary": "Hit: reps near goal 800 pace (1:55) with the rest kept.",
    "result_band": "fell_short",
    "result_detail": "The reps were slow.",
    "pace_factor_before": None,
    "pace_factor_after": None,
    "pace_factor_delta": None,
    "hard_days_this_week": {
        "planned": 2,
        "logged": 1,
        "on_track": 0,
        "fell_short": 1,
        "went_better": 0,
    },
    "later_weeks_effect": "eased",
    "easy_hr_note": None,
    "tone": "plain",
    "max_sentences": 4,
}
REPLY = {
    "headline": "Tuesday fell short",
    "body": "Tuesday fell short. Later weeks eased. The goal stays 1:55.",
    "carry_forward": "",
    "used_result_band": "fell_short",
}


def _app(directory=None, accounts: Path | None = None) -> TestClient:
    app = create_app(directory=directory, accounts=accounts, frontend_origin="http://localhost:3000", load_env=False)
    return TestClient(app, base_url="https://testserver")


def _signed(email: str = "ada@example.com") -> tuple[MemoryDirectory, TestClient]:
    directory = MemoryDirectory()
    directory.sign_up(email, "correct-horse", "Ada")
    client = _app(directory)
    response = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return directory, client


def _strava_env(monkeypatch) -> None:
    monkeypatch.setenv("RIO_STRAVA_CLIENT_ID", "test-client")
    monkeypatch.setenv("RIO_STRAVA_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("RIO_STRAVA_REDIRECT_URI", "https://testserver/strava/callback")


def _age_last_sync(client: TestClient, seconds: int = 301) -> None:
    """Move last_sync_at behind the recent-sync cooldown so the next call hits Strava."""
    now = int(time.time())
    for token in client.app.state.memory_strava.tokens.values():
        token["last_sync_at"] = now - seconds


def _install_transport(client: TestClient, rows: list, *, fail: dict | None = None) -> dict:
    seen = {"after": [], "posts": 0}

    def post(url: str, form: dict) -> dict:
        seen["posts"] += 1
        if "deauthorize" in url:
            return {}
        return {
            "access_token": "token-access-secret",
            "refresh_token": "token-refresh-secret",
            "expires_at": 4_000_000_000,
            "athlete": {"id": 7, "firstname": "Ada", "lastname": "Lovelace"},
        }

    def get(url: str, query: dict, access_token: str) -> object:
        if access_token != "token-access-secret":
            raise StravaError("Strava could not be reached.")
        if fail and fail.get("on"):
            raise StravaError("Strava could not be reached.")
        if isinstance(query, dict) and "after" in query:
            seen["after"].append(query["after"])
        page = query.get("page") if isinstance(query, dict) else None
        if page not in (None, 1, "1"):
            return []
        return list(rows)

    client.app.state.strava_post = post
    client.app.state.strava_get = get
    return seen


def _connect(client: TestClient) -> dict:
    response = client.get("/strava/connect")
    if response.status_code != 200:
        raise AssertionError(response.text)
    body = response.json()
    if "nonce" in body or "access_token" in body or "refresh_token" in body:
        raise AssertionError(body)
    return body


def _callback(client: TestClient, url: str) -> dict:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query)
    state = query["state"][0]
    response = client.get(
        "/strava/callback",
        params={"code": "test-code", "state": state},
        headers=JSON_HEADER,
    )
    if response.status_code != 200:
        raise AssertionError(response.text)
    return response.json()


def _run(day: str, ident: int) -> dict:
    return {
        "id": ident,
        "name": "Morning Run",
        "sport_type": "Run",
        "start_date_local": f"{day}T08:00:00",
        "distance": 5000.0,
        "moving_time": 1500,
        "elapsed_time": 1560,
        "average_heartrate": 148,
        "laps": [{"distance": 400, "moving_time": 20, "elapsed_time": 20}],
    }


def _session(plan: dict, week: int, weekday: str) -> dict:
    for session in plan["sessions"]:
        if session["week_number"] == week and session["day_of_week"] == weekday:
            return session
    raise AssertionError(f"week {week} has no {weekday}")


def test_strava_routes_require_sign_in() -> None:
    client = _app(MemoryDirectory())
    if client.get("/strava/status").status_code != 401:
        raise AssertionError("status was public")
    if client.get("/strava/connect").status_code != 401:
        raise AssertionError("connect was public")
    if client.post("/strava/sync", json={"scope": "recent"}).status_code != 401:
        raise AssertionError("sync was public")


def test_redirect_uri_is_configurable_and_streamlit_keeps_its_own(monkeypatch) -> None:
    monkeypatch.setenv("RIO_APP_URL", "https://riotraining.streamlit.app")
    monkeypatch.setenv("RIO_STRAVA_REDIRECT_URI", "https://new.example/strava/callback")
    if redirect_uri() != "https://riotraining.streamlit.app/":
        raise AssertionError(redirect_uri())
    if redirect_for_api() != "https://new.example/strava/callback":
        raise AssertionError(redirect_for_api())
    monkeypatch.delenv("RIO_STRAVA_REDIRECT_URI")
    if redirect_for_api() != "https://riotraining.streamlit.app/":
        raise AssertionError(redirect_for_api())


def test_connect_stores_the_nonce_and_callback_checks_it(monkeypatch) -> None:
    _strava_env(monkeypatch)
    directory, client = _signed()
    _install_transport(client, [])
    user_id = directory.by_email["ada@example.com"]
    forged = make_state(user_id, "not-stored")
    missed = client.get("/strava/callback", params={"code": "test-code", "state": forged}, headers=JSON_HEADER)
    if missed.status_code != 400:
        raise AssertionError(missed.text)
    if client.app.state.memory_strava.tokens:
        raise AssertionError("a nonce that was never stored connected Strava")
    started = _connect(client)
    parsed = urllib.parse.urlparse(started["url"])
    if parsed.netloc != "www.strava.com":
        raise AssertionError(started["url"])
    query = urllib.parse.parse_qs(parsed.query)
    if query["redirect_uri"][0] != "https://testserver/strava/callback":
        raise AssertionError(query)
    saved = client.app.state.oauth_nonces.get(user_id)
    if not isinstance(saved, dict) or saved["nonce"] not in query["state"][0]:
        raise AssertionError("the nonce was not stored on the server")
    if "rio_strava" in json.dumps(dict(client.cookies)):
        raise AssertionError("the nonce was written into a cookie")
    tampered = query["state"][0][:-1] + ("a" if query["state"][0][-1] != "a" else "b")
    refused = client.get("/strava/callback", params={"code": "test-code", "state": tampered}, headers=JSON_HEADER)
    if refused.status_code != 400:
        raise AssertionError(refused.text)
    if user_id not in client.app.state.oauth_nonces:
        raise AssertionError("a bad callback burned the stored nonce")
    done = _callback(client, started["url"])
    if done["connected"] is not True or done["athlete_name"] != "Ada Lovelace":
        raise AssertionError(done)
    if "token-access-secret" in json.dumps(done) or "token-refresh-secret" in json.dumps(done):
        raise AssertionError(done)
    if user_id in client.app.state.oauth_nonces:
        raise AssertionError("the nonce was still stored after the callback")
    again = client.get("/strava/callback", params={"code": "test-code", "state": query["state"][0]}, headers=JSON_HEADER)
    if again.status_code != 400:
        raise AssertionError("a used nonce was accepted")
    status = client.get("/strava/status")
    if status.json()["connected"] is not True or "token-access-secret" in status.text:
        raise AssertionError(status.text)
    browser = client.get("/strava/callback", params={"code": "x", "state": "nope"}, follow_redirects=False)
    if browser.status_code != 302 or "strava=error" not in (browser.headers.get("location") or ""):
        raise AssertionError(browser.headers.get("location"))


def test_another_athlete_cannot_finish_the_connect_or_read_the_token(monkeypatch) -> None:
    _strava_env(monkeypatch)
    directory, ada = _signed()
    _install_transport(ada, [])
    started = _connect(ada)
    directory.sign_up("bea@example.com", "correct-horse", "Bea")
    bea = _app(directory)
    signed = bea.post("/auth/sign-in", json={"email": "bea@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    _install_transport(bea, [])
    parsed = urllib.parse.urlparse(started["url"])
    state = urllib.parse.parse_qs(parsed.query)["state"][0]
    stolen = bea.get("/strava/callback", params={"code": "test-code", "state": state}, headers=JSON_HEADER)
    if stolen.status_code != 400:
        raise AssertionError(stolen.text)
    if bea.get("/strava/status").json()["connected"] is not False:
        raise AssertionError("Bea looked connected")
    done = _callback(ada, started["url"])
    if done["connected"] is not True:
        raise AssertionError(done)
    if bea.get("/strava/status").json()["connected"] is not False:
        raise AssertionError("Bea read Ada's Strava connection")


def test_sync_uses_the_stored_base_and_a_failure_does_not_stick(monkeypatch) -> None:
    _strava_env(monkeypatch)
    _directory, client = _signed()
    original = _generate(client)["plan"]
    tuesday = _session(original, 1, "Tuesday")
    thursday = _session(original, 1, "Thursday")
    rows = [_run(tuesday["date"], 11), {"id": 99, "name": "Ride", "sport_type": "Ride", "start_date_local": tuesday["date"] + "T18:00:00", "distance": 1000, "moving_time": 300}]
    seen = _install_transport(client, rows)
    called = {"model": 0}

    def _model(_payload):
        called["model"] += 1
        raise AssertionError("sync called the model")

    monkeypatch.setattr("engines.explain.complete_insight", _model)

    _callback(client, _connect(client)["url"])
    first = client.post("/strava/sync", json={"scope": "all"})
    if first.status_code != 200:
        raise AssertionError(first.text)
    body = first.json()
    if body["synced"] is not True or body["count"] != 1:
        raise AssertionError(body)
    if "token-access-secret" in first.text or "token-refresh-secret" in first.text:
        raise AssertionError("the sync response included a token")
    if body["committed"] is not False or body.get("marks"):
        raise AssertionError(body.get("marks"))
    if "activity_strava_excluded" not in (body.get("reason_codes") or []):
        raise AssertionError(body.get("reason_codes"))
    if _six(body["plan"]) != _six(original):
        raise AssertionError("an unconfirmed Strava sync adapted the season")
    if called["model"]:
        raise AssertionError("the model ran during sync")
    rows.append(_run(thursday["date"], 12))
    second = client.post("/strava/sync", json={"scope": "all"})
    if second.status_code != 200 or second.json()["synced"] is not True:
        raise AssertionError(second.text)
    if _six(second.json()["plan"]) != _six(original):
        raise AssertionError("the second sync adapted from an unconfirmed Strava row")
    confirmed = []
    for row in second.json()["activities"] or []:
        if not isinstance(row, dict):
            continue
        item = dict(row)
        item["source"] = "confirmed"
        item["confirmed"] = True
        confirmed.append(item)
    tue = [row for row in confirmed if row.get("date") == tuesday["date"]]
    thu = [row for row in confirmed if row.get("date") == thursday["date"]]
    goal = goal_seconds("1:55.0")
    first_mark = apply_activity_marks(original, tue, {}, goal, {}, {})
    if not first_mark.applied or first_mark.plan is None or first_mark.actuals is None or first_mark.marks is None:
        raise AssertionError(first_mark)
    with_base = apply_activity_marks(
        first_mark.plan,
        thu,
        deepcopy(first_mark.actuals),
        goal,
        {1: plan_for_adapt(original)},
        dict(first_mark.marks),
    )
    without = apply_activity_marks(
        first_mark.plan,
        thu,
        deepcopy(first_mark.actuals),
        goal,
        {},
        dict(first_mark.marks),
    )
    if with_base.plan is None or without.plan is None:
        raise AssertionError("the confirmed Thursday run did not adapt, so the base was not tested")
    if _six(with_base.plan) == _six(without.plan):
        raise AssertionError("a confirmed rep no longer shows the stored-base difference")
    _age_last_sync(client)
    recent = client.post("/strava/sync", json={"scope": "recent"})
    full = client.post("/strava/sync", json={"scope": "all"})
    if recent.status_code != 200 or full.status_code != 200:
        raise AssertionError(full.text)
    if not seen["after"] or not (seen["after"][-2] > seen["after"][-1]):
        raise AssertionError(seen["after"])
    _age_last_sync(client)
    stuck = client.get("/strava/status").json()["last_sync_at"]
    client.app.state.strava_get = lambda *_args, **_kwargs: (_ for _ in ()).throw(StravaError("Strava could not be reached."))
    failed = client.post("/strava/sync", json={"scope": "recent"})
    if failed.status_code != 200 or failed.json()["synced"] is not False:
        raise AssertionError(failed.text)
    if client.get("/strava/status").json()["last_sync_at"] != stuck:
        raise AssertionError("a failed import moved last_sync_at")
    client.app.state.strava_gate.per_quarter = 0
    blocked = client.post("/strava/sync", json={"scope": "recent"})
    if blocked.status_code != 429:
        raise AssertionError(blocked.text)


def test_disconnect_removes_tokens_and_a_missing_setup_is_refused(monkeypatch) -> None:
    directory, client = _signed()
    missing = client.get("/strava/connect")
    if missing.status_code != 503:
        raise AssertionError(missing.text)
    _strava_env(monkeypatch)
    _install_transport(client, [])
    _generate(client)
    _callback(client, _connect(client)["url"])
    user_id = directory.by_email["ada@example.com"]
    if user_id not in client.app.state.memory_strava.tokens:
        raise AssertionError("the token was not stored")
    gone = client.post("/strava/disconnect")
    if gone.status_code != 200 or gone.json()["connected"] is not False:
        raise AssertionError(gone.text)
    if "token-access-secret" in gone.text:
        raise AssertionError(gone.text)
    if client.app.state.memory_strava.tokens or client.app.state.memory_strava.activities:
        raise AssertionError("disconnect left a token or a run")
    if client.get("/strava/status").json()["connected"] is not False:
        raise AssertionError("status still says connected")


def test_disconnect_deletes_imported_runs_when_strava_cannot_be_reached(monkeypatch) -> None:
    """A failed deauthorize still removes the token and the imported runs."""
    _strava_env(monkeypatch)
    directory, client = _signed()
    plan = _generate(client)["plan"]
    tuesday = _session(plan, 1, "Tuesday")
    calls = []

    def post(url: str, form: dict) -> dict:
        calls.append((url, form.get("access_token")))
        if "deauthorize" in url:
            raise RuntimeError("down")
        return {
            "access_token": "token-access-secret",
            "refresh_token": "token-refresh-secret",
            "expires_at": 4_000_000_000,
            "athlete": {"id": 7, "firstname": "Ada", "lastname": "Lovelace"},
        }

    def get(url: str, query: dict, access_token: str) -> object:
        del url, query
        if access_token != "token-access-secret":
            raise StravaError("Strava could not be reached.")
        return [_run(tuesday["date"], 11)]

    client.app.state.strava_post = post
    client.app.state.strava_get = get
    _callback(client, _connect(client)["url"])
    synced = client.post("/strava/sync", json={"scope": "all"})
    if synced.status_code != 200 or synced.json()["count"] != 1:
        raise AssertionError(synced.text)
    user_id = directory.by_email["ada@example.com"]
    store = client.app.state.memory_strava
    if not store.activities.get(user_id) or user_id not in store.tokens:
        raise AssertionError("the run was not stored")
    store.put_token(
        "user-b",
        {"access_token": "other-access", "refresh_token": "other-refresh"},
        "memory-service",
    )
    store.put_activities("user-b", [{"id": "strava-2", "name": "Other"}])
    gone = client.post("/strava/disconnect")
    if gone.status_code != 200 or gone.json()["connected"] is not False:
        raise AssertionError(gone.text)
    if "token-access-secret" in gone.text or "other-access" in gone.text:
        raise AssertionError(gone.text)
    deauth = [item for item in calls if "deauthorize" in item[0]]
    if deauth != [("https://www.strava.com/oauth/deauthorize", "token-access-secret")]:
        raise AssertionError(deauth)
    if user_id in store.tokens or store.activities.get(user_id):
        raise AssertionError("disconnect left a token or a run")
    if store.get_token("user-b", "memory-service") is None or store.get_activities("user-b")[0]["id"] != "strava-2":
        raise AssertionError("disconnect removed another athlete")
    current = client.get("/seasons/current")
    if current.status_code != 200:
        raise AssertionError(current.text)
    for row in current.json().get("activities") or []:
        if not isinstance(row, dict):
            continue
        if row.get("source") == "strava" or str(row.get("id") or "").startswith("strava-"):
            raise AssertionError(current.text)


def test_disconnect_clears_strava_runs_on_older_local_seasons(monkeypatch, tmp_path: Path) -> None:
    """A season record keeps the run after source is stored, and an older id still drops."""
    from ui.accounts import authenticate, last_key
    from ui.plan_store import storage_key
    from services.season_store import load_local_season, save_local_season

    _strava_env(monkeypatch)
    path = tmp_path / "accounts.json"
    client = _app(None, path)
    created = client.post(
        "/auth/sign-up",
        json={"email": "local@example.com", "password": "correct-horse", "name": "Local"},
    )
    if created.status_code != 200:
        raise AssertionError(created.text)
    plan = _generate(client)["plan"]
    tuesday = _session(plan, 1, "Tuesday")
    calls = []

    def post(url: str, form: dict) -> dict:
        calls.append((url, form.get("access_token")))
        if "deauthorize" in url:
            return {}
        return {
            "access_token": "token-access-secret",
            "refresh_token": "token-refresh-secret",
            "expires_at": 4_000_000_000,
            "athlete": {"id": 7, "firstname": "Ada", "lastname": "Lovelace"},
        }

    def get(url: str, query: dict, access_token: str) -> object:
        del url, query
        if access_token != "token-access-secret":
            raise StravaError("Strava could not be reached.")
        return [_run(tuesday["date"], 11)]

    client.app.state.strava_post = post
    client.app.state.strava_get = get
    _callback(client, _connect(client)["url"])
    synced = client.post("/strava/sync", json={"scope": "all"})
    if synced.status_code != 200 or synced.json()["count"] != 1:
        raise AssertionError(synced.text)
    found = authenticate(path, "local@example.com", "correct-horse")
    if found is None:
        raise AssertionError("the local account did not open")
    email, seal = found
    current_inputs = (INPUTS["current_time"], INPUTS["start_date"], INPUTS["goal_time"], INPUTS["goal_date"])
    older = ("2:05.0", "2020-01-06", "1:55.0", "2020-04-06")
    kept_open = ("2:04.0", "2019-01-08", "1:56.0", "2019-04-08")
    marks, actuals, activities = load_local_season(path, email, seal, storage_key(current_inputs))
    activities = list(activities) + [
        {"id": "note-1", "name": "Logged", "date": "2026-04-20", "matched": False},
    ]
    save_local_season(path, email, seal, storage_key(current_inputs), marks, actuals, activities)
    save_local_season(
        path,
        email,
        seal,
        storage_key(older),
        {},
        {},
        [
            {"id": "strava-9", "name": "Old run", "date": "2020-01-08", "matched": False, "distance": 5000},
            {"id": "legacy-1", "name": "Legacy", "date": "2020-01-10", "matched": False, "source": "strava"},
            {"id": "note-2", "name": "Logged", "date": "2020-01-09", "matched": False},
        ],
    )
    save_local_season(
        path,
        email,
        seal,
        storage_key(kept_open),
        {},
        {},
        [{"id": "note-3", "name": "Logged", "date": "2019-01-09", "matched": False}],
    )
    if last_key(path, email, seal) != storage_key(kept_open):
        raise AssertionError(last_key(path, email, seal))
    gone = client.post("/strava/disconnect")
    if gone.status_code != 200 or "token-access-secret" in gone.text:
        raise AssertionError(gone.text)
    if calls[-1] != ("https://www.strava.com/oauth/deauthorize", "token-access-secret"):
        raise AssertionError(calls)
    store = client.app.state.memory_strava
    if store.tokens or store.activities:
        raise AssertionError("disconnect left a token or a run")
    _marks, _actuals, current_rows = load_local_season(path, email, seal, storage_key(current_inputs))
    if [row.get("id") for row in current_rows] != ["note-1"]:
        raise AssertionError(current_rows)
    _marks, _actuals, older_rows = load_local_season(path, email, seal, storage_key(older))
    if [row.get("id") for row in older_rows] != ["note-2"]:
        raise AssertionError(older_rows)
    _marks, _actuals, kept_rows = load_local_season(path, email, seal, storage_key(kept_open))
    if [row.get("id") for row in kept_rows] != ["note-3"]:
        raise AssertionError(kept_rows)
    if last_key(path, email, seal) != storage_key(kept_open):
        raise AssertionError(last_key(path, email, seal))


def test_recent_sync_respects_five_minute_cooldown(monkeypatch) -> None:
    """A second recent sync inside five minutes does not call Strava (N40)."""
    _strava_env(monkeypatch)
    _directory, client = _signed()
    plan = _generate(client)["plan"]
    tuesday = _session(plan, 1, "Tuesday")
    seen = _install_transport(client, [_run(tuesday["date"], 11)])
    _callback(client, _connect(client)["url"])
    first = client.post("/strava/sync", json={"scope": "recent"})
    if first.status_code != 200 or first.json()["synced"] is not True:
        raise AssertionError(first.text)
    before = len(seen["after"])
    second = client.post("/strava/sync", json={"scope": "recent"})
    if second.status_code != 200:
        raise AssertionError(second.text)
    body = second.json()
    if body["synced"] is not False or body.get("reason_code") != "activity_strava_cooldown":
        raise AssertionError(body)
    if body["committed"] is not False or body["count"] != 0:
        raise AssertionError(body)
    if len(seen["after"]) != before:
        raise AssertionError("cooldown still called Strava")
    full = client.post("/strava/sync", json={"scope": "all"})
    if full.status_code != 200 or full.json()["synced"] is not True:
        raise AssertionError(full.text)
    if len(seen["after"]) != before + 1:
        raise AssertionError("full history stayed inside the cooldown")
    _age_last_sync(client)
    third = client.post("/strava/sync", json={"scope": "recent"})
    if third.status_code != 200 or third.json()["synced"] is not True:
        raise AssertionError(third.text)
    if len(seen["after"]) != before + 2:
        raise AssertionError("aged last_sync_at still blocked recent sync")


def test_sync_without_strava_does_not_import(monkeypatch) -> None:
    """A signed-in athlete with no Strava link is not given another person's runs."""
    monkeypatch.delenv("RIO_STRAVA_CLIENT_ID", raising=False)
    monkeypatch.delenv("RIO_STRAVA_CLIENT_SECRET", raising=False)
    _directory, client = _signed()
    original = _generate(client)["plan"]
    before = client.get("/activities")
    if before.status_code != 200:
        raise AssertionError(before.text)
    if "not configured" not in (before.json().get("notice") or ""):
        raise AssertionError(before.text)
    first = client.post("/strava/sync", json={"scope": "recent"})
    if first.status_code != 200 or first.json()["synced"] is not False:
        raise AssertionError(first.text)
    if first.json()["notice"] != "Strava is not configured." or first.json()["committed"] is not False:
        raise AssertionError(first.text)
    second = client.post("/strava/sync", json={"scope": "all"})
    if second.status_code != 200 or second.json()["synced"] is not False:
        raise AssertionError(second.text)
    if second.json()["count"] != 0:
        raise AssertionError(second.text)
    current = client.get("/seasons/current")
    if current.status_code != 200:
        raise AssertionError(current.text)
    if _six(current.json()["plan"]) != _six(original):
        raise AssertionError("a disconnected sync changed the plan")


def test_a_bad_insight_returns_before_the_model_and_a_score_is_rejected(monkeypatch) -> None:
    calls = {"model": 0, "complete": 0}

    def _model(_payload):
        calls["model"] += 1
        raise AssertionError("the model was called")

    def _complete(*_args, **_kwargs):
        calls["complete"] += 1
        raise AssertionError("explain called the model")

    monkeypatch.setattr("engines.explain.complete_insight", _model)
    monkeypatch.setattr("engines.explain._complete", _complete)
    _directory, client = _signed()
    _generate(client)
    bad = dict(INSIGHT)
    bad["strava_laps"] = [{"lat": 1}]
    if insight_inputs_ok(bad) is not False:
        raise AssertionError("the fixture payload was supposed to fail the check")
    refused = client.post("/insights/workout", json={"payload": bad})
    if refused.status_code != 400:
        raise AssertionError(refused.text)
    scored = client.post("/insights/workout", json={"payload": INSIGHT, "plan": {"probability": 0.2}})
    if scored.status_code != 400:
        raise AssertionError(scored.text)
    open_week = client.post("/insights/digest", json={"payload": dict(INSIGHT)})
    if open_week.status_code != 400:
        raise AssertionError(open_week.text)
    explain = client.post("/insights/explain", json={"kind": "classification", "classification": {"family": "speed"}})
    if explain.status_code != 400:
        raise AssertionError(explain.text)
    if calls["model"] or calls["complete"]:
        raise AssertionError(calls)


def test_a_workout_note_is_pending_until_it_is_fetched(monkeypatch) -> None:
    def _note(_payload):
        return dict(REPLY)

    monkeypatch.setattr("engines.explain.complete_insight", _note)
    monkeypatch.setattr("engines.explain._complete", lambda *_args, **_kwargs: None)
    _directory, client = _signed()
    _generate(client)
    started = client.post("/insights/workout", json={"payload": INSIGHT})
    if started.status_code != 200:
        raise AssertionError(started.text)
    body = started.json()
    if body["status"] != "pending" or not body["id"]:
        raise AssertionError(body)
    fetched = client.get(f"/insights/jobs/{body['id']}")
    if fetched.status_code != 200 or fetched.json()["status"] != "ready":
        raise AssertionError(fetched.text)
    if fetched.json()["note"] != REPLY:
        raise AssertionError(fetched.json())
    by_day = client.get("/insights/workout/2026-12-01")
    if by_day.json()["note"] != REPLY:
        raise AssertionError(by_day.text)
    if "token" in fetched.text.lower() and "access_token" in fetched.text:
        raise AssertionError(fetched.text)


def test_an_identical_workout_save_does_not_start_a_second_job(monkeypatch) -> None:
    """TB-27: identical save reuses the job; a real change starts another; retries return the note."""
    calls = {"count": 0}
    first_reply = dict(REPLY)
    second_reply = {
        "headline": "Tuesday went better",
        "body": "Tuesday went better. Later weeks advanced. The goal stays 1:55.",
        "carry_forward": "",
        "used_result_band": "went_better",
    }

    def _note(payload):
        calls["count"] += 1
        if payload.get("result_band") == "went_better":
            return dict(second_reply)
        return dict(first_reply)

    monkeypatch.setattr("engines.explain.complete_insight", _note)
    monkeypatch.setattr("engines.explain._complete", lambda *_args, **_kwargs: None)
    _directory, client = _signed()
    _generate(client)

    first = client.post("/insights/workout", json={"payload": INSIGHT})
    if first.status_code != 200 or first.json()["status"] != "pending" or not first.json()["id"]:
        raise AssertionError(first.text)
    first_id = first.json()["id"]
    if calls["count"] != 1:
        raise AssertionError(calls)
    if len(client.app.state.insight_jobs) != 1:
        raise AssertionError(client.app.state.insight_jobs)

    repeat = client.post("/insights/workout", json={"payload": INSIGHT})
    if repeat.status_code != 200:
        raise AssertionError(repeat.text)
    if repeat.json()["status"] != "ready" or repeat.json()["id"] != first_id:
        raise AssertionError(repeat.json())
    if calls["count"] != 1 or len(client.app.state.insight_jobs) != 1:
        raise AssertionError((calls, len(client.app.state.insight_jobs)))

    retry = client.get(f"/insights/jobs/{first_id}")
    if retry.status_code != 200 or retry.json()["note"] != first_reply:
        raise AssertionError(retry.text)
    by_day = client.get("/insights/workout/2026-12-01")
    if by_day.json()["status"] != "ready" or by_day.json()["note"] != first_reply:
        raise AssertionError(by_day.text)

    changed = dict(INSIGHT)
    changed["result_band"] = "went_better"
    changed["result_detail"] = "The reps were fast."
    changed["later_weeks_effect"] = "advanced"
    second = client.post("/insights/workout", json={"payload": changed})
    if second.status_code != 200 or second.json()["status"] != "pending":
        raise AssertionError(second.text)
    if second.json()["id"] == first_id:
        raise AssertionError("a real change reused the old job id")
    if calls["count"] != 2 or len(client.app.state.insight_jobs) != 2:
        raise AssertionError((calls, len(client.app.state.insight_jobs)))
    ready = client.get(f"/insights/jobs/{second.json()['id']}")
    if ready.json()["status"] != "ready" or ready.json()["note"] != second_reply:
        raise AssertionError(ready.text)
    again = client.get("/insights/workout/2026-12-01")
    if again.json()["note"] != second_reply:
        raise AssertionError(again.text)


def test_an_identical_result_save_does_not_queue_a_second_note(monkeypatch) -> None:
    """TB-27 on the result route: same times reuse the note job; a new time starts one."""
    calls = {"count": 0}

    def _note(payload):
        calls["count"] += 1
        band = str(payload.get("result_band") or "fell_short")
        return {
            "headline": f"Session {band}",
            "body": f"Session {band}. The goal stays 1:55.",
            "carry_forward": "",
            "used_result_band": band if band in ("on_track", "fell_short", "went_better") else "fell_short",
        }

    monkeypatch.setattr("engines.explain.complete_insight", _note)
    monkeypatch.setattr("engines.explain._complete", lambda *_args, **_kwargs: None)
    _directory, client = _signed()
    generated = _generate(client)
    hard = next(
        row
        for row in generated["plan"]["sessions"]
        if row["day_of_week"] in ("Tuesday", "Thursday") and not str(row["template_id"]).startswith("aer_")
    )
    day = hard["date"]
    text = "90, 91, 92, 93, 94, 95"
    first = client.post("/seasons/current/results", json={"date": day, "text": text})
    if first.status_code != 200:
        first = client.post("/seasons/current/results", json={"date": day, "text": "90"})
        text = "90"
    if first.status_code != 200:
        raise AssertionError(first.text)
    insight = first.json().get("insight") or {}
    if insight.get("status") == "skipped":
        return
    if insight.get("status") not in ("pending", "ready") or not insight.get("id"):
        raise AssertionError(insight)
    first_id = insight["id"]
    jobs_after_first = len(client.app.state.insight_jobs)
    model_after_first = calls["count"]
    if model_after_first < 1 or jobs_after_first < 1:
        raise AssertionError((model_after_first, jobs_after_first))

    repeat = client.post("/seasons/current/results", json={"date": day, "text": text})
    if repeat.status_code != 200:
        raise AssertionError(repeat.text)
    again = repeat.json().get("insight") or {}
    if again.get("id") != first_id:
        raise AssertionError(again)
    if again.get("status") not in ("pending", "ready"):
        raise AssertionError(again)
    if len(client.app.state.insight_jobs) != jobs_after_first or calls["count"] != model_after_first:
        raise AssertionError((len(client.app.state.insight_jobs), calls["count"]))

    retry = client.get(f"/insights/workout/{day}")
    if retry.status_code != 200 or retry.json().get("status") != "ready" or not retry.json().get("note"):
        raise AssertionError(retry.text)

    other = "70, 71, 72, 73, 74, 75" if text != "70, 71, 72, 73, 74, 75" else "110, 111, 112, 113, 114, 115"
    changed = client.post("/seasons/current/results", json={"date": day, "text": other})
    if changed.status_code != 200:
        changed = client.post("/seasons/current/results", json={"date": day, "text": "70"})
    if changed.status_code != 200:
        raise AssertionError(changed.text)
    fresh = changed.json().get("insight") or {}
    if fresh.get("status") == "skipped":
        return
    if fresh.get("status") != "pending" or fresh.get("id") in (None, "", first_id):
        raise AssertionError(fresh)
    if len(client.app.state.insight_jobs) <= jobs_after_first or calls["count"] <= model_after_first:
        raise AssertionError((len(client.app.state.insight_jobs), calls["count"]))


def test_digest_and_explain_return_pending_and_do_not_block(monkeypatch) -> None:
    def _note(_payload):
        return dict(REPLY)

    def _complete(*_args, **_kwargs):
        return None

    monkeypatch.setattr("engines.explain.complete_insight", _note)
    monkeypatch.setattr("engines.explain._complete", _complete)
    _directory, client = _signed()
    finished = dict(INSIGHT)
    finished["week_ended"] = True
    digest = client.post("/insights/digest", json={"payload": finished})
    if digest.status_code != 200 or digest.json()["status"] != "pending":
        raise AssertionError(digest.text)
    ready = client.get(f"/insights/jobs/{digest.json()['id']}")
    if ready.json()["status"] != "ready" or ready.json()["note"] != REPLY:
        raise AssertionError(ready.text)
    explained = client.post(
        "/insights/explain",
        json={
            "kind": "classification",
            "classification": {
                "family": "speed_endurance",
                "reason_codes": ["work_600_1000m"],
                "confidence": "high",
            },
        },
    )
    if explained.status_code != 200 or explained.json()["status"] != "pending":
        raise AssertionError(explained.text)
    text = client.get(f"/insights/jobs/{explained.json()['id']}")
    if text.json()["status"] != "ready" or "speed endurance" not in (text.json()["text"] or "").lower():
        raise AssertionError(text.text)


def test_settings_library_home_plan_profile_and_session(monkeypatch) -> None:
    monkeypatch.delenv("RIO_STRAVA_CLIENT_ID", raising=False)
    directory, client = _signed()
    saved = client.patch(
        "/settings",
        json={
            "pace_units": "km",
            "timezone": "Pacific/Auckland",
            "no_watch": True,
            "easy_pace": "4:40",
            "easy_pace_unit": "km",
            "display_name": "Ada Lovelace",
            "date_format": "short",
            "confirm_adapt": True,
            "intro_seen": True,
        },
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    prefs = saved.json()["prefs"]
    if prefs["pace_units"] != "km" or prefs["no_watch"] is not True or prefs["logging"] != "done":
        raise AssertionError(prefs)
    if prefs["timezone"] != "Pacific/Auckland" or prefs["easy_pace"] != "4:40":
        raise AssertionError(prefs)
    if prefs["date_format"] != "short" or prefs["confirm_adapt"] is not True or prefs["intro_seen"] is not True:
        raise AssertionError(prefs)
    if saved.json()["display_name"] != "Ada Lovelace":
        raise AssertionError(saved.json())
    bad_pace = client.patch("/settings", json={"easy_pace": "fast", "easy_pace_unit": "km"})
    if bad_pace.status_code != 400:
        raise AssertionError(bad_pace.text)
    if client.get("/auth/me").json()["prefs"]["easy_pace"] != "4:40":
        raise AssertionError("a bad pace replaced the saved one")
    generated = _generate(client)
    if _six(generated["plan"]) != _golden()["canonical_season"]["sessions"]:
        raise AssertionError("settings changed the generated season")
    if generated["strava_offer"] is not True:
        raise AssertionError(generated.get("strava_offer"))
    home = client.get("/home")
    if home.status_code != 200 or home.json()["season"] is None:
        raise AssertionError(home.text)
    if home.json()["season"]["digest"] != generated["digest"]:
        raise AssertionError("home did not read the stored season")
    library = client.get("/library")
    if library.status_code != 200 or library.json()["count"] < 1:
        raise AssertionError(library.text)
    narrowed = client.get("/library", params={"q": "no-such-workout-xyz"})
    if narrowed.json()["count"] != 0:
        raise AssertionError(narrowed.text)
    plan = client.get("/plan")
    if plan.status_code != 200 or not plan.json()["calendar"] or not plan.json()["weeks"]:
        raise AssertionError(plan.text)
    profile = client.get("/profile")
    if profile.status_code != 200 or not profile.json()["profile_key"].startswith("rio.profile.v1"):
        raise AssertionError(profile.text)
    if profile.json()["goal_time"] != INPUTS["goal_time"]:
        raise AssertionError(profile.json())
    day = generated["plan"]["sessions"][0]["date"]
    session = client.get(f"/sessions/{day}")
    if session.status_code != 200 or session.json()["session"]["date"] != day:
        raise AssertionError(session.text)
    refused = client.post("/seasons/current/clear", json={"confirm": False})
    if refused.status_code != 400:
        raise AssertionError(refused.text)
    marked = log_week_mark(client, generated["plan"], 1, "on_track")
    if marked["quality_base_weeks"] != [1]:
        raise AssertionError(marked["quality_base_weeks"])
    cleared = client.post("/seasons/current/clear", json={"confirm": True})
    if cleared.status_code != 200 or cleared.json()["marks"] or cleared.json()["quality_base_weeks"]:
        raise AssertionError(cleared.text)
    if directory.users[directory.by_email["ada@example.com"]]["pace_units"] != "km":
        raise AssertionError("pace was not stored on the athlete")


def test_local_settings_use_the_account_file(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    email, seal = create_account(path, "local@example.com", "correct-horse", "Local")
    write_local(path, email, seal, "Local", "", "UTC", {"pace_units": "mi", "no_watch": False})
    client = _app(None, accounts=path)
    signed = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    saved = client.patch(
        "/settings",
        json={"pace_units": "km", "no_watch": True, "timezone": "UTC", "preferred": "Loc"},
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    if saved.json()["prefs"]["pace_units"] != "km" or saved.json()["prefs"]["preferred"] != "Loc":
        raise AssertionError(saved.json())
    stored = read_local(path, email) or {}
    if stored.get("settings", {}).get("no_watch") is not True or stored.get("preferred") != "Loc":
        raise AssertionError(stored)


def test_activities_notice_follows_the_plan_pull() -> None:
    """The card is the disconnected account. A connected Strava account has no notice."""
    from api.screens import connection_notice

    _rows, notice = connection_notice(False, [])
    if notice != "Strava is not configured.":
        raise AssertionError(notice)
    kept, quiet = connection_notice(True, [{"date": "2026-11-10"}])
    if quiet is not None or kept != [{"date": "2026-11-10"}]:
        raise AssertionError((quiet, kept))

    _directory, client = _signed("activities-notice@example.com")
    _generate(client)
    found = client.get("/activities")
    if found.status_code != 200 or "not configured" not in (found.json().get("notice") or ""):
        raise AssertionError(found.text)
    if "Intervals" in found.text:
        raise AssertionError(found.text)


def test_plan_pace_lines_and_month() -> None:
    """Plan days carry the same pace line Home shows. A bad month is refused."""
    _directory, client = _signed("plan-pace@example.com")
    missing = client.get("/plan")
    if missing.status_code != 404:
        raise AssertionError(missing.text)
    _generate(client)
    saved = client.patch("/settings", json={"easy_pace": "7:45", "easy_pace_unit": "mi"})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    body = plan.json()
    sessions = body.get("sessions") or []
    if not sessions or not body.get("weeks") or not body.get("calendar"):
        raise AssertionError("plan did not return the season")
    easy = next(row for row in sessions if str(row.get("template_id") or "").startswith("aer_"))
    line = (easy.get("prescription") or {}).get("line")
    if line != "Run at 7:45 per mile":
        raise AssertionError(line)
    if (easy.get("prescription") or {}).get("block"):
        raise AssertionError("an easy run used a block clock")
    from engines.pace_config import get_pace_config, number_text

    if number_text(get_pace_config().easy_cutoff) in line:
        raise AssertionError(line)
    rep = next(row for row in sessions if "@" in str((row.get("prescription") or {}).get("line") or ""))
    rep_line = rep["prescription"]["line"]
    if " m @" not in rep_line or "probability" in rep or "readiness" in rep:
        raise AssertionError(rep_line)
    speed = next((row for row in sessions if str(row.get("template_id") or "").startswith(("spd_", "mv_"))), None)
    if speed is not None and (speed.get("prescription") or {}).get("block"):
        raise AssertionError("a speed day showed the block clock")
    if any(row.get("meters") for row in body["weeks"]):
        raise AssertionError("a new season invented meters")
    refused = client.get("/plan", params={"month": "nope"})
    if refused.status_code != 400:
        raise AssertionError(refused.text)
    bad_day = client.get("/plan", params={"month": "2026-13"})
    if bad_day.status_code != 400:
        raise AssertionError(bad_day.text)
