# test_reviews_write.py — one review: post, edit, delete. Refusals store nothing.

"""An eligible runner posts, edits, and deletes one review. The 800 is
self-reported. Links, emails, phone numbers, and bad clocks are refused.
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
from engines.time_parse import TimeError
from ui.cloud_store import MemoryDirectory
from ui.reviews import (
    EMAIL_REFUSED,
    EMAIL_UNCONFIRMED,
    LIMIT_REFUSED,
    LINK_REFUSED,
    NOT_USED_RIO,
    PHONE_REFUSED,
    PR_LABEL,
    PR_REFUSED,
    RULE_VERSION,
    USERNAME_REQUIRED,
    clean_text,
    eligible,
    evaluate,
    form_token_ok,
    issue_form_token,
    parse_pr,
    revalidate_request,
    strict_text_ok,
)

ORIGIN = "http://localhost:3000"
SECRET = "test-form-secret"
BODY = "Rio made the season easy to follow."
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


def _app(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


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


def _post(
    client: TestClient,
    token: str,
    body: str = BODY,
    pr: str = PR,
    *,
    fresh: bool = False,
    **extra,
) -> object:
    payload = {"body": body, "pr": pr, "form_token": token}
    payload.update(extra)
    if fresh:
        return client.post("/reviews", json=payload)
    with _after_fill():
        return client.post("/reviews", json=payload)


def _open_write(client: TestClient, method: str, payload: dict) -> object:
    with _after_fill():
        return client.request(method, "/reviews", json=payload)


def _stored(directory: MemoryDirectory, user_id: str) -> dict | None:
    bag = getattr(directory, "api_reviews", None)
    if not isinstance(bag, dict):
        return None
    found = bag.get(user_id)
    return found if isinstance(found, dict) else None


def test_rules_read_the_lf4_clock_and_label_it_self_reported() -> None:
    """1:30 and 4:10 stay. 1:75, 0:30, and 99:99 do not. The label is fixed."""
    if RULE_VERSION != 1 or PR_LABEL != "self-reported":
        raise AssertionError((RULE_VERSION, PR_LABEL))
    for sample in ("1:30", "4:10", "2:05.0", "1:55"):
        text, _seconds = parse_pr(sample)
        if text != sample:
            raise AssertionError(text)
    for sample in ("1:75", "1:75.0", "0:30", "99:99", "1:29.9", "4:10.1"):
        try:
            parse_pr(sample)
        except TimeError:
            pass
        else:
            raise AssertionError(sample)
    kept = evaluate(
        BODY,
        "2:05.0",
        email_confirmed=True,
        used_rio=True,
        username="lane4",
        has_review=False,
    )
    if kept.reason_code != "published" or kept.pr_label != PR_LABEL or kept.pr != "2:05.0":
        raise AssertionError(kept)
    if kept.body != BODY:
        raise AssertionError(kept.body)
    for code, kwargs in (
        (EMAIL_UNCONFIRMED, {"email_confirmed": False}),
        (NOT_USED_RIO, {"used_rio": False}),
        (USERNAME_REQUIRED, {"username": ""}),
        (LIMIT_REFUSED, {"has_review": True}),
    ):
        facts = {
            "email_confirmed": True,
            "used_rio": True,
            "username": "lane4",
            "has_review": False,
        }
        facts.update(kwargs)
        found = eligible(**facts)
        if found != code:
            raise AssertionError((code, found))
    if clean_text("  hello   there  ") != "hello there":
        raise AssertionError(clean_text("  hello   there  "))
    if clean_text("") is not None or clean_text("x" * 501) is not None:
        raise AssertionError("length")
    if not strict_text_ok("I ran 2:05.0 and liked the 800."):
        raise AssertionError("a clock was treated as a phone")
    if strict_text_ok("See https://example.com"):
        raise AssertionError("link")
    if strict_text_ok("Write runner@example.com"):
        raise AssertionError("email")
    if strict_text_ok("Text 555-123-4567"):
        raise AssertionError("phone")
    held = evaluate(
        "a zzzmed note about training",
        "2:05",
        email_confirmed=True,
        used_rio=True,
        username="lane4",
        has_review=False,
        hold_medical_on=True,
        medical_words=("zzzmed",),
    )
    if held.reason_code != "held_medical" or held.pr_label != PR_LABEL:
        raise AssertionError(held)
    open_hold = evaluate(
        "a zzzmed note about training",
        "2:05",
        email_confirmed=True,
        used_rio=True,
        username="lane4",
        has_review=False,
        hold_medical_on=False,
        medical_words=("zzzmed",),
    )
    if open_hold.reason_code != "published":
        raise AssertionError(open_hold)
    abused = evaluate(
        "please kill yourself",
        "2:05",
        email_confirmed=True,
        used_rio=True,
        username="lane4",
        has_review=False,
    )
    if abused.reason_code != "abuse_refused" or abused.body:
        raise AssertionError(abused)
    blank = evaluate(
        BODY,
        "",
        email_confirmed=True,
        used_rio=True,
        username="lane4",
        has_review=False,
    )
    if blank.reason_code != "published" or blank.pr or blank.pr_label or blank.pr_seconds:
        raise AssertionError(blank)
    if evaluate(
        BODY,
        "   ",
        email_confirmed=True,
        used_rio=True,
        username="lane4",
        has_review=False,
    ).pr:
        raise AssertionError("spaces became a clock")


def test_a_blank_800_is_optional_and_stores_no_clock() -> None:
    """The form may leave the 800 empty. A written clock is still checked."""
    directory = MemoryDirectory()
    client = _app(directory)
    with _env(REVIEWS_FORM_SECRET=SECRET):
        user_id = _sign(directory, client, "ada@example.com", "lane4")
        _use(directory, user_id)
        token = _token(client)
        posted = _post(client, token, pr="")
        if posted.status_code != 200 or posted.json().get("reason_code") != "published":
            raise AssertionError(posted.text)
        review = posted.json()["review"]
        if review["pr"] or review["pr_label"] or review["pr_seconds"]:
            raise AssertionError(review)
        stored = _stored(directory, user_id)
        if stored is None or stored.get("pr_text") or stored.get("pr_label"):
            raise AssertionError(stored)
        bad = _open_write(
            client,
            "PATCH",
            {"body": BODY, "pr": "1:75", "form_token": token, "website": ""},
        )
        if bad.status_code != 400 or bad.json().get("reason_code") != PR_REFUSED:
            raise AssertionError(bad.text)
        if _stored(directory, user_id).get("pr_text"):
            raise AssertionError("a refused clock was stored")


def test_an_eligible_runner_posts_edits_and_deletes_one_review() -> None:
    """One row. A second post is refused. The 800 stays self-reported."""
    directory = MemoryDirectory()
    client = _app(directory)
    with _env(REVIEWS_FORM_SECRET=SECRET, REVIEWS_REVALIDATE_SECRET="test-revalidate-secret"):
        user_id = _sign(directory, client, "ada@example.com", "lane4")
        _use(directory, user_id)
        listed = client.get("/reviews")
        if listed.status_code != 200 or listed.json().get("reviews") != []:
            raise AssertionError(listed.text)
        if "ada@example.com" in listed.text or "form_token" in listed.json():
            raise AssertionError(listed.text)
        opened = client.get("/reviews/me")
        if opened.status_code != 200 or opened.json()["review"] is not None:
            raise AssertionError(opened.text)
        token = opened.json()["form_token"]
        if not token or "ada@example.com" in token:
            raise AssertionError(token)
        posted = _post(client, token)
        if posted.status_code != 200 or posted.json()["reason_code"] != "published":
            raise AssertionError(posted.text)
        review = posted.json()["review"]
        if review["pr"] != PR or review["pr_label"] != PR_LABEL or review["rule_version"] != 1:
            raise AssertionError(review)
        if review.get("user_id") or "ada@example.com" in json.dumps(review):
            raise AssertionError(review)
        public = client.get("/reviews")
        if public.status_code != 200 or public.json().get("total") != 1:
            raise AssertionError(public.text)
        shown = public.json()["reviews"][0]
        if shown.get("username") != "lane4" or shown.get("body") != BODY or shown.get("pr_label") != PR_LABEL:
            raise AssertionError(public.text)
        if shown.get("user_id") or "ada@example.com" in public.text:
            raise AssertionError(public.text)
        stored = _stored(directory, user_id)
        if stored is None or stored.get("pr_label") != PR_LABEL:
            raise AssertionError(stored)
        raw = json.dumps(stored)
        if "ada@example.com" in raw or "form_token" in raw or SECRET in raw:
            raise AssertionError(raw)
        if directory.reviews_revalidate_n != 1:
            raise AssertionError(directory.reviews_revalidate_n)
        log = directory.api_review_log[-1]
        if log.get("reason_code") != "published" or "body" in log:
            raise AssertionError(log)
        again = _post(client, token, body="A different sentence about the season.")
        if again.status_code != 400 or again.json().get("reason_code") != LIMIT_REFUSED:
            raise AssertionError(again.text)
        if "already have a review" not in again.json()["detail"]:
            raise AssertionError(again.text)
        if _stored(directory, user_id)["body"] != BODY or directory.reviews_revalidate_n != 1:
            raise AssertionError("a second review was stored")
        edited = _open_write(
            client,
            "PATCH",
            {"body": "A clearer sentence about the season.", "pr": "2:01", "form_token": token},
        )
        if edited.status_code != 200 or edited.json()["review"]["pr_label"] != PR_LABEL:
            raise AssertionError(edited.text)
        if edited.json()["review"]["pr"] != "2:01" or not edited.json()["review"]["body"].startswith("A clearer"):
            raise AssertionError(edited.text)
        if len(directory.api_reviews) != 1:
            raise AssertionError(directory.api_reviews)
        quiet = _open_write(client, "DELETE", {"confirm": False, "form_token": token})
        if quiet.status_code != 400 or _stored(directory, user_id) is None:
            raise AssertionError(quiet.text)
        removed = _open_write(client, "DELETE", {"confirm": True, "form_token": token})
        if removed.status_code != 200 or removed.json().get("reason_code") != "review_deleted":
            raise AssertionError(removed.text)
        if _stored(directory, user_id) is not None:
            raise AssertionError("the review stayed")
        if client.get("/reviews/me").json()["review"] is not None:
            raise AssertionError("the form still shows a review")
        if client.get("/reviews").json().get("reviews") != []:
            raise AssertionError("a removed review stayed on the public list")
        restored = _post(client, _token(client))
        if restored.status_code != 200 or restored.json()["review"]["pr_label"] != PR_LABEL:
            raise AssertionError(restored.text)


def test_eligibility_and_text_and_clocks_are_refused_clearly() -> None:
    """Not used, no username, unconfirmed email, links, emails, phones, bad clocks."""
    with _env(REVIEWS_FORM_SECRET=SECRET):
        directory = MemoryDirectory()
        client = _app(directory)
        user_id = _sign(directory, client, "ada@example.com", "lane4")
        token = _token(client)
        unused = _post(client, token)
        if unused.status_code != 400 or unused.json().get("reason_code") != NOT_USED_RIO:
            raise AssertionError(unused.text)
        if "Use Rio" not in unused.json()["detail"] or _stored(directory, user_id) is not None:
            raise AssertionError(unused.text)

        _use(directory, user_id)
        directory.users[user_id]["email_confirmed_at"] = ""
        unconfirmed = _post(client, token)
        if unconfirmed.status_code != 400 or unconfirmed.json().get("reason_code") != EMAIL_UNCONFIRMED:
            raise AssertionError(unconfirmed.text)
        if "Confirm your email" not in unconfirmed.json()["detail"] or _stored(directory, user_id) is not None:
            raise AssertionError(unconfirmed.text)
        directory.users[user_id]["email_confirmed_at"] = "2026-01-01T00:00:00+00:00"

        bare = MemoryDirectory()
        bare_client = _app(bare)
        bare_id = _sign(bare, bare_client, "bea@example.com")
        _use(bare, bare_id)
        nameless = _post(bare_client, _token(bare_client))
        if nameless.status_code != 400 or nameless.json().get("reason_code") != USERNAME_REQUIRED:
            raise AssertionError(nameless.text)
        if "Set a username" not in nameless.json()["detail"] or _stored(bare, bare_id) is not None:
            raise AssertionError(nameless.text)

        for body, pr, code, words in (
            ("See https://example.com today", PR, LINK_REFUSED, "Links"),
            ("Write runner@example.com today", PR, EMAIL_REFUSED, "Email"),
            ("Text 555-123-4567 today", PR, PHONE_REFUSED, "Phone"),
            (BODY, "1:75", PR_REFUSED, "not a time"),
            (BODY, "0:30", PR_REFUSED, "1:30"),
            (BODY, "99:99", PR_REFUSED, "not a time"),
        ):
            refused = _post(client, token, body=body, pr=pr)
            if refused.status_code != 400 or refused.json().get("reason_code") != code:
                raise AssertionError((body, pr, refused.text))
            if words not in refused.json()["detail"] or _stored(directory, user_id) is not None:
                raise AssertionError(refused.text)
        missing = _open_write(client, "PATCH", {"body": BODY, "pr": PR, "form_token": token})
        if missing.status_code != 400 or missing.json().get("reason_code") != "review_missing":
            raise AssertionError(missing.text)
        gone = _open_write(client, "DELETE", {"confirm": True, "form_token": token})
        if gone.status_code != 400 or gone.json().get("reason_code") != "review_missing":
            raise AssertionError(gone.text)
        if _stored(directory, user_id) is not None:
            raise AssertionError("a missing review was stored")


def test_a_bad_token_a_closed_flag_and_a_banned_key_store_nothing() -> None:
    directory = MemoryDirectory()
    client = _app(directory)
    with _env(REVIEWS_FORM_SECRET=SECRET):
        user_id = _sign(directory, client, "ada@example.com", "lane4")
        _use(directory, user_id)
        token = _token(client)
        missing = client.post("/reviews", json={"body": BODY, "pr": PR})
        if missing.status_code != 400 or missing.json().get("reason_code") != "form_refused":
            raise AssertionError(missing.text)
        if _stored(directory, user_id) is not None:
            raise AssertionError("a missing token stored a review")
        other = MemoryDirectory()
        other_client = _app(other)
        _sign(other, other_client, "bea@example.com", "lane5")
        stolen = _post(client, _token(other_client))
        if stolen.status_code != 400 or stolen.json().get("reason_code") != "form_refused":
            raise AssertionError(stolen.text)
        if _stored(directory, user_id) is not None:
            raise AssertionError("another account's token stored a review")
        issued = issue_form_token(user_id, now=1_000)
        if form_token_ok(user_id, issued, now=1_000 + 60) is not True:
            raise AssertionError("a fresh token was refused")
        if form_token_ok(user_id, issued, now=1_000 + 3 * 60 * 60):
            raise AssertionError("an expired token was accepted")
        if form_token_ok("someone-else", issued, now=1_000 + 60):
            raise AssertionError("a token worked for another account")
        scored = _post(client, token, score=1)
        if scored.status_code != 400 or _stored(directory, user_id) is not None:
            raise AssertionError(scored.text)
        posted = _post(client, token, captcha_token="not-a-real-token")
        if posted.status_code != 200:
            raise AssertionError(posted.text)
        raw = json.dumps(_stored(directory, user_id))
        if "captcha" in raw or "not-a-real-token" in raw:
            raise AssertionError(raw)
        if posted.json()["review"]["pr_label"] != PR_LABEL:
            raise AssertionError(posted.text)
    with _env(REVIEWS_ENABLED="off", REVIEWS_FORM_SECRET=SECRET):
        closed = client.get("/reviews/me")
        if closed.status_code != 404 or closed.json().get("reason_code") != "reviews_disabled":
            raise AssertionError(closed.text)
        if client.post("/reviews", json={"body": BODY, "pr": PR, "form_token": token}).status_code != 404:
            raise AssertionError("a closed flag still accepted a post")
        if client.get("/username").status_code != 200:
            raise AssertionError("username closed with reviews")
    fresh = MemoryDirectory()
    quiet = _app(fresh)
    with _env(REVIEWS_FORM_SECRET=None):
        user_id = _sign(fresh, quiet, "ada@example.com", "lane4")
        _use(fresh, user_id)
        opened = quiet.get("/reviews/me")
        if opened.status_code != 200 or opened.json().get("form_token"):
            raise AssertionError(opened.text)
        refused = quiet.post("/reviews", json={"body": BODY, "pr": PR, "form_token": "anything"})
        if refused.status_code != 400 or refused.json().get("reason_code") != "form_refused":
            raise AssertionError(refused.text)
        if refused.json().get("detail") != "Reviews can't be posted right now. Please try again later.":
            raise AssertionError(refused.text)
        if _stored(fresh, user_id) is not None:
            raise AssertionError("an unset secret stored a review")
    stranger = _app(MemoryDirectory())
    if stranger.get("/reviews/me").status_code != 401:
        raise AssertionError(stranger.get("/reviews/me").text)


def test_migration_030_adds_the_self_reported_label_and_writes_no_rows() -> None:
    sql = (ROOT / "supabase" / "migrations" / "030_review_pr.sql").read_text(encoding="utf-8").lower()
    for needle in (
        "add column if not exists pr_text",
        "add column if not exists pr_label",
        "pr_label = 'self-reported'",
        "enable row level security",
        "revoke all on table public.reviews from anon",
        "revoke all on table public.reviews from authenticated",
        "grant all on table public.reviews to service_role",
    ):
        if needle not in sql:
            raise AssertionError(needle)
    if "insert into" in sql:
        raise AssertionError("030 writes a row")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "030_review_pr.sql" not in readme or "self-reported" not in readme:
        raise AssertionError("the migration note is missing")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in ("REVIEWS_FORM_SECRET=", "REVIEWS_REVALIDATE_SECRET=", "REVIEWS_ENABLED=", "REVIEWS_HOLD_MEDICAL="):
        if name not in example:
            raise AssertionError(name)
    for relative in ("ui/reviews.py", "ui/reviews_store.py", "api/review_routes.py"):
        text = (ROOT / relative).read_text(encoding="utf-8").lower()
        for banned in ("openai", "anthropic", "probability", "readiness"):
            if banned in text:
                raise AssertionError((relative, banned))


def test_revalidate_request_keeps_the_secret_out_of_the_url() -> None:
    """The header carries the secret. An unset or path-bearing origin does not call out."""
    secret = "test-revalidate-secret"
    with _env(RIO_FRONTEND_ORIGIN=None):
        if revalidate_request(secret) is not None:
            raise AssertionError("an unset origin still built a url")
    with _env(RIO_FRONTEND_ORIGIN=""):
        if revalidate_request(secret) is not None:
            raise AssertionError("a blank origin still built a url")
    with _env(RIO_FRONTEND_ORIGIN="http://127.0.0.1:3000/reviews"):
        if revalidate_request(secret) is not None:
            raise AssertionError("a path on the origin was accepted")
    with _env(RIO_FRONTEND_ORIGIN="http://user@127.0.0.1:3000"):
        if revalidate_request(secret) is not None:
            raise AssertionError("userinfo on the origin was accepted")
    if revalidate_request("") is not None or revalidate_request("  ") is not None:
        raise AssertionError("an empty secret built a url")
    with _env(RIO_FRONTEND_ORIGIN="https://www.riorunning.com/"):
        built = revalidate_request(secret)
        if built != ("https://www.riorunning.com/revalidate-reviews", secret):
            raise AssertionError(built)
        if secret in built[0]:
            raise AssertionError(built[0])


def test_a_removal_revalidates_the_landing_cache() -> None:
    """Deleting a review posts the cache drop. The secret stays in the header."""
    import httpx

    directory = MemoryDirectory()
    client = _app(directory)
    calls: list[dict] = []

    def fake_post(url, *, content=b"", headers=None, timeout=0, follow_redirects=True):
        calls.append(
            {
                "url": url,
                "content": content,
                "headers": dict(headers or {}),
                "timeout": timeout,
                "follow": follow_redirects,
            }
        )

        class Response:
            status_code = 204

        return Response()

    secret = "test-revalidate-secret"
    with _env(
        REVIEWS_FORM_SECRET=SECRET,
        REVIEWS_REVALIDATE_SECRET=secret,
        RIO_FRONTEND_ORIGIN="http://127.0.0.1:3000",
    ):
        with patch.object(httpx, "post", fake_post):
            user_id = _sign(directory, client, "ada@example.com", "lane4")
            _use(directory, user_id)
            token = _token(client)
            posted = _post(client, token)
            if posted.status_code != 200:
                raise AssertionError(posted.text)
            if len(calls) != 1:
                raise AssertionError(len(calls))
            removed = _open_write(client, "DELETE", {"confirm": True, "form_token": token})
            if removed.status_code != 200 or removed.json().get("reason_code") != "review_deleted":
                raise AssertionError(removed.text)
    if len(calls) != 2:
        raise AssertionError(len(calls))
    drop = calls[-1]
    if drop["url"] != "http://127.0.0.1:3000/revalidate-reviews":
        raise AssertionError(drop["url"])
    body = drop["content"] if isinstance(drop["content"], bytes) else b""
    if secret in drop["url"] or secret.encode() in body:
        raise AssertionError("the secret left the header")
    if drop["headers"].get("x-revalidate-secret") != secret:
        raise AssertionError(sorted(drop["headers"]))
    if drop["follow"] is not False:
        raise AssertionError(drop["follow"])
    if _stored(directory, user_id) is not None:
        raise AssertionError("the review stayed")
    if directory.reviews_revalidate_n != 2:
        raise AssertionError(directory.reviews_revalidate_n)
