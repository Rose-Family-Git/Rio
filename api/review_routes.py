# review_routes.py — one review per account, and the public list.

"""GET /reviews is public. The form token comes from GET /reviews/me.

REVIEWS_ENABLED off is a missing path. A write while the form secret is
unset stores nothing. The hidden field stays empty. A post under 4 seconds
is refused. Unknown keys are dropped. A captcha key is one of those. The
self-reported 800 is not a pace mark. The client address is not read. A
report from any signed-in account leaves the review where it is. Holds and
removals are the admin account, and each removal writes one log line.
The founder posts one reply under a published review. A link stores nothing.
"""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError
from api.routes import _principal
from api.username_flow import reject_banned
from ui.access import viewer_is_admin
from ui.review_limits import (
    FILL_REFUSED,
    HIDDEN_FIELD,
    HIDDEN_FIELD_LEGACY,
    HIDDEN_REFUSED,
    fill_too_fast,
    hidden_filled,
)
from ui.reviews import (
    CONFIRM_REQUIRED,
    FORM_REFUSED,
    FORM_UNCONFIGURED,
    REVIEW_DELETED,
    REVIEWS_DISABLED,
    STORE_CODES,
    form_secret,
    form_token_ok,
    hold_medical,
    issue_form_token,
    evaluate,
    message_for,
    reviews_enabled,
)
from ui.review_prompt import clean_source, clean_stars
from ui.review_prompt_store import prompt_action, prompt_status
from ui.reviews_store import (
    account_facts,
    delete_review,
    hold_review,
    load_review,
    public_reviews,
    remove_review_for_reason,
    report_review,
    save_reply,
    save_review,
)

router = APIRouter(tags=["reviews"])
_LOG = logging.getLogger("rio.reviews")


class ReviewBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    body: str = ""
    pr: str = ""
    form_token: str = ""
    website: str = ""
    rio_hp_field: str = ""
    stars: int | None = None
    source: str = ""


class PromptBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    action: str = ""


class DeleteBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    confirm: bool = False
    form_token: str = ""
    website: str = ""
    rio_hp_field: str = ""


class ReportBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    reason_code: str = ""
    stars: int | None = None


class ModerationBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    reason_code: str = ""
    confirm: bool = False
    stars: int | None = None


class ReplyBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    body: str = ""
    confirm: bool = False
    stars: int | None = None


def _open(request: Request):
    """The signed-in athlete, or a missing path when reviews are off."""
    if not reviews_enabled():
        raise ApiError(404, message_for(REVIEWS_DISABLED), reason_code=REVIEWS_DISABLED)
    return _principal(request)


def _payload(who, **fields) -> dict:
    body = dict(fields)
    configured = bool(form_secret())
    if not configured:
        _LOG.warning("REVIEWS_FORM_SECRET is unset")
    body["form_configured"] = configured
    body["form_token"] = issue_form_token(who.user_id) if configured else ""
    body["hidden_field"] = HIDDEN_FIELD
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


@router.get("/reviews/prompt")
def read_prompt(request: Request, standing: str = "") -> dict:
    """Whether the prompt card asks. This read writes nothing.

    standing=1 is the standing link. The calendar supplies a finished
    block or season end. How the session went is not read.
    """
    who = _open(request)
    return prompt_status(who, request.app.state.directory, standing=standing)


@router.post("/reviews/prompt")
def write_prompt(body: PromptBody, request: Request, standing: str = "") -> dict:
    """Record the card, or don't ask again. A bad action writes nothing."""
    who = _open(request)
    reject_banned(_sent(body))
    return prompt_action(who, request.app.state.directory, action=body.action, standing=standing)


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
    _form(who.user_id, body.form_token, _honeypot(body))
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
    _form(who.user_id, body.form_token, _honeypot(body))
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
        stars=body.stars,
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
        stars=clean_stars(body.stars),
        prompt_source=clean_source(body.source),
    )
    return _payload(
        who,
        reason_code=decision.reason_code,
        detail=decision.message,
        review=review,
    )


@router.post("/reviews/{review_id}/reply")
def reply_to_review(review_id: str, body: ReplyBody, request: Request) -> dict:
    """The founder posts one reply. A link stores nothing. Stars are not read."""
    who = _open(request)
    _staff(who)
    reject_banned(_sent(body))
    if body.confirm is not True:
        _refused(CONFIRM_REQUIRED)
    code = save_reply(who, request.app.state.directory, review_id, body.body)
    return {"reason_code": code, "detail": message_for(code)}


@router.post("/reviews/{review_id}/report")
def report(review_id: str, body: ReportBody, request: Request) -> dict:
    """Any signed-in account can report. The review stays as it is."""
    who = _open(request)
    reject_banned(_sent(body))
    code = report_review(who, request.app.state.directory, review_id, body.reason_code)
    return {"reason_code": code, "detail": message_for(code)}


@router.post("/reviews/{review_id}/hold")
def hold(review_id: str, body: ModerationBody, request: Request) -> dict:
    """Admin holds a review for one reason. Stars are not read."""
    who = _open(request)
    _staff(who)
    reject_banned(_sent(body))
    if body.confirm is not True:
        _refused(CONFIRM_REQUIRED)
    code = hold_review(who, request.app.state.directory, review_id, body.reason_code)
    return {"reason_code": code, "detail": message_for(code)}


@router.post("/reviews/{review_id}/remove")
def remove_for_reason(review_id: str, body: ModerationBody, request: Request) -> dict:
    """Admin removes a review. The log stores that reason and no body."""
    who = _open(request)
    _staff(who)
    reject_banned(_sent(body))
    if body.confirm is not True:
        _refused(CONFIRM_REQUIRED)
    code = remove_review_for_reason(who, request.app.state.directory, review_id, body.reason_code)
    return {"reason_code": code, "detail": "The review was removed."}


def _staff(who) -> None:
    """Admin is the configured email. Everyone else is refused."""
    if not viewer_is_admin(who.email):
        raise ApiError(403, "That page is for the admin account.")


def _honeypot(body: ReviewBody | DeleteBody) -> str:
    """The new hidden field, or the old website key for one release."""
    current = body.rio_hp_field if isinstance(body.rio_hp_field, str) else ""
    legacy = body.website if isinstance(body.website, str) else ""
    extra = body.model_extra or {}
    extra_current = extra.get(HIDDEN_FIELD)
    extra_legacy = extra.get(HIDDEN_FIELD_LEGACY)
    if hidden_filled(current):
        return current
    if hidden_filled(legacy):
        return legacy
    if hidden_filled(extra_current):
        return extra_current if isinstance(extra_current, str) else "x"
    if hidden_filled(extra_legacy):
        return extra_legacy if isinstance(extra_legacy, str) else "x"
    return ""


def _form(user_id: str, token: str, hidden: str) -> None:
    """The token, then the hidden field, then the 4 second fill."""
    moment = int(time.time())
    if not form_secret():
        _LOG.warning("REVIEWS_FORM_SECRET is unset")
        raise ApiError(400, FORM_UNCONFIGURED, reason_code=FORM_REFUSED)
    if not form_token_ok(user_id, token, now=moment):
        _refused(FORM_REFUSED)
    if hidden_filled(hidden):
        _refused(HIDDEN_REFUSED)
    if fill_too_fast(token, now=moment):
        _refused(FILL_REFUSED)


def _sent(body: ReviewBody | DeleteBody | ReportBody | ModerationBody | PromptBody | ReplyBody) -> dict:
    """Declared fields plus unknown keys, so a banned key is still refused."""
    sent = body.model_dump()
    extra = body.model_extra or {}
    sent.update(extra)
    return sent
