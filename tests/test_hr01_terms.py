# test_hr01_terms.py — Terms gate, legal version, and the HR data opt-in.

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.hr_consent import seed_resting_for_tests, seed_stream_for_tests
from api.legal import LEGAL_VERSION
from api.main import create_app
from ui.cloud_store import MemoryDirectory

ORIGIN = "http://localhost:3000"
MIGRATION = ROOT / "supabase" / "migrations" / "055_legal_hr_consent.sql"


def _client(directory=None, accounts: Path | None = None) -> TestClient:
    app = create_app(directory=directory, accounts=accounts, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _signup(client: TestClient, email: str = "ada@example.com", **extra) -> None:
    body = {
        "email": email,
        "password": "correct-horse",
        "name": "Ada",
        "age_confirmed_13_plus": True,
        **extra,
    }
    created = client.post("/auth/sign-up", json=body)
    if created.status_code != 200:
        raise AssertionError(created.text)


def _accept(client: TestClient, **extra) -> object:
    body = {"legal_version": LEGAL_VERSION, "age_confirmed_13_plus": True, **extra}
    return client.post("/legal/accept", json=body)


@pytest.mark.keep_terms_gate
def test_hosted_signup_without_terms_is_refused() -> None:
    client = _client(MemoryDirectory())
    refused = client.post(
        "/auth/sign-up",
        json={"email": "ada@example.com", "password": "correct-horse", "name": "Ada"},
    )
    if refused.status_code != 400 or "Please agree to the Terms and Privacy Policy to continue." not in refused.text:
        raise AssertionError(refused.text)
    missing = client.post(
        "/auth/sign-up",
        json={
            "email": "bea@example.com",
            "password": "correct-horse",
            "name": "Bea",
            "legal_accepted": False,
            "legal_version": LEGAL_VERSION,
        },
    )
    if missing.status_code != 400:
        raise AssertionError(missing.text)


@pytest.mark.keep_terms_gate
def test_app_data_is_403_until_the_current_version_is_accepted() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    _signup(client, legal_accepted=True, legal_version=LEGAL_VERSION)
    # Signup records acceptance. Drop it to stand in for an existing account.
    user_id = next(iter(directory.users))
    directory.api_legal = {user_id: {"acceptances": [], "pending": None}}
    blocked = client.get("/heart-rate")
    if blocked.status_code != 403 or blocked.json() != {
        "detail": {"code": "terms_required", "legal_version": LEGAL_VERSION}
    }:
        raise AssertionError(blocked.text)
    me = client.get("/auth/me")
    if me.status_code != 200 or me.json().get("legal_accepted") is not False:
        raise AssertionError(me.text)
    username = client.get("/username")
    if username.status_code != 200:
        raise AssertionError(username.text)
    accepted = _accept(client, source="existing_user")
    if accepted.status_code != 200 or accepted.json().get("legal_accepted") is not True:
        raise AssertionError(accepted.text)
    opened = client.get("/heart-rate")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    row = directory.api_legal[user_id]["acceptances"][0]
    if row["legal_version"] != LEGAL_VERSION or "T" not in row["accepted_at"]:
        raise AssertionError(row)


@pytest.mark.keep_terms_gate
def test_older_legal_version_reprompts_once() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    _signup(client, legal_accepted=True, legal_version=LEGAL_VERSION)
    user_id = next(iter(directory.users))
    directory.api_legal[user_id] = {
        "acceptances": [
            {
                "legal_version": "2026-11-v0",
                "terms_updated": "November 1, 2026",
                "accepted_at": "2026-11-01T00:00:00+00:00",
                "source": "signup",
            }
        ],
        "pending": None,
    }
    status = client.get("/legal/status")
    if status.json().get("legal_accepted") is not False or status.json().get("reprompt") is not True:
        raise AssertionError(status.text)
    blocked = client.get("/seasons/current")
    if blocked.status_code != 403:
        raise AssertionError(blocked.text)
    again = _accept(client)
    if again.json().get("source") != "reprompt":
        raise AssertionError(again.text)
    twice = _accept(client)
    if twice.status_code != 200:
        raise AssertionError(twice.text)


@pytest.mark.keep_terms_gate
def test_confirm_signup_writes_source_on_first_sign_in() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    directory.users["pending-user"] = {
        "id": "pending-user",
        "email": "confirm@example.com",
        "password": "correct-horse",
        "display_name": "Confirm",
        "role": "athlete",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "email_confirmed_at": datetime.now(timezone.utc).isoformat(),
        "legal_pending": {"legal_version": LEGAL_VERSION, "source": "signup_confirm"},
    }
    directory.by_email["confirm@example.com"] = "pending-user"
    directory.goals["pending-user"] = {
        "event": "800m",
        "goal_time": "",
        "goal_date": "",
        "current_mark": "",
    }
    directory.plans["pending-user"] = []
    directory.results["pending-user"] = []
    signed = client.post("/auth/sign-in", json={"email": "confirm@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    me = client.get("/auth/me")
    if me.json().get("legal_accepted") is not True:
        raise AssertionError(me.text)
    rows = directory.api_legal["pending-user"]["acceptances"]
    if not rows or rows[0]["source"] != "signup_confirm":
        raise AssertionError(rows)


@pytest.mark.keep_terms_gate
def test_hr_opt_in_starts_off_and_delete_keeps_zones() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    _signup(client, legal_accepted=True, legal_version=LEGAL_VERSION)
    _accept(client)
    consent = client.get("/hr-consent")
    if consent.status_code != 200 or consent.json().get("streams_opt_in") is not False:
        raise AssertionError(consent.text)
    saved = client.put(
        "/heart-rate",
        json={"resting_hr": 60, "max_hr": 180, "no_monitor": False},
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    user_id = next(iter(directory.users))
    old = (datetime.now(timezone.utc) - timedelta(days=91)).isoformat()
    fresh = datetime.now(timezone.utc).isoformat()
    seed_stream_for_tests(directory, user_id, {"activity_id": "old", "source": "fit", "started_at": old})
    seed_stream_for_tests(directory, user_id, {"activity_id": "new", "source": "fit", "started_at": fresh})
    seed_resting_for_tests(directory, user_id, {"day": "2026-12-01", "resting_hr": 58})
    refused = client.put("/hr-consent", json={"streams_opt_in": True})
    if refused.status_code != 200 or refused.json().get("streams_opt_in") is not True:
        raise AssertionError(refused.text)
    from api.hr_consent import read_streams
    from api.identity import Principal

    who = Principal(
        kind="hosted",
        email="ada@example.com",
        display_name="Ada",
        user_id=user_id,
        role="athlete",
        token="token",
        refresh=None,
        seal=None,
        accounts_path=None,
        issued_at=0,
        sid="",
    )
    # MemoryDirectory.user_id uses the access token. Seed reads use the bag directly.
    rows = [row for row in directory.api_run_hr_samples[user_id] if row["activity_id"] == "new"]
    if len(rows) != 1:
        raise AssertionError(directory.api_run_hr_samples)
    deleted = client.post("/hr-consent/delete")
    if deleted.status_code != 200 or deleted.json().get("message") != "Heart-rate details deleted.":
        raise AssertionError(deleted.text)
    if directory.api_run_hr_samples.get(user_id):
        raise AssertionError(directory.api_run_hr_samples)
    if directory.api_resting_hr_log.get(user_id):
        raise AssertionError(directory.api_resting_hr_log)
    zones = client.get("/heart-rate")
    if zones.json().get("resting_hr") != 60 or zones.json().get("max_hr") != 180:
        raise AssertionError(zones.text)
    if client.get("/hr-consent").json().get("streams_opt_in") is not False:
        raise AssertionError("opt-in stayed on")


@pytest.mark.keep_terms_gate
def test_runner_b_cannot_read_runner_a_consent() -> None:
    directory = MemoryDirectory()
    ada = _client(directory)
    bea = _client(directory)
    _signup(ada, "ada@example.com", legal_accepted=True, legal_version=LEGAL_VERSION)
    _accept(ada)
    ada.put("/hr-consent", json={"streams_opt_in": True})
    _signup(bea, "bea@example.com", legal_accepted=True, legal_version=LEGAL_VERSION)
    _accept(bea)
    other = bea.get("/hr-consent")
    if other.json().get("streams_opt_in") is not False:
        raise AssertionError(other.text)
    ada_id = directory.by_email["ada@example.com"]
    bea_id = directory.by_email["bea@example.com"]
    if ada_id == bea_id:
        raise AssertionError("same account")
    if directory.api_hr_consent[ada_id]["streams_opt_in"] is not True:
        raise AssertionError(directory.api_hr_consent)


class _FailingQuery:
    def __init__(self, message: str) -> None:
        self.message = message

    def select(self, *_args, **_kwargs):
        return self

    def insert(self, *_args, **_kwargs):
        return self

    def upsert(self, *_args, **_kwargs):
        return self

    def delete(self, *_args, **_kwargs):
        return self

    def eq(self, *_args, **_kwargs):
        return self

    def lt(self, *_args, **_kwargs):
        return self

    def gte(self, *_args, **_kwargs):
        return self

    def execute(self):
        raise RuntimeError(self.message)


class _HostedTables:
    """Hosted stand-in whose table calls fail. Fake ids only."""

    rio_hosted_tables = True

    def __init__(self, message: str = "connection refused") -> None:
        self.message = message
        self.sessions: dict[str, dict] = {}

    def sign_in(self, email: object, password: object) -> dict:
        if password != "correct-horse":
            from ui.cloud_store import CloudAuthError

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
        from ui.cloud_store import CloudAuthError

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
            def table(self, _name: str):
                return _FailingQuery(directory.message)

        return _Client()

    def _token_user(self, _client, access_token: str) -> str:
        return self.user_id(access_token)


@pytest.mark.keep_terms_gate
def test_hosted_acceptance_read_failure_does_not_open_app_data() -> None:
    directory = _HostedTables("legal_acceptances read failed")
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    blocked = client.get("/heart-rate")
    if blocked.status_code not in (403, 503):
        raise AssertionError(blocked.text)
    if blocked.status_code == 403 and blocked.json() != {
        "detail": {"code": "terms_required", "legal_version": LEGAL_VERSION}
    }:
        raise AssertionError(blocked.text)
    if getattr(directory, "api_legal", None):
        raise AssertionError("a failed hosted read must not count as accepted from memory")


@pytest.mark.keep_terms_gate
def test_hosted_hr_delete_failure_is_not_success() -> None:
    directory = _HostedTables("run_hr_samples delete failed")
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    # Acceptance cannot be verified either, so seed the in-process path by
    # turning the hosted flag off for the accept call only.
    directory.rio_hosted_tables = False
    accepted = _accept(client)
    if accepted.status_code != 200:
        raise AssertionError(accepted.text)
    directory.rio_hosted_tables = True
    opted = client.put("/hr-consent", json={"streams_opt_in": True})
    if opted.status_code == 200:
        raise AssertionError("a failed hosted consent write must not report success")
    deleted = client.post("/hr-consent/delete")
    if deleted.status_code == 200:
        raise AssertionError(deleted.text)
    missing = _HostedTables('relation "run_hr_samples" does not exist')
    other = _client(missing)
    other.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    missing.rio_hosted_tables = False
    _accept(other)
    missing.rio_hosted_tables = True
    gone = other.post("/hr-consent/delete")
    # Missing 057/059 is skipped; missing 055 consent write still surfaces.
    if gone.status_code == 200:
        raise AssertionError("missing consent table must not report delete success")


@pytest.mark.keep_terms_gate
def test_hosted_signup_without_age_is_refused() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    missing = client.post(
        "/auth/sign-up",
        json={
            "email": "ada@example.com",
            "password": "correct-horse",
            "name": "Ada",
            "legal_accepted": True,
            "legal_version": LEGAL_VERSION,
        },
    )
    if missing.status_code != 400 or "Confirm you are 13 or older." not in missing.text:
        raise AssertionError(missing.text)
    refused = client.post(
        "/auth/sign-up",
        json={
            "email": "bea@example.com",
            "password": "correct-horse",
            "name": "Bea",
            "legal_accepted": True,
            "legal_version": LEGAL_VERSION,
            "age_confirmed_13_plus": False,
        },
    )
    if refused.status_code != 400 or "Confirm you are 13 or older." not in refused.text:
        raise AssertionError(refused.text)
    if directory.users:
        raise AssertionError(directory.users)
    created = client.post(
        "/auth/sign-up",
        json={
            "email": "cam@example.com",
            "password": "correct-horse",
            "name": "Cam",
            "legal_accepted": True,
            "legal_version": LEGAL_VERSION,
            "age_confirmed_13_plus": True,
        },
    )
    if created.status_code != 200:
        raise AssertionError(created.text)


@pytest.mark.keep_terms_gate
def test_accept_without_age_writes_no_row() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    _signup(client, legal_accepted=True, legal_version=LEGAL_VERSION)
    user_id = next(iter(directory.users))
    directory.api_legal = {user_id: {"acceptances": [], "pending": None}}
    refused = client.post("/legal/accept", json={"legal_version": LEGAL_VERSION})
    if refused.status_code != 400 or "Confirm you are 13 or older." not in refused.text:
        raise AssertionError(refused.text)
    rows = directory.api_legal.get(user_id, {}).get("acceptances") or []
    if rows:
        raise AssertionError(rows)
    accepted = _accept(client, source="existing_user")
    if accepted.status_code != 200 or accepted.json().get("legal_accepted") is not True:
        raise AssertionError(accepted.text)


@pytest.mark.keep_terms_gate
def test_confirm_signup_pending_uses_legal_version() -> None:
    routes = (ROOT / "api" / "account_routes.py").read_text(encoding="utf-8")
    if "2026-12-v1" in routes:
        raise AssertionError("account_routes still hard-codes the old legal version")
    if "LEGAL_VERSION" not in routes:
        raise AssertionError("account_routes does not read LEGAL_VERSION")
    directory = MemoryDirectory()
    directory.sign_up("confirm@example.com", "correct-horse", "Confirm", legal_pending=True)
    user_id = directory.by_email["confirm@example.com"]
    pending = directory.users[user_id].get("legal_pending")
    if not isinstance(pending, dict) or pending.get("legal_version") != LEGAL_VERSION:
        raise AssertionError(pending)
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": "confirm@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    me = client.get("/auth/me")
    if me.json().get("legal_accepted") is not True:
        raise AssertionError(me.text)
    rows = directory.api_legal[user_id]["acceptances"]
    if not rows or rows[0]["source"] != "signup_confirm" or rows[0]["legal_version"] != LEGAL_VERSION:
        raise AssertionError(rows)


@pytest.mark.keep_terms_gate
def test_v1_only_account_is_reprompted_after_the_bump() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    _signup(client, legal_accepted=True, legal_version=LEGAL_VERSION)
    user_id = next(iter(directory.users))
    directory.api_legal[user_id] = {
        "acceptances": [
            {
                "legal_version": "2026-12-v1",
                "terms_updated": "December 19, 2026",
                "accepted_at": "2026-12-19T00:00:00+00:00",
                "source": "signup",
            }
        ],
        "pending": None,
    }
    status = client.get("/legal/status")
    if status.json().get("legal_accepted") is not False or status.json().get("reprompt") is not True:
        raise AssertionError(status.text)
    me = client.get("/auth/me")
    if me.json().get("legal_accepted") is not False:
        raise AssertionError(me.text)
    accepted = _accept(client)
    if accepted.status_code != 200 or accepted.json().get("legal_accepted") is not True:
        raise AssertionError(accepted.text)
    if accepted.json().get("source") != "reprompt":
        raise AssertionError(accepted.text)
    again = client.get("/legal/status")
    if again.json().get("legal_accepted") is not True or again.json().get("reprompt") is not False:
        raise AssertionError(again.text)
    versions = [row["legal_version"] for row in directory.api_legal[user_id]["acceptances"]]
    if "2026-12-v1" not in versions or LEGAL_VERSION not in versions:
        raise AssertionError(versions)


def test_migration_055_is_idempotent_and_own_row() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "create table if not exists public.legal_acceptances",
        "create table if not exists public.hr_data_consent",
        "enable row level security",
        "revoke all on table public.legal_acceptances from anon",
        "revoke all on table public.legal_acceptances from authenticated",
        "grant select, insert on table public.legal_acceptances to authenticated",
        "revoke all on table public.hr_data_consent from anon",
        "auth.uid() = user_id",
        "safe to run more than once",
        "legal_acceptances_select",
        "legal_acceptances_insert",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered:
        raise AssertionError("055 writes a row")
    if "for all to authenticated" in lowered.split("legal_acceptances_insert", 1)[0]:
        raise AssertionError("acceptances must stay append-only")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if names[-1] != "059_resting_hr_log.sql":
        raise AssertionError(names[-1])
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "055_legal_hr_consent.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
