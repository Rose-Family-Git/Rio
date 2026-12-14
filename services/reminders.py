# reminders.py — one optional season reminder. Rules only. No model.

"""A name and an email, with no account id.

RIO_SEASON_REMINDER unset means nothing is sent. The confirm message is
the only mail before the confirm click. The season reminder goes once
after that click, and the row is deleted. Unsubscribe is one click and
deletes the row. An email address is never logged.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote

ENV_FLAG = "RIO_SEASON_REMINDER"
ENV_KEY = "RIO_SEASON_REMINDER_KEY"

OFF = "season_reminder_off"
REFUSED = "season_reminder_refused"
PENDING = "season_reminder_pending"
UNCONFIGURED = "season_reminder_unconfigured"
CONFIRMED = "season_reminder_confirmed"
UNSUBSCRIBED = "season_reminder_unsubscribed"
MISSING = "season_reminder_missing"
QUIET = "season_reminder_quiet"
SENT = "season_reminder_sent"
UNSENT = "season_reminder_unsent"
UNREADY = "season_reminder_unready"

TEXT_CONFIRMED = "You will get one season reminder."
TEXT_CONFIRM_INVALID = "This confirm link is not valid."
TEXT_UNSUBSCRIBED = "You will not get a season reminder."
TEXT_UNSUBSCRIBE_INVALID = "This unsubscribe link is not valid."
TEXT_UNAVAILABLE = "Season reminder is not available."
TEXT_REFUSED = "Enter a name and an email address."
TITLE_CONFIRMED = "Confirmed"
TITLE_CONFIRM = "Confirm"
TITLE_UNSUBSCRIBED = "Unsubscribed"
TITLE_UNSUBSCRIBE = "Unsubscribe"
TITLE_UNAVAILABLE = "Season reminder"
CONFIRM_SUBJECT = "Confirm your RIO season reminder"
REMINDER_SUBJECT = "Your RIO season reminder"
CONFIRM_LEAD = "Confirm this address to get one season reminder."
CONFIRM_WAIT = "Nothing is sent until you confirm."
REMINDER_HEADING = "Your season reminder"
REMINDER_LINE = "this is your one season reminder."
REMINDER_ONCE = "RIO sends this once. The address is removed after this message."
LINK_CONFIRM = "Confirm"
LINK_UNSUBSCRIBE = "Unsubscribe"

TABLE = "season_reminders"
COLUMNS = "token_hash,name,email,confirmed_at,sent_at"
PAGE = 1000
SEND_URL = "https://api.resend.com/emails"
SENDER = "RIO <no-reply@riorunning.com>"
ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "docs" / "email" / "season-reminder.html"

_ON = frozenset({"1", "true", "yes", "on"})
_BANNED = ("score", "probability", "readiness", "grade")
_TOKEN_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")
_FIELDS = ("token_hash", "name", "email", "confirmed_at", "sent_at")


class ReminderError(Exception):
    """A reminder step failed. The message is the reason code and nothing else."""

    def __init__(self, reason_code: str) -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)


def reminder_enabled(environ: dict | None = None) -> bool:
    """True only when the flag is 1, true, yes, or on. Unset is off."""
    source = os.environ if environ is None else environ
    raw = source.get(ENV_FLAG, "")
    if not isinstance(raw, str):
        return False
    return raw.strip().lower() in _ON


def reminder_key(environ: dict | None = None) -> str:
    """The Resend key, stripped. Empty means the job must not call Resend."""
    source = os.environ if environ is None else environ
    raw = source.get(ENV_KEY, "")
    if not isinstance(raw, str):
        return ""
    return raw.strip()


def hash_token(token: str) -> str:
    """SHA-256 hex of the raw token. The raw token is not stored."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def clean_name(value: object) -> str | None:
    """One line, 1 to 80 characters. No address, no markup, no banned word."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or len(text) > 80:
        return None
    if any(ord(char) < 32 for char in text):
        return None
    if any(mark in text for mark in ("<", ">", "@")):
        return None
    if _has_banned(text):
        return None
    return text


def clean_email(value: object) -> str | None:
    """Lowercase address, or None. The value is not logged."""
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if not _email_ok(text) or len(text) > 254:
        return None
    return text


def request_reminder(store, *, name: object, email: object, origin: object, key: object, opener) -> str:
    """Store one row and send the confirm message.

    A second request for the same address writes nothing and sends nothing.
    An empty key or a bad origin stores nothing and does not call Resend.
    The season reminder is not sent here.
    """
    cleaned_name = clean_name(name)
    cleaned_email = clean_email(email)
    if cleaned_name is None or cleaned_email is None:
        raise ReminderError(REFUSED)
    key_text = key.strip() if isinstance(key, str) else ""
    if not key_text or opener is None or not origin_ok(origin):
        return UNCONFIGURED
    if store.find_email(cleaned_email) is not None:
        return PENDING
    token = new_token()
    token_hash = hash_token(token)
    row = {
        "token_hash": token_hash,
        "name": cleaned_name,
        "email": cleaned_email,
        "confirmed_at": None,
        "sent_at": None,
    }
    if not store.insert(row):
        return PENDING
    mail = confirm_mail(cleaned_email, origin, token)
    if mail is None or _mail_banned(mail) or _body_has_address(mail, cleaned_email):
        store.delete(token_hash)
        raise ReminderError(UNREADY)
    try:
        post_resend(mail, key_text, opener)
    except ReminderError:
        store.delete(token_hash)
        raise
    return PENDING


def confirm_token(store, token: object) -> str:
    """Set confirmed_at once. This click sends nothing."""
    digest = _digest(token)
    if digest is None:
        return MISSING
    when = datetime.now(timezone.utc).isoformat()
    if not store.confirm(digest, when):
        return MISSING
    return CONFIRMED


def unsubscribe_token(store, token: object) -> str:
    """Delete the row. This click sends nothing."""
    digest = _digest(token)
    if digest is None:
        return MISSING
    if not store.delete(digest):
        return MISSING
    return UNSUBSCRIBED


def deliver_due(store, *, key: object, origin: object, opener) -> str:
    """Send the season reminder once for each confirmed row, then delete it.

    A row that already has sent_at is deleted and not sent again.
    An unconfirmed row is left alone. A failed send leaves that row.
    """
    key_text = key.strip() if isinstance(key, str) else ""
    if not key_text or opener is None or not origin_ok(origin):
        return UNCONFIGURED
    for row in store.all_rows():
        if _sent(row):
            store.delete(str(row.get("token_hash") or ""))
    due = [row for row in store.all_rows() if _confirmed(row) and not _sent(row)]
    due.sort(key=lambda item: str(item.get("token_hash") or ""))
    if not due:
        return QUIET
    sent = 0
    for row in due:
        if _send_one(store, row, key_text, str(origin), opener):
            sent += 1
    return SENT if sent else QUIET


def confirm_mail(email: str, origin: object, token: str) -> dict | None:
    """The double opt-in message. The season reminder is a different subject."""
    confirm_url = reminder_link(origin, "confirm", token)
    unsub_url = reminder_link(origin, "unsubscribe", token)
    if not confirm_url or not unsub_url:
        return None
    text = f"{CONFIRM_LEAD}\n{CONFIRM_WAIT}\n{confirm_url}\n\n{LINK_UNSUBSCRIBE}\n{unsub_url}\n"
    html = (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{escape(CONFIRM_SUBJECT)}</title></head><body>"
        f"<p>{escape(CONFIRM_LEAD)}</p>"
        f"<p>{escape(CONFIRM_WAIT)}</p>"
        f"<p><a href=\"{escape(confirm_url, quote=True)}\">{escape(LINK_CONFIRM)}</a></p>"
        f"<p><a href=\"{escape(unsub_url, quote=True)}\">{escape(LINK_UNSUBSCRIBE)}</a></p>"
        "</body></html>"
    )
    return {
        "to": email,
        "subject": CONFIRM_SUBJECT,
        "html": html,
        "text": text,
        "headers": _unsub_headers(unsub_url),
    }


def reminder_mail(name: str, email: str, origin: object, token: str) -> dict | None:
    """The one season reminder. The address stays out of the body."""
    unsub_url = reminder_link(origin, "unsubscribe", token)
    template = _template()
    if not unsub_url or not template or "{{NAME}}" not in template or "{{UNSUBSCRIBE_BLOCK}}" not in template:
        return None
    html = template.replace("{{NAME}}", escape(name)).replace("{{UNSUBSCRIBE_BLOCK}}", _unsub_html(unsub_url))
    if "{{" in html:
        return None
    text = (
        f"{REMINDER_HEADING}\n"
        f"{name}, {REMINDER_LINE}\n"
        f"{REMINDER_ONCE}\n\n"
        f"{LINK_UNSUBSCRIBE}\n"
        f"{unsub_url}\n"
    )
    return {
        "to": email,
        "subject": REMINDER_SUBJECT,
        "html": html,
        "text": text,
        "headers": _unsub_headers(unsub_url),
    }


def post_resend(mail: dict, key: str, opener) -> None:
    """POST one message. The key stays in the header. Errors carry no address."""
    payload: dict = {
        "from": SENDER,
        "to": [mail["to"]],
        "subject": mail["subject"],
        "html": mail["html"],
        "text": mail["text"],
    }
    headers = mail.get("headers")
    if isinstance(headers, dict) and headers:
        payload["headers"] = headers
    request = urllib.request.Request(
        SEND_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with opener(request, timeout=20) as response:
            status = getattr(response, "status", None)
            if status is None:
                status = getattr(response, "code", 200)
            if int(status) >= 400:
                raise ReminderError(UNSENT)
    except ReminderError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError):
        raise ReminderError(UNSENT) from None
    except Exception:
        raise ReminderError(UNSENT) from None


def reminder_link(origin: object, action: str, token: str) -> str:
    base = public_base(origin)
    if not base or action not in ("confirm", "unsubscribe") or not token:
        return ""
    return f"{base}/api/reminders/{action}?t={quote(token, safe='')}"


def origin_ok(origin: object) -> bool:
    return bool(public_base(origin))


def public_base(origin: object) -> str:
    if not isinstance(origin, str):
        return ""
    text = origin.strip().rstrip("/")
    if not text.startswith("http://") and not text.startswith("https://"):
        return ""
    if any(char in text for char in "\n\r "):
        return ""
    return text


class MemoryReminders:
    """In-memory rows for tests. The same methods as the service-role store."""

    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    def all_rows(self) -> list[dict]:
        return [_copy_row(row) for row in self.rows.values()]

    def get(self, token_hash: str) -> dict | None:
        row = self.rows.get(token_hash)
        if row is None:
            return None
        return _copy_row(row)

    def find_email(self, email: str) -> dict | None:
        for row in self.rows.values():
            if row.get("email") == email:
                return _copy_row(row)
        return None

    def insert(self, row: dict) -> bool:
        copied = _copy_row(row)
        token_hash = copied["token_hash"]
        if not token_hash or token_hash in self.rows:
            return False
        if any(item.get("email") == copied["email"] for item in self.rows.values()):
            return False
        self.rows[token_hash] = copied
        return True

    def confirm(self, token_hash: str, at: str) -> bool:
        row = self.rows.get(token_hash)
        if row is None:
            return False
        if not _confirmed(row):
            row["confirmed_at"] = at
        return True

    def delete(self, token_hash: str) -> bool:
        if token_hash not in self.rows:
            return False
        del self.rows[token_hash]
        return True

    def mark_sent(self, token_hash: str, at: str) -> bool:
        row = self.rows.get(token_hash)
        if row is None or _sent(row):
            return False
        row["sent_at"] = at
        return True

    def replace(self, old_hash: str, new_hash: str) -> bool:
        row = self.rows.get(old_hash)
        if row is None or not new_hash or new_hash == old_hash or new_hash in self.rows:
            return False
        moved = _copy_row(row)
        moved["token_hash"] = new_hash
        del self.rows[old_hash]
        self.rows[new_hash] = moved
        return True


class ServiceReminders:
    """service_role access to season_reminders. Callers do not log the rows."""

    def __init__(self, client) -> None:
        self.client = client

    def all_rows(self) -> list[dict]:
        rows: list[dict] = []
        start = 0
        while True:
            try:
                found = self._table().select(COLUMNS).range(start, start + PAGE - 1).execute()
            except Exception:
                raise ReminderError(UNREADY) from None
            batch = found.data or []
            for raw in batch:
                if isinstance(raw, dict):
                    rows.append(_copy_row(raw))
            if len(batch) < PAGE:
                return rows
            start += PAGE

    def get(self, token_hash: str) -> dict | None:
        if not token_hash:
            return None
        try:
            found = self._table().select(COLUMNS).eq("token_hash", token_hash).limit(1).execute()
        except Exception:
            raise ReminderError(UNREADY) from None
        for raw in found.data or []:
            if isinstance(raw, dict):
                return _copy_row(raw)
        return None

    def find_email(self, email: str) -> dict | None:
        if not email:
            return None
        try:
            found = self._table().select(COLUMNS).eq("email", email).limit(1).execute()
        except Exception:
            raise ReminderError(UNREADY) from None
        for raw in found.data or []:
            if isinstance(raw, dict):
                return _copy_row(raw)
        return None

    def insert(self, row: dict) -> bool:
        payload = _copy_row(row)
        try:
            self._table().insert(payload).execute()
        except Exception as exc:
            if _duplicate(exc):
                return False
            raise ReminderError(UNREADY) from None
        return True

    def confirm(self, token_hash: str, at: str) -> bool:
        row = self.get(token_hash)
        if row is None:
            return False
        if _confirmed(row):
            return True
        try:
            self._table().update({"confirmed_at": at}).eq("token_hash", token_hash).execute()
        except Exception:
            raise ReminderError(UNREADY) from None
        return True

    def delete(self, token_hash: str) -> bool:
        if not token_hash or self.get(token_hash) is None:
            return False
        try:
            self._table().delete().eq("token_hash", token_hash).execute()
        except Exception:
            raise ReminderError(UNREADY) from None
        return True

    def mark_sent(self, token_hash: str, at: str) -> bool:
        row = self.get(token_hash)
        if row is None or _sent(row):
            return False
        try:
            self._table().update({"sent_at": at}).eq("token_hash", token_hash).execute()
        except Exception:
            raise ReminderError(UNREADY) from None
        return True

    def replace(self, old_hash: str, new_hash: str) -> bool:
        row = self.get(old_hash)
        if row is None or not new_hash or new_hash == old_hash or self.get(new_hash) is not None:
            return False
        saved = _copy_row(row)
        saved["token_hash"] = old_hash
        moved = _copy_row(row)
        moved["token_hash"] = new_hash
        try:
            self._table().delete().eq("token_hash", old_hash).execute()
        except Exception:
            raise ReminderError(UNREADY) from None
        try:
            self._table().insert(moved).execute()
        except Exception:
            try:
                self._table().insert(saved).execute()
            except Exception:
                raise ReminderError(UNREADY) from None
            raise ReminderError(UNREADY) from None
        return True

    def _table(self):
        return self.client.table(TABLE)


def _send_one(store, row: dict, key: str, origin: str, opener) -> bool:
    old = str(row.get("token_hash") or "")
    name = row.get("name") if isinstance(row.get("name"), str) else ""
    email = row.get("email") if isinstance(row.get("email"), str) else ""
    if not old or not name or not _email_ok(email):
        return False
    token = new_token()
    new_hash = hash_token(token)
    if not store.replace(old, new_hash):
        return False
    mail = reminder_mail(name, email, origin, token)
    if mail is None or _mail_banned(mail) or _body_has_address(mail, email):
        store.replace(new_hash, old)
        return False
    try:
        post_resend(mail, key, opener)
    except ReminderError:
        store.replace(new_hash, old)
        raise
    when = datetime.now(timezone.utc).isoformat()
    try:
        store.mark_sent(new_hash, when)
    except ReminderError:
        store.delete(new_hash)
        raise
    store.delete(new_hash)
    return True


def _unsub_headers(url: str) -> dict[str, str]:
    return {
        "List-Unsubscribe": f"<{url}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def _unsub_html(url: str) -> str:
    href = escape(url, quote=True)
    return (
        '<p style="margin:0;font-size:14px;line-height:1.5;color:#6e6a64;">'
        f'<a href="{href}" style="color:#E25A32;">{escape(LINK_UNSUBSCRIBE)}</a></p>'
    )


def _template() -> str:
    try:
        return TEMPLATE.read_text(encoding="utf-8")
    except OSError:
        return ""


def _copy_row(raw: dict) -> dict:
    copied = {}
    for key in _FIELDS:
        copied[key] = raw.get(key)
    if not isinstance(copied["token_hash"], str):
        copied["token_hash"] = ""
    if not isinstance(copied["name"], str):
        copied["name"] = ""
    if not isinstance(copied["email"], str):
        copied["email"] = ""
    return copied


def _confirmed(row: dict) -> bool:
    return _stamp(row.get("confirmed_at"))


def _sent(row: dict) -> bool:
    return _stamp(row.get("sent_at"))


def _stamp(value: object) -> bool:
    if value is None or value is False:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


def _digest(token: object) -> str | None:
    if not isinstance(token, str):
        return None
    text = token.strip()
    if len(text) < 20 or len(text) > 200:
        return None
    if any(char not in _TOKEN_CHARS for char in text):
        return None
    return hash_token(text)


def _mail_banned(mail: dict) -> bool:
    return any(_has_banned(str(mail.get(key) or "")) for key in ("subject", "html", "text"))


def _body_has_address(mail: dict, email: str) -> bool:
    if not email:
        return False
    return email in str(mail.get("html") or "") or email in str(mail.get("text") or "")


def _has_banned(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in _BANNED)


def _email_ok(value: object) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    if text.count("@") != 1 or any(mark in text for mark in (" ", "\n", "\t")):
        return False
    local, _, host = text.partition("@")
    return bool(local) and "." in host and not host.startswith(".") and not host.endswith(".")


def _duplicate(exc: BaseException) -> bool:
    """True on a unique violation. The exception text is not read."""
    code = getattr(exc, "code", None)
    if code == "23505":
        return True
    args = getattr(exc, "args", ())
    if args and isinstance(args[0], dict) and args[0].get("code") == "23505":
        return True
    return False
