# weekly_email.py — opt-in flag and signed one-click unsubscribe. Rules only.

"""HMAC links turn weekly email off without a session.

The secret is RIO_WEEKLY_EMAIL_SECRET. It never leaves the environment.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from html import escape

from api.errors import ApiError

SECRET_NAME = "RIO_WEEKLY_EMAIL_SECRET"
_PURPOSE = "weekly-email-unsub"


def secret() -> str:
    return os.environ.get(SECRET_NAME, "").strip()


def configured() -> bool:
    return bool(secret())


def sign(user_id: object) -> str:
    """Hex digest bound to this athlete. Blank when the secret is missing."""
    if not isinstance(user_id, str) or not user_id or not configured():
        return ""
    key = secret().encode("utf-8")
    return hmac.new(key, f"{_PURPOSE}:{user_id}".encode("utf-8"), hashlib.sha256).hexdigest()


def signature_ok(user_id: object, digest: object) -> bool:
    if not isinstance(user_id, str) or not user_id:
        return False
    if not isinstance(digest, str) or not digest:
        return False
    expected = sign(user_id)
    if not expected:
        return False
    return hmac.compare_digest(expected, digest)


def unsubscribe_path(user_id: str, digest: str | None = None) -> str:
    """Frontend path. The Next page calls the API with the same query."""
    token = digest if isinstance(digest, str) and digest else sign(user_id)
    if not token:
        return ""
    return f"/unsubscribe?u={user_id}&s={token}"


def clear_weekly_email(directory, user_id: str) -> None:
    """Set weekly_email false. A missing row is still success after a valid signature."""
    if hasattr(directory, "users"):
        user = directory.users.get(user_id)
        if isinstance(user, dict):
            user["weekly_email"] = False
        return
    service = getattr(directory, "service_key", None)
    client_fn = getattr(directory, "_client", None)
    if not isinstance(service, str) or not service or not callable(client_fn):
        raise ApiError(503, "Weekly email is not available.")
    try:
        client_fn(service).table("profiles").update({"weekly_email": False}).eq("id", user_id).execute()
    except Exception as exc:
        raise ApiError(400, "This unsubscribe link could not be used.") from exc


def apply_unsubscribe(directory, user_id: object, digest: object) -> dict:
    if not configured():
        raise ApiError(503, "Weekly email is not available.")
    if not signature_ok(user_id, digest):
        raise ApiError(400, "This unsubscribe link is not valid.")
    clear_weekly_email(directory, str(user_id))
    return {"ok": True, "weekly_email": False}


def result_html(ok: bool, message: str) -> str:
    title = "Unsubscribed" if ok else "Unsubscribe"
    body = escape(message)
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{title} · RIO</title></head><body>"
        f"<main><h1>{title}</h1><p>{body}</p></main></body></html>"
    )
