# test_coach_requests.py — coach sign-up, the admin queue, and the notify mail.

"""No network. Fake example.com accounts. The mail sender is a stand-in.
The account stays athlete until approve. Admin is refused a role change.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.cloud_store import MemoryDirectory
from tests.test_api_step2c import _admin_env, _restore_admin
from tests.test_team_routes import _client, _sign_in, _teams_on

MIGRATION = ROOT / "supabase" / "migrations" / "051_coach_requests.sql"
BODY = {
    "full_name": "Avery Sample",
    "team_or_club": "North Loop Club",
    "confirmed_adult_18_plus": True,
    "coaching_goals": "I coach adults at a small club and want an 800 plan they can follow together.",
}


def _env(**values):
    saved = {name: os.environ.get(name) for name in values}
    for name, value in values.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    return saved


def _restore(saved: dict) -> None:
    for name, value in saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def test_migration_051_is_service_role_only() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "create table if not exists public.coach_requests",
        "confirmed_adult_18_plus",
        "coach_requests_one_pending",
        "where status = 'pending'",
        "enable row level security",
        "revoke all on table public.coach_requests from public",
        "revoke all on table public.coach_requests from anon",
        "revoke all on table public.coach_requests from authenticated",
        "grant all on table public.coach_requests to service_role",
        "safe to run more than once",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered:
        raise AssertionError("051 writes a row")
    if "profiles.role" in lowered or "profiles_lock_role" in lowered:
        raise AssertionError("051 changes roles")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "051_coach_requests.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if not names[-1].startswith("058_"):
        raise AssertionError(names[-1])
    lock = (ROOT / "supabase" / "migrations" / "002_lock_roles.sql").read_text(encoding="utf-8")
    if "coach_requests" in lock:
        raise AssertionError("002 changed")


def test_submit_stays_athlete_and_duplicate_is_conflict() -> None:
    previous = _admin_env("admin@example.com")
    mail = _env(RIO_REVIEWS_DIGEST_KEY=None, RIO_ADMIN_EMAIL="admin@example.com")
    sent: list = []
    try:
        with _teams_on():
            directory = MemoryDirectory()
            athlete = _sign_in(directory, "avery.sample@example.com", "Avery")
            athlete.app.state.coach_mail_send = lambda mail, key: sent.append((mail, key))
            created = athlete.post("/coach-requests", json=BODY)
            if created.status_code != 200:
                raise AssertionError(created.text)
            body = created.json()
            if body["request"]["status"] != "pending" or "email" in body["request"]:
                raise AssertionError(body)
            user_id = directory.by_email["avery.sample@example.com"]
            if directory.users[user_id]["role"] != "athlete":
                raise AssertionError(directory.users[user_id]["role"])
            if athlete.get("/auth/me").json().get("role") != "athlete":
                raise AssertionError(athlete.get("/auth/me").text)
            mine = athlete.get("/coach-requests/me")
            if mine.status_code != 200 or mine.json()["request"]["full_name"] != "Avery Sample":
                raise AssertionError(mine.text)
            again = athlete.post("/coach-requests", json=BODY)
            if again.status_code != 409:
                raise AssertionError(again.text)
            if sent:
                raise AssertionError("mail sent without a key")
    finally:
        _restore(mail)
        _restore_admin(previous)


def test_signed_out_is_401_and_flag_off_is_404() -> None:
    previous = _admin_env("admin@example.com")
    try:
        directory = MemoryDirectory()
        with _teams_on():
            bare = _client(directory)
            if bare.post("/coach-requests", json=BODY).status_code != 401:
                raise AssertionError("signed-out submit")
            if bare.get("/coach-requests/me").status_code != 401:
                raise AssertionError("signed-out me")
            if bare.get("/admin/coach-requests").status_code != 401:
                raise AssertionError("signed-out admin list")
        previous_flag = os.environ.get("RIO_FEATURE_TEAMS")
        os.environ.pop("RIO_FEATURE_TEAMS", None)
        try:
            athlete = _sign_in(directory, "riley.sample@example.com", "Riley")
            if athlete.post("/coach-requests", json=BODY).status_code != 404:
                raise AssertionError("flag off submit")
            if athlete.get("/coach-requests/me").status_code != 404:
                raise AssertionError("flag off me")
            admin = _sign_in(directory, "admin@example.com", "Admin")
            if admin.get("/admin/coach-requests").status_code != 404:
                raise AssertionError("flag off admin list")
        finally:
            if previous_flag is None:
                os.environ.pop("RIO_FEATURE_TEAMS", None)
            else:
                os.environ["RIO_FEATURE_TEAMS"] = previous_flag
    finally:
        _restore_admin(previous)


def test_invalid_body_is_422_and_coach_cannot_apply() -> None:
    previous = _admin_env("admin@example.com")
    try:
        with _teams_on():
            directory = MemoryDirectory()
            athlete = _sign_in(directory, "jordan.example@example.com", "Jordan")
            bad = athlete.post(
                "/coach-requests",
                json={**BODY, "confirmed_adult_18_plus": False},
            )
            if bad.status_code != 422:
                raise AssertionError(bad.text)
            extra = athlete.post("/coach-requests", json={**BODY, "email": "other@example.com"})
            if extra.status_code != 422:
                raise AssertionError(extra.text)
            empty = athlete.post("/coach-requests", json={**BODY, "full_name": "  "})
            if empty.status_code != 422:
                raise AssertionError(empty.text)
            coach = _sign_in(directory, "coach@example.com", "Coach")
            directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
            refused = coach.post("/coach-requests", json=BODY)
            if refused.status_code != 409:
                raise AssertionError(refused.text)
            admin = _sign_in(directory, "admin@example.com", "Admin")
            if admin.post("/coach-requests", json=BODY).status_code != 409:
                raise AssertionError("admin applied")
    finally:
        _restore_admin(previous)


def test_admin_queue_approve_and_decline() -> None:
    previous = _admin_env("admin@example.com")
    try:
        with _teams_on():
            directory = MemoryDirectory()
            athlete = _sign_in(directory, "casey.placeholder@example.com", "Casey")
            other = _sign_in(directory, "riley.sample@example.com", "Riley")
            admin = _sign_in(directory, "admin@example.com", "Admin")
            created = athlete.post("/coach-requests", json=BODY)
            request_id = created.json()["request"]["id"]
            if other.get("/admin/coach-requests").status_code != 403:
                raise AssertionError("non-admin listed requests")
            if other.post(f"/admin/coach-requests/{request_id}/approve").status_code != 403:
                raise AssertionError("non-admin approved")
            listed = admin.get("/admin/coach-requests")
            if listed.status_code != 200:
                raise AssertionError(listed.text)
            rows = listed.json()["requests"]
            if len(rows) != 1 or rows[0]["email"] != "casey.placeholder@example.com":
                raise AssertionError(rows)
            if rows[0]["coaching_goals"] != BODY["coaching_goals"]:
                raise AssertionError(rows[0])
            approved = admin.post(f"/admin/coach-requests/{request_id}/approve")
            if approved.status_code != 200 or approved.json()["request"]["status"] != "approved":
                raise AssertionError(approved.text)
            user_id = directory.by_email["casey.placeholder@example.com"]
            if directory.users[user_id]["role"] != "coach":
                raise AssertionError(directory.users[user_id]["role"])
            if athlete.get("/auth/me").json().get("role") != "coach":
                raise AssertionError(athlete.get("/auth/me").text)
            again = admin.post(f"/admin/coach-requests/{request_id}/approve")
            if again.status_code != 409:
                raise AssertionError(again.text)
            missing = admin.post("/admin/coach-requests/missing-id/decline")
            if missing.status_code != 404:
                raise AssertionError(missing.text)

            pending = other.post("/coach-requests", json={**BODY, "full_name": "Riley Sample"})
            other_id = pending.json()["request"]["id"]
            declined = admin.post(f"/admin/coach-requests/{other_id}/decline")
            if declined.status_code != 200 or declined.json()["request"]["status"] != "declined":
                raise AssertionError(declined.text)
            other_uid = directory.by_email["riley.sample@example.com"]
            if directory.users[other_uid]["role"] != "athlete":
                raise AssertionError(directory.users[other_uid]["role"])
            mine = other.get("/coach-requests/me").json()["request"]
            if mine["status"] != "declined":
                raise AssertionError(mine)
            retry = other.post("/coach-requests", json={**BODY, "full_name": "Riley Sample"})
            if retry.status_code != 200 or retry.json()["request"]["status"] != "pending":
                raise AssertionError(retry.text)
    finally:
        _restore_admin(previous)


def test_approve_does_not_change_an_admin_account() -> None:
    previous = _admin_env("admin@example.com")
    try:
        with _teams_on():
            directory = MemoryDirectory()
            admin = _sign_in(directory, "admin@example.com", "Admin")
            user_id = directory.by_email["admin@example.com"]
            directory.coach_requests = [
                {
                    "id": "admin-row",
                    "user_id": user_id,
                    "email": "admin@example.com",
                    "full_name": "Admin",
                    "team_or_club": "",
                    "confirmed_adult_18_plus": True,
                    "coaching_goals": "Should not promote admin.",
                    "status": "pending",
                    "created_at": "2026-12-01T00:00:00+00:00",
                    "reviewed_at": None,
                    "reviewed_by": None,
                }
            ]
            approved = admin.post("/admin/coach-requests/admin-row/approve")
            if approved.status_code != 200:
                raise AssertionError(approved.text)
            if directory.users[user_id]["role"] != "athlete":
                raise AssertionError(directory.users[user_id]["role"])
    finally:
        _restore_admin(previous)


def test_mail_sends_when_configured_and_failure_keeps_the_row() -> None:
    previous = _admin_env("admin@example.com")
    mail = _env(RIO_REVIEWS_DIGEST_KEY="x", RIO_ADMIN_EMAIL="admin@example.com")
    sent: list = []
    try:
        with _teams_on():
            directory = MemoryDirectory()
            athlete = _sign_in(directory, "avery.sample@example.com", "Avery")

            def sender(payload, key):
                sent.append((payload, key))

            athlete.app.state.coach_mail_send = sender
            created = athlete.post("/coach-requests", json=BODY)
            if created.status_code != 200:
                raise AssertionError(created.text)
            if len(sent) != 1:
                raise AssertionError(sent)
            payload, key = sent[0]
            if key != "x" or payload["to"] != "admin@example.com":
                raise AssertionError(sent)
            text = payload["text"]
            for needle in (
                "Avery Sample",
                "North Loop Club",
                BODY["coaching_goals"],
                "avery.sample@example.com",
                "https://www.riorunning.com/admin",
            ):
                if needle not in text:
                    raise AssertionError(text)
            if payload.get("key") or "RIO_REVIEWS_DIGEST_KEY" in text:
                raise AssertionError("key leaked into the message")

            other = _sign_in(directory, "jordan.example@example.com", "Jordan")

            def boom(payload, key):
                raise RuntimeError("send failed")

            other.app.state.coach_mail_send = boom
            saved = other.post("/coach-requests", json={**BODY, "full_name": "Jordan Example"})
            if saved.status_code != 200:
                raise AssertionError(saved.text)
            mine = other.get("/coach-requests/me").json()["request"]
            if mine["status"] != "pending" or mine["full_name"] != "Jordan Example":
                raise AssertionError(mine)
    finally:
        _restore(mail)
        _restore_admin(previous)
