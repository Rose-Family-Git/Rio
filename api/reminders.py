# reminders.py — optional season reminder. Off is a missing path.

"""RIO_SEASON_REMINDER unset means nothing is sent and these routes are missing.

A confirm click is required before the season reminder. Unsubscribe is
one click. The pages are this process's own text. No web file.
"""

from __future__ import annotations

import urllib.request
from html import escape

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

from api.errors import ApiError
from api.insight_flow import reject_score
from services.reminders import (
    CONFIRMED,
    MISSING,
    PENDING,
    REFUSED,
    TEXT_CONFIRM_INVALID,
    TEXT_CONFIRMED,
    TEXT_REFUSED,
    TEXT_UNAVAILABLE,
    TEXT_UNSUBSCRIBE_INVALID,
    TEXT_UNSUBSCRIBED,
    TITLE_CONFIRM,
    TITLE_CONFIRMED,
    TITLE_UNAVAILABLE,
    TITLE_UNSUBSCRIBE,
    TITLE_UNSUBSCRIBED,
    UNCONFIGURED,
    UNSUBSCRIBED,
    ReminderError,
    ServiceReminders,
    confirm_token,
    reminder_enabled,
    reminder_key,
    request_reminder,
    unsubscribe_token,
)

router = APIRouter(tags=["reminders"])

_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
_SCORE_KEYS = {"score", "grade"}


def page_html(title: str, message: str) -> str:
    """One title and one sentence. The token and the address stay off the page."""
    safe_title = escape(title)
    safe_message = escape(message)
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{safe_title} · RIO</title></head><body>"
        f"<main><h1>{safe_title}</h1><p>{safe_message}</p></main></body></html>"
    )


def _missing() -> None:
    raise ApiError(404, "Not Found")


def _store(request: Request):
    override = getattr(request.app.state, "reminder_store", None)
    if override is not None:
        return override
    directory = getattr(request.app.state, "directory", None)
    service = getattr(directory, "service_key", None)
    client_fn = getattr(directory, "_client", None)
    if not isinstance(service, str) or not service.strip() or not callable(client_fn):
        return None
    try:
        client = client_fn(service.strip())
    except Exception:
        return None
    return ServiceReminders(client)


def _opener(request: Request):
    opener = getattr(request.app.state, "reminder_opener", None)
    if opener is None:
        return urllib.request.urlopen
    return opener


def _html_wanted(request: Request) -> bool:
    if request.method == "GET":
        return True
    accept = (request.headers.get("accept") or "").lower()
    return "text/html" in accept and "application/json" not in accept


def _answer(request: Request, *, title: str, message: str, status: int, reason: str):
    headers = {"Cache-Control": "no-store"}
    if _html_wanted(request):
        return HTMLResponse(page_html(title, message), status_code=status, headers=headers)
    body = {"ok": status < 400, "reason_code": reason}
    reject_score(body)
    return JSONResponse(body, status_code=status, headers=headers)


def _scored_key(value: object) -> bool:
    if isinstance(value, dict):
        if any(str(key).lower() in _SCORE_KEYS for key in value):
            return True
        return any(_scored_key(item) for item in value.values())
    if isinstance(value, list):
        return any(_scored_key(item) for item in value)
    return False


async def _subscribe(request: Request):
    try:
        payload = await request.json()
    except Exception:
        raise ApiError(400, TEXT_REFUSED, reason_code=REFUSED) from None
    if not isinstance(payload, dict):
        raise ApiError(400, TEXT_REFUSED, reason_code=REFUSED)
    reject_score(payload)
    if _scored_key(payload):
        raise ApiError(400, "A plan with a score is rejected.")
    store = _store(request)
    if store is None:
        raise ApiError(503, TEXT_UNAVAILABLE, reason_code=UNCONFIGURED)
    origin = request.app.state.settings.frontend_origin
    try:
        code = request_reminder(
            store,
            name=payload.get("name"),
            email=payload.get("email"),
            origin=origin,
            key=reminder_key(),
            opener=_opener(request),
        )
    except ReminderError as exc:
        if exc.reason_code == REFUSED:
            raise ApiError(400, TEXT_REFUSED, reason_code=REFUSED) from None
        raise ApiError(503, TEXT_UNAVAILABLE, reason_code=exc.reason_code) from None
    if code == UNCONFIGURED:
        raise ApiError(503, TEXT_UNAVAILABLE, reason_code=UNCONFIGURED)
    if code != PENDING:
        raise ApiError(503, TEXT_UNAVAILABLE, reason_code=code)
    body = {"ok": True, "reason_code": PENDING}
    reject_score(body)
    return JSONResponse(body, headers={"Cache-Control": "no-store"})


def _confirm(request: Request, token: str):
    store = _store(request)
    if store is None:
        return _answer(
            request,
            title=TITLE_UNAVAILABLE,
            message=TEXT_UNAVAILABLE,
            status=503,
            reason=UNCONFIGURED,
        )
    try:
        code = confirm_token(store, token)
    except ReminderError as exc:
        return _answer(
            request,
            title=TITLE_UNAVAILABLE,
            message=TEXT_UNAVAILABLE,
            status=503,
            reason=exc.reason_code,
        )
    if code == CONFIRMED:
        return _answer(
            request,
            title=TITLE_CONFIRMED,
            message=TEXT_CONFIRMED,
            status=200,
            reason=CONFIRMED,
        )
    return _answer(
        request,
        title=TITLE_CONFIRM,
        message=TEXT_CONFIRM_INVALID,
        status=400,
        reason=MISSING,
    )


def _unsubscribe(request: Request, token: str):
    store = _store(request)
    if store is None:
        return _answer(
            request,
            title=TITLE_UNAVAILABLE,
            message=TEXT_UNAVAILABLE,
            status=503,
            reason=UNCONFIGURED,
        )
    try:
        code = unsubscribe_token(store, token)
    except ReminderError as exc:
        return _answer(
            request,
            title=TITLE_UNAVAILABLE,
            message=TEXT_UNAVAILABLE,
            status=503,
            reason=exc.reason_code,
        )
    if code == UNSUBSCRIBED:
        return _answer(
            request,
            title=TITLE_UNSUBSCRIBED,
            message=TEXT_UNSUBSCRIBED,
            status=200,
            reason=UNSUBSCRIBED,
        )
    return _answer(
        request,
        title=TITLE_UNSUBSCRIBE,
        message=TEXT_UNSUBSCRIBE_INVALID,
        status=400,
        reason=MISSING,
    )


@router.api_route("/reminders", methods=_METHODS, include_in_schema=False)
@router.api_route("/reminders/", methods=_METHODS, include_in_schema=False)
async def reminders_root(request: Request):
    if not reminder_enabled():
        _missing()
    if request.method == "POST":
        return await _subscribe(request)
    _missing()


@router.api_route("/reminders/confirm", methods=_METHODS, include_in_schema=False)
def reminders_confirm(request: Request, t: str = ""):
    if not reminder_enabled():
        _missing()
    if request.method not in ("GET", "POST"):
        _missing()
    return _confirm(request, t)


@router.api_route("/reminders/unsubscribe", methods=_METHODS, include_in_schema=False)
def reminders_unsubscribe(request: Request, t: str = ""):
    if not reminder_enabled():
        _missing()
    if request.method not in ("GET", "POST"):
        _missing()
    return _unsubscribe(request, t)
