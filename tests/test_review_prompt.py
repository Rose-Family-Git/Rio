# test_review_prompt.py — the card asks on the calendar, not on the session.

"""Week 1 never asks. Thirty days is the cap. Don't ask again stays off.
A finished block, season end, and the standing link are the occasions.
The same dates with a different session result take the same code.
"""

from __future__ import annotations

import inspect
import os
import re
import sys
import time
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.season import phase_lengths, season_length_weeks
from ui.cloud_store import MemoryDirectory
from ui.review_prompt import (
    PROMPT_ASK,
    PROMPT_NO_OCCASION,
    PROMPT_OPTED_OUT,
    PROMPT_RECENT,
    PROMPT_SOURCES,
    PROMPT_WEEK_ONE,
    SKEW_MINIMUM,
    calendar_for,
    next_prompt_on,
    occasion_for,
    should_prompt,
    skew_report,
)
from ui.review_prompt_store import _date_rows

ORIGIN = "http://localhost:3000"
SECRET = "test-form-secret"
START = date(2026, 1, 4)
GOAL = date(2026, 6, 21)
BODY = "Rio made the season easy to follow."
BANNED = ("score", "probability", "readiness", "readiness_score", "user_id", "email")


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


def _plan(directory: MemoryDirectory, user_id: str, *, actuals: dict, marks: dict) -> None:
    directory.plans[user_id] = [
        {
            "current_time": "2:30.0",
            "start_date": START.isoformat(),
            "goal_time": "2:10.0",
            "goal_date": GOAL.isoformat(),
            "actuals": actuals,
            "marks": marks,
            "plan": {"sessions": [{"outcome": actuals, "mark": marks}]},
        }
    ]


def _client(today: date, *, actuals: dict | None = None, marks: dict | None = None, email: str = "ada@example.com"):
    directory = MemoryDirectory()
    client = _app(directory)
    user_id = _sign(directory, client, email, "lane4")
    _plan(directory, user_id, actuals=actuals or {}, marks=marks or {})
    return directory, client, user_id, patch("ui.review_prompt_store.prompt_today", lambda *_args, **_kwargs: today)


