# test_admin_role.py — admin sets the coach role and only reads membership.

"""No network. No production Supabase. Fixture accounts use example.com.
Membership is not edited. No health measurement is returned.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.accounts import create_account
from ui.cloud_store import MemoryDirectory
from tests.test_api_step2c import _admin_env, _client as file_client, _restore_admin
from tests.test_team_routes import PASSWORD, _client, _join_body, _sign_in, _teams_on

BANNED = ("score", "probability", "readiness", "readiness_score", "heart_rate", "strava", "injury_areas")


def _flags_off():
    saved = {
        "RIO_FEATURE_TEAMS": os.environ.get("RIO_FEATURE_TEAMS"),
        "RIO_FEATURE_TEAMS_USERS": os.environ.get("RIO_FEATURE_TEAMS_USERS"),
    }
    os.environ.pop("RIO_FEATURE_TEAMS", None)
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)
    return saved


def _flags_restore(saved: dict) -> None:
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def test_admin_sets_and_removes_coach_and_membership_stays_read_only(tmp_path: Path) -> None:
    previous = _admin_env("ada@example.com")
    flags = _flags_off()
    try:
        directory = MemoryDirectory()
        admin = _sign_in(directory, "ada@example.com", "Ada")
        coach = _sign_in(directory, "coach@example.com", "Coach")
        athlete = _sign_in(directory, "bea@example.com", "Bea")
        outsider = coach.get("/admin/membership")
        if outsider.status_code != 403:
            raise AssertionError(outsider.text)
        if coach.post("/admin/role", json={"email": "bea@example.com", "role": "coach"}).status_code != 403:
            raise AssertionError("a non-admin set a role")
        if _client(directory).get("/admin/membership").status_code != 401:
            raise AssertionError("membership did not require a cookie")
        if _client(directory).post("/admin/role", json={"email": "bea@example.com", "role": "coach"}).status_code != 401:
            raise AssertionError("role did not require a cookie")

        empty = admin.get("/admin/membership")
        if empty.status_code != 200 or empty.headers.get("cache-control") != "no-store":
            raise AssertionError(empty.text)
        if empty.json() != {"available": True, "memberships": [], "reason_code": "admin_membership_read"}:
            raise AssertionError(empty.json())

        granted = admin.post("/admin/role", json={"email": "Coach@Example.com", "role": "coach"})
        if granted.status_code != 200 or granted.headers.get("cache-control") != "no-store":
            raise AssertionError(granted.text)
        if granted.json()["reason_code"] != "coach_role_set" or granted.json()["role"] != "coach":
            raise AssertionError(granted.json())
        coach_id = directory.by_email["coach@example.com"]
        if directory.users[coach_id]["role"] != "coach":
            raise AssertionError(directory.users[coach_id]["role"])
        if coach.get("/auth/me").json().get("role") != "coach":
            raise AssertionError(coach.get("/auth/me").text)

        calls = {"n": 0}
        original = directory.set_role

        def _counting(*args, **kwargs):
            calls["n"] += 1
            return original(*args, **kwargs)

        directory.set_role = _counting
        same = admin.post("/admin/role", json={"email": "coach@example.com", "role": "coach"})
        if same.status_code != 200 or same.json()["reason_code"] != "coach_role_unchanged" or calls["n"] != 0:
            raise AssertionError(same.text)
        refused = admin.post("/admin/role", json={"email": "coach@example.com", "role": "admin"})
        if refused.status_code != 400 or refused.json().get("reason_code") != "coach_role_refused" or calls["n"] != 0:
            raise AssertionError(refused.text)
        if directory.users[coach_id]["role"] != "coach":
            raise AssertionError("admin was stored on the profile")
        scored = admin.post(
            "/admin/role",
            json={"email": "coach@example.com", "role": "athlete", "score": 1},
        )
        if scored.status_code != 400 or calls["n"] != 0:
            raise AssertionError(scored.text)
        missing = admin.post("/admin/role", json={"email": "nobody@example.com", "role": "coach"})
        if missing.status_code != 400 or missing.json().get("reason_code") != "coach_role_refused":
            raise AssertionError(missing.text)

        with _teams_on():
            opened = coach.post("/teams", json={"adult": True})
            if opened.status_code != 200:
                raise AssertionError(opened.text)
            team_id = opened.json()["team_id"]
            invite = coach.post(f"/teams/{team_id}/invites")
            if invite.status_code != 200:
                raise AssertionError(invite.text)
            code = invite.json()["code"]
            joined = athlete.post("/teams/join", json=_join_body(code))
            if joined.status_code != 200:
                raise AssertionError(joined.text)

        listed = admin.get("/admin/membership")
        if listed.status_code != 200:
            raise AssertionError(listed.text)
        body = listed.json()
        if body["reason_code"] != "admin_membership_read" or len(body["memberships"]) != 1:
            raise AssertionError(body)
        row = body["memberships"][0]
        if row["status"] != "active" or row["coach_email"] != "coach@example.com":
            raise AssertionError(row)
        if row["athlete_email"] != "bea@example.com" or row["athlete_name"] != "Bea":
            raise AssertionError(row)
        if row["share"] != {"plan": True, "results": True, "health": False}:
            raise AssertionError(row)
        text = listed.text.lower()
        if code.lower() in text:
            raise AssertionError("the invite code was on the admin read")
        for banned in BANNED:
            if banned in text:
                raise AssertionError(banned)
        if "code" in row or "adult_confirmed_at" in row:
            raise AssertionError(row)

        for method in ("POST", "PUT", "PATCH", "DELETE"):
            edited = admin.request(method, "/admin/membership", json={"status": "removed", "athlete_email": "bea@example.com"})
            if edited.status_code != 405:
                raise AssertionError(method + " " + edited.text)
        again = admin.get("/admin/membership").json()["memberships"][0]
        if again["status"] != "active" or again["share"]["health"] is not False:
            raise AssertionError(again)

        removed = admin.post("/admin/role", json={"email": "coach@example.com", "role": "athlete"})
        if removed.status_code != 200 or removed.json()["reason_code"] != "coach_role_removed":
            raise AssertionError(removed.text)
        if directory.users[coach_id]["role"] != "athlete":
            raise AssertionError(directory.users[coach_id]["role"])
        if admin.get("/admin/membership").json()["memberships"][0]["status"] != "active":
            raise AssertionError("removing the coach role edited the membership")
        if coach.get("/auth/me").json().get("role") != "athlete":
            raise AssertionError(coach.get("/auth/me").text)

        bea_id = directory.by_email["bea@example.com"]
        directory.set_role(bea_id, "admin", "memory-service")
        kept = admin.post("/admin/role", json={"email": "bea@example.com", "role": "coach"})
        if kept.status_code != 400 or kept.json().get("reason_code") != "coach_role_refused":
            raise AssertionError(kept.text)
        if directory.users[bea_id]["role"] != "admin":
            raise AssertionError(directory.users[bea_id]["role"])

        path = tmp_path / "accounts.json"
        create_account(path, "local@example.com", PASSWORD, "Local")
        os.environ["RIO_ADMIN_EMAIL"] = "local@example.com"
        local = file_client(None, accounts=path)
        signed = local.post("/auth/sign-in", json={"email": "local@example.com", "password": PASSWORD})
        if signed.status_code != 200:
            raise AssertionError(signed.text)
        local_role = local.post("/admin/role", json={"email": "local@example.com", "role": "coach"})
        if local_role.status_code != 400 or local_role.json().get("reason_code") != "coach_role_refused":
            raise AssertionError(local_role.text)
        local_links = local.get("/admin/membership")
        if local_links.status_code != 200 or local_links.json()["available"] is not False:
            raise AssertionError(local_links.text)
        if local_links.json()["memberships"]:
            raise AssertionError(local_links.json())
    finally:
        _flags_restore(flags)
        _restore_admin(previous)
