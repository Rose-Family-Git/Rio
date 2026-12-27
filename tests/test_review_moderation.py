# test_review_moderation.py — one reason list. Stars and report counts stay out.

"""The same text at 1 star or 5 stars takes the same code. A report does
not change visibility. A removal writes one log line and no body.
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
from ui.reviews import (
    ABUSE,
    CONFIDENTIAL,
    FAKE,
    HELD_MEDICAL,
    LINK,
    MEDICAL,
    PERSONAL,
    PUBLISHED,
    REASONS,
    hold_for_text,
    review_visible,
)

ORIGIN = "http://localhost:3000"
SECRET = "test-form-secret"
BODY = "Rio made the season easy to follow."
HARSH = "I hate this app and it ruined my season."
MEDICAL_TEXT = "a zzzmed note about training"
PR = "2:05.0"
SKIP_DIRS = {".git", ".next", ".venv", "__pycache__", "node_modules", "dist", "coverage"}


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
    """The form has to stay open for 4 seconds. Tests move the clock."""
    real = time.time
    with patch("time.time", lambda: real() + 5):
        yield


def _post(client: TestClient, token: str, body: str = BODY, pr: str = PR, **extra):
    payload = {"body": body, "pr": pr, "form_token": token}
    payload.update(extra)
    with _after_fill():
        return client.post("/reviews", json=payload)


def _stored(directory: MemoryDirectory, user_id: str) -> dict | None:
    bag = getattr(directory, "api_reviews", None)
    if not isinstance(bag, dict):
        return None
    found = bag.get(user_id)
    return found if isinstance(found, dict) else None


def _reports(directory: MemoryDirectory) -> list:
    found = getattr(directory, "api_review_reports", None)
    return found if isinstance(found, list) else []


def _log(directory: MemoryDirectory) -> list:
    found = getattr(directory, "api_review_log", None)
    return found if isinstance(found, list) else []


def test_reasons_are_one_list_and_stars_do_not_change_the_hold() -> None:
    """REASONS is assigned once. 1 star and 5 stars take the same reason."""
    if REASONS != (LINK, PERSONAL, ABUSE, CONFIDENTIAL, FAKE, MEDICAL):
        raise AssertionError(REASONS)
    hits: list[str] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        for name in filenames:
            if not name.endswith(".py"):
                continue
            path = Path(dirpath) / name
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("REASONS =") or stripped.startswith("REASONS="):
                    hits.append(str(path.relative_to(ROOT)))
    if hits != ["ui/reviews.py"]:
        raise AssertionError(hits)
    samples = (
        (BODY, None),
        (HARSH, None),
        ("This review is fake and confidential.", None),
        ("See https://example.com today", LINK),
        ("Write runner@example.com today", PERSONAL),
        ("Text 555-123-4567 today", PERSONAL),
        ("please kill yourself", ABUSE),
    )
    for text, expected in samples:
        one = hold_for_text(text, 1)
        five = hold_for_text(text, 5)
        if one != five or one != expected:
            raise AssertionError((text, one, five, expected))
        if hold_for_text(text, "1") != hold_for_text(text, None):
            raise AssertionError(text)
    held = hold_for_text(MEDICAL_TEXT, 1, medical_on=True, medical_words=("zzzmed",))
    held_five = hold_for_text(MEDICAL_TEXT, 5, medical_on=True, medical_words=("zzzmed",))
    if held != MEDICAL or held_five != MEDICAL:
        raise AssertionError((held, held_five))
    if hold_for_text(MEDICAL_TEXT, 1, medical_on=False, medical_words=("zzzmed",)) is not None:
        raise AssertionError("medical matched while the switch was off")
    for code, tally in (
        (PUBLISHED, 0),
        (PUBLISHED, 1),
        (PUBLISHED, 100),
        (HELD_MEDICAL, 0),
        (HELD_MEDICAL, 40),
        (FAKE, 0),
        (FAKE, 9),
        (LINK, 2),
    ):
        visible = review_visible(code, tally)
        if visible is not (code == PUBLISHED):
            raise AssertionError((code, tally, visible))


def test_the_same_text_at_1_star_or_5_stars_is_stored_the_same() -> None:
    """A harsh line and a medical line do not change with the star count."""
    with _env(REVIEWS_FORM_SECRET=SECRET, REVIEWS_HOLD_MEDICAL="on"):
        directory = MemoryDirectory()
        low, high = _clients(directory, 2)
        low_id = _sign(directory, low, "low@example.com", "lane1")
        high_id = _sign(directory, high, "high@example.com", "lane5")
        _use(directory, low_id)
        _use(directory, high_id)
        posted_low = _post(low, _token(low), body=HARSH, stars=1)
        posted_high = _post(high, _token(high), body=HARSH, stars=5)
        if posted_low.status_code != 200 or posted_high.status_code != 200:
            raise AssertionError((posted_low.text, posted_high.text))
        if posted_low.json()["reason_code"] != PUBLISHED or posted_high.json()["reason_code"] != PUBLISHED:
            raise AssertionError((posted_low.text, posted_high.text))
        low_row = _stored(directory, low_id)
        high_row = _stored(directory, high_id)
        if low_row["reason_code"] != high_row["reason_code"] or low_row["body"] != high_row["body"]:
            raise AssertionError("star count changed the stored review")
        if low_row.get("stars") != 1 or high_row.get("stars") != 5:
            raise AssertionError((low_row, high_row))
        if posted_low.json()["review"].get("stars") != 1 or "hate" not in low_row["body"]:
            raise AssertionError(posted_low.json()["review"])
    with _env(REVIEWS_FORM_SECRET=SECRET, REVIEWS_HOLD_MEDICAL="on"):
        directory = MemoryDirectory()
        low, high = _clients(directory, 2)
        low_id = _sign(directory, low, "med1@example.com", "med1")
        high_id = _sign(directory, high, "med5@example.com", "med5")
        _use(directory, low_id)
        _use(directory, high_id)
        # The word is not on the shipped list. The rule still has to agree at both stars.
        from ui import reviews as reviews_module

        previous = reviews_module._medical
        reviews_module._medical = lambda text, words: "zzzmed" in text
        try:
            posted_low = _post(low, _token(low), body=MEDICAL_TEXT, stars=1)
            posted_high = _post(high, _token(high), body=MEDICAL_TEXT, stars=5)
        finally:
            reviews_module._medical = previous
        if posted_low.json().get("reason_code") != HELD_MEDICAL:
            raise AssertionError(posted_low.text)
        if posted_high.json().get("reason_code") != HELD_MEDICAL:
            raise AssertionError(posted_high.text)
        if review_visible(HELD_MEDICAL, 1) or review_visible(HELD_MEDICAL, 5):
            raise AssertionError("a held review became public")
    with _env(REVIEWS_FORM_SECRET=SECRET, REVIEWS_HOLD_MEDICAL=None):
        directory = MemoryDirectory()
        low, high = _clients(directory, 2)
        low_id = _sign(directory, low, "off1@example.com", "off1")
        high_id = _sign(directory, high, "off5@example.com", "off5")
        _use(directory, low_id)
        _use(directory, high_id)
        posted_low = _post(low, _token(low), body=MEDICAL_TEXT, stars=1)
        posted_high = _post(high, _token(high), body=MEDICAL_TEXT, stars=5)
        if posted_low.json().get("reason_code") != PUBLISHED or posted_high.json().get("reason_code") != PUBLISHED:
            raise AssertionError((posted_low.text, posted_high.text))
    with _env(REVIEWS_FORM_SECRET=SECRET):
        directory = MemoryDirectory()
        low, high = _clients(directory, 2)
        low_id = _sign(directory, low, "link1@example.com", "lk1")
        high_id = _sign(directory, high, "link5@example.com", "lk5")
        _use(directory, low_id)
        _use(directory, high_id)
        refused_low = _post(low, _token(low), body="See https://example.com today", stars=1)
        refused_high = _post(high, _token(high), body="See https://example.com today", stars=5)
        if refused_low.json().get("reason_code") != "link_refused":
            raise AssertionError(refused_low.text)
        if refused_high.json().get("reason_code") != refused_low.json().get("reason_code"):
            raise AssertionError(refused_high.text)
        if _stored(directory, low_id) is not None or _stored(directory, high_id) is not None:
            raise AssertionError("a refused review was stored")


def test_reports_do_not_change_visibility_and_removal_logs_one_line() -> None:
    """Any signed-in account can report. The tally does not hide the row."""
    with _env(REVIEWS_FORM_SECRET=SECRET, RIO_ADMIN_EMAIL="admin@example.com"):
        directory = MemoryDirectory()
        author, reporter, stranger, quiet, admin = _clients(directory, 5)
        author_id = _sign(directory, author, "ada@example.com", "lane4")
        _use(directory, author_id)
        reporter_id = _sign(directory, reporter, "bea@example.com")
        directory.users[reporter_id]["email_confirmed_at"] = ""
        stranger_id = _sign(directory, stranger, "cy@example.com", "cy9")
        _sign(directory, quiet, "dee@example.com", "dee9")
        admin_id = _sign(directory, admin, "admin@example.com", "admin1")
        posted = _post(author, _token(author), body=HARSH, stars=1)
        if posted.status_code != 200 or posted.json()["reason_code"] != PUBLISHED:
            raise AssertionError(posted.text)
        review_id = posted.json()["review"]["id"]
        if _stored(directory, author_id).get("stars") != 1:
            raise AssertionError(_stored(directory, author_id))
        if posted.json()["review"].get("stars") != 1:
            raise AssertionError(posted.json()["review"])
        bare = author.post("/reviews/" + review_id + "/report", json={"reason_code": FAKE, "stars": 1})
        if bare.status_code != 200 or bare.json().get("reason_code") != "report_noted":
            raise AssertionError(bare.text)
        if "body" in bare.json() or _stored(directory, author_id)["reason_code"] != PUBLISHED:
            raise AssertionError(bare.text)
        again = author.post("/reviews/" + review_id + "/report", json={"reason_code": ABUSE, "stars": 5})
        if again.status_code != 200 or again.json().get("reason_code") != "report_duplicate":
            raise AssertionError(again.text)
        if len(_reports(directory)) != 1 or _reports(directory)[0]["reason_code"] != FAKE:
            raise AssertionError(_reports(directory))
        for client, code in ((reporter, PERSONAL), (stranger, CONFIDENTIAL), (quiet, LINK)):
            noted = client.post("/reviews/" + review_id + "/report", json={"reason_code": code})
            if noted.status_code != 200 or noted.json().get("reason_code") != "report_noted":
                raise AssertionError(noted.text)
        if len(_reports(directory)) != 4:
            raise AssertionError(_reports(directory))
        if _stored(directory, author_id)["reason_code"] != PUBLISHED:
            raise AssertionError("a report changed the stored code")
        if directory.users[reporter_id].get("email_confirmed_at"):
            raise AssertionError("the reporter was treated as confirmed")
        if not review_visible(PUBLISHED, len(_reports(directory))):
            raise AssertionError("the report tally hid a published review")
        if not review_visible(_stored(directory, author_id)["reason_code"], 0):
            raise AssertionError("zero reports hid the review")
        refused = reporter.post("/reviews/" + review_id + "/report", json={"reason_code": "sentiment"})
        if refused.status_code != 400 or refused.json().get("reason_code") != "reason_refused":
            raise AssertionError(refused.text)
        if len(_reports(directory)) != 4:
            raise AssertionError("a bad reason stored a report")
        scored = reporter.post("/reviews/" + review_id + "/report", json={"reason_code": FAKE, "score": 1})
        if scored.status_code != 400:
            raise AssertionError(scored.text)
        missing = TestClient(author.app, base_url="https://testserver")
        if missing.post("/reviews/" + review_id + "/report", json={"reason_code": FAKE}).status_code != 401:
            raise AssertionError("a signed-out report was accepted")
        blocked = author.post(
            "/reviews/" + review_id + "/hold",
            json={"reason_code": FAKE, "confirm": True, "stars": 1},
        )
        if blocked.status_code != 403 or _stored(directory, author_id)["reason_code"] != PUBLISHED:
            raise AssertionError(blocked.text)
        quiet_hold = admin.post(
            "/reviews/" + review_id + "/hold",
            json={"reason_code": FAKE, "confirm": False, "stars": 5},
        )
        if quiet_hold.status_code != 400 or _stored(directory, author_id)["reason_code"] != PUBLISHED:
            raise AssertionError(quiet_hold.text)
        held = admin.post(
            "/reviews/" + review_id + "/hold",
            json={"reason_code": FAKE, "confirm": True, "stars": 1},
        )
        held_again_stars = FAKE
        if held.status_code != 200 or held.json().get("reason_code") != held_again_stars:
            raise AssertionError(held.text)
        if _stored(directory, author_id)["reason_code"] != FAKE:
            raise AssertionError(_stored(directory, author_id))
        if review_visible(FAKE, len(_reports(directory))) or review_visible(FAKE, 0):
            raise AssertionError("a hold stayed public")
        later = stranger.post("/reviews/" + review_id + "/report", json={"reason_code": ABUSE})
        if later.status_code != 200 or later.json().get("reason_code") != "report_duplicate":
            raise AssertionError(later.text)
        if _stored(directory, author_id)["reason_code"] != FAKE:
            raise AssertionError("a later report changed a hold")
        hold_lines = [item for item in _log(directory) if item.get("reason_code") == FAKE]
        if len(hold_lines) != 1 or "body" in hold_lines[0] or hold_lines[0].get("actor_id") != admin_id:
            raise AssertionError(hold_lines)
        medical = admin.post(
            "/reviews/" + review_id + "/hold",
            json={"reason_code": MEDICAL, "confirm": True},
        )
        if medical.status_code != 400 or medical.json().get("reason_code") != "hold_refused":
            raise AssertionError(medical.text)
        if _stored(directory, author_id)["reason_code"] != FAKE:
            raise AssertionError("a closed medical hold changed the row")
        before = len(_log(directory))
        removed = admin.post(
            "/reviews/" + review_id + "/remove",
            json={"reason_code": ABUSE, "confirm": True, "stars": 5},
        )
        if removed.status_code != 200 or removed.json().get("reason_code") != ABUSE:
            raise AssertionError(removed.text)
        if "body" in removed.json() or _stored(directory, author_id) is not None:
            raise AssertionError(removed.text)
        added = _log(directory)[before:]
        if len(added) != 1 or added[0].get("reason_code") != ABUSE or "body" in added[0]:
            raise AssertionError(added)
        if added[0].get("review_id") != review_id or added[0].get("actor_id") != admin_id:
            raise AssertionError(added)
        second = admin.post(
            "/reviews/" + review_id + "/remove",
            json={"reason_code": ABUSE, "confirm": True},
        )
        if second.status_code != 400 or second.json().get("reason_code") != "review_missing":
            raise AssertionError(second.text)
        if len(_log(directory)) != before + 1:
            raise AssertionError("a missing removal wrote another log line")
        outsider = author.post(
            "/reviews/" + review_id + "/remove",
            json={"reason_code": ABUSE, "confirm": True},
        )
        if outsider.status_code != 403:
            raise AssertionError(outsider.text)
        if admin_id == author_id:
            raise AssertionError("the admin account collided with the author")


def test_a_medical_hold_when_the_switch_is_on_logs_the_reason() -> None:
    """The switch gates the medical hold. The log line is medical, with no body."""
    with _env(
        REVIEWS_FORM_SECRET=SECRET,
        REVIEWS_HOLD_MEDICAL="on",
        RIO_ADMIN_EMAIL="admin@example.com",
    ):
        directory = MemoryDirectory()
        author, admin = _clients(directory, 2)
        author_id = _sign(directory, author, "ada@example.com", "lane4")
        _use(directory, author_id)
        _sign(directory, admin, "admin@example.com", "admin1")
        posted = _post(author, _token(author), stars=5)
        review_id = posted.json()["review"]["id"]
        before = len(_log(directory))
        held = admin.post(
            "/reviews/" + review_id + "/hold",
            json={"reason_code": MEDICAL, "confirm": True, "stars": 1},
        )
        if held.status_code != 200 or held.json().get("reason_code") != MEDICAL:
            raise AssertionError(held.text)
        if _stored(directory, author_id)["reason_code"] != HELD_MEDICAL:
            raise AssertionError(_stored(directory, author_id))
        if review_visible(HELD_MEDICAL, 8):
            raise AssertionError("medical hold stayed public")
        added = _log(directory)[before:]
        if len(added) != 1 or added[0].get("reason_code") != MEDICAL or "body" in added[0]:
            raise AssertionError(added)


def test_author_delete_still_logs_one_line() -> None:
    """The athlete's own delete writes review_deleted and no body."""
    with _env(REVIEWS_FORM_SECRET=SECRET):
        directory = MemoryDirectory()
        client = _clients(directory, 1)[0]
        user_id = _sign(directory, client, "ada@example.com", "lane4")
        _use(directory, user_id)
        token = _token(client)
        if _post(client, token, stars=1).status_code != 200:
            raise AssertionError("the review did not post")
        before = len(_log(directory))
        with _after_fill():
            removed = client.request("DELETE", "/reviews", json={"confirm": True, "form_token": token})
        if removed.status_code != 200 or removed.json().get("reason_code") != "review_deleted":
            raise AssertionError(removed.text)
        added = _log(directory)[before:]
        if len(added) != 1 or added[0].get("reason_code") != "review_deleted" or "body" in added[0]:
            raise AssertionError(added)
        if _stored(directory, user_id) is not None:
            raise AssertionError("the review stayed")


