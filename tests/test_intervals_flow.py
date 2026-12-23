# test_intervals_flow.py — OAuth connect, callback, status, and disconnect.

"""No network. The HTTP client and the store are injected. Test values are x.

T3 is a cancelled connect. T11 is an expired state. A wrong or reused
state stores nothing. Tokens stay off the response, the authorize URL,
and the exception text.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.errors import ApiError
from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG, INTERVALS_USER_AGENT, configured
from api.intervals_flow import (
    AUTHORIZE_URL,
    DISCONNECT_URL,
    MSG_ALREADY,
    MSG_CANCEL,
    MSG_EXPIRED,
    MSG_FAIL,
    MSG_NOT_CONNECTED,
    TOKEN_URL,
    _UrllibHttp,
    _expired,
    begin_connect,
    finish_callback,
    finish_disconnect,
    read_status,
)
from api.main import create_app
from ui.accounts import create_account
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    ENV_TOKEN_KEY,
    PREFS_KEYS,
    TABLE_ACTIVITIES,
    TABLE_CONNECTIONS,
    TABLE_OAUTH,
    activity_counts,
    put_activities,
    server_tokens,
)

TOKEN = "x-access"
ROTATED = "x-rotated"
DECOY = "x-refresh"
CODE = "x-code"
OWNER = "athlete-1"
FIXED = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
_SECRET_KEYS = (
    "access_token",
    "refresh_token",
    "code_verifier",
    "client_secret",
    "nonce",
    "score",
    "probability",
    "readiness",
    "readiness_score",
)


class Clock:
    def __init__(self) -> None:
        self.moment = FIXED

    def __call__(self) -> datetime:
        return self.moment


class MemoryClient:
    """In-memory stand-in. It does not open a socket."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            TABLE_OAUTH: [],
            TABLE_CONNECTIONS: [],
            TABLE_ACTIVITIES: [],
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


