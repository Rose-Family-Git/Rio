# coach_request_routes.py — coach sign-up and the admin queue.

"""Teams flag off is a missing path. The cookie is the session.

POST stores a pending row and leaves profiles.role as it is. Approve is
the admin path that sets coach. Mail is best-effort after the save.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.coach_mail import notify_admin
from api.coach_request_store import (
    REASON_APPROVED,
    REASON_DECLINED,
    REASON_NONE,
    REASON_PENDING,
    applicant_view,
    create_request,
    latest_for,
    list_all,
    parse_submit,
    public_row,
    review_request,
)
from api.errors import ApiError
from api.flags import feature_teams_enabled, teams_access
from api.insight_flow import reject_score
from api.routes import _principal
from ui.access import viewer_is_admin

router = APIRouter(tags=["coach-requests"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])


class SubmitBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    full_name: str = ""
    team_or_club: str = ""
    confirmed_adult_18_plus: bool | None = None
    coaching_goals: str = ""


def _incoming(body: BaseModel) -> dict:
    payload = body.model_dump(exclude_unset=True)
    extra = body.model_extra or {}
    payload.update(extra)
    reject_score(payload)
    return payload


def _teams_open(request: Request):
    """Missing when the pilot flag is off or this account is off the list."""
    if not feature_teams_enabled():
        raise ApiError(404, "Not Found")
    who = _principal(request)
    allowed, _reason = teams_access(who.email, who.user_id)
    if not allowed:
        raise ApiError(404, "Not Found")
    return who


def _admin(request: Request):
    who = _teams_open(request)
    if not viewer_is_admin(who.email):
        raise ApiError(403, "That page is for the admin account.")
    return who


@router.post("/coach-requests")
def submit_request(body: SubmitBody, request: Request) -> dict:
    who = _teams_open(request)
    fields = parse_submit(_incoming(body))
    directory = request.app.state.directory
    row = create_request(request.app, directory, who, fields)
    sender = getattr(request.app.state, "coach_mail_send", None)
    notify_admin(row, sender=sender)
    return {"request": applicant_view(row), "reason_code": REASON_PENDING}


@router.get("/coach-requests/me")
def my_request(request: Request) -> dict:
    who = _teams_open(request)
    row = latest_for(request.app, request.app.state.directory, who.user_id)
    if row is None:
        return {"request": None, "reason_code": REASON_NONE}
    return {"request": applicant_view(row), "reason_code": row.get("status") or REASON_PENDING}


@admin_router.get("/coach-requests")
def admin_list(request: Request) -> dict:
    _admin(request)
    rows = list_all(request.app, request.app.state.directory)
    return {"requests": [public_row(row) for row in rows]}


@admin_router.post("/coach-requests/{request_id}/approve")
def admin_approve(request_id: str, request: Request) -> dict:
    who = _admin(request)
    row = review_request(request.app, request.app.state.directory, who, request_id, "approved")
    return {"request": public_row(row), "reason_code": REASON_APPROVED}


@admin_router.post("/coach-requests/{request_id}/decline")
def admin_decline(request_id: str, request: Request) -> dict:
    who = _admin(request)
    row = review_request(request.app, request.app.state.directory, who, request_id, "declined")
    return {"request": public_row(row), "reason_code": REASON_DECLINED}
