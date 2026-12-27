# test_review_limits.py — the post count, the hidden field, and the 4 second fill.

"""Limits live in the shared store. A filled hidden field or a fast post is refused.

The form token is signed from REVIEWS_FORM_SECRET in the environment.
The client address is not read. No captcha script is loaded.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.identity import Principal
from api.main import create_app
from ui.accounts import create_account, read_record, write_record
from ui.cloud_store import MemoryDirectory, SupabaseDirectory
from ui.review_limits import (
    FILL_REFUSED,
    HIDDEN_FIELD,
    HIDDEN_FIELD_LEGACY,
    HIDDEN_REFUSED,
    MIN_FILL_SECONDS,
    POSTS,
    TOKEN_TTL,
    CounterLedger,
    claim_post,
    count_from_rpc,
    fill_too_fast,
    hidden_filled,
    issued_at,
    read_posts,
    release_post,
)
from ui.reviews import form_secret, form_token_ok, issue_form_token, message_for

ORIGIN = "http://localhost:3000"
SECRET = "test-form-secret"
BODY = "Rio made the season easy to follow."
PR = "2:05.0"
USER = "00000000-0000-4000-8000-000000000009"
OTHER = "00000000-0000-4000-8000-000000000010"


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


@contextmanager
def _after(seconds: int):
    real = time.time
    with patch("time.time", lambda: real() + seconds):
        yield


def _app(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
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


def _token(client: TestClient) -> str:
    opened = client.get("/reviews/me")
    if opened.status_code != 200 or not opened.json().get("form_token"):
        raise AssertionError(opened.text)
    return opened.json()["form_token"]


def _post(client: TestClient, token: str, *, fresh: bool = False, seconds: int = 5, **extra) -> object:
    payload = {"body": BODY, "pr": PR, "form_token": token}
    payload.update(extra)
    if fresh:
        return client.post("/reviews", json=payload)
    with _after(seconds):
        return client.post("/reviews", json=payload)


def _stored(directory: MemoryDirectory, user_id: str) -> dict | None:
    bag = getattr(directory, "api_reviews", None)
    if not isinstance(bag, dict):
        return None
    found = bag.get(user_id)
    return found if isinstance(found, dict) else None


def _count(directory: MemoryDirectory, user_id: str) -> int:
    rows = getattr(directory, "api_review_counters", None)
    if not isinstance(rows, dict):
        return 0
    value = rows.get((user_id, POSTS), 0)
    return value if isinstance(value, int) else 0


def _who(email: str, seal: str, path: Path, user_id: str = USER) -> Principal:
    return Principal(
        kind="local",
        email=email,
        display_name="Ada",
        user_id=user_id,
        role="athlete",
        token=None,
        refresh=None,
        seal=seal,
        accounts_path=path,
        issued_at=1,
        sid="sid",
    )


def _hosted(store: dict, calls: list, seen: list) -> SupabaseDirectory:
    directory = SupabaseDirectory("https://example.supabase.co", "anon-key", "service-key")

    def _client(key: str):
        seen.append(key)
        return _Client(store, calls)

    directory._client = _client  # type: ignore[method-assign]
    return directory


class _Result:
    def __init__(self, data: object) -> None:
        self.data = data


class _Delete:
    def __init__(self, store: dict) -> None:
        self.store = store
        self.user_id = ""
        self.name = ""

    def eq(self, column: str, value: str) -> _Delete:
        if column == "user_id":
            self.user_id = value
        if column == "counter_name":
            self.name = value
        return self

    def execute(self) -> _Result:
        self.store.pop((self.user_id, self.name), None)
        return _Result([])


class _Table:
    def __init__(self, store: dict) -> None:
        self.store = store

    def delete(self) -> _Delete:
        return _Delete(self.store)


class _Rpc:
    def __init__(self, store: dict, params: dict, calls: list) -> None:
        self.store = store
        self.params = params
        self.calls = calls

    def execute(self) -> _Result:
        self.calls.append(dict(self.params))
        user = self.params.get("p_user_id")
        name = self.params.get("p_name")
        key = (user, name)
        nxt = int(self.store.get(key, 0)) + 1
        self.store[key] = nxt
        return _Result(nxt)


class _Client:
    def __init__(self, store: dict, calls: list) -> None:
        self.store = store
        self.calls = calls

    def rpc(self, name: str, params: dict) -> _Rpc:
        if name != "bump_counter":
            raise AssertionError(name)
        return _Rpc(self.store, params, self.calls)

    def table(self, name: str) -> _Table:
        if name != "review_counters":
            raise AssertionError(name)
        return _Table(self.store)


def test_limits_hold_across_a_restart_and_two_instances() -> None:
    """The count is in the shared map. A new object and a second caller see it."""
    shared: dict[tuple[str, str], int] = {}
    private: dict[tuple[str, str], int] = {}
    first = CounterLedger(shared)
    second = CounterLedger(shared)
    if first.bump("runner-a", POSTS) != 1:
        raise AssertionError("the first post did not count as 1")
    if second.read("runner-a", POSTS) != 1:
        raise AssertionError("the second instance missed the count")
    restarted = CounterLedger(shared)
    if restarted.read("runner-a", POSTS) != 1:
        raise AssertionError("a restart missed the count")
    if CounterLedger(private).read("runner-a", POSTS) != 0:
        raise AssertionError("a separate store inherited the count")
    if second.bump("runner-a", POSTS) != 2:
        raise AssertionError("the second post was not over the cap")
    if restarted.read("runner-a", POSTS) != 2:
        raise AssertionError("the restart lost the second count")
    if second.read("runner-b", POSTS) != 0:
        raise AssertionError("another account inherited the count")
    if first.bump("runner-a", "Posts") is not None or first.bump("runner-a", "127.0.0.1") is not None:
        raise AssertionError("a bad counter name was stored")
    if ("runner-a", "Posts") in shared or ("runner-a", "127.0.0.1") in shared:
        raise AssertionError(shared)
    restarted.clear("runner-a", POSTS)
    if second.read("runner-a", POSTS) != 0:
        raise AssertionError("the clear stayed on one instance")
    if first.bump("runner-a", POSTS) != 1:
        raise AssertionError("a cleared account could not post again")


def test_hosted_and_file_counts_survive_a_restart() -> None:
    """Supabase and the account file keep the count. The service key is the writer."""
    store: dict[tuple[str, str], int] = {}
    calls: list[dict] = []
    seen: list[str] = []
    who = Principal(
        kind="hosted",
        email="ada@example.com",
        display_name="Ada",
        user_id=USER,
        role="athlete",
        token="access-token",
        refresh=None,
        seal=None,
        accounts_path=None,
        issued_at=1,
        sid="sid",
    )
    one = _hosted(store, calls, seen)
    if claim_post(who, one) != 1:
        raise AssertionError("the hosted count did not start at 1")
    restarted = _hosted(store, calls, seen)
    if store.get((USER, POSTS)) != 1:
        raise AssertionError("a new directory lost the hosted count")
    two = _hosted(store, calls, seen)
    if claim_post(who, two) != 2 or store.get((USER, POSTS)) != 2:
        raise AssertionError("the second instance did not share the cap")
    release_post(who, restarted)
    if (USER, POSTS) in store:
        raise AssertionError("release left the hosted count")
    if claim_post(who, one) != 1:
        raise AssertionError("a released account stayed capped")
    other = Principal(
        kind="hosted",
        email="bea@example.com",
        display_name="Bea",
        user_id=OTHER,
        role="athlete",
        token="access-token",
        refresh=None,
        seal=None,
        accounts_path=None,
        issued_at=1,
        sid="sid-b",
    )
    if claim_post(other, two) != 1 or store.get((USER, POSTS)) != 1:
        raise AssertionError("the other account moved this count")
    if seen != ["service-key"] * len(seen) or "access-token" in seen:
        raise AssertionError(seen)
    for params in calls:
        if set(params) != {"p_user_id", "p_name"} or params.get("p_name") != POSTS:
            raise AssertionError(params)
        if "ip" in params or "127.0.0.1" in json.dumps(params):
            raise AssertionError(params)
    for sample, expected in (
        (1, 1),
        ("2", 2),
        ([3], 3),
        ([{"bump_counter": 4}], 4),
        ({"n": 5}, 5),
        (None, None),
        (True, None),
        ("no", None),
    ):
        if count_from_rpc(sample) != expected:
            raise AssertionError((sample, count_from_rpc(sample)))

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "accounts.json"
        email, seal = create_account(path, "ada@example.com", "correct-horse", "Ada")
        write_record(path, email, seal, "rio.api.state.v1", "{\"ok\":1}")
        first = _who(email, seal, path)
        second = _who(email, seal, path)
        if claim_post(first, None) != 1:
            raise AssertionError("the file count did not start at 1")
        if read_posts(second, None) != 1:
            raise AssertionError("the second file reader missed the count")
        if read_posts(_who(email, seal, path), None) != 1:
            raise AssertionError("a restarted reader missed the file count")
        if read_record(path, email, seal, "rio.api.state.v1") != "{\"ok\":1}":
            raise AssertionError("the counter write replaced another record")
        raw = read_record(path, email, seal, "rio.api.review_counters.v1")
        if not isinstance(raw, str) or json.loads(raw) != {"posts": 1}:
            raise AssertionError(raw)
        if email in raw or "127.0.0.1" in raw or "body" in raw:
            raise AssertionError(raw)
        if claim_post(second, None) != 2:
            raise AssertionError("the file cap did not hold")
        release_post(first, None)
        if read_posts(second, None) != 0:
            raise AssertionError("the file count survived a clear")
        if claim_post(_who(email, seal, path), None) != 1:
            raise AssertionError("a cleared file account stayed capped")
        _email_b, seal_b = create_account(path, "bea@example.com", "correct-horse", "Bea")
        if claim_post(_who(_email_b, seal_b, path, OTHER), None) != 1:
            raise AssertionError("the second account could not count")
        if read_posts(first, None) != 1:
            raise AssertionError("the second account changed the first count")


def test_a_filled_hidden_field_or_a_fast_post_is_refused() -> None:
    """Empty is allowed. A value, or a post under 4 seconds, stores nothing."""
    if HIDDEN_FIELD != "rio_hp_field" or HIDDEN_FIELD_LEGACY != "website" or MIN_FILL_SECONDS != 4:
        raise AssertionError((HIDDEN_FIELD, HIDDEN_FIELD_LEGACY, MIN_FILL_SECONDS))
    if hidden_filled("") or hidden_filled(None) or hidden_filled("   ".strip()):
        raise AssertionError("a blank field was treated as filled")
    if not hidden_filled("  ") or not hidden_filled("https://spam.example") or not hidden_filled(1):
        raise AssertionError("a filled field was treated as empty")
    with _env(REVIEWS_FORM_SECRET=SECRET):
        if form_secret() != SECRET:
            raise AssertionError("the form secret was not read from the environment")
        token = issue_form_token("acct", now=10_000)
        if not token or SECRET in token:
            raise AssertionError("the secret was copied into the token")
        if issued_at(token) != 10_000:
            raise AssertionError(issued_at(token))
        if fill_too_fast(token, now=10_000 + 3) is not True:
            raise AssertionError("3 seconds was accepted")
        if fill_too_fast(token, now=10_000 + 4) is not False:
            raise AssertionError("4 seconds was refused")
        if form_token_ok("acct", token, now=10_000 + 4) is not True:
            raise AssertionError("a signed token was refused at 4 seconds")
        expiry, digest = token.split(".", 1)
        forged = "%s.%s" % (int(expiry) - 10, digest)
        if form_token_ok("acct", forged, now=10_000 + 4):
            raise AssertionError("a moved expiry still verified")
        if message_for(HIDDEN_REFUSED) != "The form could not be accepted.":
            raise AssertionError(message_for(HIDDEN_REFUSED))
        if message_for(FILL_REFUSED) != "The form was sent too quickly. Wait a moment and try again.":
            raise AssertionError(message_for(FILL_REFUSED))
    with _env(REVIEWS_FORM_SECRET=None):
        if issue_form_token("acct") != "" or form_secret() != "":
            raise AssertionError("an unset secret still signed a token")
    source = (ROOT / "ui" / "reviews.py").read_text(encoding="utf-8")
    if 'os.environ.get(ENV_FORM_SECRET, "")' not in source:
        raise AssertionError("the form secret is not read from the environment")
    if TOKEN_TTL != 2 * 60 * 60:
        raise AssertionError(TOKEN_TTL)


def test_the_form_refuses_a_hidden_value_and_a_fast_post() -> None:
    """Two instances share the cap. The hidden field and the fill time store nothing."""
    directory = MemoryDirectory()
    first = _app(directory)
    second = _app(directory)
    with _env(REVIEWS_FORM_SECRET=SECRET):
        user_id = _sign(directory, first, "ada@example.com", "lane4")
        _use(directory, user_id)
        opened = first.get("/reviews/me")
        if opened.json().get("hidden_field") != "rio_hp_field" or "<script" in opened.text:
            raise AssertionError(opened.text)
        token = opened.json()["form_token"]
        fast = _post(first, token, fresh=True)
        if fast.status_code != 400 or fast.json().get("reason_code") != FILL_REFUSED:
            raise AssertionError(fast.text)
        if _stored(directory, user_id) is not None or _count(directory, user_id) != 0:
            raise AssertionError("a fast post stored a review")
        hidden = _post(first, token, rio_hp_field="https://spam.example")
        if hidden.status_code != 400 or hidden.json().get("reason_code") != HIDDEN_REFUSED:
            raise AssertionError(hidden.text)
        if _stored(directory, user_id) is not None or "spam.example" in repr(directory.__dict__):
            raise AssertionError("a filled hidden field stored a review")
        legacy = _post(first, token, website="https://spam.example")
        if legacy.status_code != 400 or legacy.json().get("reason_code") != HIDDEN_REFUSED:
            raise AssertionError(legacy.text)
        both = _post(first, token, fresh=True, rio_hp_field="https://spam.example")
        if both.status_code != 400 or both.json().get("reason_code") != HIDDEN_REFUSED:
            raise AssertionError(both.text)
        posted = _post(first, token, seconds=4)
        if posted.status_code != 200 or posted.json().get("reason_code") != "published":
            raise AssertionError(posted.text)
        if "<script" in posted.text or _count(directory, user_id) != 1:
            raise AssertionError(posted.text)
        stored = json.dumps(_stored(directory, user_id))
        if "spam.example" in stored or "website" in stored or "127.0.0.1" in stored:
            raise AssertionError(stored)
        if list(directory.api_review_counters) != [(user_id, POSTS)]:
            raise AssertionError(directory.api_review_counters)
        signed = second.post(
            "/auth/sign-in",
            json={"email": "ada@example.com", "password": "correct-horse"},
        )
        if signed.status_code != 200:
            raise AssertionError(signed.text)
        again = _post(second, _token(second))
        if again.status_code != 400 or again.json().get("reason_code") != "limit_refused":
            raise AssertionError(again.text)
        if _count(directory, user_id) != 1 or _stored(directory, user_id)["body"] != BODY:
            raise AssertionError("the second instance stored another review")
        restarted = _app(directory)
        if _count(directory, user_id) != 1:
            raise AssertionError("a new app reset the count")
        restarted.post(
            "/auth/sign-in",
            json={"email": "ada@example.com", "password": "correct-horse"},
        )
        directory.api_reviews.pop(user_id)
        blocked = _post(restarted, _token(restarted))
        if blocked.status_code != 400 or blocked.json().get("reason_code") != "limit_refused":
            raise AssertionError(blocked.text)
        if _stored(directory, user_id) is not None or _count(directory, user_id) != 2:
            raise AssertionError("dropping the row cleared the limit")
        blank = MemoryDirectory()
        if getattr(blank, "api_review_counters", None):
            raise AssertionError("the count was process-global")
        release_post(
            Principal(
                kind="hosted",
                email="ada@example.com",
                display_name="Ada",
                user_id=user_id,
                role="athlete",
                token=None,
                refresh=None,
                seal=None,
                accounts_path=None,
                issued_at=1,
                sid="sid",
            ),
            directory,
        )
        if _count(directory, user_id) != 0:
            raise AssertionError("release left the memory count")
        restored = _post(restarted, _token(restarted))
        if restored.status_code != 200 or _count(directory, user_id) != 1:
            raise AssertionError(restored.text)
        aged = _token(restarted)
        with _after(5):
            filled = restarted.patch(
                "/reviews",
                json={"body": "A clearer sentence about the season.", "pr": "2:01", "form_token": aged, "website": "x"},
            )
        if filled.status_code != 400 or filled.json().get("reason_code") != HIDDEN_REFUSED:
            raise AssertionError(filled.text)
        if _stored(directory, user_id)["body"] != BODY:
            raise AssertionError("a filled edit replaced the review")
        with _after(5):
            removed = restarted.request(
                "DELETE",
                "/reviews",
                json={"confirm": True, "form_token": aged, "website": "x"},
            )
        if removed.status_code != 400 or removed.json().get("reason_code") != HIDDEN_REFUSED:
            raise AssertionError(removed.text)
        if _stored(directory, user_id) is None:
            raise AssertionError("a filled delete removed the review")
        fresh_token = _token(restarted)
        rushed = restarted.request(
            "DELETE",
            "/reviews",
            json={"confirm": True, "form_token": fresh_token},
        )
        if rushed.status_code != 400 or rushed.json().get("reason_code") != FILL_REFUSED:
            raise AssertionError(rushed.text)
        if _stored(directory, user_id) is None or _count(directory, user_id) != 1:
            raise AssertionError("a fast delete removed the review")
        other = _app(directory)
        other_id = _sign(directory, other, "bea@example.com", "lane5")
        _use(directory, other_id)
        theirs = _post(other, _token(other))
        if theirs.status_code != 200 or _count(directory, other_id) != 1 or _count(directory, user_id) != 1:
            raise AssertionError(theirs.text)


def test_no_ip_and_no_third_party_script() -> None:
    """The review modules do not read an address or load a captcha script."""
    owned = (
        "ui/review_limits.py",
        "api/review_routes.py",
        "ui/reviews_store.py",
        "ui/reviews.py",
    )
    banned = (
        "x-forwarded-for",
        "x-real-ip",
        "remote_addr",
        "client.host",
        "request.client",
        "recaptcha",
        "hcaptcha",
        "turnstile",
        "<script",
        "challenges.cloudflare.com",
    )
    for relative in owned:
        text = (ROOT / relative).read_text(encoding="utf-8").lower()
        for word in banned:
            if word in text:
                raise AssertionError((relative, word))
        for banned_word in ("openai", "anthropic", "probability", "readiness"):
            if banned_word in text:
                raise AssertionError((relative, banned_word))
