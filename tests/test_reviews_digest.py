# test_reviews_digest.py — hourly digest and the new-account burst hold.

"""A held review never sends its own email. The digest is at most hourly
and only when there is news. A burst of new accounts is held. An older
account stays published.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.error import URLError

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.reviews import review_visible

_SPEC = importlib.util.spec_from_file_location(
    "reviews_digest",
    ROOT / "scripts" / "reviews_digest.py",
)
assert _SPEC is not None and _SPEC.loader is not None
digest = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(digest)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
ADMIN = "admin@example.com"
ATHLETE = "runner@example.com"
OLDER_MAIL = "older@example.com"


def _cfg(n: int = 3, window: int = 60, days: int = 7):
    return digest.BurstConfig(n, window, days)


def _review(
    review_id: str,
    user_id: str,
    reason: str,
    created: datetime,
    username: str,
    body: str = "The track felt fast today.",
) -> dict:
    return {
        "id": review_id,
        "user_id": user_id,
        "username": username,
        "body": body,
        "reason_code": reason,
        "created_at": created,
        "pr_text": "",
        "email": ATHLETE,
    }


def _plan(**overrides) -> dict:
    payload = {
        "reviews": [],
        "accounts": [],
        "state": None,
        "hold_logs": [],
        "now": NOW,
        "config": _cfg(),
        "admin_email": ADMIN,
        "mail_ready": True,
        "reviews_on": True,
        "origin": "https://www.riorunning.com",
    }
    payload.update(overrides)
    return digest.plan_digest(**payload)


def _mail(plan: dict) -> dict:
    mail = plan.get("mail")
    if not isinstance(mail, dict):
        raise AssertionError(plan)
    return mail


def test_a_held_review_never_sends_its_own_email() -> None:
    """Held reviews share one admin digest. The athlete is not a recipient."""
    held_a = _review("held-a", "user-held-a", "held_medical", NOW - timedelta(minutes=20), "helda")
    held_b = _review("held-b", "user-held-b", "link", NOW - timedelta(minutes=10), "heldb")
    plan = _plan(reviews=[held_a, held_b])
    mail = _mail(plan)
    sent = [mail]
    if len(sent) != 1 or mail["to"] != ADMIN:
        raise AssertionError(mail)
    if mail["to"] == ATHLETE or ATHLETE in mail["text"] or OLDER_MAIL in mail["text"]:
        raise AssertionError(mail["text"])
    if "user-held-a" in mail["text"] or "user-held-b" in mail["text"]:
        raise AssertionError("the account id was copied into the message")
    if "helda" not in mail["text"] or "heldb" not in mail["text"]:
        raise AssertionError(mail["text"])
    if not mail["text"].startswith("Held reviews: 2"):
        raise AssertionError(mail["text"])
    if plan["holds"]:
        raise AssertionError(plan["holds"])
    for banned in ("score", "probability", "readiness"):
        if banned in plan or banned in mail:
            raise AssertionError(banned)
    waiting = _plan(
        reviews=[
            held_a,
            held_b,
            _review("held-c", "user-held-c", "fake", NOW + timedelta(minutes=5), "heldc"),
        ],
        state=plan["state"],
        now=NOW + timedelta(minutes=30),
    )
    if waiting["reason_code"] != digest.DIGEST_WAIT or waiting["mail"] is not None:
        raise AssertionError(waiting)
    if review_visible("held_burst") or review_visible("held_medical"):
        raise AssertionError("a held review was public")


def test_digest_goes_out_at_most_hourly_and_only_when_there_is_news() -> None:
    quiet = _plan(
        reviews=[_review("pub-1", "user-old", "published", NOW - timedelta(minutes=5), "olderlane")],
        accounts=[{"id": "user-old", "created_at": NOW - timedelta(days=40)}],
    )
    if quiet["reason_code"] != digest.DIGEST_QUIET or quiet["mail"] is not None:
        raise AssertionError(quiet)
    first = _plan(reviews=[_review("held-a", "user-held-a", "held_medical", NOW - timedelta(minutes=15), "helda")])
    if first["reason_code"] != digest.DIGEST_SENT or first["state"] is None:
        raise AssertionError(first)
    if "helda" not in _mail(first)["text"]:
        raise AssertionError(first)
    early = _plan(
        reviews=[
            _review("held-a", "user-held-a", "held_medical", NOW - timedelta(minutes=15), "helda"),
            _review("held-b", "user-held-b", "fake", NOW + timedelta(minutes=20), "heldb"),
        ],
        state=first["state"],
        now=NOW + timedelta(minutes=30),
    )
    if early["reason_code"] != digest.DIGEST_WAIT or early["mail"] is not None or early["state"] is not None:
        raise AssertionError(early)
    later = _plan(
        reviews=[
            _review("held-a", "user-held-a", "held_medical", NOW - timedelta(minutes=15), "helda"),
            _review("held-b", "user-held-b", "fake", NOW + timedelta(minutes=20), "heldb"),
        ],
        state=first["state"],
        now=NOW + timedelta(hours=1),
    )
    if later["reason_code"] != digest.DIGEST_SENT:
        raise AssertionError(later)
    text = _mail(later)["text"]
    if "heldb" not in text or "helda" in text:
        raise AssertionError(text)
    if not text.startswith("Held reviews: 1"):
        raise AssertionError(text)
    again = _plan(
        reviews=[_review("held-b", "user-held-b", "fake", NOW + timedelta(minutes=20), "heldb")],
        state=later["state"],
        now=NOW + timedelta(hours=2),
    )
    if again["reason_code"] != digest.DIGEST_QUIET or again["mail"] is not None:
        raise AssertionError(again)
    off = _plan(
        reviews=[_review("held-a", "user-held-a", "held_medical", NOW, "helda")],
        reviews_on=False,
    )
    if off["reason_code"] != digest.DIGEST_OFF or off["mail"] is not None or off["holds"]:
        raise AssertionError(off)


def test_a_burst_of_new_accounts_is_held_while_older_accounts_still_publish() -> None:
    """Three new accounts inside the window are held. Older accounts stay published."""
    new_accounts = []
    reviews = []
    for index, name in enumerate(("newone", "newtwo", "newthree")):
        user_id = "user-new-%s" % index
        new_accounts.append({"id": user_id, "created_at": NOW - timedelta(minutes=10), "email": ATHLETE})
        reviews.append(
            _review("burst-%s" % index, user_id, "published", NOW - timedelta(minutes=5), name, "A good season.")
        )
    recent_new = {"id": "user-two-day", "created_at": NOW - timedelta(days=2), "email": ATHLETE}
    reviews.append(_review("two-day", "user-two-day", "published", NOW - timedelta(days=1), "twoday", "Still new."))
    older = {"id": "user-old", "created_at": NOW - timedelta(days=30), "email": OLDER_MAIL}
    reviews.append(_review("older", "user-old", "published", NOW - timedelta(minutes=4), "olderlane", "A long season."))
    plan = _plan(reviews=reviews, accounts=[*new_accounts, recent_new, older])
    if plan["reason_code"] != digest.DIGEST_SENT:
        raise AssertionError(plan)
    if sorted(plan["holds"]) != ["burst-0", "burst-1", "burst-2"]:
        raise AssertionError(plan["holds"])
    text = _mail(plan)["text"]
    for name in ("newone", "newtwo", "newthree"):
        if name not in text or "held_burst" not in text:
            raise AssertionError(text)
    if "olderlane" in text or "twoday" in text:
        raise AssertionError(text)
    if ATHLETE in text or OLDER_MAIL in text or "user-new-0" in text or "user-old" in text:
        raise AssertionError(text)
    if not text.startswith("Held reviews: 3"):
        raise AssertionError(text)
    short = _plan(
        reviews=reviews[:2] + reviews[3:],
        accounts=new_accounts[:2] + [recent_new, older],
    )
    if short["holds"] or short["reason_code"] != digest.DIGEST_QUIET or short["mail"] is not None:
        raise AssertionError(short)
    wide = _plan(
        reviews=[
            _review("day-0", "user-day-0", "published", NOW - timedelta(hours=2), "dayzero"),
            _review("day-1", "user-day-1", "published", NOW - timedelta(hours=2), "dayone"),
            _review("day-2", "user-day-2", "published", NOW - timedelta(hours=2), "daytwo"),
            _review("edge", "user-edge", "published", NOW - timedelta(hours=3), "edgeacct"),
            _review("ten", "user-ten", "published", NOW - timedelta(hours=3), "tenacct"),
        ],
        accounts=[
            {"id": "user-day-0", "created_at": NOW - timedelta(days=1)},
            {"id": "user-day-1", "created_at": NOW - timedelta(days=1)},
            {"id": "user-day-2", "created_at": NOW - timedelta(days=1)},
            {"id": "user-edge", "created_at": NOW - timedelta(days=7)},
            {"id": "user-ten", "created_at": NOW - timedelta(days=10)},
        ],
        config=_cfg(n=3, window=20 * 24 * 60, days=7),
    )
    if sorted(wide["holds"]) != ["day-0", "day-1", "day-2"]:
        raise AssertionError(wide["holds"])
    closed = _plan(reviews=reviews, accounts=[*new_accounts, recent_new, older], reviews_on=False)
    if closed["reason_code"] != digest.DIGEST_OFF or closed["holds"]:
        raise AssertionError(closed)
    unconfigured = _plan(reviews=reviews, accounts=[*new_accounts, recent_new, older], mail_ready=False)
    if unconfigured["reason_code"] != digest.DIGEST_UNCONFIGURED or unconfigured["mail"] is not None:
        raise AssertionError(unconfigured)
    if sorted(unconfigured["holds"]) != ["burst-0", "burst-1", "burst-2"]:
        raise AssertionError(unconfigured["holds"])


def test_a_hold_from_the_quiet_hour_is_in_the_next_digest() -> None:
    state = {
        "last_review_id": "held-old",
        "last_created_at": NOW - timedelta(hours=3),
        "updated_at": NOW - timedelta(hours=2),
    }
    plan = _plan(
        reviews=[_review("burst-old", "user-new", "held_burst", NOW - timedelta(hours=4), "burstold")],
        state=state,
        hold_logs=[{"review_id": "burst-old", "created_at": NOW - timedelta(minutes=30)}],
    )
    if plan["reason_code"] != digest.DIGEST_SENT or "burstold" not in _mail(plan)["text"]:
        raise AssertionError(plan)


def test_burst_settings_default_when_unset_or_invalid() -> None:
    defaults = digest.load_config({})
    if (defaults.burst_n, defaults.burst_window_min, defaults.new_account_days) != (5, 60, 7):
        raise AssertionError((defaults.burst_n, defaults.burst_window_min, defaults.new_account_days))
    invalid = digest.load_config({digest.ENV_BURST_N: "0", digest.ENV_BURST_WINDOW_MIN: "nope", digest.ENV_NEW_ACCOUNT_DAYS: ""})
    if (invalid.burst_n, invalid.burst_window_min, invalid.new_account_days) != (5, 60, 7):
        raise AssertionError((invalid.burst_n, invalid.burst_window_min, invalid.new_account_days))
    chosen = digest.load_config({digest.ENV_BURST_N: "4", digest.ENV_BURST_WINDOW_MIN: "15", digest.ENV_NEW_ACCOUNT_DAYS: "2"})
    if (chosen.burst_n, chosen.burst_window_min, chosen.new_account_days) != (4, 15, 2):
        raise AssertionError((chosen.burst_n, chosen.burst_window_min, chosen.new_account_days))


def test_assemble_keeps_email_off_the_rows() -> None:
    reviews, accounts = digest.assemble(
        [
            {
                "id": "11111111-1111-4111-8111-111111111111",
                "user_id": "22222222-2222-4222-8222-222222222222",
                "body": "A good season.",
                "reason_code": "published",
                "created_at": "2026-12-05T11:00:00+00:00",
                "pr_text": "2:05.0",
                "email": ATHLETE,
            }
        ],
        [
            {
                "id": "22222222-2222-4222-8222-222222222222",
                "created_at": "2026-12-01T00:00:00+00:00",
                "email": ATHLETE,
                "display_name": "Ada Runner",
            }
        ],
        [{"user_id": "22222222-2222-4222-8222-222222222222", "username": "ada"}],
    )
    packed = json.dumps({"reviews": reviews, "accounts": accounts}, default=str)
    if ATHLETE in packed or "Ada Runner" in packed:
        raise AssertionError(packed)
    if reviews[0]["username"] != "ada" or accounts[0].keys() != {"id", "created_at"}:
        raise AssertionError((reviews, accounts))
    if "email" in digest.SELECT_ACCOUNTS or "email" in digest.SELECT_REVIEWS or "email" in digest.SELECT_USERNAMES:
        raise AssertionError("the digest read includes email")


def test_apply_sends_one_message_and_logs_the_hold_without_a_body() -> None:
    review_id = "33333333-3333-4333-8333-333333333333"
    other_id = "44444444-4444-4444-8444-444444444444"
    sent = []
    client = _Client()
    plan = {
        "holds": [review_id, other_id],
        "mail": {"to": ADMIN, "subject": "RIO review digest", "text": "Held reviews: 2\n"},
        "state": {
            "last_review_id": other_id,
            "last_created_at": NOW,
            "updated_at": NOW,
        },
    }
    digest.apply_plan(client, plan, sent.append)
    if len(sent) != 1 or sent[0]["to"] != ADMIN:
        raise AssertionError(sent)
    updates = [call for call in client.calls if call["table"] == "reviews"]
    logs = [call for call in client.calls if call["table"] == "review_log"]
    cursors = [call for call in client.calls if call["table"] == "review_digest_state"]
    if len(updates) != 2 or len(logs) != 2 or len(cursors) != 1:
        raise AssertionError(client.calls)
    for call in updates:
        if call["kind"] != "update" or call["payload"] != {"reason_code": "held_burst"} or "body" in call["payload"]:
            raise AssertionError(call)
    for call in logs:
        if call["kind"] != "insert" or call["payload"].get("reason_code") != "held_burst" or "body" in call["payload"]:
            raise AssertionError(call)
    if cursors[0]["kind"] != "upsert":
        raise AssertionError(cursors)

    failed = _Client()

    def boom(_mail) -> None:
        raise digest.DigestError(digest.DIGEST_UNSENT)

    try:
        digest.apply_plan(failed, plan, boom)
    except digest.DigestError as exc:
        if exc.reason_code != digest.DIGEST_UNSENT:
            raise AssertionError(exc.reason_code) from exc
    else:
        raise AssertionError("a failed send was ignored")
    if any(call["table"] == "review_digest_state" for call in failed.calls):
        raise AssertionError(failed.calls)


def test_a_failed_send_does_not_report_the_key() -> None:
    def opener(_request, timeout=0):
        del timeout
        raise URLError("down")

    try:
        digest.send_resend(
            {"to": ADMIN, "subject": "RIO review digest", "text": "Held reviews: 1\n"},
            "secret-key-value",
            opener=opener,
        )
    except digest.DigestError as exc:
        if exc.reason_code != digest.DIGEST_UNSENT or "secret-key-value" in str(exc):
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("a failed send was treated as success")


def test_migration_033_allows_held_burst_and_writes_no_rows() -> None:
    sql = (ROOT / "supabase" / "migrations" / "033_review_burst.sql").read_text(encoding="utf-8").lower()
    for needle in (
        "drop constraint if exists reviews_reason",
        "'held_burst'",
        "'published'",
        "enable row level security",
        "revoke all on table public.reviews from anon",
        "revoke all on table public.reviews from authenticated",
        "grant all on table public.reviews to service_role",
        "revoke all on table public.review_digest_state from anon",
    ):
        if needle not in sql:
            raise AssertionError(needle)
    if "insert into" in sql:
        raise AssertionError("033 writes a row")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "033_review_burst.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("the migration note is missing")
    source = (ROOT / "scripts" / "reviews_digest.py").read_text(encoding="utf-8")
    for name in ("BURST_N", "BURST_WINDOW_MIN", "NEW_ACCOUNT_DAYS", "RIO_REVIEWS_DIGEST_KEY"):
        if name not in source:
            raise AssertionError(name)
    for banned in ("openai", "anthropic", "probability", "readiness_score"):
        if banned in source:
            raise AssertionError(banned)


class _Query:
    def __init__(self, client: "_Client", name: str) -> None:
        self.client = client
        self.name = name
        self.kind = ""
        self.payload = None

    def update(self, payload: dict) -> "_Query":
        self.kind = "update"
        self.payload = payload
        return self

    def insert(self, payload: dict) -> "_Query":
        self.kind = "insert"
        self.payload = payload
        return self

    def upsert(self, payload: dict, on_conflict: str | None = None) -> "_Query":
        del on_conflict
        self.kind = "upsert"
        self.payload = payload
        return self

    def eq(self, column: str, value: object) -> "_Query":
        del column, value
        return self

    def execute(self) -> SimpleNamespace:
        self.client.calls.append({"table": self.name, "kind": self.kind, "payload": self.payload})
        return SimpleNamespace(data=[])


class _Client:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def table(self, name: str) -> _Query:
        return _Query(self, name)