def test_migration_031_allows_hold_reasons_and_writes_no_rows() -> None:
    """031 restates the lock and does not insert a review."""
    sql = (ROOT / "supabase" / "migrations" / "031_review_reasons.sql").read_text(encoding="utf-8").lower()
    for needle in (
        "drop constraint if exists reviews_reason",
        "'published'",
        "'held_medical'",
        "'link'",
        "'personal'",
        "'abuse'",
        "'confidential'",
        "'fake'",
        "'medical'",
        "enable row level security",
        "revoke all on table public.reviews from anon",
        "revoke all on table public.reviews from authenticated",
        "revoke all on table public.review_reports from anon",
        "revoke all on table public.review_log from anon",
        "grant all on table public.reviews to service_role",
    ):
        if needle not in sql:
            raise AssertionError(needle)
    if "insert into" in sql:
        raise AssertionError("031 writes a row")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "031_review_reasons.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("the migration note is missing")
    for relative in ("ui/reviews.py", "ui/reviews_store.py", "api/review_routes.py"):
        text = (ROOT / relative).read_text(encoding="utf-8").lower()
        for banned in ("openai", "anthropic", "probability", "readiness"):
            if banned in text:
                raise AssertionError((relative, banned))


def test_reports_close_when_reviews_are_off() -> None:
    """The kill switch closes report, hold, and remove. Username stays open."""
    with _env(REVIEWS_FORM_SECRET=SECRET, REVIEWS_ENABLED="off"):
        directory = MemoryDirectory()
        client = _clients(directory, 1)[0]
        _sign(directory, client, "ada@example.com", "lane4")
        closed = client.post(
            "/reviews/00000000-0000-4000-8000-000000000001/report",
            json={"reason_code": FAKE},
        )
        if closed.status_code != 404 or closed.json().get("reason_code") != "reviews_disabled":
            raise AssertionError(closed.text)
        if client.get("/username").status_code != 200:
            raise AssertionError("username closed with reviews")
