# review_admin_routes.py — the admin review queue.

"""Held reviews for the admin account.

Publish and remove each write one log line and no review text. days_left
is a count on the queue. It does not change a row. REVIEWS_ENABLED off
is a missing path. Any other account is refused.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError
from api.routes import _principal
from api.username_flow import reject_banned
from ui.access import viewer_is_admin
from ui.reviews import (
    CONFIRM_REQUIRED,
    PUBLISHED,
    REVIEWS_DISABLED,
    message_for,
    reviews_enabled,
)
from ui.review_prompt_store import prompt_skew
from ui.reviews_store import admin_queue, publish_review, remove_review_for_reason

router = APIRouter(prefix="/admin/reviews", tags=["admin-reviews"])


class PublishBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    confirm: bool = False
    stars: int | None = None


class RemoveBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    reason_code: str = ""
    confirm: bool = False
    stars: int | None = None


def _open(request: Request):
    """The admin account, or a missing path when reviews are off."""
    if not reviews_enabled():
        raise ApiError(404, message_for(REVIEWS_DISABLED), reason_code=REVIEWS_DISABLED)
    who = _principal(request)
    if not viewer_is_admin(who.email):
        raise ApiError(403, "That page is for the admin account.")
    return who


@router.get("")
def queue(request: Request) -> dict:
    """Held reviews, with days left. This read writes no log line."""
    _open(request)
    return admin_queue(request.app.state.directory)


@router.get("/skew")
def skew(request: Request) -> dict:
    """Star counts by prompt source. A source under 30 has no distribution.

    The read is counts only. It does not return a review body, a name,
    or anything about how a session went.
    """
    _open(request)
    return prompt_skew(request.app.state.directory)


@router.post("/{review_id}/publish")
def publish(review_id: str, body: PublishBody, request: Request) -> dict:
    """Publish a held review. The log stores review_published and no body."""
    who = _open(request)
    reject_banned(_sent(body))
    if body.confirm is not True:
        raise ApiError(400, "Confirm the publish first.", reason_code=CONFIRM_REQUIRED)
    code = publish_review(who, request.app.state.directory, review_id)
    if code == PUBLISHED:
        return {"reason_code": code, "detail": "The review is already on the public page."}
    return {"reason_code": code, "detail": message_for(code)}


@router.post("/{review_id}/remove")
def remove(review_id: str, body: RemoveBody, request: Request) -> dict:
    """Remove a review for one reason. The log stores that reason and no body."""
    who = _open(request)
    reject_banned(_sent(body))
    if body.confirm is not True:
        raise ApiError(400, "Confirm the delete first.", reason_code=CONFIRM_REQUIRED)
    code = remove_review_for_reason(who, request.app.state.directory, review_id, body.reason_code)
    return {"reason_code": code, "detail": "The review was removed."}


def _sent(body: PublishBody | RemoveBody) -> dict:
    """Declared fields plus unknown keys, so a banned key is still refused."""
    sent = body.model_dump()
    extra = body.model_extra or {}
    sent.update(extra)
    return sent
