# test_review_account_delete.py — RV9 keep-my-review on account delete.

"""The default removes the review. Keep my review clears the username and the 800.

The kept text stays off the public page. The log stores a reason code and no body.
"""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.errors import ApiError
from api.main import create_app
from ui.cloud_store import MemoryDirectory
from ui.reviews import KEEP_FAILED, REVIEW_KEPT_USER_CLEARED, REVIEW_REMOVED_WITH_PROFILE
from ui.reviews_store import begin_account_delete_review, undo_account_delete_review

ORIGIN = "http://localhost:3000"
SECRET = "test-form-secret"
BODY = "Rio made the season easy to follow."
PR = "2:05.0"
BANNED = ("score", "probability", "readiness", "readiness_score")


@contextmanager
def _env(**values: str | None):
    previous = {key: os.environ.get(key) for key in values}
    for key, value in values.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    try:
        yield
    finally:
        for key, old in previous.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old


def _client(directory: MemoryDirectory | None, accounts: Path | None = None) -> TestClient:
    app = create_app(directory=directory, accounts=accounts, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign(directory: MemoryDirectory, client: TestClient, email: str, username: str) -> str:
    created = client.post(
        "/auth/sign-up",
        json={"email": email, "password": "correct-horse", "name": "Ada", "username": username},
    )
    if created.status_code != 200:
        raise AssertionError(created.text)
    return directory.by_email[email]


def _use(directory: MemoryDirectory, user_id: str) -> None:
    directory.plans[user_id] = [{"id": "season"}]


def _post(client: TestClient, body: str = BODY, pr: str = PR) -> None:
    opened = client.get("/reviews/me")
    if opened.status_code != 200 or not opened.json().get("form_token"):
        raise AssertionError(opened.text)
    payload = {"body": body, "pr": pr, "form_token": opened.json()["form_token"], "website": ""}
    real = time.time
    with patch("time.time", lambda: real() + 5):
        posted = client.post("/reviews", json=payload)
    if posted.status_code != 200 or posted.json().get("reason_code") != "published":
        raise AssertionError(posted.text)


def _kept_rows(directory: MemoryDirectory) -> list[dict]:
    bag = getattr(directory, "api_reviews", None)
    if not isinstance(bag, dict):
        return []
    return [row for row in bag.values() if isinstance(row, dict)]


def test_default_delete_removes_the_review_and_frees_the_username() -> None:
    """Unchecked is the default. The review text is not kept and is not logged."""
    with _env(REVIEWS_FORM_SECRET=SECRET, REVIEWS_REVALIDATE_SECRET="revalidate-test"):
        directory = MemoryDirectory()
        client = _client(directory)
        user_id = _sign(directory, client, "ada@example.com", "laneone")
        _use(directory, user_id)
        _post(client)
        if client.get("/reviews").json()["reviews"][0]["username"] != "laneone":
            raise AssertionError("the review was not public")
        refused = client.post("/auth/delete", json={"confirm": False, "keep_review": True})
        if refused.status_code != 400 or BODY not in json.dumps(_kept_rows(directory)):
            raise AssertionError(refused.text)
        before = getattr(directory, "reviews_revalidate_n", 0)
        removed = client.post("/auth/delete", json={"confirm": True})
        if removed.status_code != 200 or removed.json() != {"deleted": True}:
            raise AssertionError(removed.text)
        for key in BANNED:
            if key in removed.json():
                raise AssertionError(key)
        if any(row.get("body") == BODY for row in _kept_rows(directory)):
            raise AssertionError("the default kept the review")
        log = getattr(directory, "api_review_log", [])
        removed_logs = [item for item in log if item.get("reason_code") == REVIEW_REMOVED_WITH_PROFILE]
        if removed_logs != [{"review_id": None, "actor_id": None, "reason_code": REVIEW_REMOVED_WITH_PROFILE}]:
            raise AssertionError(log)
        if BODY in json.dumps(log) or PR in json.dumps(log):
            raise AssertionError(log)
        if user_id in getattr(directory, "api_usernames", {}):
            raise AssertionError("the username stayed")
        if getattr(directory, "reviews_revalidate_n", 0) != before + 1:
            raise AssertionError("the public cache was not dropped")
        if BODY in client.get("/reviews").text:
            raise AssertionError("the removed review stayed public")


def test_keep_my_review_scrubs_the_username_and_the_800() -> None:
    """The checked box keeps the text, clears the handle and the 800, and hides the row."""
    with _env(REVIEWS_FORM_SECRET=SECRET, REVIEWS_REVALIDATE_SECRET="revalidate-test"):
        directory = MemoryDirectory()
        app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
        ada = TestClient(app, base_url="https://testserver")
        bea = TestClient(app, base_url="https://testserver")
        ada_id = _sign(directory, ada, "ada@example.com", "laneone")
        bea_id = _sign(directory, bea, "bea@example.com", "lanetwo")
        _use(directory, ada_id)
        _use(directory, bea_id)
        _post(ada, BODY, PR)
        _post(bea, "Bea logged the easy days.", "2:10")
        kept = ada.post("/auth/delete", json={"confirm": True, "keep_review": True})
        if kept.status_code != 200 or kept.json().get("deleted") is not True:
            raise AssertionError(kept.text)
        rows = _kept_rows(directory)
        ada_rows = [row for row in rows if row.get("body") == BODY]
        if len(ada_rows) != 1:
            raise AssertionError(rows)
        row = ada_rows[0]
        if row.get("kept") is not True or row.get("user_id") is not None:
            raise AssertionError(row)
        if row.get("pr_text") or row.get("pr_label") or row.get("pr_seconds"):
            raise AssertionError(row)
        if "username" in row or "email" in row:
            raise AssertionError(sorted(row))
        log = getattr(directory, "api_review_log", [])
        if not any(item.get("reason_code") == REVIEW_KEPT_USER_CLEARED for item in log):
            raise AssertionError(log)
        if BODY in json.dumps(log) or PR in json.dumps(log) or "laneone" in json.dumps(log):
            raise AssertionError(log)
        if ada_id in directory.api_usernames or any(
            item.get("username") == "laneone" for item in directory.api_usernames.values()
        ):
            raise AssertionError(directory.api_usernames)
        public = bea.get("/reviews").json()
        names = [item["username"] for item in public["reviews"]]
        if names != ["lanetwo"]:
            raise AssertionError(public)
        if BODY in bea.get("/reviews").text or PR in json.dumps(public):
            raise AssertionError(public)
        if bea_id not in directory.api_usernames:
            raise AssertionError("the other username was removed")


def test_keep_with_no_review_still_deletes_the_account() -> None:
    directory = MemoryDirectory()
    client = _client(directory)
    _sign(directory, client, "ada@example.com", "laneone")
    removed = client.post("/auth/delete", json={"confirm": True, "keep_review": True})
    if removed.status_code != 200 or "ada@example.com" in directory.by_email:
        raise AssertionError(removed.text)
    if _kept_rows(directory):
        raise AssertionError("a missing review was stored")


def test_local_keep_does_not_delete_the_account(tmp_path: Path) -> None:
    client = _client(None, tmp_path / "accounts.json")
    created = client.post(
        "/auth/sign-up",
        json={"email": "local@example.com", "password": "correct-horse", "name": "Local"},
    )
    if created.status_code != 200:
        raise AssertionError(created.text)
    refused = client.post(
        "/auth/delete",
        json={
            "confirm": True,
            "email": "local@example.com",
            "password": "correct-horse",
            "keep_review": True,
        },
    )
    if refused.status_code != 400 or "no public review" not in refused.text:
        raise AssertionError(refused.text)
    if client.get("/auth/me").status_code != 200:
        raise AssertionError("the refused keep deleted the local account")


class _Hosted:
    def __init__(self, *, fail: bool = False, empty: bool = False) -> None:
        self.service_key = "service-role-test"
        self.fail = fail
        self.updates: list[dict] = []
        self.row = {
            "id": "rev-1",
            "user_id": "user-1",
            "body": BODY,
            "reason_code": "published",
            "kept": False,
            "created_at": "2026-12-01T00:00:00+00:00",
            "pr_text": PR,
            "pr_label": "self-reported",
        }
        self.empty = empty

    def _client(self, key: str):
        if key != self.service_key:
            raise AssertionError("the service key was not used")
        return self

    def table(self, name: str):
        if name != "reviews":
            raise AssertionError(name)
        return self

    def select(self, *_args, **_kwargs):
        return self

    def update(self, payload: dict):
        self.updates.append(payload)
        if self.fail:
            raise RuntimeError("reviews down")
        return self

    def eq(self, *_args, **_kwargs):
        return self

    def limit(self, *_args, **_kwargs):
        return self

    def execute(self):
        if self.empty:
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(self.row)])