class StubHttp:
    """The Intervals server. It records calls and does not open a socket."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.token_status = 200
        self.token_body: object = _token_body(TOKEN)
        self.disconnect_status = 204

    def send(self, method, url, form, headers):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "form": None if form is None else dict(form),
                "headers": None if headers is None else dict(headers),
            }
        )
        if url == TOKEN_URL:
            return self.token_status, self.token_body
        if url == DISCONNECT_URL:
            return self.disconnect_status, {}
        raise AssertionError("unexpected url")


def _token_body(token: str) -> dict:
    return {
        "token_type": "Bearer",
        "access_token": token,
        "scope": INTERVALS_SCOPE,
        "athlete": {"id": "icu-1", "name": "Example"},
        "refresh_token": DECOY,
    }


def _same(table: str, item: dict, row: dict) -> bool:
    if table == TABLE_ACTIVITIES:
        return item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id")
    return item.get("user_id") == row.get("user_id")


def _match(item: dict, filters: list[tuple[str, object]]) -> bool:
    return all(item.get(key) == value for key, value in filters)


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")


def _offline(monkeypatch) -> list:
    seen: list = []

    def _send(_self, *_args, **_kwargs):
        seen.append("live")
        raise AssertionError("network")

    monkeypatch.setattr("api.intervals_flow._UrllibHttp.send", _send)
    return seen


def _s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _hidden(blob: object, secret: str) -> None:
    text = blob if isinstance(blob, str) else json.dumps(blob, default=str)
    if secret and secret in text:
        raise AssertionError("a token left the server")


def _walk(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _SECRET_KEYS:
                raise AssertionError(key)
            _walk(item)
        return
    if isinstance(value, list):
        for item in value:
            _walk(item)


def _start(monkeypatch) -> tuple[MemoryClient, StubHttp, Clock, dict]:
    _env(monkeypatch)
    if not configured():
        raise AssertionError("the flag and the four values did not open")
    client = MemoryClient()
    stub = StubHttp()
    clock = Clock()
    body = begin_connect(client, OWNER, now=clock, reconnect=False)
    return client, stub, clock, body


def _callback(client, stub, clock, state: str, **kwargs) -> dict:
    query = {"code": kwargs.get("code", CODE), "state": state}
    error = kwargs.get("error", "")
    if error:
        query["error"] = error
    return finish_callback(
        client,
        OWNER,
        kwargs.get("code", CODE),
        state,
        error,
        query,
        http=stub,
        now=clock,
    )


def test_t3_cancel_stores_nothing(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, body = _start(monkeypatch)
    _hidden(body, client.tables[TABLE_OAUTH][0]["nonce"])
    state = client.tables[TABLE_OAUTH][0]["state"]
    try:
        _callback(client, stub, clock, state, error="access_denied", code=CODE)
    except ApiError as exc:
        if exc.status != 400 or str(exc) != MSG_CANCEL:
            raise AssertionError(str(exc))
        if exc.__cause__ is not None or exc.__context__ is not None:
            raise AssertionError("cancel kept a cause")
    else:
        raise AssertionError("cancel was accepted")
    if stub.calls or client.tables[TABLE_OAUTH] or client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("cancel stored a row or called the hub")
    again = begin_connect(client, OWNER, now=clock, reconnect=False)
    state = client.tables[TABLE_OAUTH][0]["state"]
    _callback(client, stub, clock, state)
    sealed = client.tables[TABLE_CONNECTIONS][0]["access_token"]
    try:
        begin_connect(client, OWNER, now=clock, reconnect=True)
    except ApiError as exc:
        raise AssertionError(str(exc)) from exc
    state = client.tables[TABLE_OAUTH][0]["state"]
    try:
        _callback(client, stub, clock, state, error=" access_denied ")
    except ApiError as exc:
        if str(exc) != MSG_CANCEL:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a reconnect cancel was accepted")
    if client.tables[TABLE_CONNECTIONS][0]["access_token"] != sealed:
        raise AssertionError("cancel replaced the token")
    if client.tables[TABLE_OAUTH] or len(stub.calls) != 1:
        raise AssertionError("cancel called the hub again")
    _hidden(again, TOKEN)
    if live:
        raise AssertionError("network")


def test_t11_expiry_stores_nothing(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, _body = _start(monkeypatch)
    if client.tables[TABLE_OAUTH][0]["expires_at"] != "2026-06-01T12:05:00Z":
        raise AssertionError(client.tables[TABLE_OAUTH][0]["expires_at"])
    state = client.tables[TABLE_OAUTH][0]["state"]
    clock.moment = FIXED + timedelta(minutes=5)
    try:
        _callback(client, stub, clock, state)
    except ApiError as exc:
        if exc.status != 400 or str(exc) != MSG_EXPIRED:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("an expired state was accepted")
    if stub.calls or client.tables[TABLE_OAUTH] or client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("expiry stored a connection")
    clock.moment = FIXED
    begin_connect(client, OWNER, now=clock, reconnect=False)
    _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    sealed = client.tables[TABLE_CONNECTIONS][0]["access_token"]
    begin_connect(client, OWNER, now=clock, reconnect=True)
    state = client.tables[TABLE_OAUTH][0]["state"]
    clock.moment = FIXED + timedelta(minutes=5)
    try:
        _callback(client, stub, clock, state)
    except ApiError as exc:
        if str(exc) != MSG_EXPIRED:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a reconnect expiry was accepted")
    if client.tables[TABLE_OAUTH] or client.tables[TABLE_CONNECTIONS][0]["access_token"] != sealed:
        raise AssertionError("expiry rotated the token")
    if server_tokens(client, OWNER)["access_token"] != TOKEN:
        raise AssertionError("the stored token changed")
    if len(stub.calls) != 1:
        raise AssertionError("expiry called the hub")
    if live:
        raise AssertionError("network")


def test_callback_accepts_postgres_timestamptz_expiry(monkeypatch) -> None:
    live = _offline(monkeypatch)
    for stamp in (
        "2026-06-01T12:05:00+00:00",
        "2026-06-01T12:05:00.123456+00:00",
    ):
        client, stub, clock, _body = _start(monkeypatch)
        client.tables[TABLE_OAUTH][0]["expires_at"] = stamp
        prefs = _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
        if prefs.get("connected") is not True:
            raise AssertionError((stamp, prefs))
        if not client.tables[TABLE_CONNECTIONS] or client.tables[TABLE_OAUTH]:
            raise AssertionError("a live postgres expiry did not store the connection")
        if len(stub.calls) != 1:
            raise AssertionError("a live postgres expiry skipped the token exchange")
        _hidden(prefs, TOKEN)
    if live:
        raise AssertionError("network")


def test_expired_parses_iso8601_stamps() -> None:
    now = FIXED
    future = (
        "2026-06-01T12:05:00Z",
        "2026-06-01T12:05:00+00:00",
        "2026-06-01T12:05:00.123456+00:00",
        "2026-06-01T04:05:00-08:00",
    )
    for stamp in future:
        if _expired(stamp, now):
            raise AssertionError(stamp)
    past = (
        "2026-06-01T11:59:00+00:00",
        "2026-06-01T11:59:00Z",
    )
    for stamp in past:
        if not _expired(stamp, now):
            raise AssertionError(stamp)
    for stamp in ("", None, "not-a-stamp", "2026-06-01T12:05:00"):
        if not _expired(stamp, now):
            raise AssertionError(stamp)


def test_integer_athlete_id_is_stored_as_text(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, _body = _start(monkeypatch)
    refused = (True, False, 1.0, " 42", "42 ", "", "x" * 81, 10**80, None)
    for bad in refused:
        state = client.tables[TABLE_OAUTH][0]["state"]
        stub.token_body = _token_body(TOKEN)
        stub.token_body["athlete"] = {"id": bad}
        try:
            _callback(client, stub, clock, state)
        except ApiError as exc:
            if str(exc) != MSG_FAIL or TOKEN in str(exc):
                raise AssertionError("a bad athlete id was accepted or leaked")
        else:
            raise AssertionError(type(bad).__name__)
        if client.tables[TABLE_CONNECTIONS] or client.tables[TABLE_OAUTH]:
            raise AssertionError("a bad athlete id stored a row")
        begin_connect(client, OWNER, now=clock, reconnect=False)
    stub.token_body = _token_body(TOKEN)
    stub.token_body["athlete"] = {"id": 42}
    prefs = _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    if prefs["athlete_id"] != "42" or tuple(prefs) != PREFS_KEYS:
        raise AssertionError(prefs)
    if client.tables[TABLE_CONNECTIONS][0]["athlete_id"] != "42":
        raise AssertionError("the integer id was not stored as text")
    _hidden(prefs, TOKEN)
    if "Example" in json.dumps(prefs):
        raise AssertionError("the athlete name was returned")
    begin_connect(client, OWNER, now=clock, reconnect=True)
    stub.token_body = _token_body(ROTATED)
    stub.token_body["athlete"] = {"id": 0}
    again = _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    if again["athlete_id"] != "0" or client.tables[TABLE_CONNECTIONS][0]["athlete_id"] != "0":
        raise AssertionError(again.get("athlete_id"))
    _hidden(again, TOKEN)
    _hidden(again, ROTATED)
    if live:
        raise AssertionError("network")


def test_wrong_and_reused_state_store_nothing(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, _body = _start(monkeypatch)
    nonce = client.tables[TABLE_OAUTH][0]["nonce"]
    state = client.tables[TABLE_OAUTH][0]["state"]
    try:
        _callback(client, stub, clock, "not-the-state")
    except ApiError as exc:
        if str(exc) != MSG_FAIL:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a wrong state was accepted")
    if stub.calls or not client.tables[TABLE_OAUTH] or client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("a wrong state stored a connection or burned the nonce")
    prefs = _callback(client, stub, clock, state)
    if prefs["connected"] is not True or prefs["athlete_id"] != "icu-1":
        raise AssertionError(prefs)
    sealed = client.tables[TABLE_CONNECTIONS][0]["access_token"]
    try:
        _callback(client, stub, clock, state)
    except ApiError as exc:
        if str(exc) != MSG_FAIL:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a reused state was accepted")
    if client.tables[TABLE_CONNECTIONS][0]["access_token"] != sealed or len(stub.calls) != 1:
        raise AssertionError("a reused state wrote again")
    _hidden(prefs, TOKEN)
    _hidden(prefs, nonce)
    _hidden(prefs, DECOY)
    if live:
        raise AssertionError("network")


def test_callback_seals_one_token_and_hides_it(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, body = _start(monkeypatch)
    row = client.tables[TABLE_OAUTH][0]
    if len(row["nonce"]) != 43 or len(row["state"]) != 43:
        raise AssertionError((len(row["nonce"]), len(row["state"])))
    parts = urlsplit(body["url"])
    query = parse_qs(parts.query)
    if parts.scheme + "://" + parts.netloc + parts.path != AUTHORIZE_URL:
        raise AssertionError(parts.path)
    if query["code_challenge"] != [_s256(row["nonce"])] or query["code_challenge_method"] != ["S256"]:
        raise AssertionError("the challenge was not S256")
    if query["scope"] != [INTERVALS_SCOPE] or query["response_type"] != ["code"] or query["state"] != [row["state"]]:
        raise AssertionError(query)
    if "client_secret" in query or "code_verifier" in query or row["nonce"] in body["url"]:
        raise AssertionError("the verifier or the secret was on the authorize URL")
    if tuple(body) != ("url",):
        raise AssertionError(tuple(body))
    put_activities(client, OWNER, [{"activity_id": "act-1", "name": "Easy", "confirmed": False}])
    prefs = _callback(client, stub, clock, row["state"])
    if tuple(prefs) != PREFS_KEYS or prefs["scope"] != INTERVALS_SCOPE or prefs["status"] != "connected":
        raise AssertionError(prefs)
    _walk(prefs)
    for secret in (TOKEN, DECOY, row["nonce"], CODE):
        _hidden(prefs, secret)
        _hidden(body, secret)
    stored = client.tables[TABLE_CONNECTIONS][0]
    if not stored["access_token"].startswith("f2.") or stored["refresh_token"] != "":
        raise AssertionError("the token was not sealed on its own")
    if TOKEN in stored["access_token"] or DECOY in json.dumps(stored):
        raise AssertionError("plaintext was stored")
    if server_tokens(client, OWNER) != {"access_token": TOKEN, "refresh_token": ""}:
        raise AssertionError("the server could not open its own seal")
    if len(stub.calls) != 1 or stub.calls[0]["method"] != "POST" or stub.calls[0]["url"] != TOKEN_URL:
        raise AssertionError(stub.calls)
    form = stub.calls[0]["form"]
    if set(form) != {"client_id", "client_secret", "code", "grant_type", "redirect_uri", "code_verifier"}:
        raise AssertionError(sorted(form))
    if form["grant_type"] != "authorization_code" or form["client_secret"] != "x":
        raise AssertionError("the exchange was not one request")
    if form["code"] != CODE or form["code_verifier"] != row["nonce"] or form["redirect_uri"] != "x":
        raise AssertionError("the exchange did not use the stored verifier")
    if client.tables[TABLE_OAUTH]:
        raise AssertionError("the state could be reused")
    activity = client.tables[TABLE_ACTIVITIES][0]
    if activity["confirmed"] is not False or activity_counts(activity):
        raise AssertionError("a hub row counted")
    if read_status(client, OWNER) != prefs:
        raise AssertionError("status changed the prefs")
    try:
        begin_connect(client, OWNER, now=clock, reconnect=False)
    except ApiError as exc:
        if exc.status != 409 or str(exc) != MSG_ALREADY:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("connect ran again while connected")
    if live:
        raise AssertionError("network")


def test_reconnect_rotates_the_token(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, _body = _start(monkeypatch)
    _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    first = client.tables[TABLE_CONNECTIONS][0]["access_token"]
    try:
        begin_connect(client, OWNER, now=clock, reconnect=False)
    except ApiError as exc:
        if exc.status != 409 or str(exc) != MSG_ALREADY:
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("connect ran again while connected")
    empty = MemoryClient()
    try:
        begin_connect(empty, OWNER, now=clock, reconnect=True)
    except ApiError as exc:
        if exc.status != 409 or str(exc) != MSG_NOT_CONNECTED:
            raise AssertionError(str(exc))
    else:
        raise AssertionError("reconnect ran with no connection")
    stub.token_body = _token_body(ROTATED)
    url = begin_connect(client, OWNER, now=clock, reconnect=True)
    nonce = client.tables[TABLE_OAUTH][0]["nonce"]
    if nonce in url["url"]:
        raise AssertionError("the verifier was on the reconnect URL")
    prefs = _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    second = client.tables[TABLE_CONNECTIONS][0]["access_token"]
    if second == first or not second.startswith("f2."):
        raise AssertionError("the token was not rotated")
    if server_tokens(client, OWNER)["access_token"] != ROTATED:
        raise AssertionError("the new token did not replace the old one")
    if client.tables[TABLE_CONNECTIONS][0]["refresh_token"] != "":
        raise AssertionError("a second grant was stored")
    _hidden(prefs, TOKEN)
    _hidden(prefs, ROTATED)
    _hidden(prefs, DECOY)
    if live:
        raise AssertionError("network")


def test_disconnect_calls_the_hub_with_or_without_runs(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, _body = _start(monkeypatch)
    _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    put_activities(
        client,
        OWNER,
        [{"activity_id": "act-1", "name": "Easy", "reason_code": "activity_intervals_hub"}],
    )
    kept = finish_disconnect(client, OWNER, {"delete_runs": False}, http=stub)
    if kept["connected"] is not False or kept["status"] != "disconnected":
        raise AssertionError(kept)
    if not client.tables[TABLE_ACTIVITIES] or client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("keeping runs removed them, or left the token")
    if activity_counts(client.tables[TABLE_ACTIVITIES][0]):
        raise AssertionError("a hub row counted after disconnect")
    if stub.calls[-1]["method"] != "DELETE" or stub.calls[-1]["url"] != DISCONNECT_URL:
        raise AssertionError(stub.calls[-1]["url"])
    if stub.calls[-1]["headers"]["Authorization"] != "Bearer " + TOKEN:
        raise AssertionError("disconnect did not present the token to the hub")
    _hidden(kept, TOKEN)
    again = finish_disconnect(client, OWNER, {"delete_runs": False}, http=stub)
    if again["connected"] is not False or len([call for call in stub.calls if call["method"] == "DELETE"]) != 1:
        raise AssertionError("a second disconnect called the hub")
    begin_connect(client, OWNER, now=clock, reconnect=False)
    _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    removed = finish_disconnect(client, OWNER, {}, http=stub)
    if removed["connected"] is not False or client.tables[TABLE_ACTIVITIES] or client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("the default disconnect left a run or a token")
    deletes = [call for call in stub.calls if call["method"] == "DELETE"]
    if len(deletes) != 2 or deletes[0]["url"] != deletes[1]["url"]:
        raise AssertionError("the two disconnect calls were not the same endpoint")
    _hidden(removed, TOKEN)
    if live:
        raise AssertionError("network")


def test_a_raised_token_and_a_missing_key_store_nothing(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, _body = _start(monkeypatch)
    state = client.tables[TABLE_OAUTH][0]["state"]

    class Boom:
        def send(self, *_args, **_kwargs):
            raise RuntimeError(TOKEN)

    try:
        finish_callback(client, OWNER, CODE, state, "", {"code": CODE, "state": state}, http=Boom(), now=clock)
    except ApiError as exc:
        if str(exc) != MSG_FAIL or TOKEN in str(exc):
            raise AssertionError("a token left the server")
        if exc.__cause__ is not None or exc.__context__ is not None:
            raise AssertionError("the cause kept the token")
    else:
        raise AssertionError("a failed exchange was stored")
    if client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("a failed exchange stored a connection")
    monkeypatch.delenv(ENV_TOKEN_KEY, raising=False)
    begin_connect(client, OWNER, now=clock, reconnect=False)
    try:
        _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    except ApiError as exc:
        if str(exc) != MSG_FAIL or TOKEN in str(exc):
            raise AssertionError("a token left the server")
    else:
        raise AssertionError("a missing key stored a connection")
    if client.tables[TABLE_CONNECTIONS] or client.tables[TABLE_OAUTH]:
        raise AssertionError("a missing key left a row")
    if live:
        raise AssertionError("network")


def test_score_keys_are_refused_and_nothing_is_marked(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, _body = _start(monkeypatch)
    state = client.tables[TABLE_OAUTH][0]["state"]
    try:
        finish_callback(
            client,
            OWNER,
            CODE,
            state,
            "",
            {"code": CODE, "state": state, "readiness": 1},
            http=stub,
            now=clock,
        )
    except ApiError as exc:
        if exc.status != 400 or "rejected" not in str(exc):
            raise AssertionError(str(exc))
    else:
        raise AssertionError("a score key was accepted")
    if stub.calls or client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("a score key stored a connection")
    if not client.tables[TABLE_OAUTH]:
        raise AssertionError("a score key burned the nonce")
    prefs = _callback(client, stub, clock, state)
    if prefs["connected"] is not True:
        raise AssertionError(prefs)
    for payload in ({"score": 1}, {"probability": 1}, {"delete_runs": "yes"}, {"note": "x"}):
        try:
            finish_disconnect(client, OWNER, payload, http=stub)
        except ApiError as exc:
            if exc.status != 400:
                raise AssertionError(str(exc))
        else:
            raise AssertionError(payload)
    if server_tokens(client, OWNER)["access_token"] != TOKEN:
        raise AssertionError("a refused disconnect removed the token")
    if len([call for call in stub.calls if call["method"] == "DELETE"]) != 0:
        raise AssertionError("a refused disconnect called the hub")
    flow = (ROOT / "api" / "intervals_flow.py").read_text(encoding="utf-8")
    routes = (ROOT / "api" / "intervals_routes.py").read_text(encoding="utf-8")
    if "refresh_token" in flow:
        raise AssertionError("refresh token code was added")
    for banned in ("apply_activity_marks", "print(", "logging", "strava"):
        if banned in flow:
            raise AssertionError(banned)
    if "intervals_store" in routes or "server_tokens" in routes:
        raise AssertionError("the guard reached into the store")
    if "def reject_score(" not in (ROOT / "api" / "insight_flow.py").read_text(encoding="utf-8"):
        raise AssertionError("reject_score was removed")
    if live:
        raise AssertionError("network")


def test_routes_hide_tokens_and_stay_missing_when_closed(tmp_path: Path, monkeypatch) -> None:
    live = _offline(monkeypatch)
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv(ENV_TOKEN_KEY, raising=False)
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=None, accounts=path, frontend_origin="http://localhost:3000", load_env=False)
    store = MemoryClient()
    stub = StubHttp()
    clock = Clock()
    app.state.intervals_client = store
    app.state.intervals_http = stub
    app.state.intervals_clock = clock
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    for method, route in (
        ("GET", "/intervals/connect"),
        ("GET", "/intervals/callback"),
        ("GET", "/intervals/status"),
        ("GET", "/intervals/reconnect"),
        ("POST", "/intervals/disconnect"),
        ("GET", "/intervals/webhook"),
    ):
        response = client.request(method, route, json={"n": "x"})
        if response.status_code != 404 or response.json() != {"detail": "Not Found"}:
            raise AssertionError(response.text)
        if "interval" in response.text.casefold():
            raise AssertionError(response.text)
    _env(monkeypatch)
    guest = TestClient(app, base_url="https://testserver")
    closed = guest.get("/intervals/connect")
    if closed.status_code != 401:
        raise AssertionError(closed.text)
    started = client.get("/intervals/connect")
    if started.status_code != 200 or tuple(started.json()) != ("url",):
        raise AssertionError(started.text)
    oauth = store.tables[TABLE_OAUTH][0]
    _hidden(started.text, oauth["nonce"])
    _hidden(started.text, TOKEN)
    if started.headers.get("location"):
        raise AssertionError(started.headers.get("location"))
    clock.moment = FIXED + timedelta(minutes=5)
    expired = client.get("/intervals/callback", params={"code": CODE, "state": oauth["state"]})
    if expired.status_code != 400 or expired.json() != {
        "detail": MSG_EXPIRED,
        "reason_code": "intervals_oauth_expired",
    }:
        raise AssertionError(expired.text)
    if stub.calls or store.tables[TABLE_CONNECTIONS]:
        raise AssertionError("the route stored an expired callback")
    clock.moment = FIXED
    started = client.get("/intervals/connect")
    oauth = store.tables[TABLE_OAUTH][0]
    cancelled = client.get(
        "/intervals/callback",
        params={"error": "access_denied", "state": oauth["state"], "code": CODE},
    )
    if cancelled.status_code != 400 or cancelled.json() != {
        "detail": MSG_CANCEL,
        "reason_code": "intervals_oauth_cancelled",
    }:
        raise AssertionError(cancelled.text)
    if TOKEN in cancelled.text or oauth["nonce"] in cancelled.text or stub.calls:
        raise AssertionError("cancel leaked or called the hub")
    started = client.get("/intervals/connect")
    oauth = store.tables[TABLE_OAUTH][0]
    done = client.get("/intervals/callback", params={"code": CODE, "state": oauth["state"]})
    if done.status_code != 200:
        raise AssertionError(done.text)
    body = done.json()
    if body["connected"] is not True or body["athlete_id"] != "icu-1" or tuple(body) != PREFS_KEYS:
        raise AssertionError(body)
    _walk(body)
    for secret in (TOKEN, DECOY, oauth["nonce"], CODE):
        _hidden(done.text, secret)
        if secret in done.headers.get("location", ""):
            raise AssertionError("a token left on a redirect")
    if "Example" in done.text:
        raise AssertionError("the athlete name was returned")
    status = client.get("/intervals/status")
    if status.status_code != 200 or status.json() != body:
        raise AssertionError(status.text)
    stub.token_body = _token_body(ROTATED)
    rotated = client.get("/intervals/reconnect")
    if rotated.status_code != 200:
        raise AssertionError(rotated.text)
    oauth = store.tables[TABLE_OAUTH][0]
    _hidden(rotated.text, oauth["nonce"])
    second = client.get("/intervals/callback", params={"code": CODE, "state": oauth["state"]})
    if second.status_code != 200 or ROTATED in second.text or TOKEN in second.text:
        raise AssertionError("a rotated token left the server")
    if server_tokens(store, "ada@example.com")["access_token"] != ROTATED:
        raise AssertionError("the route did not rotate the token")
    put_activities(store, "ada@example.com", [{"activity_id": "act-1", "name": "Easy"}])
    kept = client.post("/intervals/disconnect", json={"delete_runs": False})
    if kept.status_code != 200 or kept.json()["connected"] is not False:
        raise AssertionError(kept.text)
    _hidden(kept.text, ROTATED)
    if not store.tables[TABLE_ACTIVITIES] or store.tables[TABLE_CONNECTIONS]:
        raise AssertionError("the route deleted runs that were kept, or left the token")
    if activity_counts(store.tables[TABLE_ACTIVITIES][0]):
        raise AssertionError("a hub row counted")
    refused = client.post("/intervals/disconnect", json={"readiness": 1})
    if refused.status_code != 400:
        raise AssertionError(refused.text)
    missing = client.get("/intervals/webhook")
    if missing.status_code != 404 or "interval" in missing.text.casefold():
        raise AssertionError(missing.text)
    if live:
        raise AssertionError("network")


def _expect_fail(exc: ApiError, reason_code: str, *secrets: str) -> None:
    if str(exc) != MSG_FAIL:
        raise AssertionError(str(exc))
    if exc.reason_code != reason_code:
        raise AssertionError(exc.reason_code)
    blob = str(exc) + " " + str(exc.reason_code)
    for secret in secrets:
        if secret and secret in blob:
            raise AssertionError("a token left the server")


def test_callback_failures_carry_fixed_reason_codes(monkeypatch) -> None:
    live = _offline(monkeypatch)
    client, stub, clock, _body = _start(monkeypatch)
    nonce = client.tables[TABLE_OAUTH][0]["nonce"]
    state = client.tables[TABLE_OAUTH][0]["state"]
    try:
        _callback(client, stub, clock, "not-the-state")
    except ApiError as exc:
        _expect_fail(exc, "intervals_state_mismatch", TOKEN, CODE, nonce, state)
    else:
        raise AssertionError("a wrong state was accepted")
    client.tables[TABLE_OAUTH][0]["redirect_uri"] = "https://other.example/callback"
    try:
        _callback(client, stub, clock, state)
    except ApiError as exc:
        _expect_fail(exc, "intervals_redirect_mismatch", TOKEN, CODE, nonce, state)
    else:
        raise AssertionError("a redirect mismatch was accepted")
    begin_connect(client, OWNER, now=clock, reconnect=False)
    stub.token_status = 403
    try:
        _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    except ApiError as exc:
        _expect_fail(exc, "intervals_token_http_403", TOKEN, CODE)
    else:
        raise AssertionError("a 403 token response was accepted")
    stub.token_status = 200
    begin_connect(client, OWNER, now=clock, reconnect=False)
    stub.token_body = _token_body(TOKEN)
    stub.token_body["scope"] = "ACTIVITY:READ,WELLNESS:READ"
    try:
        _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    except ApiError as exc:
        _expect_fail(exc, "intervals_scope_mismatch", TOKEN, CODE)
    else:
        raise AssertionError("a scope mismatch was accepted")
    stub.token_body = _token_body(TOKEN)
    monkeypatch.delenv(ENV_TOKEN_KEY, raising=False)
    begin_connect(client, OWNER, now=clock, reconnect=False)
    try:
        _callback(client, stub, clock, client.tables[TABLE_OAUTH][0]["state"])
    except ApiError as exc:
        _expect_fail(exc, "intervals_store_key", TOKEN, CODE)
    else:
        raise AssertionError("a missing key stored a connection")
    if client.tables[TABLE_CONNECTIONS]:
        raise AssertionError("a failed callback stored a connection")
    if live:
        raise AssertionError("network")


def test_callback_route_logs_reason_code_without_secrets(tmp_path: Path, monkeypatch, caplog) -> None:
    live = _offline(monkeypatch)
    _env(monkeypatch)
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=None, accounts=path, frontend_origin="http://localhost:3000", load_env=False)
    store = MemoryClient()
    stub = StubHttp()
    clock = Clock()
    app.state.intervals_client = store
    app.state.intervals_http = stub
    app.state.intervals_clock = clock
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    started = client.get("/intervals/connect")
    if started.status_code != 200:
        raise AssertionError(started.text)
    oauth = store.tables[TABLE_OAUTH][0]
    stub.token_status = 403
    caplog.set_level(logging.WARNING, logger="rio.intervals")
    failed = client.get("/intervals/callback", params={"code": CODE, "state": oauth["state"]})
    body = failed.json()
    if failed.status_code != 400 or body.get("detail") != MSG_FAIL:
        raise AssertionError(failed.text)
    if body.get("reason_code") != "intervals_token_http_403":
        raise AssertionError(body)
    logged = "\n".join(
        record.getMessage() for record in caplog.records if record.name == "rio.intervals"
    )
    if "intervals_callback_failed" not in logged or "status=400" not in logged:
        raise AssertionError(logged)
    if "intervals_token_http_403" not in logged:
        raise AssertionError(logged)
    for banned in (TOKEN, CODE, oauth["state"], oauth["nonce"], "client_secret", "TOKEN", "CODE", "state", "nonce"):
        if banned in logged:
            raise AssertionError(logged)
    if TOKEN in failed.text or CODE in failed.text or oauth["nonce"] in failed.text:
        raise AssertionError("a token left the server")
    if live:
        raise AssertionError("network")


class _HubReply:
    status = 200
    headers: dict = {}

    def read(self, _limit: int) -> bytes:
        return b"{}"

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> bool:
        return False


def _capture_urlopen(monkeypatch) -> list:
    seen: list = []

    def _open(request, timeout=None):
        del timeout
        seen.append(request)
        return _HubReply()

    monkeypatch.setattr("urllib.request.urlopen", _open)
    return seen


def _sent_user_agent(request) -> str:
    found = request.get_header("User-agent")
    if not isinstance(found, str) or not found:
        raise AssertionError("User-Agent missing")
    if found.startswith("Python-urllib"):
        raise AssertionError(found)
    return found


def test_urllib_http_sends_rio_user_agent(monkeypatch) -> None:
    seen = _capture_urlopen(monkeypatch)
    http = _UrllibHttp()
    status, body = http.send("POST", TOKEN_URL, {"code": "x"}, {"Accept": "application/json"})
    if status != 200 or body != {}:
        raise AssertionError((status, body))
    status, body = http.send("DELETE", DISCONNECT_URL, None, {"Authorization": "Bearer x"})
    if status != 200 or body != {}:
        raise AssertionError((status, body))
    if len(seen) != 2:
        raise AssertionError(len(seen))
    for request in seen:
        if _sent_user_agent(request) != INTERVALS_USER_AGENT:
            raise AssertionError(_sent_user_agent(request))
        if INTERVALS_USER_AGENT != "RIO-Running/1.0":
            raise AssertionError(INTERVALS_USER_AGENT)
    http.send("POST", TOKEN_URL, {"code": "x"}, {"user-agent": "RIO-Override/1.0"})
    if _sent_user_agent(seen[-1]) != "RIO-Override/1.0":
        raise AssertionError(_sent_user_agent(seen[-1]))
    http.send("DELETE", DISCONNECT_URL, None, {"User-Agent": "RIO-Override/1.0"})
    if _sent_user_agent(seen[-1]) != "RIO-Override/1.0":
        raise AssertionError(_sent_user_agent(seen[-1]))
