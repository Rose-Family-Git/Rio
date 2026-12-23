# intervals_routes.py — Intervals.icu routes, behind the same guard.

"""A closed flag or a blank credential is a missing path.

The handlers above the catch-all run only when configured() is true.
They call the flow. This file does not call the network.
A path with no handler is missing when the flag is on, too.

POST /webhook is the one path with no session cookie and no origin check.
The handler compares the webhook secret before it reads the body.
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from api.errors import ApiError
from api.intervals_config import configured
from api.intervals_flow import attempt_sync, callback, connect, disconnect, reconnect, status
from api.routes import _resolved

router = APIRouter(prefix="/intervals", tags=["intervals"])
_LOG = logging.getLogger("rio.intervals")

_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def _missing() -> None:
    if not configured():
        raise ApiError(404, "Not Found")
    raise ApiError(404, "Not Found")


def _open(request: Request):
    if not configured():
        raise ApiError(404, "Not Found")
    who, _view = _resolved(request)
    return who


@router.get("/connect", include_in_schema=False)
def intervals_connect(request: Request) -> dict:
    who = _open(request)
    return connect(request.app, who.user_id)


@router.get("/reconnect", include_in_schema=False)
def intervals_reconnect(request: Request) -> dict:
    who = _open(request)
    return reconnect(request.app, who.user_id)


@router.get("/callback", include_in_schema=False)
def intervals_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
) -> dict:
    who = _open(request)
    try:
        return callback(request.app, who.user_id, code, state, error, dict(request.query_params))
    except ApiError as exc:
        _LOG.warning("intervals_callback_failed status=%s reason_code=%s", exc.status, exc.reason_code or "none")
        raise exc


@router.get("/status", include_in_schema=False)
def intervals_status(request: Request) -> dict:
    who = _open(request)
    return status(request.app, who.user_id)


@router.post("/disconnect", include_in_schema=False)
async def intervals_disconnect(request: Request) -> dict:
    who = _open(request)
    result = disconnect(request.app, who.user_id, await _payload(request))
    try:
        from api.hr_consent import delete_intervals_streams

        delete_intervals_streams(who, request.app.state.directory)
    except Exception:
        pass
    return result


@router.post("/test-sync", include_in_schema=False)
async def intervals_test_sync(request: Request) -> JSONResponse:
    """One hub read. The session is required. A closed flag is missing."""
    who = _open(request)
    result = attempt_sync(request.app, who.user_id, await _payload(request))
    return JSONResponse(status_code=int(result["status"]), content=result["content"])


@router.api_route("/webhook", methods=_METHODS, include_in_schema=False)
async def intervals_webhook(request: Request) -> dict:
    """No session and no origin check. Other methods stay missing."""
    if request.method != "POST":
        _missing()
    from api.intervals_webhook import accept

    return await accept(request)


@router.api_route("", methods=_METHODS, include_in_schema=False)
def intervals_root() -> None:
    _missing()


@router.api_route("/", methods=_METHODS, include_in_schema=False)
def intervals_slash() -> None:
    _missing()


@router.api_route("/{rest:path}", methods=_METHODS, include_in_schema=False)
def intervals_rest(rest: str) -> None:
    del rest
    _missing()


async def _payload(request: Request) -> object:
    raw = await request.body()
    if not raw or not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return None