def test_hosted_keep_clears_the_800_before_the_profile_goes() -> None:
    """The update sets kept and clears the 800. The body is not in that write."""
    directory = _Hosted()
    previous = begin_account_delete_review(directory, "user-1", keep=True)
    if previous != {"pr_text": PR, "pr_label": "self-reported"}:
        raise AssertionError(previous)
    if directory.updates != [{"kept": True, "pr_text": None, "pr_label": None}]:
        raise AssertionError(directory.updates)
    if "body" in directory.updates[0]:
        raise AssertionError(directory.updates)
    undo_account_delete_review(directory, "user-1", previous)
    if directory.updates[-1] != {"kept": False, "pr_text": PR, "pr_label": "self-reported"}:
        raise AssertionError(directory.updates)
    if begin_account_delete_review(directory, "user-1", keep=False) is not None:
        raise AssertionError("the default wrote the review")
    empty = _Hosted(empty=True)
    if begin_account_delete_review(empty, "user-1", keep=True) is not None or empty.updates:
        raise AssertionError(empty.updates)
    down = _Hosted(fail=True)
    try:
        begin_account_delete_review(down, "user-1", keep=True)
    except ApiError as exc:
        if str(exc) != KEEP_FAILED or exc.status != 400:
            raise AssertionError(exc) from exc
    else:
        raise AssertionError("a failed keep continued")