def test_rules_ignore_how_the_session_went() -> None:
    """Two opposite sessions are the same decision. The rule text does not read them."""
    today = date(2026, 3, 1)
    fast = should_prompt(
        enabled=True,
        week=5,
        occasion="block",
        prompted_on=None,
        opted_out=False,
        today=today,
    )
    slow = should_prompt(
        enabled=True,
        week=5,
        occasion="block",
        prompted_on=None,
        opted_out=False,
        today=today,
    )
    if fast != slow or fast != (True, PROMPT_ASK):
        raise AssertionError((fast, slow))
    week_one = should_prompt(
        enabled=True,
        week=1,
        occasion="standing_link",
        prompted_on=None,
        opted_out=False,
        today=today,
    )
    if week_one != (False, PROMPT_WEEK_ONE):
        raise AssertionError(week_one)
    if START.weekday() != 6:
        raise AssertionError("the fixture start is not a Sunday")
    length = season_length_weeks(START, GOAL)
    phase1 = phase_lengths(length)[0]
    if phase1 < 1:
        raise AssertionError(phase_lengths(length))
    opening = calendar_for(start=START, goal=GOAL, today=START)
    if opening["week"] != 1 or opening["block_finished"] or opening["season_ended"]:
        raise AssertionError(opening)
    after = calendar_for(start=START, goal=GOAL, today=START + timedelta(days=7 * phase1))
    if not after["block_finished"] or after["season_ended"] or after["week"] == 1:
        raise AssertionError(after)
    ended = calendar_for(start=START, goal=GOAL, today=GOAL)
    if not ended["season_ended"]:
        raise AssertionError(ended)
    if occasion_for(season_ended=True, block_finished=True, standing_link=False) != "season_end":
        raise AssertionError("season end lost to the block")
    if occasion_for(season_ended=True, block_finished=True, standing_link=True) != "standing_link":
        raise AssertionError("the standing link lost")
    recent = should_prompt(
        enabled=True,
        week=6,
        occasion="season_end",
        prompted_on=today - timedelta(days=29),
        opted_out=False,
        today=today,
    )
    if recent != (False, PROMPT_RECENT):
        raise AssertionError(recent)
    again = should_prompt(
        enabled=True,
        week=6,
        occasion="season_end",
        prompted_on=today - timedelta(days=30),
        opted_out=False,
        today=today,
    )
    if again != (True, PROMPT_ASK) or next_prompt_on(today - timedelta(days=30)) != today:
        raise AssertionError(again)
    opted = should_prompt(
        enabled=True,
        week=8,
        occasion="standing_link",
        prompted_on=today - timedelta(days=40),
        opted_out=True,
        today=today,
    )
    if opted != (False, PROMPT_OPTED_OUT):
        raise AssertionError(opted)
    short = calendar_for(start=START, goal=date(2026, 1, 10), today=date(2026, 1, 10))
    if short["week"] != 1 or not short["season_ended"]:
        raise AssertionError(short)
    if should_prompt(
        enabled=True,
        week=short["week"],
        occasion=occasion_for(season_ended=True, block_finished=True, standing_link=True),
        prompted_on=None,
        opted_out=False,
        today=date(2026, 1, 10),
    ) != (False, PROMPT_WEEK_ONE):
        raise AssertionError("week 1 asked at season end")
    if occasion_for(season_ended=False, block_finished=False, standing_link=False) != "":
        raise AssertionError("an empty calendar invented an occasion")
    if should_prompt(
        enabled=True,
        week=None,
        occasion="",
        prompted_on=None,
        opted_out=False,
        today=today,
    ) != (False, PROMPT_NO_OCCASION):
        raise AssertionError("no occasion asked")
    source = inspect.getsource(should_prompt) + inspect.getsource(calendar_for) + inspect.getsource(occasion_for)
    source += inspect.getsource(_date_rows)
    source = re.sub(r'""".*?"""', "", source, flags=re.S)
    for word in ("actuals", "marks", "rpe", "smashing", "not_hitting", "splits"):
        if word in source:
            raise AssertionError(word)


