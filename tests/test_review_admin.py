# test_review_admin.py — the admin queue. Publish and remove are logged.

"""Admin only. A held review shows days left. Publish and remove each
write one log line and no review text. A published review stays off the queue.
"""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from ui.cloud_store import MemoryDirectory
from ui.reviews import ABUSE, FAKE, PUBLISHED, QUEUE_WINDOW_DAYS, REVIEW_PUBLISHED, days_left

ORIGIN = "http://localhost:3000"
SECRET = "test-form-secret"
BODY = "Rio made the season easy to follow."
PR = "2:05.0"
BANNED = ("score", "probability", "readiness", "user_id", "email")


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


def _clients(directory: MemoryDirectory, count: int) -> list[TestClient]:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return [TestClient(app, base_url="https://testserver") for _ in range(count)]


def _sign(directory: MemoryDirectory, client: TestClient, email: str, username: str = "") -> str:
    payload = {"email": email, "password": "correct-horse", "name": "Ada"}
    if username:
        payload["username"] = username
    created = client.post("/auth/sign-up", json=payload)
    if created.status_code != 200:
        raise AssertionError(created.text)
    return directory.by_email[email]


def _use(directory: MemoryDirectory, user_id: str) -> None:
    directory.plans[user_id] = [{"id": "season"}]


def _token(client: TestClient) -> str:
    opened = client.get("/reviews/me")
    if opened.status_code != 200 or not opened.json().get("form_token"):
        raise AssertionError(opened.text)
    return opened.json()["form_token"]


@contextmanager
def _after_fill():
    real = time.time
    with patch("time.time", lambda: real() + 5):
        yield


def _post(client: TestClient, token: str, body: str = BODY, pr: str = PR):
    with _after_fill():
        return client.post("/reviews", json={"body": body, "pr": pr, "form_token": token})


def _stored(directory: MemoryDirectory, user_id: str) -> dict | None:
    bag = getattr(directory, "api_reviews", None)
    if not isinstance(bag, dict):
        return None
    found = bag.get(user_id)
    return found if isinstance(found, dict) else None


def _log(directory: MemoryDirectory) -> list:
    found = getattr(directory, "api_review_log", None)
    return found if isinstance(found, list) else []


def test_days_left_counts_the_stored_day_and_stops_at_zero() -> None:
    """Today has 14 left. The 14th later day has 0. The count changes no row."""
    if QUEUE_WINDOW_DAYS != 14:
        raise AssertionError(QUEUE_WINDOW_DAYS)
    start = datetime(2026, 12, 1, 23, 0, tzinfo=timezone.utc)
    if days_left(start.isoformat(), start) != 14:
        raise AssertionError(days_left(start.isoformat(), start))
    day_13 = datetime(2026, 12, 14, 0, 30, tzinfo=timezone.utc)
    if days_left(start, day_13) != 1:
        raise AssertionError(days_left(start, day_13))
    day_14 = datetime(2026, 12, 15, 0, 1, tzinfo=timezone.utc)
    if days_left("2026-12-01T23:00:00Z", day_14) != 0:
        raise AssertionError("the window did not close")
    if days_left(start, datetime(2026, 11, 1, tzinfo=timezone.utc)) != 14:
        raise AssertionError("a future time left the window")
    if days_left("not-a-time", start) != 0 or days_left(None, start) != 0:
        raise AssertionError("an unreadable time invented a count")


