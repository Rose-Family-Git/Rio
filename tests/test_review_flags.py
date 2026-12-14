# test_review_flags.py — reviews default on. The kill switch closes every write.

"""Unset means reviews are on. Off is a missing path on every write.
Lawyer notes are an empty template and gate nothing.
"""

from __future__ import annotations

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
from ui.reviews import hold_medical, reviews_enabled

ORIGIN = "http://localhost:3000"
SECRET = "test-form-secret"
BODY = "Rio made the season easy to follow."
PR = "2:05.0"
REVIEW_ID = "00000000-0000-4000-8000-000000000001"

WRITES = (
    ("POST", "/reviews", {"body": BODY, "pr": PR, "form_token": "x", "website": ""}),
    ("PATCH", "/reviews", {"body": BODY, "pr": PR, "form_token": "x", "website": ""}),
    ("DELETE", "/reviews", {"confirm": True, "form_token": "x", "website": ""}),
    ("POST", "/reviews/prompt", {"action": "shown"}),
    ("POST", "/reviews/" + REVIEW_ID + "/report", {"reason_code": "fake"}),
    ("POST", "/reviews/" + REVIEW_ID + "/reply", {"body": "Thanks.", "confirm": True}),
    ("POST", "/reviews/" + REVIEW_ID + "/hold", {"reason_code": "fake", "confirm": True}),
    ("POST", "/reviews/" + REVIEW_ID + "/remove", {"reason_code": "fake", "confirm": True}),
    ("POST", "/admin/reviews/" + REVIEW_ID + "/publish", {"confirm": True}),
    ("POST", "/admin/reviews/" + REVIEW_ID + "/remove", {"reason_code": "fake", "confirm": True}),
)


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


def test_reviews_are_on_when_no_env_is_set() -> None:
    """Unset REVIEWS_ENABLED is on. Unset REVIEWS_HOLD_MEDICAL is off."""
    with _env(REVIEWS_ENABLED=None, REVIEWS_HOLD_MEDICAL=None):
        if reviews_enabled() is not True:
            raise AssertionError("unset reviews were off")
        if reviews_enabled("") is not True or reviews_enabled("on") is not True:
            raise AssertionError("a blank or on flag closed reviews")
        for closed in ("0", "false", "off", "OFF"):
            if reviews_enabled(closed):
                raise AssertionError(closed)
        if hold_medical() is not False or hold_medical("") is not False or hold_medical("off"):
            raise AssertionError("medical hold defaulted on")
        for opened in ("1", "true", "on", "ON"):
            if hold_medical(opened) is not True:
                raise AssertionError(opened)
        flags = (ROOT / "web" / "lib" / "flags.ts").read_text(encoding="utf-8")
        rules = (ROOT / "ui" / "reviews.py").read_text(encoding="utf-8")
        for name in ("REVIEWS_ENABLED", "REVIEWS_HOLD_MEDICAL"):
            if name not in flags or name not in rules:
                raise AssertionError(name)


def test_flag_off_hides_every_write_and_flag_on_stores_one_review() -> None:
    """Off is 404 on every write. On stores one published review. The row stays when the flag closes."""
    directory = MemoryDirectory()
    client = _app(directory)
    with _env(REVIEWS_ENABLED=None, REVIEWS_HOLD_MEDICAL=None, REVIEWS_FORM_SECRET=SECRET):
        listed = client.get("/reviews")
        if listed.status_code != 200 or listed.json().get("reviews") != []:
            raise AssertionError(listed.text)
        created = client.post(
            "/auth/sign-up",
            json={"email": "ada@example.com", "password": "correct-horse", "name": "Ada", "username": "lane4"},
        )
        if created.status_code != 200:
            raise AssertionError(created.text)
        user_id = directory.by_email["ada@example.com"]
        directory.plans[user_id] = [{"id": "season"}]
        opened = client.get("/reviews/me")
        if opened.status_code != 200 or not opened.json().get("form_token"):
            raise AssertionError(opened.text)
        real = time.time
        with patch("time.time", lambda: real() + 5):
            posted = client.post(
                "/reviews",
                json={"body": BODY, "pr": PR, "form_token": opened.json()["form_token"], "website": ""},
            )
        if posted.status_code != 200 or posted.json().get("reason_code") != "published":
            raise AssertionError(posted.text)
        public = client.get("/reviews")
        if public.status_code != 200 or public.json()["reviews"][0]["body"] != BODY:
            raise AssertionError(public.text)
        if "ada@example.com" in public.text:
            raise AssertionError(public.text)
        if client.get("/username").status_code != 200:
            raise AssertionError("username closed while reviews were on")
    with _env(REVIEWS_ENABLED="off", REVIEWS_HOLD_MEDICAL=None, REVIEWS_FORM_SECRET=SECRET):
        if reviews_enabled() is not False:
            raise AssertionError("off did not close reviews")
        closed = client.get("/reviews")
        if closed.status_code != 404 or closed.json().get("reason_code") != "reviews_disabled":
            raise AssertionError(closed.text)
        if BODY in closed.text:
            raise AssertionError(closed.text)
        for method, path, payload in WRITES:
            response = client.request(method, path, json=payload)
            if response.status_code != 404 or response.json().get("reason_code") != "reviews_disabled":
                raise AssertionError((method, path, response.status_code, response.text))
            if BODY in response.text and path != "/reviews":
                raise AssertionError((method, path, response.text))
        if client.get("/username").status_code != 200:
            raise AssertionError("username closed with reviews")
        stored = directory.api_reviews.get(user_id) if isinstance(getattr(directory, "api_reviews", None), dict) else None
        if not isinstance(stored, dict) or stored.get("body") != BODY:
            raise AssertionError("the kill switch deleted the stored review")


def test_lawyer_notes_are_an_empty_template_and_gate_nothing() -> None:
    """The notes file has no real note. The flag readers do not open it."""
    path = ROOT / "docs" / "lawyer-notes.md"
    text = path.read_text(encoding="utf-8")
    allowed = {
        "# Lawyer notes",
        "This file is an empty template. It gates nothing.",
        "Date:",
        "Note:",
    }
    extra = [line for line in text.splitlines() if line.strip() and line.strip() not in allowed]
    if extra:
        raise AssertionError(extra)
    lowered = text.lower()
    for banned in ("@", "http", "score", "probability", "readiness"):
        if banned in lowered:
            raise AssertionError(banned)
    for relative in (
        "ui/reviews.py",
        "ui/reviews_store.py",
        "api/review_routes.py",
        "web/lib/flags.ts",
        "web/lib/reviews-flag.tsx",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        if "lawyer-notes" in source or "lawyer_notes" in source:
            raise AssertionError(relative + " reads the lawyer notes file")