def test_prompt_routes_follow_the_calendar_and_not_the_session() -> None:
    after = START + timedelta(days=7 * phase_lengths(season_length_weeks(START, GOAL))[0])
    smashed = {"2026-02-01": {"outcome": "smashing", "pace": "fast"}}
    bailed = {"2026-02-01": {"outcome": "bailed", "rpe": 10, "completed": False}}
    directory, client, _user, clock = _client(after, actuals=smashed, marks={"2": "smashing"})
    with clock:
        first = client.get("/reviews/prompt")
        if first.status_code != 200:
            raise AssertionError(first.text)
        _plan(directory, _user, actuals=bailed, marks={"2": "not_hitting"})
        second = client.get("/reviews/prompt")
    if first.json() != second.json():
        raise AssertionError((first.json(), second.json()))
    body = first.json()
    if body["ask"] is not True or body["reason_code"] != PROMPT_ASK or body["source"] != "block":
        raise AssertionError(body)
    for key in BANNED:
        if key in body:
            raise AssertionError(key)
    with patch("ui.review_prompt_store.prompt_today", lambda *_args, **_kwargs: START):
        week_one = client.get("/reviews/prompt?standing=1")
    if week_one.status_code != 200 or week_one.json()["reason_code"] != PROMPT_WEEK_ONE or week_one.json()["ask"]:
        raise AssertionError(week_one.text)
    with patch("ui.review_prompt_store.prompt_today", lambda *_args, **_kwargs: after):
        shown = client.post("/reviews/prompt", json={"action": "shown"})
        if shown.status_code != 200 or shown.json()["reason_code"] != "prompt_shown" or shown.json()["source"] != "block":
            raise AssertionError(shown.text)
        again = client.post("/reviews/prompt", json={"action": "shown"})
        if again.json()["reason_code"] != "prompt_shown":
            raise AssertionError(again.text)
        quiet = client.get("/reviews/prompt")
        if quiet.json()["ask"] or quiet.json()["reason_code"] != PROMPT_RECENT:
            raise AssertionError(quiet.text)
    with patch("ui.review_prompt_store.prompt_today", lambda *_args, **_kwargs: after + timedelta(days=29)):
        held = client.get("/reviews/prompt")
    if held.json()["ask"] or held.json()["reason_code"] != PROMPT_RECENT:
        raise AssertionError(held.text)
    with patch("ui.review_prompt_store.prompt_today", lambda *_args, **_kwargs: after + timedelta(days=30)):
        later = client.get("/reviews/prompt")
    if later.json()["ask"] is not True or later.json()["source"] != "block":
        raise AssertionError(later.text)
    with patch("ui.review_prompt_store.prompt_today", lambda *_args, **_kwargs: GOAL):
        season = client.get("/reviews/prompt")
        if season.json()["source"] != "season_end" or season.json()["ask"] is not True:
            raise AssertionError(season.text)
        link = client.get("/reviews/prompt?standing=1")
        if link.json()["source"] != "standing_link" or link.json()["ask"] is not True:
            raise AssertionError(link.text)
        opted = client.post("/reviews/prompt?standing=1", json={"action": "opt_out"})
    if opted.status_code != 200 or opted.json()["reason_code"] != PROMPT_OPTED_OUT:
        raise AssertionError(opted.text)
    with patch("ui.review_prompt_store.prompt_today", lambda *_args, **_kwargs: GOAL + timedelta(days=40)):
        stayed = client.get("/reviews/prompt?standing=1")
        if stayed.json()["ask"] or stayed.json()["reason_code"] != PROMPT_OPTED_OUT:
            raise AssertionError(stayed.text)
        refused = client.post("/reviews/prompt", json={"action": "smashing"})
        if refused.status_code != 400 or refused.json().get("reason_code") != "prompt_action_refused":
            raise AssertionError(refused.text)
        banned = client.post("/reviews/prompt", json={"action": "opt_out", "score": 1})
        if banned.status_code != 400:
            raise AssertionError(banned.text)
        if client.get("/reviews/prompt").json()["reason_code"] != PROMPT_OPTED_OUT:
            raise AssertionError("a refused prompt cleared don't ask again")