def test_the_queue_is_admin_only_and_every_action_is_logged() -> None:
    """A held review can be published or removed. Each action writes one log line."""
    with _env(
        REVIEWS_FORM_SECRET=SECRET,
        REVIEWS_REVALIDATE_SECRET="test-revalidate",
        RIO_ADMIN_EMAIL="admin@example.com",
    ):
        directory = MemoryDirectory()
        author, other, admin, outsider = _clients(directory, 4)
        author_id = _sign(directory, author, "ada@example.com", "lane4")
        _use(directory, author_id)
        other_id = _sign(directory, other, "bea@example.com", "lane5")
        _use(directory, other_id)
        admin_id = _sign(directory, admin, "admin@example.com", "admin1")
        _sign(directory, outsider, "cy@example.com", "cy9")
        fresh = _post(author, _token(author))
        if fresh.status_code != 200 or fresh.json().get("reason_code") != PUBLISHED:
            raise AssertionError(fresh.text)
        review_id = fresh.json()["review"]["id"]
        before = len(_log(directory))
        empty = admin.get("/admin/reviews")
        if empty.status_code != 200 or empty.json() != {"reviews": [], "total": 0}:
            raise AssertionError(empty.text)
        if len(_log(directory)) != before:
            raise AssertionError("reading the queue wrote a log line")
        held = admin.post(
            "/reviews/" + review_id + "/hold",
            json={"reason_code": FAKE, "confirm": True},
        )
        if held.status_code != 200:
            raise AssertionError(held.text)
        waiting = other_review(directory, other, admin)
        listed = admin.get("/admin/reviews")
        if listed.status_code != 200 or listed.json().get("total") != 2:
            raise AssertionError(listed.text)
        rows = listed.json()["reviews"]
        if rows[0]["id"] != waiting or rows[0]["days_left"] != 0:
            raise AssertionError(rows)
        if rows[1]["id"] != review_id or rows[1]["days_left"] != 14:
            raise AssertionError(rows)
        if rows[1]["username"] != "lane4" or rows[1]["body"] != BODY or rows[1]["reason_code"] != FAKE:
            raise AssertionError(rows[1])
        if rows[1]["pr"] != PR or rows[1]["pr_label"] != "self-reported":
            raise AssertionError(rows[1])
        dumped = json.dumps(listed.json())
        for key in BANNED:
            if '"' + key + '"' in dumped:
                raise AssertionError(key)
        if "ada@example.com" in dumped:
            raise AssertionError("the queue included an email")
        blocked = outsider.get("/admin/reviews")
        if blocked.status_code != 403 or blocked.json().get("detail") != "That page is for the admin account.":
            raise AssertionError(blocked.text)
        signed_out = TestClient(admin.app, base_url="https://testserver")
        if signed_out.get("/admin/reviews").status_code != 401:
            raise AssertionError("a signed-out queue was accepted")
        quiet = admin.post("/admin/reviews/" + review_id + "/publish", json={"confirm": False, "stars": 1})
        if quiet.status_code != 400 or quiet.json().get("reason_code") != "confirm_required":
            raise AssertionError(quiet.text)
        if _stored(directory, author_id)["reason_code"] != FAKE:
            raise AssertionError("an unconfirmed publish changed the row")
        scored = admin.post(
            "/admin/reviews/" + review_id + "/publish",
            json={"confirm": True, "score": 1, "stars": 5},
        )
        if scored.status_code != 400 or _stored(directory, author_id)["reason_code"] != FAKE:
            raise AssertionError(scored.text)
        logged = len(_log(directory))
        published = admin.post("/admin/reviews/" + review_id + "/publish", json={"confirm": True, "stars": 5})
        if published.status_code != 200 or published.json().get("reason_code") != REVIEW_PUBLISHED:
            raise AssertionError(published.text)
        if "body" in published.json() or _stored(directory, author_id)["reason_code"] != PUBLISHED:
            raise AssertionError(published.text)
        added = _log(directory)[logged:]
        if len(added) != 1 or added[0].get("reason_code") != REVIEW_PUBLISHED or "body" in added[0]:
            raise AssertionError(added)
        if added[0].get("actor_id") != admin_id or added[0].get("review_id") != review_id:
            raise AssertionError(added)
        if BODY in json.dumps(added):
            raise AssertionError("the log copied the review")
        public = admin.get("/reviews")
        names = [row.get("username") for row in public.json().get("reviews", [])]
        if "lane4" not in names:
            raise AssertionError(public.text)
        again = admin.post("/admin/reviews/" + review_id + "/publish", json={"confirm": True})
        if again.status_code != 200 or again.json().get("reason_code") != PUBLISHED:
            raise AssertionError(again.text)
        if len(_log(directory)) != logged + 1:
            raise AssertionError("publishing again wrote another log line")
        still = admin.get("/admin/reviews")
        if still.json().get("total") != 1 or still.json()["reviews"][0]["id"] != waiting:
            raise AssertionError(still.text)
        bad = admin.post(
            "/admin/reviews/" + waiting + "/remove",
            json={"reason_code": "sentiment", "confirm": True},
        )
        if bad.status_code != 400 or bad.json().get("reason_code") != "reason_refused":
            raise AssertionError(bad.text)
        if _stored(directory, other_id) is None:
            raise AssertionError("a bad reason removed the review")
        skipped = admin.post(
            "/admin/reviews/" + waiting + "/remove",
            json={"reason_code": ABUSE, "confirm": False, "stars": 1},
        )
        if skipped.status_code != 400 or skipped.json().get("reason_code") != "confirm_required":
            raise AssertionError(skipped.text)
        marked = len(_log(directory))
        removed = outsider.post(
            "/admin/reviews/" + waiting + "/remove",
            json={"reason_code": ABUSE, "confirm": True},
        )
        if removed.status_code != 403:
            raise AssertionError(removed.text)
        if _stored(directory, other_id) is None:
            raise AssertionError("a non-admin removal deleted the row")
        gone = admin.post(
            "/admin/reviews/" + waiting + "/remove",
            json={"reason_code": ABUSE, "confirm": True, "stars": 5},
        )
        if gone.status_code != 200 or gone.json().get("reason_code") != ABUSE:
            raise AssertionError(gone.text)
        if "body" in gone.json() or _stored(directory, other_id) is not None:
            raise AssertionError(gone.text)
        removal = _log(directory)[marked:]
        if len(removal) != 1 or removal[0].get("reason_code") != ABUSE or "body" in removal[0]:
            raise AssertionError(removal)
        if removal[0].get("actor_id") != admin_id or BODY in json.dumps(removal):
            raise AssertionError(removal)
        if admin.get("/admin/reviews").json().get("total") != 0:
            raise AssertionError("a removed review stayed in the queue")
        missing = admin.post(
            "/admin/reviews/" + waiting + "/remove",
            json={"reason_code": ABUSE, "confirm": True},
        )
        if missing.status_code != 400 or missing.json().get("reason_code") != "review_missing":
            raise AssertionError(missing.text)
        if getattr(directory, "reviews_revalidate_n", 0) < 2:
            raise AssertionError("publish and remove did not drop the public cache")


