# email_routes.py — one-click weekly email unsubscribe. No model.

"""GET /email/unsubscribe turns the opt-in off when the signature matches.

No session cookie. The HMAC in the query is the only check.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

from api.errors import ApiError
from api.weekly_email import apply_unsubscribe, result_html

router = APIRouter(prefix="/email", tags=["email"])


@router.get("/unsubscribe")
@router.post("/unsubscribe")
def unsubscribe(request: Request, u: str = "", s: str = ""):
    """One click. A valid signature sets weekly_email to false."""
    accept = (request.headers.get("accept") or "").lower()
    want_html = "text/html" in accept and "application/json" not in accept
    try:
        body = apply_unsubscribe(request.app.state.directory, u, s)
    except ApiError as exc:
        if want_html:
            return HTMLResponse(result_html(False, exc.message), status_code=exc.status)
        return JSONResponse({"detail": exc.message}, status_code=exc.status)
    if want_html:
        return HTMLResponse(result_html(True, "You are unsubscribed from the weekly email."))
    return body
