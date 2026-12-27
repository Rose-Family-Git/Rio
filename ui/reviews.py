# reviews.py — who may post, and what the text and the 800 may say.

"""One review per account. Rules only. No model call.

The clock is the LF4 parser in engines/time_parse.py. An 800 has to sit
in the pace file's range, 90 through 250 seconds. The label on that time
is self-reported. It is not a pace mark.

A write returns one reason code. The order is the list in
docs/architecture.md. This module does not write a row.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from engines.time_parse import TimeError, require_800
from ui.usernames import fold

RULE_VERSION = 1
PR_LABEL = "self-reported"
# RV8. The reply under a review uses this label. It is not the username.
REPLY_LABEL = "Reply from the owner"
# RV8. The founder's own published review shows this chip.
FOUNDER_CHIP = "Founder"

ENV_ENABLED = "REVIEWS_ENABLED"
ENV_HOLD = "REVIEWS_HOLD_MEDICAL"
ENV_FORM_SECRET = "REVIEWS_FORM_SECRET"
ENV_REVALIDATE_SECRET = "REVIEWS_REVALIDATE_SECRET"

REVIEWS_DISABLED = "reviews_disabled"
FORM_REFUSED = "form_refused"
FORM_UNCONFIGURED = "Reviews can't be posted right now. Please try again later."
EMAIL_UNCONFIRMED = "email_unconfirmed"
NOT_USED_RIO = "not_used_rio"
USERNAME_REQUIRED = "username_required"
TEXT_INVALID = "text_invalid"
LINK_REFUSED = "link_refused"
EMAIL_REFUSED = "email_refused"
PHONE_REFUSED = "phone_refused"
ABUSE_REFUSED = "abuse_refused"
PR_REFUSED = "pr_refused"
LIMIT_REFUSED = "limit_refused"
HELD_MEDICAL = "held_medical"
HELD_BURST = "held_burst"
PUBLISHED = "published"
REVIEW_MISSING = "review_missing"
CONFIRM_REQUIRED = "confirm_required"
REVIEW_DELETED = "review_deleted"
REVIEW_PUBLISHED = "review_published"
REVIEW_REMOVED_WITH_PROFILE = "review_removed_with_profile"
REVIEW_KEPT_USER_CLEARED = "review_kept_user_cleared"
KEEP_REVIEW_LABEL = "Keep my review"
KEEP_REVIEW_NOTE = (
    "Leave this unchecked and your review is deleted with the account. "
    "Check it to keep the review text. Your username and self-reported 800 are removed, "
    "and the review leaves the public page."
)
KEEP_FAILED = "The review could not be kept. The account was not deleted."
REPORT_NOTED = "report_noted"
REPORT_DUPLICATE = "report_duplicate"
REASON_REFUSED = "reason_refused"
HOLD_REFUSED = "hold_refused"
REPLY_STORED = "reply_stored"
REPLY_REFUSED = "reply_refused"
REPLY_LIMIT = "reply_limit"

# A held review shows this many days left on the stored day. The count
# does not publish or remove the row.
QUEUE_WINDOW_DAYS = 14

# One list for a hold, a report, and a removal. Written here only.
LINK = "link"
PERSONAL = "personal"
ABUSE = "abuse"
CONFIDENTIAL = "confidential"
FAKE = "fake"
MEDICAL = "medical"

REASONS = (
    LINK,
    PERSONAL,
    ABUSE,
    CONFIDENTIAL,
    FAKE,
    MEDICAL,
)

STORE_CODES = frozenset({PUBLISHED, HELD_MEDICAL})

_MESSAGES = {
    REVIEWS_DISABLED: "Not found.",
    FORM_REFUSED: "The form token is not valid.",
    "hidden_refused": "The form could not be accepted.",
    "fill_refused": "The form was sent too quickly. Wait a moment and try again.",
    EMAIL_UNCONFIRMED: "Confirm your email before you post a review.",
    NOT_USED_RIO: "Use Rio before you post a review.",
    USERNAME_REQUIRED: "Set a username before you post a review.",
    TEXT_INVALID: "Write a review from 1 to 500 characters.",
    LINK_REFUSED: "Links are not allowed in a review.",
    EMAIL_REFUSED: "Email addresses are not allowed in a review.",
    PHONE_REFUSED: "Phone numbers are not allowed in a review.",
    ABUSE_REFUSED: "That review is not allowed.",
    LIMIT_REFUSED: "You already have a review.",
    HELD_MEDICAL: "This review is held and is not on the public page.",
    HELD_BURST: "This review is held and is not on the public page.",
    PUBLISHED: "Your review is posted.",
    REVIEW_MISSING: "You do not have a review to change.",
    CONFIRM_REQUIRED: "Confirm that you want to delete this review.",
    REVIEW_DELETED: "Your review was deleted.",
    REVIEW_PUBLISHED: "The review is on the public page.",
    REPORT_NOTED: "The report was saved. The review stays as it is.",
    REPORT_DUPLICATE: "You already reported this review.",
    REASON_REFUSED: "That reason is not one of the review reasons.",
    HOLD_REFUSED: "Medical holds are off.",
    REPLY_STORED: "The reply is under that review.",
    REPLY_REFUSED: "A reply goes on a published review.",
    REPLY_LIMIT: "This review already has a reply.",
    LINK: "This review is held and is not on the public page.",
    PERSONAL: "This review is held and is not on the public page.",
    ABUSE: "This review is held and is not on the public page.",
    CONFIDENTIAL: "This review is held and is not on the public page.",
    FAKE: "This review is held and is not on the public page.",
    MEDICAL: "This review is held and is not on the public page.",
}

_MAX = 500
TOKEN_TTL = 2 * 60 * 60
_PURPOSE = "review-form"
_CONTAINS_AT = 4
_DATA = Path(__file__).resolve().parent.parent / "data"
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff\u2060"), None)

_EMAIL = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}", re.IGNORECASE)
_LINK = re.compile(
    r"(https?://|www\.)|(?:[a-z0-9-]+\.)+(?:com|net|org|io|co|app)\b",
    re.IGNORECASE,
)
_PHONE = re.compile(
    r"(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{3}\)?[\s.\-]*)\d{3}[\s.\-]*\d{4}\b"
)
_LONG_DIGITS = re.compile(r"\d(?:[\s.\-]*\d){6,}")

_ABUSE: tuple[tuple[str, bool], ...] | None = None
_MEDICAL: tuple[str, ...] | None = None


class ReviewDecision(NamedTuple):
    """One rule result. body and pr are set only when a row may be stored."""

    reason_code: str
    message: str
    body: str
    pr: str
    pr_seconds: str
    pr_label: str


def message_for(code: str) -> str:
    """The sentence for this code. An unknown code gets a plain refusal."""
    return _MESSAGES.get(code, "That review could not be saved.")


def reviews_enabled(raw: object | None = None) -> bool:
    """REVIEWS_ENABLED. Unset means on. 0, false, or off turn it off.

    Lawyer notes are not read. They gate nothing.
    """
    if raw is None:
        raw = os.environ.get(ENV_ENABLED)
    if not isinstance(raw, str):
        return True
    text = raw.strip().casefold()
    if not text:
        return True
    return text not in {"0", "false", "off"}


def hold_medical(raw: object | None = None) -> bool:
    """REVIEWS_HOLD_MEDICAL. Unset means off. 1, true, or on turn it on.

    Lawyer notes are not read. They gate nothing.
    """
    if raw is None:
        raw = os.environ.get(ENV_HOLD)
    if not isinstance(raw, str):
        return False
    return raw.strip().casefold() in {"1", "true", "on"}


def days_left(created_at: object, now: datetime | None = None) -> int:
    """Days still inside the 14-day queue window.

    The stored UTC day counts as day 0, so that day has 14 left. Each
    later UTC day subtracts one. The count stays at 0 once the window
    is over. An unreadable time is 0. A future time stays at 14.
    This count does not publish, remove, or write a log line.
    """
    moment = now if isinstance(now, datetime) else datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    else:
        moment = moment.astimezone(timezone.utc)
    start = _queue_day(created_at)
    if start is None:
        return 0
    elapsed = (moment.date() - start).days
    if elapsed < 0:
        elapsed = 0
    left = QUEUE_WINDOW_DAYS - elapsed
    return left if left > 0 else 0


def _queue_day(value: object):
    """The UTC calendar day of a stored time, or None when it cannot be read."""
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc).date()
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).date()


def reason_ok(code: object) -> bool:
    """True when code is one entry of REASONS."""
    return isinstance(code, str) and code in REASONS


def review_visible(reason_code: object, report_count: object = 0) -> bool:
    """True only when the row is published.

    report_count is accepted so a caller can pass a tally. The tally is
    not read. A published row stays public at any tally. Any other stored
    code stays off the public page at any tally.
    """
    del report_count
    return reason_code == PUBLISHED


def visibility_code(reason: str) -> str:
    """The code stored on the row for this hold reason.

    Medical stores held_medical, the code the write rule already uses.
    The other reasons store themselves. Each of those is off the public page.
    """
    if reason == MEDICAL:
        return HELD_MEDICAL
    return reason


def hold_for_text(
    text: object,
    stars: object = None,
    *,
    medical_on: bool = False,
    medical_words: tuple[str, ...] | None = None,
) -> str | None:
    """The first hold reason for this text, or None.

    stars is accepted so a 1-star review and a 5-star review share this
    call. The value is not read. confidential and fake are on REASONS for
    a report, a hold, and a removal. They are not inferred from the text.
    Medical is returned only when the switch is on and the medical rule matches.
    """
    del stars
    cleaned = clean_text(text)
    if cleaned is None:
        return None
    # Email before the link rule. example.com inside an address is personal.
    if _EMAIL.search(cleaned):
        return PERSONAL
    if _LINK.search(cleaned):
        return LINK
    if _PHONE.search(cleaned) or _LONG_DIGITS.search(cleaned):
        return PERSONAL
    if _abuse(cleaned):
        return ABUSE
    if medical_on and _medical(cleaned, medical_words):
        return MEDICAL
    return None


def form_secret() -> str:
    """The form secret. Empty when it is unset. The value is not logged."""
    raw = os.environ.get(ENV_FORM_SECRET, "")
    if not isinstance(raw, str):
        return ""
    return raw.strip()


def revalidate_secret() -> str:
    """The cache-drop secret. Empty when it is unset. The value is not logged."""
    raw = os.environ.get(ENV_REVALIDATE_SECRET, "")
    if not isinstance(raw, str):
        return ""
    return raw.strip()


REVALIDATE_HEADER = "x-revalidate-secret"
REVALIDATE_PATH = "/revalidate-reviews"


def revalidate_request(secret: str) -> tuple[str, str] | None:
    """The landing-cache URL and the header value.

    None when the secret is empty or RIO_FRONTEND_ORIGIN is unset, blank,
    or not a single origin. The secret is not placed in the URL.
    """
    if not isinstance(secret, str):
        return None
    header = secret.strip()
    if not header:
        return None
    raw = os.environ.get("RIO_FRONTEND_ORIGIN", "")
    if not isinstance(raw, str):
        return None
    origin = raw.strip().rstrip("/")
    if origin.startswith("https://"):
        host = origin[len("https://") :]
    elif origin.startswith("http://"):
        host = origin[len("http://") :]
    else:
        return None
    if not host or "/" in host or " " in host or "@" in host or "\\" in host:
        return None
    return origin + REVALIDATE_PATH, header


def issue_form_token(user_id: object, *, now: int | None = None) -> str:
    """A token for this account. Blank when the form secret is unset."""
    secret = form_secret()
    if not secret or not isinstance(user_id, str) or not user_id:
        return ""
    moment = int(time.time()) if now is None else int(now)
    expiry = moment + TOKEN_TTL
    return f"{expiry}.{_sign(secret, user_id, expiry)}"


def form_token_ok(user_id: object, token: object, *, now: int | None = None) -> bool:
    """True when this token was signed for this account and has not expired."""
    secret = form_secret()
    if not secret or not isinstance(user_id, str) or not user_id:
        return False
    if not isinstance(token, str) or token.count(".") != 1:
        return False
    expiry_text, digest = token.split(".", 1)
    if not expiry_text.isdigit() or not digest:
        return False
    expiry = int(expiry_text)
    moment = int(time.time()) if now is None else int(now)
    if expiry < moment or expiry > moment + TOKEN_TTL:
        return False
    expected = _sign(secret, user_id, expiry)
    return hmac.compare_digest(expected, digest)


def eligible(
    *,
    email_confirmed: bool,
    used_rio: bool,
    username: object,
    has_review: bool,
    editing: bool = False,
) -> str | None:
    """The first eligibility miss, or None when this account may write.

    Order is email, used Rio, username, then a second review. An edit
    skips the second-review check. Nothing here stores a row.
    """
    if not email_confirmed:
        return EMAIL_UNCONFIRMED
    if not used_rio:
        return NOT_USED_RIO
    if not isinstance(username, str) or not username.strip():
        return USERNAME_REQUIRED
    if has_review and not editing:
        return LIMIT_REFUSED
    return None


def clean_text(value: object) -> str | None:
    """Trimmed review text, 1 to 500 characters, or None."""
    if not isinstance(value, str):
        return None
    text = unicodedata.normalize("NFKC", value).translate(_INVISIBLE)
    text = " ".join(text.split())
    if not text or len(text) > _MAX:
        return None
    return text


def strict_text_ok(text: object) -> bool:
    """False when the text has a link, an email address, or a phone number."""
    return text_block(text) is None


def text_block(text: object) -> str | None:
    """The first text rule that matches, or None. Email, then link, then phone."""
    if not isinstance(text, str) or not text:
        return None
    if _EMAIL.search(text):
        return EMAIL_REFUSED
    if _LINK.search(text):
        return LINK_REFUSED
    if _PHONE.search(text) or _LONG_DIGITS.search(text):
        return PHONE_REFUSED
    return None


def parse_pr(value: object) -> tuple[str, str]:
    """The written 800 and its seconds, labeled self-reported by the caller.

    Reads the clock through the LF4 parser and the pace file's range.
    `1:75` is not a time. A time outside 90–250 seconds is refused.
    This does not store a mark.
    """
    reading = require_800(value, invalid_message="That is not a time.")
    return reading.text, str(reading.total)


def evaluate(
    text: object,
    pr: object,
    *,
    email_confirmed: bool,
    used_rio: bool,
    username: object,
    has_review: bool,
    editing: bool = False,
    hold_medical_on: bool = False,
    medical_words: tuple[str, ...] | None = None,
    stars: object = None,
) -> ReviewDecision:
    """The first review rule that matches. A refusal carries no text to store.

    stars is passed through to the hold rule and is not read. The same text
    at 1 star or 5 stars takes the same code.
    """
    gate = eligible(
        email_confirmed=email_confirmed,
        used_rio=used_rio,
        username=username,
        has_review=False,
        editing=True,
    )
    if gate is not None:
        return _refuse(gate)
    if editing and not has_review:
        return _refuse(REVIEW_MISSING, "You do not have a review to edit.")
    cleaned = clean_text(text)
    if cleaned is None:
        return _refuse(TEXT_INVALID)
    blocked = text_block(cleaned)
    if blocked is not None:
        return _refuse(blocked)
    if _abuse(cleaned):
        return _refuse(ABUSE_REFUSED)
    pr_text, pr_seconds = "", ""
    # A blank clock is optional. A written clock still goes through the LF4 parser.
    if isinstance(pr, str) and pr.strip():
        try:
            pr_text, pr_seconds = parse_pr(pr)
        except TimeError as exc:
            return _refuse(PR_REFUSED, str(exc))
    elif pr is not None and not isinstance(pr, str):
        return _refuse(PR_REFUSED, "That is not a time.")
    if has_review and not editing:
        return _refuse(LIMIT_REFUSED)
    if hold_for_text(
        cleaned,
        stars,
        medical_on=hold_medical_on,
        medical_words=medical_words,
    ) == MEDICAL:
        return _keep(HELD_MEDICAL, cleaned, pr_text, pr_seconds)
    return _keep(PUBLISHED, cleaned, pr_text, pr_seconds)


def evaluate_reply(text: object) -> tuple[str, str]:
    """The first reply rule. A refusal carries no text to store.

    A reply is not held. A link, an email address, a phone number, or an
    abuse-list match stores nothing. The page label is REPLY_LABEL.
    """
    cleaned = clean_text(text)
    if cleaned is None:
        return TEXT_INVALID, ""
    blocked = text_block(cleaned)
    if blocked is not None:
        return blocked, ""
    if _abuse(cleaned):
        return ABUSE_REFUSED, ""
    return REPLY_STORED, cleaned


def _refuse(code: str, message: str | None = None) -> ReviewDecision:
    return ReviewDecision(code, message or message_for(code), "", "", "", "")


def _keep(code: str, body: str, pr: str, seconds: str) -> ReviewDecision:
    label = PR_LABEL if pr else ""
    return ReviewDecision(code, message_for(code), body, pr, seconds, label)


def _sign(secret: str, user_id: str, expiry: int) -> str:
    payload = f"{_PURPOSE}.{user_id}.{expiry}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def _abuse(text: str) -> bool:
    key = fold(text)
    if not key:
        return False
    return _hits(key, _abuse_entries())


def _medical(text: str, words: tuple[str, ...] | None) -> bool:
    key = fold(text)
    if not key:
        return False
    if words is None:
        entries = _medical_entries()
    else:
        entries = tuple(fold(word) for word in words if fold(word))
    for folded in entries:
        if not folded:
            continue
        if key == folded or (len(folded) >= _CONTAINS_AT and folded in key):
            return True
    return False


def _hits(key: str, entries: tuple[tuple[str, bool], ...]) -> bool:
    for folded, exact in entries:
        if not folded:
            continue
        if key == folded:
            return True
        if exact or len(folded) < _CONTAINS_AT:
            continue
        if folded in key:
            return True
    return False


def _abuse_entries() -> tuple[tuple[str, bool], ...]:
    global _ABUSE
    if _ABUSE is None:
        _ABUSE = _load_abuse(_DATA / "username_blocklist.txt")
    return _ABUSE


def _medical_entries() -> tuple[str, ...]:
    global _MEDICAL
    if _MEDICAL is None:
        _MEDICAL = _load_plain(_DATA / "review_medical.txt")
    return _MEDICAL


def _load_abuse(path: Path) -> tuple[tuple[str, bool], ...]:
    if not path.is_file():
        return ()
    rows: list[tuple[str, bool]] = []
    abuse = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            marker = line[1:].strip().casefold()
            abuse = marker in ("category: abuse", "category:abuse")
            continue
        if not abuse:
            continue
        exact = line.startswith("=")
        text = line[1:].strip() if exact else line
        key = fold(text)
        if key:
            rows.append((key, exact))
    return tuple(rows)


def _load_plain(path: Path) -> tuple[str, ...]:
    if not path.is_file():
        return ()
    rows: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key = fold(line[1:].strip() if line.startswith("=") else line)
        if key:
            rows.append(key)
    return tuple(rows)
