# review_routes.py — one review per account, and the public list.

"""GET /reviews is public. The form token comes from GET /reviews/me.

REVIEWS_ENABLED off is a missing path. A write while the form secret is
unset stores nothing. Unknown keys are dropped. A captcha key is one of
those. The self-reported 800 is not a pace mark.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError
from api.routes import _principal
from api.username_flow import reject_banned
from ui.reviews import (
    CONFIRM_REQUIRED,
    FORM_REFUSED,
    REVIEW_DELETED,
    REVIEWS_DISABLED,
    STORE_CODES,
    form_token_ok,
    hold_medical,
    issue_form_token,
    evaluate,
    message_for,
    reviews_enabled,
)
from ui.reviews_store import account_facts, delete_review, load_review, public_reviews, save_review

router = APIRouter(tags=["reviews"])


class ReviewBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    body: str = ""
    pr: str = ""
    form_token: str = ""


class DeleteBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    confirm: bool = False
    form_token: str = ""


def _open(request: Request):
    """The signed-in athlete, or a missing path when reviews are off."""
    if not reviews_enabled():
        raise ApiError(404, message_for(REVIEWS_DISABLED), reason_code=REVIEWS_DISABLED)
    return _principal(request)


def _payload(who, **fields) -> dict:
    body = dict(fields)
    body["form_token"] = issue_form_token(who.user_id)
    return body


def _refused(code: str, message: str | None = None) -> None:
    raise ApiError(400, message or message_for(code), reason_code=code)


@router.get("/reviews")
def list_reviews(request: Request, sort: str = "newest", page: str = "1") -> dict:
    """Published reviews. No cookie. The flag off is a missing path."""
    if not reviews_enabled():
        raise ApiError(404, message_for(REVIEWS_DISABLED), reason_code=REVIEWS_DISABLED)
    return public_reviews(request.app.state.directory, sort=sort, page=page)


@router.get("/reviews/me")
def read_mine(request: Request) -> dict:
    """This account's review, and a form token for the next write."""
    who = _open(request)
    return _payload(who, review=load_review(who, request.app.state.directory))


@router.post("/reviews")
def post_review(body: ReviewBody, request: Request) -> dict:
    """Store one review. A second post is refused and writes nothing."""
    return _write(body, request, editing=False)


@router.patch("/reviews")
def patch_review(body: ReviewBody, request: Request) -> dict:
    """Replace this account's review. The same eligibility rules apply."""
    return _write(body, request, editing=True)


@router.delete("/reviews")
def remove_review(body: DeleteBody, request: Request) -> dict:
    """Delete this account's review when confirm is true."""
    who = _open(request)
    if not form_token_ok(who.user_id, body.form_token):
        _refused(FORM_REFUSED)
    reject_banned(_sent(body))
    if body.confirm is not True:
        _refused(CONFIRM_REQUIRED)
    delete_review(who, request.app.state.directory)
    return _payload(
        who,
        reason_code=REVIEW_DELETED,
        detail=message_for(REVIEW_DELETED),
        review=None,
    )


def _write(body: ReviewBody, request: Request, *, editing: bool) -> dict:
    who = _open(request)
    if not form_token_ok(who.user_id, body.form_token):
        _refused(FORM_REFUSED)
    reject_banned(_sent(body))
    facts = account_facts(who, request.app.state.directory)
    decision = evaluate(
        body.body,
        body.pr,
        email_confirmed=bool(facts["email_confirmed"]),
        used_rio=bool(facts["used_rio"]),
        username=facts["username"],
        has_review=bool(facts["has_review"]),
        editing=editing,
        hold_medical_on=hold_medical(),
    )
    if decision.reason_code not in STORE_CODES:
        _refused(decision.reason_code, decision.message)
    review = save_review(
        who,
        request.app.state.directory,
        body=decision.body,
        pr=decision.pr,
        pr_seconds=decision.pr_seconds,
        reason_code=decision.reason_code,
        editing=editing,
    )
    return _payload(
        who,
        reason_code=decision.reason_code,
        detail=decision.message,
        review=review,
    )


def _sent(body: ReviewBody | DeleteBody) -> dict:
    """Declared fields plus unknown keys, so a banned key is still refused."""
    sent = body.model_dump()
    extra = body.model_extra or {}
    sent.update(extra)
    return sent
