# test_reviews_public.py — signed-out reads. Held and removed reviews stay off.

"""GET /reviews needs no cookie. The first page is 20 published rows.
A held row, a deleted row, and a row with no username are not in it.
"""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from ui.cloud_store import MemoryDirectory
from ui.reviews import PR_LABEL

ORIGIN = "http://localhost:3000"
BANNED = ("score", "probability", "readiness", "readiness_score", "user_id", "email", "form_token", "kept")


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


def _app(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _row(body: str, pr: str, seconds: str, created: str, *, reason: str = "published", user_id: str | None = "set") -> dict:
    return {
        "user_id": "pending" if user_id == "set" else user_id,
        "body": body,
        "reason_code": reason,
        "kept": user_id is None,
        "created_at": created,
        "pr_text": pr,
        "pr_seconds": seconds,
        "pr_label": PR_LABEL,
    }


def test_signed_out_list_drops_held_removed_and_nameless() -> None:
    """A visitor with no cookie reads published rows only."""
    directory = MemoryDirectory()
    client = _app(directory)
    directory.api_usernames = {
        "alpha": {"username": "alpha", "updated_at": "2026-01-01T00:00:00+00:00"},
        "beta": {"username": "beta", "updated_at": "2026-01-01T00:00:00+00:00"},
        "gamma": {"username": "gamma", "updated_at": "2026-01-01T00:00:00+00:00"},
        "delta": {"username": "delta", "updated_at": "2026-01-01T00:00:00+00:00"},
        "held": {"username": "held", "updated_at": "2026-01-01T00:00:00+00:00"},
        "kept": {"username": "kept", "updated_at": "2026-01-01T00:00:00+00:00"},
    }
    directory.api_reviews = {
        "alpha": _row("Alpha ran the season.", "2:10", "130", "2026-01-02T00:00:00+00:00"),
        "beta": _row("Beta ran the season.", "2:00", "120", "2026-06-02T00:00:00+00:00"),
        "gamma": _row("Gamma ran the season.", "2:20", "140", "2026-03-02T00:00:00+00:00"),
        "delta": _row("Delta is held.", "1:40", "100", "2026-12-02T00:00:00+00:00", reason="held_medical"),
        "held": _row("A fake hold stays off the page.", "1:50", "110", "2026-11-02T00:00:00+00:00", reason="fake"),
        "gone": _row("This review was removed.", "2:05", "125", "2026-07-02T00:00:00+00:00"),
        "kept": _row("A kept review has no account.", "2:08", "128", "2026-08-02T00:00:00+00:00", user_id=None),
        "quiet": _row("No username on this row.", "2:04", "124", "2026-05-02T00:00:00+00:00"),
    }
    for key, row in directory.api_reviews.items():
        if row.get("user_id") == "pending":
            row["user_id"] = key
    del directory.api_reviews["gone"]

    listed = client.get("/reviews")
    if listed.status_code != 200:
        raise AssertionError(listed.text)
    body = listed.json()
    if body["sort"] != "newest" or body["page"] != 1 or body["page_size"] != 20 or body["total"] != 3:
        raise AssertionError(body)
    names = [row["username"] for row in body["reviews"]]
    if names != ["beta", "gamma", "alpha"]:
        raise AssertionError(names)
    text = listed.text
    for hidden in ("Delta is held.", "A fake hold stays off the page.", "This review was removed.", "A kept review has no account.", "No username"):
        if hidden in text:
            raise AssertionError(hidden)
    for row in body["reviews"]:
        if set(row) != {"username", "body", "created_at", "pr", "pr_label", "founder", "reply", "stars"}:
            raise AssertionError(sorted(row))
        if row["pr_label"] != PR_LABEL or row["founder"] is not False or row["reply"] is not None:
            raise AssertionError(row)
        for key in BANNED:
            if key in row:
                raise AssertionError(key)
    oldest = client.get("/reviews?sort=oldest")
    if [row["username"] for row in oldest.json()["reviews"]] != ["alpha", "gamma", "beta"]:
        raise AssertionError(oldest.text)
    fastest = client.get("/reviews?sort=fastest")
    if [row["pr"] for row in fastest.json()["reviews"]] != ["2:00", "2:10", "2:20"]:
        raise AssertionError(fastest.text)
    slowest = client.get("/reviews?sort=slowest")
    if [row["pr"] for row in slowest.json()["reviews"]] != ["2:20", "2:10", "2:00"]:
        raise AssertionError(slowest.text)
    fallback = client.get("/reviews?sort=score")
    if fallback.json()["sort"] != "newest" or "score" in fallback.json():
        raise AssertionError(fallback.text)
    directory.api_usernames["beta"]["username"] = "lane2"
    renamed = client.get("/reviews?sort=newest")
    if renamed.json()["reviews"][0]["username"] != "lane2":
        raise AssertionError(renamed.text)


def test_the_first_page_is_twenty_and_the_flag_off_is_missing() -> None:
    """Page 1 has the 20 newest. Page 2 has the one left. Off is 404."""
    directory = MemoryDirectory()
    client = _app(directory)
    directory.api_usernames = {}
    directory.api_reviews = {}
    for number in range(1, 22):
        user_id = "user%02d" % number
        directory.api_usernames[user_id] = {"username": "lane%02d" % number}
        directory.api_reviews[user_id] = _row(
            "Review %02d." % number,
            "2:05",
            "125",
            "2026-01-%02dT00:00:00+00:00" % number,
            user_id=user_id,
        )
    first = client.get("/reviews")
    if first.status_code != 200 or first.json()["total"] != 21 or len(first.json()["reviews"]) != 20:
        raise AssertionError(first.text)
    if first.json()["reviews"][0]["body"] != "Review 21.":
        raise AssertionError(first.json()["reviews"][0])
    if any(row["body"] == "Review 01." for row in first.json()["reviews"]):
        raise AssertionError("page 1 included the oldest review")
    second = client.get("/reviews?page=2")
    if second.json()["page"] != 2 or len(second.json()["reviews"]) != 1:
        raise AssertionError(second.text)
    if second.json()["reviews"][0]["body"] != "Review 01.":
        raise AssertionError(second.text)
    odd = client.get("/reviews?page=nope")
    if odd.json()["page"] != 1 or len(odd.json()["reviews"]) != 20:
        raise AssertionError(odd.text)
    with _env(REVIEWS_ENABLED="off"):
        closed = client.get("/reviews")
        if closed.status_code != 404 or closed.json().get("reason_code") != "reviews_disabled":
            raise AssertionError(closed.text)
        if "Review 21." in closed.text:
            raise AssertionError(closed.text)
