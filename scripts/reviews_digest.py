# reviews_digest.py — hourly admin digest and the new-account burst hold.

"""One message for held reviews. A held review does not send its own mail.

Render runs this at minute 0. The script also waits out the rest of the
hour. It sends only when a held review is news. A burst of new accounts
is stored as held_burst. An older account's published review stays
published.

Rules only. No model call. The log stores held_burst and no body.
Email, the account id, and the private display name stay off the message.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.reviews import HELD_BURST, PUBLISHED, days_left, reviews_enabled

DIGEST_SENT = "digest_sent"
DIGEST_QUIET = "digest_quiet"
DIGEST_WAIT = "digest_wait"
DIGEST_OFF = "digest_off"
DIGEST_UNCONFIGURED = "digest_unconfigured"
DIGEST_UNSENT = "digest_unsent"
DIGEST_UNREADY = "digest_unready"

ENV_BURST_N = "BURST_N"
ENV_BURST_WINDOW_MIN = "BURST_WINDOW_MIN"
ENV_NEW_ACCOUNT_DAYS = "NEW_ACCOUNT_DAYS"
ENV_DIGEST_KEY = "RIO_REVIEWS_DIGEST_KEY"

DEFAULT_BURST_N = 5
DEFAULT_BURST_WINDOW_MIN = 60
DEFAULT_NEW_ACCOUNT_DAYS = 7
HOUR = timedelta(hours=1)
PAGE = 1000
SEND_URL = "https://api.resend.com/emails"
SENDER = "RIO <no-reply@riorunning.com>"
SUBJECT = "RIO review digest"

SELECT_REVIEWS = "id,user_id,body,reason_code,created_at,pr_text"
SELECT_ACCOUNTS = "id,created_at"
SELECT_USERNAMES = "user_id,username"
SELECT_STATE = "id,last_review_id,last_created_at,updated_at"
SELECT_LOG = "review_id,created_at,reason_code"

_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


class DigestError(Exception):
    """A digest step failed. The message is the reason code and nothing else."""

    def __init__(self, reason_code: str) -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)


class BurstConfig:
    """The three burst settings. Each one is a positive integer."""

    def __init__(self, burst_n: int, burst_window_min: int, new_account_days: int) -> None:
        self.burst_n = burst_n
        self.burst_window_min = burst_window_min
        self.new_account_days = new_account_days


def load_config(environ: Mapping[str, str] | None = None) -> BurstConfig:
    """Read the burst settings. Unset or invalid uses the defaults."""
    source = os.environ if environ is None else environ
    return BurstConfig(
        _positive(source, ENV_BURST_N, DEFAULT_BURST_N),
        _positive(source, ENV_BURST_WINDOW_MIN, DEFAULT_BURST_WINDOW_MIN),
        _positive(source, ENV_NEW_ACCOUNT_DAYS, DEFAULT_NEW_ACCOUNT_DAYS),
    )


def plan_digest(
    *,
    reviews: list[dict],
    accounts: list[dict],
    state: dict | None,
    hold_logs: list[dict],
    now: datetime,
    config: BurstConfig,
    admin_email: str,
    mail_ready: bool,
    reviews_on: bool,
    origin: str = "",
) -> dict:
    """Decide the holds and the one message.

    The result has reason_code, holds, mail, and state. mail is one
    message or None. A held review is a line in that message.
    """
    if not reviews_on:
        return _result(DIGEST_OFF)
    moment = _utc(now)
    burst = burst_account_ids(accounts, moment, config)
    planned: list[dict] = []
    holds: list[str] = []
    for review in reviews:
        row = _review_row(review)
        if row is None:
            continue
        if row["reason_code"] == PUBLISHED and row["user_id"] in burst:
            row["reason_code"] = HELD_BURST
            holds.append(row["id"])
        planned.append(row)
    news = _news(planned, holds, state, hold_logs)
    if not news:
        return _result(DIGEST_QUIET, holds)
    if not _hour_open(state, moment):
        return _result(DIGEST_WAIT, holds)
    if not mail_ready or not _email_ok(admin_email):
        return _result(DIGEST_UNCONFIGURED, holds)
    newest = news[-1]
    return _result(
        DIGEST_SENT,
        holds,
        mail={
            "to": admin_email.strip(),
            "subject": SUBJECT,
            "text": _render(news, origin, moment),
        },
        state={
            "last_review_id": newest["id"],
            "last_created_at": newest["created_at"],
            "updated_at": moment,
        },
    )


def burst_account_ids(accounts: list[dict], now: datetime, config: BurstConfig) -> set[str]:
    """Accounts in the burst, or an empty set when the count is under BURST_N.

    A counted account was created inside the window and is younger than
    NEW_ACCOUNT_DAYS. An older account is left out, so a published review
    from that account stays published.
    """
    moment = _utc(now)
    window_start = moment - timedelta(minutes=config.burst_window_min)
    age_limit = timedelta(days=config.new_account_days)
    found: list[str] = []
    for account in accounts:
        if not isinstance(account, dict):
            continue
        user_id = str(account.get("id") or "")
        created = _as_time(account.get("created_at"))
        if not user_id or created is None:
            continue
        if created > moment or created < window_start:
            continue
        if moment - created >= age_limit:
            continue
        found.append(user_id)
    unique = set(found)
    if len(unique) >= config.burst_n:
        return unique
    return set()


def assemble(
    raw_reviews: list[dict],
    raw_accounts: list[dict],
    raw_usernames: list[dict],
) -> tuple[list[dict], list[dict]]:
    """Join handles onto reviews. Email and the account id stay off the row copy.

    The account list keeps id and created_at. A handle with @ is blank.
    """
    names: dict[str, str] = {}
    for row in raw_usernames:
        if not isinstance(row, dict):
            continue
        user_id = str(row.get("user_id") or "")
        handle = row.get("username") if isinstance(row.get("username"), str) else ""
        if "@" in handle:
            handle = ""
        if user_id:
            names[user_id] = handle.strip()
    accounts: list[dict] = []
    for row in raw_accounts:
        if not isinstance(row, dict):
            continue
        user_id = str(row.get("id") or "")
        created = _parse_time(row.get("created_at"))
        if not user_id or created is None:
            continue
        accounts.append({"id": user_id, "created_at": created})
    reviews: list[dict] = []
    for row in raw_reviews:
        if not isinstance(row, dict):
            continue
        review_id = str(row.get("id") or "")
        created = _parse_time(row.get("created_at"))
        if not review_id or created is None:
            continue
        user_id = str(row.get("user_id") or "")
        body = row.get("body") if isinstance(row.get("body"), str) else ""
        pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
        reviews.append(
            {
                "id": review_id,
                "user_id": user_id,
                "username": names.get(user_id, ""),
                "body": body.strip(),
                "reason_code": str(row.get("reason_code") or ""),
                "created_at": created,
                "pr_text": pr.strip(),
            }
        )
    return reviews, accounts


def apply_plan(client, plan: dict, sender) -> None:
    """Store each hold, send the one message, then move the cursor.

    A send that fails leaves the cursor where it was. The hold log is
    how the next run still sees that review.
    """
    for review_id in plan.get("holds") or []:
        if not _uuid_ok(review_id):
            continue
        (
            client.table("reviews")
            .update({"reason_code": HELD_BURST})
            .eq("id", review_id)
            .eq("reason_code", PUBLISHED)
            .execute()
        )
        client.table("review_log").insert(
            {"review_id": review_id, "reason_code": HELD_BURST}
        ).execute()
    mail = plan.get("mail")
    if mail is not None:
        sender(mail)
    state = plan.get("state")
    if not isinstance(state, dict):
        return
    last_id = state.get("last_review_id")
    client.table("review_digest_state").upsert(
        {
            "id": "global",
            "last_review_id": last_id if _uuid_ok(last_id) else None,
            "last_created_at": _iso(state.get("last_created_at")),
        },
        on_conflict="id",
    ).execute()


def send_resend(mail: dict, key: str, opener=None) -> None:
    """POST one message. The key stays in the header and out of the error."""
    payload = json.dumps(
        {
            "from": SENDER,
            "to": [mail["to"]],
            "subject": mail["subject"],
            "text": mail["text"],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        SEND_URL,
        data=payload,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=20) as response:
            status = getattr(response, "status", None)
            if status is None:
                status = getattr(response, "code", 200)
            if int(status) >= 400:
                raise DigestError(DIGEST_UNSENT)
    except DigestError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError):
        raise DigestError(DIGEST_UNSENT) from None


def load_snapshot(client, *, now: datetime | None = None, config: BurstConfig | None = None) -> dict:
    """Read the rows the plan needs. Profiles are id and created_at."""
    moment = _utc(now or datetime.now(timezone.utc))
    settings = config or load_config()
    lookback = max(
        timedelta(days=settings.new_account_days),
        timedelta(minutes=settings.burst_window_min),
    )
    raw_reviews = _pages(client, "reviews", SELECT_REVIEWS)
    raw_accounts = _pages_since(client, "profiles", SELECT_ACCOUNTS, "created_at", moment - lookback)
    raw_names = _pages(client, "usernames", SELECT_USERNAMES)
    reviews, accounts = assemble(raw_reviews, raw_accounts, raw_names)
    state = _load_state(client)
    logs: list[dict] = []
    updated = state.get("updated_at") if isinstance(state, dict) else None
    if updated is not None:
        raw_logs = _pages_since(
            client,
            "review_log",
            SELECT_LOG,
            "created_at",
            updated,
            eqs=(("reason_code", HELD_BURST),),
        )
        for row in raw_logs:
            if not isinstance(row, dict):
                continue
            if str(row.get("reason_code") or "") != HELD_BURST:
                continue
            created = _parse_time(row.get("created_at"))
            review_id = str(row.get("review_id") or "")
            if review_id and created is not None:
                logs.append({"review_id": review_id, "created_at": created})
    return {"reviews": reviews, "accounts": accounts, "state": state, "hold_logs": logs}


def main(argv: list[str] | None = None) -> int:
    """Run one digest. Prints the reason code. Exit 1 when the send failed."""
    del argv
    if not reviews_enabled():
        print(DIGEST_OFF)
        return 0
    try:
        code = _run()
    except DigestError as exc:
        print(exc.reason_code)
        return 1 if exc.reason_code == DIGEST_UNSENT else 0
    except Exception:
        print(DIGEST_UNREADY)
        return 1
    print(code)
    return 0


def _run() -> str:
    url = os.environ.get("RIO_SUPABASE_URL", "").strip()
    service = os.environ.get("RIO_SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not service:
        return DIGEST_UNCONFIGURED
    from ui.cloud_store import supabase_client

    client = supabase_client(url, service)
    snapshot = load_snapshot(client)
    admin = os.environ.get("RIO_ADMIN_EMAIL", "")
    key = os.environ.get(ENV_DIGEST_KEY, "")
    admin_text = admin if isinstance(admin, str) else ""
    key_text = key.strip() if isinstance(key, str) else ""
    origin = os.environ.get("RIO_FRONTEND_ORIGIN", "")
    plan = plan_digest(
        reviews=snapshot["reviews"],
        accounts=snapshot["accounts"],
        state=snapshot["state"],
        hold_logs=snapshot["hold_logs"],
        now=datetime.now(timezone.utc),
        config=load_config(),
        admin_email=admin_text,
        mail_ready=bool(key_text) and _email_ok(admin_text),
        reviews_on=True,
        origin=origin if isinstance(origin, str) else "",
    )

    def sender(mail: dict) -> None:
        send_resend(mail, key_text)

    apply_plan(client, plan, sender)
    return str(plan["reason_code"])


def _news(planned: list[dict], holds: list[str], state: dict | None, hold_logs: list[dict]) -> list[dict]:
    by_id = {row["id"]: row for row in planned}
    hold_ids = set(holds)
    chosen: list[dict] = []
    seen: set[str] = set()
    for row in planned:
        if row["reason_code"] == PUBLISHED:
            continue
        if _after_cursor(row, state) or row["id"] in hold_ids:
            chosen.append(row)
            seen.add(row["id"])
    for log in hold_logs:
        if not isinstance(log, dict) or not _log_fresh(log, state):
            continue
        review_id = str(log.get("review_id") or "")
        row = by_id.get(review_id)
        if row is None or review_id in seen or row["reason_code"] == PUBLISHED:
            continue
        chosen.append(row)
        seen.add(review_id)
    chosen.sort(key=lambda row: (row["created_at"], row["id"]))
    return chosen


def _after_cursor(row: dict, state: dict | None) -> bool:
    if not isinstance(state, dict) or state.get("last_created_at") is None:
        return True
    created = row["created_at"]
    last = _as_time(state.get("last_created_at"))
    if last is None:
        return True
    if created > last:
        return True
    if created < last:
        return False
    return row["id"] > str(state.get("last_review_id") or "")


def _log_fresh(log: dict, state: dict | None) -> bool:
    if not isinstance(state, dict) or state.get("updated_at") is None:
        return False
    created = _as_time(log.get("created_at"))
    updated = _as_time(state.get("updated_at"))
    if created is None or updated is None:
        return False
    return created > updated


def _hour_open(state: dict | None, now: datetime) -> bool:
    if not isinstance(state, dict) or state.get("updated_at") is None:
        return True
    updated = _as_time(state.get("updated_at"))
    if updated is None:
        return True
    if updated > now:
        return False
    return now - updated >= HOUR


def _render(rows: list[dict], origin: str, now: datetime) -> str:
    lines = ["Held reviews: %s" % len(rows), ""]
    base = origin.strip().rstrip("/") if isinstance(origin, str) else ""
    if base.startswith("https://") or base.startswith("http://"):
        lines.append(base + "/admin/reviews")
        lines.append("")
    for row in rows:
        name = row.get("username") or "(no username)"
        lines.append(str(name))
        lines.append("reason: " + str(row.get("reason_code") or ""))
        lines.append("posted: " + row["created_at"].isoformat())
        lines.append("days left: " + str(days_left(row["created_at"], now)))
        pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
        if pr.strip() and "@" not in pr:
            lines.append("800: self-reported " + pr.strip())
        lines.append(str(row.get("body") or ""))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _review_row(review: dict) -> dict | None:
    if not isinstance(review, dict):
        return None
    review_id = str(review.get("id") or "")
    created = _as_time(review.get("created_at"))
    if not review_id or created is None:
        return None
    username = review.get("username") if isinstance(review.get("username"), str) else ""
    if "@" in username:
        username = ""
    pr = review.get("pr_text") if isinstance(review.get("pr_text"), str) else ""
    body = review.get("body") if isinstance(review.get("body"), str) else ""
    return {
        "id": review_id,
        "user_id": str(review.get("user_id") or ""),
        "username": username.strip(),
        "body": body.strip(),
        "reason_code": str(review.get("reason_code") or ""),
        "created_at": created,
        "pr_text": pr.strip(),
    }


def _result(reason: str, holds: list[str] | tuple = (), mail: dict | None = None, state: dict | None = None) -> dict:
    return {
        "reason_code": reason,
        "holds": list(holds),
        "mail": mail,
        "state": state,
    }


def _load_state(client) -> dict | None:
    found = (
        client.table("review_digest_state")
        .select(SELECT_STATE)
        .eq("id", "global")
        .limit(1)
        .execute()
    )
    rows = found.data or []
    if not rows:
        return None
    row = rows[0]
    if not isinstance(row, dict):
        return None
    return {
        "last_review_id": str(row.get("last_review_id") or "") or None,
        "last_created_at": _parse_time(row.get("last_created_at")),
        "updated_at": _parse_time(row.get("updated_at")),
    }


def _pages(client, table: str, columns: str, eqs: tuple = ()) -> list[dict]:
    return _pages_since(client, table, columns, "", None, eqs=eqs)


def _pages_since(client, table: str, columns: str, column: str, start_at, eqs: tuple = ()) -> list[dict]:
    rows: list[dict] = []
    start = 0
    while True:
        query = client.table(table).select(columns)
        for key, value in eqs:
            query = query.eq(key, value)
        if column and start_at is not None:
            query = query.gte(column, _iso(start_at))
        found = query.range(start, start + PAGE - 1).execute()
        batch = found.data or []
        for row in batch:
            if isinstance(row, dict):
                rows.append(row)
        if len(batch) < PAGE:
            return rows
        start += PAGE


def _positive(source: Mapping[str, str], name: str, default: int) -> int:
    raw = source.get(name, "")
    if not isinstance(raw, str):
        return default
    text = raw.strip()
    if not text.isdigit():
        return default
    value = int(text)
    if value < 1:
        return default
    return value


def _email_ok(value: object) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    if text.count("@") != 1 or any(mark in text for mark in (" ", "\n", "\t")):
        return False
    local, _, host = text.partition("@")
    return bool(local) and "." in host and not host.startswith(".") and not host.endswith(".")


def _uuid_ok(value: object) -> bool:
    return isinstance(value, str) and bool(_UUID.match(value))


def _as_time(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return _utc(value)
    return _parse_time(value)


def _parse_time(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return _utc(value)
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return _utc(parsed)


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _iso(moment: object) -> str | None:
    parsed = _as_time(moment)
    if parsed is None:
        return None
    return parsed.isoformat()


if __name__ == "__main__":
    raise SystemExit(main())
