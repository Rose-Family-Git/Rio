# test_weekly_email.py — opt-in default and signed one-click unsubscribe.

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app
from api.weekly_email import apply_unsubscribe, sign, signature_ok
from ui.cloud_store import MemoryDirectory

ROOT = Path(__file__).resolve().parent.parent
MIGRATION = ROOT / "supabase" / "migrations" / "022_profiles_weekly_email.sql"
ORIGIN = "http://localhost:3000"


def _client(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign_up(directory: MemoryDirectory, email: str = "runner@example.com") -> TestClient:
    directory.sign_up(email, "password12", "Runner")
    client = _client(directory)
    response = client.post("/auth/sign-in", json={"email": email, "password": "password12"})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def test_migration_adds_weekly_email_off_by_default() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    if "weekly_email boolean not null default false" not in sql:
        raise AssertionError("weekly_email is not off by default")
    if "revoke all on table public.profiles from anon" not in sql:
        raise AssertionError("anon was not revoked")
    if "grant update (display_name, weekly_email)" not in sql:
        raise AssertionError("authenticated cannot update weekly_email")
    if "enable row level security" not in sql:
        raise AssertionError("rls is missing")


def test_signature_round_trip(monkeypatch) -> None:
    monkeypatch.setenv("RIO_WEEKLY_EMAIL_SECRET", "test-weekly-secret")
    digest = sign("athlete-1")
    if not digest or not signature_ok("athlete-1", digest):
        raise AssertionError("signature failed")
    if signature_ok("athlete-1", "deadbeef"):
        raise AssertionError("bad signature accepted")
    if signature_ok("other", digest):
        raise AssertionError("cross-user signature accepted")


def test_unsubscribe_clears_opt_in(monkeypatch) -> None:
    monkeypatch.setenv("RIO_WEEKLY_EMAIL_SECRET", "test-weekly-secret")
    directory = MemoryDirectory()
    session = directory.sign_up("runner@example.com", "password12", "Runner")
    user_id = session["user_id"]
    directory.save_weekly_email(session["access_token"], True)
    if directory.users[user_id].get("weekly_email") is not True:
        raise AssertionError("opt-in was not stored")
    body = apply_unsubscribe(directory, user_id, sign(user_id))
    if body != {"ok": True, "weekly_email": False}:
        raise AssertionError(body)
    if directory.users[user_id].get("weekly_email") is not False:
        raise AssertionError("opt-in stayed on")


def test_api_one_click_unsubscribe(monkeypatch) -> None:
    monkeypatch.setenv("RIO_WEEKLY_EMAIL_SECRET", "test-weekly-secret")
    directory = MemoryDirectory()
    session = directory.sign_up("runner@example.com", "password12", "Runner")
    user_id = session["user_id"]
    directory.save_weekly_email(session["access_token"], True)
    client = _client(directory)
    bad = client.get("/email/unsubscribe", params={"u": user_id, "s": "nope"})
    if bad.status_code != 400:
        raise AssertionError(bad.status_code)
    ok = client.get("/email/unsubscribe", params={"u": user_id, "s": sign(user_id)})
    if ok.status_code != 200 or ok.json().get("weekly_email") is not False:
        raise AssertionError(ok.text)
    if directory.users[user_id].get("weekly_email") is not False:
        raise AssertionError("one click did not clear the flag")
    again = client.post("/email/unsubscribe", params={"u": user_id, "s": sign(user_id)})
    if again.status_code != 200:
        raise AssertionError(again.status_code)


def test_settings_patch_defaults_off(monkeypatch) -> None:
    monkeypatch.setenv("RIO_WEEKLY_EMAIL_SECRET", "test-weekly-secret")
    directory = MemoryDirectory()
    client = _sign_up(directory)
    me = client.get("/auth/me")
    if me.status_code != 200:
        raise AssertionError(me.text)
    prefs = me.json().get("prefs") or {}
    if prefs.get("weekly_email") is not False:
        raise AssertionError(prefs)
    saved = client.patch("/settings", json={"weekly_email": True})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    if saved.json()["prefs"].get("weekly_email") is not True:
        raise AssertionError(saved.json())
    off = client.patch("/settings", json={"weekly_email": False})
    if off.status_code != 200 or off.json()["prefs"].get("weekly_email") is not False:
        raise AssertionError(off.json())