def test_stars_do_not_change_the_code_and_skew_needs_thirty() -> None:
    directory = MemoryDirectory()
    client = _app(directory)
    with _env(REVIEWS_FORM_SECRET=SECRET, RIO_ADMIN_EMAIL="admin@example.com"):
        admin_app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
        admin = TestClient(admin_app, base_url="https://testserver")
        _sign(directory, client, "ada@example.com", "lane4")
        directory.plans[directory.by_email["ada@example.com"]] = [{"id": "season"}]
        _sign(directory, admin, "admin@example.com", "lane9")
        token = client.get("/reviews/me").json()["form_token"]
        real = time.time
        with patch("time.time", lambda: real() + 5):
            low = client.post("/reviews", json={"body": BODY, "pr": "", "form_token": token, "stars": 1, "source": "block"})
        if low.status_code != 200 or low.json()["reason_code"] != "published":
            raise AssertionError(low.text)
        if low.json()["review"].get("stars") != 1 or "source" in low.json()["review"]:
            raise AssertionError(low.json()["review"])
        stored = directory.api_reviews[directory.by_email["ada@example.com"]]
        if stored.get("stars") != 1 or stored.get("prompt_source") != "block":
            raise AssertionError(stored)
        mine = client.get("/reviews/me").json()["review"]
        if not isinstance(mine, dict) or mine.get("stars") != 1:
            raise AssertionError(mine)
        other = MemoryDirectory()
        other_client = _app(other)
        with _env(REVIEWS_FORM_SECRET=SECRET):
            _sign(other, other_client, "bea@example.com", "lane5")
            other.plans[other.by_email["bea@example.com"]] = [{"id": "season"}]
            other_token = other_client.get("/reviews/me").json()["form_token"]
            with patch("time.time", lambda: real() + 5):
                high = other_client.post(
                    "/reviews",
                    json={"body": BODY, "pr": "", "form_token": other_token, "stars": 5, "source": "block"},
                )
        if high.json()["reason_code"] != low.json()["reason_code"]:
            raise AssertionError((low.json(), high.json()))
        listed = client.get("/reviews")
        if listed.status_code != 200:
            raise AssertionError(listed.text)
        for item in listed.json()["reviews"]:
            if item.get("stars") not in (1, 5) or "prompt_source" in item or "body" not in item:
                raise AssertionError(item)
        rows = []
        for index in range(SKEW_MINIMUM - 1):
            rows.append({"prompt_source": "block", "stars": 5, "body": f"hidden {index}"})
        for index in range(SKEW_MINIMUM):
            rows.append({"prompt_source": "season_end", "stars": 1 if index == 0 else 4, "email": "a@example.com"})
        rows.append({"prompt_source": "standing_link", "stars": 9, "body": "not a star"})
        report = skew_report(rows)
        by_source = {item["source"]: item for item in report["sources"]}
        if list(by_source) != list(PROMPT_SOURCES):
            raise AssertionError(report)
        if by_source["block"]["count"] != SKEW_MINIMUM - 1 or by_source["block"]["shown"] or "stars" in by_source["block"]:
            raise AssertionError(by_source["block"])
        season = by_source["season_end"]
        if season["count"] != SKEW_MINIMUM or season["shown"] is not True:
            raise AssertionError(season)
        if season["stars"]["1"] != 1 or season["stars"]["4"] != SKEW_MINIMUM - 1:
            raise AssertionError(season)
        if by_source["standing_link"]["count"] != 0 or by_source["standing_link"]["shown"]:
            raise AssertionError(by_source["standing_link"])
        directory.api_reviews = {str(index): row for index, row in enumerate(rows)}
        denied = client.get("/admin/reviews/skew")
        if denied.status_code != 403:
            raise AssertionError(denied.text)
        opened = admin.get("/admin/reviews/skew")
        if opened.status_code != 200 or opened.json()["reason_code"] != "prompt_skew":
            raise AssertionError(opened.text)
        text = opened.text
        for leaked in ("hidden", "a@example.com", "not a star", "user_id"):
            if leaked in text:
                raise AssertionError(leaked)
        if opened.json()["sources"][0]["shown"] or "stars" not in opened.json()["sources"][1]:
            raise AssertionError(opened.json())
    stranger = _app(MemoryDirectory())
    if stranger.get("/reviews/prompt").status_code != 401:
        raise AssertionError(stranger.get("/reviews/prompt").text)
    with _env(REVIEWS_ENABLED="off"):
        closed = _app(directory)
        missing = closed.get("/reviews/prompt")
        if missing.status_code != 404 or missing.json().get("reason_code") != "reviews_disabled":
            raise AssertionError(missing.text)


def test_migration_038_locks_the_new_columns_and_writes_no_rows() -> None:
    sql = (ROOT / "supabase" / "migrations" / "038_review_prompt.sql").read_text(encoding="utf-8").lower()
    for needle in (
        "add column if not exists stars",
        "add column if not exists prompt_source",
        "add column if not exists source",
        "stars between 1 and 5",
        "season_end",
        "standing_link",
        "enable row level security",
        "revoke all on table public.reviews from anon",
        "revoke all on table public.reviews from authenticated",
        "revoke all on table public.review_prompt_state from anon",
        "grant all on table public.reviews to service_role",
        "grant all on table public.review_prompt_state to service_role",
    ):
        if needle not in sql:
            raise AssertionError(needle)
    if "insert into" in sql:
        raise AssertionError("038 writes a row")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "038_review_prompt.sql" not in readme or "037_review_replies.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("the migration note is missing")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if 38 not in numbers or 4 in numbers or numbers != sorted(set(numbers)):
        raise AssertionError(names)
