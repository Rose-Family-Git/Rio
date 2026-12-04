# test_username_account.py — sign-up, Settings, and the 30-day change.

"""Email and Google sign-up can end on a username. An existing account
sets one from Settings. A different handle waits 30 days. The account
name is not the Home greeting.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.account_flow import code_from_authorize_url
from api.main import create_app
from api.username_flow import USERNAME_COOLDOWN, write_username
from ui.cloud_store import MemoryDirectory
from ui.usernames import USERNAME_INVALID, USERNAME_REFUSED, USERNAME_SET, USERNAME_TAKEN

ORIGIN = "http://localhost:3000"


def _hosted() -> tuple[MemoryDirectory, TestClient]:
    directory = MemoryDirectory()
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return directory, TestClient(app, base_url="https://testserver")


def _local(path: Path) -> TestClient:
    app = create_app(directory=None, accounts=path, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign_up(client: TestClient, email: str, username: str, name: str = "Ada") -> dict:
    response = client.post(
        "/auth/sign-up",
        json={"email": email, "password": "correct-horse", "name": name, "username": username},
    )
    return {"status": response.status_code, "body": response.json()}


def test_email_sign_up_stores_the_username_and_home_hides_the_account_name() -> None:
    _directory, client = _hosted()
    created = _sign_up(client, "ada@example.com", "Lane4", "Ada Lovelace")
    if created["status"] != 200 or created["body"].get("needs_username") is not False:
        raise AssertionError(created)
    if created["body"].get("username") != "lane4":
        raise AssertionError(created["body"])
    state = client.get("/username")
    if state.status_code != 200 or state.json()["username"] != "lane4":
        raise AssertionError(state.text)
    home = client.get("/home").json()
    if home["hello"] != "Hey, lane4" or home["athlete"].get("username") != "lane4":
        raise AssertionError(home["hello"])
    if "Ada" in home["hello"] or "Lovelace" in home["hello"]:
        raise AssertionError(home["hello"])


def test_a_refused_username_does_not_create_the_account() -> None:
    directory, client = _hosted()
    for username, code in (("!!!", USERNAME_INVALID), ("rio", USERNAME_REFUSED), ("1234", USERNAME_INVALID)):
        refused = _sign_up(client, f"{username}@example.com", username)
        if refused["status"] != 400 or refused["body"].get("reason_code") != code:
            raise AssertionError(refused)
    if directory.by_email:
        raise AssertionError(directory.by_email)
    taken = _sign_up(client, "ada@example.com", "lane4")
    if taken["status"] != 200:
        raise AssertionError(taken)
    second = _sign_up(client, "bea@example.com", "LANE4")
    if second["status"] != 400 or second["body"].get("reason_code") != USERNAME_TAKEN:
        raise AssertionError(second)
    if "bea@example.com" in directory.by_email:
        raise AssertionError("a taken handle still created the account")


def test_a_handle_changes_once_every_30_days() -> None:
    directory, client = _hosted()
    created = _sign_up(client, "ada@example.com", "lane4")
    if created["status"] != 200:
        raise AssertionError(created)
    user_id = directory.by_email["ada@example.com"]
    blocked = client.put("/username", json={"username": "lane5"})
    if blocked.status_code != 400 or blocked.json().get("reason_code") != USERNAME_COOLDOWN:
        raise AssertionError(blocked.text)
    if client.get("/username").json()["username"] != "lane4":
        raise AssertionError("a refused change was stored")
    same = client.put("/username", json={"username": "LANE4"})
    if same.status_code != 200 or same.json().get("reason_code") != USERNAME_SET:
        raise AssertionError(same.text)
    if client.get("/username").json()["can_change"] is not False:
        raise AssertionError("saving the same handle reset the wait")
    stamp = datetime.fromisoformat(directory.api_usernames[user_id]["updated_at"])
    opened = write_username(
        "lane5",
        kind="hosted",
        user_id=user_id,
        email="ada@example.com",
        token="",
        directory=directory,
        accounts_path=None,
        now=stamp + timedelta(days=30),
    )
    if opened["reason_code"] != USERNAME_SET or opened["username"] != "lane5":
        raise AssertionError(opened)


def test_google_sign_up_needs_a_username_and_a_return_does_not() -> None:
    directory, client = _hosted()
    started = client.get("/auth/google")
    code = code_from_authorize_url(started.json()["url"])
    first = client.get(
        "/auth/google/callback",
        params={"code": code, "flow": "flow"},
        headers={"X-RIO-Response": "json"},
    )
    if first.status_code != 200 or first.json().get("needs_username") is not True:
        raise AssertionError(first.text)
    if "Athlete" in first.json().get("email", ""):
        raise AssertionError(first.text)
    picked = client.put("/username", json={"username": "googlelane"})
    if picked.status_code != 200:
        raise AssertionError(picked.text)
    started = client.get("/auth/google")
    code = code_from_authorize_url(started.json()["url"])
    again = client.get(
        "/auth/google/callback",
        params={"code": code, "flow": "flow"},
        headers={"X-RIO-Response": "json"},
    )
    if again.status_code != 200 or again.json().get("needs_username") is not False:
        raise AssertionError(again.text)
    if again.json().get("username") != "googlelane":
        raise AssertionError(again.text)
    if directory.users[directory.by_email["google-athlete@example.com"]]["display_name"] != "Athlete":
        raise AssertionError("the private account name was dropped")


def test_local_sign_up_and_settings_share_one_handle(tmp_path: Path) -> None:
    client = _local(tmp_path / "accounts.json")
    created = _sign_up(client, "ada@example.com", "LocalLane", "Ada")
    if created["status"] != 200 or created["body"].get("username") != "locallane":
        raise AssertionError(created)
    if client.get("/home").json()["hello"] != "Hey, locallane":
        raise AssertionError(client.get("/home").json()["hello"])
    missing = TestClient(
        create_app(directory=None, accounts=tmp_path / "accounts.json", frontend_origin=ORIGIN, load_env=False),
        base_url="https://testserver",
    )
    if missing.get("/username").status_code != 401:
        raise AssertionError(missing.get("/username").text)
    scored = client.put("/username", json={"username": "lane9", "score": 1})
    if scored.status_code != 400 or "score" not in scored.json()["detail"]:
        raise AssertionError(scored.text)


def test_an_existing_account_has_no_username_until_settings() -> None:
    directory, client = _hosted()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200 or signed.json().get("needs_username") is True:
        raise AssertionError(signed.text)
    state = client.get("/username")
    if state.status_code != 200 or state.json()["username"] != "" or state.json()["needs_username"] is not True:
        raise AssertionError(state.text)
    if client.get("/home").json()["hello"] != "Welcome back":
        raise AssertionError(client.get("/home").json()["hello"])
