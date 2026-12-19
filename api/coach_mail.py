# coach_mail.py — one admin message after a coach request is saved.

"""Notify RIO_ADMIN_EMAIL through the existing Resend sender.

The key is RIO_REVIEWS_DIGEST_KEY. A missing key or admin address skips
the send. A send failure never raises. The key is not logged.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

from ui.access import configured_admin_email

ROOT = Path(__file__).resolve().parent.parent
ADMIN_LINK = "https://www.riorunning.com/admin"
ENV_KEY = "RIO_REVIEWS_DIGEST_KEY"
SUBJECT = "RIO coach request"

_SPEC = importlib.util.spec_from_file_location(
    "rio_reviews_digest_sender",
    ROOT / "scripts" / "reviews_digest.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_DIGEST = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_DIGEST)


def mail_body(row: dict) -> str:
    name = str(row.get("full_name") or "").strip()
    team = str(row.get("team_or_club") or "").strip() or "Not given"
    goals = str(row.get("coaching_goals") or "").strip()
    email = str(row.get("email") or "").strip()
    return (
        f"Applicant name: {name}\n"
        f"Team or club: {team}\n"
        f"Coaching goals and background: {goals}\n"
        f"Applicant email: {email}\n"
        f"Admin: {ADMIN_LINK}\n"
    )


def notify_admin(row: dict, *, sender=None) -> bool:
    """Send one message. False when the send is skipped or fails."""
    key = os.environ.get(ENV_KEY, "")
    key_text = key.strip() if isinstance(key, str) else ""
    admin = configured_admin_email()
    if not key_text or admin is None:
        return False
    mail = {"to": admin, "subject": SUBJECT, "text": mail_body(row)}
    send = sender or _DIGEST.send_resend
    try:
        send(mail, key_text)
    except Exception:
        return False
    return True
