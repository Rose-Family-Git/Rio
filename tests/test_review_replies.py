# test_review_replies.py — owner replies and the founder chip.

"""A reply sits under its review with the exact label. A link is not stored.
The founder's own published review carries the chip.
"""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from ui.cloud_store import MemoryDirectory
from ui.reviews import FOUNDER_CHIP, LINK_REFUSED, REPLY_LABEL, REPLY_LIMIT, REPLY_STORED

ORIGIN = "http://localhost:3000"
SECRET = "test-form-secret"
BODY = "Rio made the season easy to follow."
REPLY = "Glad the season stayed clear."
PR = "2:05.0"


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


def _token(client: TestClient) -> str:
    opened = client.get("/reviews/me")
    if opened.status_code != 200 or not opened.json().get("form_token"):
        raise AssertionError(opened.text)
    return opened.json()["form_token"]


def _post(client: TestClient, token: str, body: str = BODY):
    real = time.time
    with patch("time.time", lambda: real() + 5):
        return client.post("/reviews", json={"body": body, "pr": PR, "form_token": token})


def test_reply_uses_the_exact_label_and_a_link_is_refused() -> None:
    """The reply is under that review. A link stores nothing. The chip is the founder's."""
    page = (ROOT / "web" / "components" / "ReviewCard.tsx").read_text(encoding="utf-8")
    public = (ROOT / "web" / "lib" / "reviews-public.ts").read_text(encoding="utf-8")
    if 'REPLY_LABEL = "%s"' % REPLY_LABEL not in public or "{REPLY_LABEL}" not in page:
        raise AssertionError("the reply label is missing")
    if 'FOUNDER_CHIP = "%s"' % FOUNDER_CHIP not in public or "{FOUNDER_CHIP}" not in page:
        raise AssertionError("the founder chip is missing")
    reply_markup = page.split("rio-review-reply", 1)[-1]
    if "<a" in reply_markup or "href=" in reply_markup:
        raise AssertionError("the reply can hold a link")
    migration = (ROOT / "supabase" / "migrations" / "034_review_replies.sql").read_text(encoding="utf-8")
    for piece in (
        "create unique index if not exists review_replies_one",
        "enable row level security",
        "revoke all on table public.review_replies from anon",
        "grant all on table public.review_replies to service_role",
    ):
        if piece not in migration:
            raise AssertionError(piece)

    with _env(REVIEWS_FORM_SECRET=SECRET, RIO_ADMIN_EMAIL="founder@example.com"):
        directory = MemoryDirectory()
        author, founder, other = _clients(directory, 3)
        author_id = _sign(directory, author, "ada@example.com", "lane4")
        founder_id = _sign(directory, founder, "founder@example.com", "chase")
        _sign(directory, other, "bea@example.com", "lane5")
        _use(directory, author_id)
        _use(directory, founder_id)
        posted = _post(author, _token(author))
        if posted.status_code != 200:
            raise AssertionError(posted.text)
        review_id = posted.json()["review"]["id"]
        own = _post(founder, _token(founder), body="I run the same plan.")
        if own.status_code != 200:
            raise AssertionError(own.text)
        quiet = founder.post("/reviews/" + review_id + "/reply", json={"body": REPLY, "confirm": False, "stars": 1})
        if quiet.status_code != 400 or quiet.json().get("reason_code") != "confirm_required":
            raise AssertionError(quiet.text)
        if getattr(directory, "api_review_replies", None):
            raise AssertionError("a reply was stored without confirm")
        blocked = other.post("/reviews/" + review_id + "/reply", json={"body": REPLY, "confirm": True})
        if blocked.status_code != 403:
            raise AssertionError(blocked.text)
        linked = founder.post(
            "/reviews/" + review_id + "/reply",
            json={"body": "See https://example.com/plan", "confirm": True},
        )
        if linked.status_code != 400 or linked.json().get("reason_code") != LINK_REFUSED:
            raise AssertionError(linked.text)
        if getattr(directory, "api_review_replies", None):
            raise AssertionError("a link was stored")
        if directory.api_reviews[author_id]["reason_code"] != "published":
            raise AssertionError("a reply changed the review")
        scored = founder.post(
            "/reviews/" + review_id + "/reply",
            json={"body": REPLY, "confirm": True, "score": 1},
        )
        if scored.status_code != 400:
            raise AssertionError(scored.text)
        saved = founder.post("/reviews/" + review_id + "/reply", json={"body": REPLY, "confirm": True, "stars": 5})
        if saved.status_code != 200 or saved.json().get("reason_code") != REPLY_STORED:
            raise AssertionError(saved.text)
        if REPLY in json.dumps(saved.json()):
            raise AssertionError("the reply body came back on the write")
        log = directory.api_review_log[-1]
        if log.get("reason_code") != REPLY_STORED or "body" in log or REPLY in json.dumps(log):
            raise AssertionError(log)
        stored = directory.api_review_replies[review_id]
        if stored.get("body") != REPLY or stored.get("author_id") != founder_id:
            raise AssertionError(stored)
        if "founder@example.com" in json.dumps(stored):
            raise AssertionError("the reply row stored an email")
        again = founder.post("/reviews/" + review_id + "/reply", json={"body": "A second line.", "confirm": True})
        if again.status_code != 400 or again.json().get("reason_code") != REPLY_LIMIT:
            raise AssertionError(again.text)
        if directory.api_review_replies[review_id]["body"] != REPLY:
            raise AssertionError("a second reply replaced the first")
        listed = author.get("/reviews?sort=oldest")
        if listed.status_code != 200:
            raise AssertionError(listed.text)
        rows = {row["username"]: row for row in listed.json()["reviews"]}
        lane = rows["lane4"]
        if lane["reply"] != {"body": REPLY, "label": REPLY_LABEL} or lane["founder"] is not False:
            raise AssertionError(lane)
        if rows["chase"]["founder"] is not True or rows["chase"]["reply"] is not None:
            raise AssertionError(rows["chase"])
        dumped = listed.text
        if "founder@example.com" in dumped or "ada@example.com" in dumped or '"user_id"' in dumped:
            raise AssertionError("the public list included an account")
        if "https://example.com" in dumped:
            raise AssertionError("a link reached the public list")
        directory.api_review_replies[review_id] = {"body": "Visit www.example.com", "author_id": founder_id}
        hidden = author.get("/reviews")
        shown = {row["username"]: row for row in hidden.json()["reviews"]}
        if shown["lane4"]["reply"] is not None:
            raise AssertionError(shown["lane4"])
        directory.api_review_replies[review_id] = stored
        held = founder.post("/reviews/" + review_id + "/hold", json={"reason_code": "fake", "confirm": True})
        if held.status_code != 200:
            raise AssertionError(held.text)
        athlete_reply = founder.post(
            "/reviews/" + review_id + "/reply",
            json={"body": "This one is held.", "confirm": True},
        )
        if athlete_reply.status_code != 400 or athlete_reply.json().get("reason_code") != "reply_refused":
            raise AssertionError(athlete_reply.text)
        if directory.api_review_replies[review_id]["body"] != REPLY:
            raise AssertionError("a refused reply replaced the stored one")
        token = _token(author)
        real = time.time
        with patch("time.time", lambda: real() + 5):
            removed = author.request(
                "DELETE",
                "/reviews",
                json={"confirm": True, "form_token": token, "website": ""},
            )
        if removed.status_code != 200:
            raise AssertionError(removed.text)
        if review_id in directory.api_review_replies:
            raise AssertionError("the reply stayed after the review was removed")


def test_replies_close_when_reviews_are_off() -> None:
    """The flag off is a missing path. Nothing is stored."""
    with _env(REVIEWS_ENABLED="off", RIO_ADMIN_EMAIL="founder@example.com"):
        directory = MemoryDirectory()
        client = _clients(directory, 1)[0]
        closed = client.post("/reviews/not-a-review/reply", json={"body": REPLY, "confirm": True})
        if closed.status_code != 404 or closed.json().get("reason_code") != "reviews_disabled":
            raise AssertionError(closed.text)
        if getattr(directory, "api_review_replies", None):
            raise AssertionError("a reply was stored while reviews were off")