def other_review(directory: MemoryDirectory, client: TestClient, admin: TestClient) -> str:
    """A second held review whose stored day is outside the window."""
    posted = _post(client, _token(client))
    if posted.status_code != 200:
        raise AssertionError(posted.text)
    review_id = posted.json()["review"]["id"]
    user_id = directory.by_email["bea@example.com"]
    row = _stored(directory, user_id)
    if row is None:
        raise AssertionError("the second review was not stored")
    row["created_at"] = "2020-01-01T00:00:00+00:00"
    held = admin.post("/reviews/" + review_id + "/hold", json={"reason_code": FAKE, "confirm": True})
    if held.status_code != 200:
        raise AssertionError(held.text)
    return review_id


def test_the_queue_closes_when_reviews_are_off() -> None:
    """The kill switch closes the queue. Username stays open."""
    with _env(REVIEWS_ENABLED="off", RIO_ADMIN_EMAIL="admin@example.com"):
        directory = MemoryDirectory()
        admin = _clients(directory, 1)[0]
        _sign(directory, admin, "admin@example.com", "admin1")
        closed = admin.get("/admin/reviews")
        if closed.status_code != 404 or closed.json().get("reason_code") != "reviews_disabled":
            raise AssertionError(closed.text)
        if admin.post("/admin/reviews/00000000-0000-4000-8000-000000000001/publish", json={"confirm": True}).status_code != 404:
            raise AssertionError("publish stayed open")
        if admin.get("/username").status_code != 200:
            raise AssertionError("username closed with reviews")


def test_queue_modules_call_no_model() -> None:
    """The queue files do not call a model."""
    for relative in ("api/review_admin_routes.py", "ui/reviews.py", "ui/reviews_store.py"):
        text = (ROOT / relative).read_text(encoding="utf-8").lower()
        for banned in ("openai", "anthropic", "probability", "readiness"):
            if banned in text:
                raise AssertionError((relative, banned))
