# account_routes.py — sign-up, password, email, delete, and Google.

"""The cookie is set the same way sign-in sets it. A token is not in the JSON.

Delete requires confirm: true. Local delete also requires the email and password,
which is what the Settings form asks for. Hosted delete uses the signed-in
client for the rows and the service role only to remove the auth user.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict

from api.account_flow import (
    change_email_for,
    change_password_for,
    confirm_email,
    delete_account_for,
    forgot_password,
    google_finish,
    google_id_token,
    google_start,
    raise_auth,
    resend_confirmation,
    reset_password,
    sign_up_hosted,
    _rewrite_hosted_email,
)
from api.errors import ApiError
from api.identity import (
    clear_session_cookie,
    set_session_cookie,
    sign_in_local,
    sign_out,
)
from api.routes import _principal
from ui.accounts import AccountError, create_account

router = APIRouter(prefix="/auth", tags=["auth"])


class SignUpBody(BaseModel):
    email: str
    password: str
    name: str
    username: str = ""
    legal_accepted: bool = False
    legal_version: str = ""
    age_confirmed_13_plus: bool = False


class UsernameBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    username: str = ""


class EmailBody(BaseModel):
    email: str


class ConfirmBody(BaseModel):
    token: str = ""
    access_token: str = ""
    refresh_token: str = ""
    type: str = ""


class ResetBody(BaseModel):
    token: str = ""
    password: str = ""
    access_token: str = ""
    refresh_token: str = ""
    type: str = ""


class PasswordBody(BaseModel):
    current_password: str = ""
    new_password: str = ""


class ChangeEmailBody(BaseModel):
    email: str = ""
    password: str = ""


class DeleteAccountBody(BaseModel):
    confirm: bool = False
    email: str = ""
    password: str = ""
    keep_review: bool = False


class GoogleIdTokenBody(BaseModel):
    token: str = ""
    nonce: str = ""


def _json(request: Request) -> bool:
    return request.headers.get("x-rio-response", "").strip().lower() == "json"


def _front(request: Request, flag: str) -> str:
    origin = request.app.state.settings.frontend_origin
    return f"{origin}/?google={flag}"


def _checked_username(body: SignUpBody, request: Request) -> str:
    """Refuse a bad handle before the account is created."""
    if not body.username.strip():
        return ""
    from api.username_flow import USERNAME_SET, judge_new, message_for

    code = judge_new(
        body.username,
        directory=request.app.state.directory,
        accounts_path=request.app.state.accounts_path,
        kind="local" if request.app.state.directory is None else "hosted",
    )
    if code != USERNAME_SET:
        raise ApiError(400, message_for(code), reason_code=code)
    from ui.usernames import check_shape

    stored = check_shape(body.username)
    if stored is None:
        raise ApiError(400, message_for("username_invalid"), reason_code="username_invalid")
    return stored


@router.post("/sign-up")
def sign_up(body: SignUpBody, request: Request, response: Response) -> dict:
    from api.legal import LEGAL_VERSION, record_signup, require_age_confirmed, require_signup_accepted, store_pending

    directory = request.app.state.directory
    pending = _checked_username(body, request)
    require_signup_accepted(body.legal_accepted is True, body.legal_version, hosted=directory is not None)
    require_age_confirmed(body.age_confirmed_13_plus is True, hosted=directory is not None)
    if directory is None:
        try:
            created_email, _seal = create_account(
                request.app.state.accounts_path,
                body.email,
                body.password,
                body.name,
            )
        except AccountError as exc:
            raise_auth(exc)
        if pending:
            from api.username_flow import write_username

            write_username(
                pending,
                kind="local",
                user_id=created_email,
                email=created_email,
                token="",
                directory=None,
                accounts_path=request.app.state.accounts_path,
            )
        try:
            sid, issued, session = sign_in_local(
                request.app,
                request.app.state.accounts_path,
                created_email,
                body.password,
            )
        except AccountError as exc:
            raise_auth(exc)
        set_session_cookie(response, request.app.state.settings, sid, issued)
        from api.identity import principal_from_cookie

        who = principal_from_cookie(
            request.app,
            None,
            request.app.state.accounts_path,
            sid,
        )
        if who is not None:
            record_signup(who, None, source="signup")
        return {
            "email": session.get("email") or "",
            "display_name": session.get("display_name") or "",
            "kind": "local",
            "confirm": False,
            "username": pending,
            "needs_username": pending == "",
        }
    outcome = sign_up_hosted(
        directory,
        body.email,
        body.password,
        body.name,
        request.app.state.settings.frontend_origin,
        pending,
        legal_pending=body.legal_accepted is True and body.legal_version == LEGAL_VERSION,
    )
    if outcome.get("confirm") is True:
        user_id = str(outcome.get("user_id") or "")
        if user_id:
            store_pending(directory, user_id)
        return {"confirm": True, "message": outcome.get("message") or ""}
    set_session_cookie(response, request.app.state.settings, outcome["sid"], outcome["issued"])
    from api.identity import principal_from_cookie

    who = principal_from_cookie(
        request.app,
        directory,
        request.app.state.accounts_path,
        outcome["sid"],
    )
    if who is not None:
        record_signup(who, directory, source="signup")
    return {
        "email": outcome.get("email") or "",
        "display_name": outcome.get("display_name") or "",
        "kind": "hosted",
        "confirm": False,
        "username": outcome.get("username") or "",
        "needs_username": outcome.get("needs_username") is True,
    }


@router.post("/forgot-password")
def forgot(body: EmailBody, request: Request) -> dict:
    return forgot_password(
        request.app.state.directory,
        body.email,
        request.app.state.settings.frontend_origin,
    )


@router.post("/reset-password")
def reset(body: ResetBody, request: Request) -> dict:
    return reset_password(
        request.app.state.directory,
        body.token,
        body.password,
        access_token=body.access_token,
        refresh_token=body.refresh_token,
        recovery_type=body.type,
    )


@router.post("/resend-confirmation")
def resend(body: EmailBody, request: Request) -> dict:
    return resend_confirmation(
        request.app.state.directory,
        body.email,
        request.app.state.settings.frontend_origin,
    )


@router.post("/confirm")
def confirm(body: ConfirmBody, request: Request) -> dict:
    outcome = confirm_email(
        request.app.state.directory,
        body.token,
        access_token=body.access_token,
        refresh_token=body.refresh_token,
        link_type=body.type,
    )
    refreshed = _apply_confirmed_email(request, outcome)
    return {
        "ok": True,
        "kind": outcome.get("kind") or "",
        "message": outcome.get("message") or "",
        "refreshed": refreshed,
    }


def _apply_confirmed_email(request: Request, outcome: dict) -> bool:
    """After an email-change link, the open session shows the new address.

    Signup confirmation does not start a session. A link opened on another
    browser leaves the old session until the next sign-in.
    """
    if outcome.get("kind") != "email_change":
        return False
    email = outcome.get("email")
    if not isinstance(email, str) or not email:
        return False
    try:
        who = _principal(request)
    except ApiError:
        return False
    if who.kind != "hosted" or not who.sid:
        return False
    if email.casefold() == who.email.casefold():
        return False
    directory = request.app.state.directory
    _rewrite_hosted_email(directory, who.sid, email)
    return True


@router.post("/password")
def password(body: PasswordBody, request: Request) -> dict:
    who = _principal(request)
    return change_password_for(
        request.app,
        request.app.state.directory,
        who,
        body.current_password,
        body.new_password,
    )


@router.post("/email")
def email(body: ChangeEmailBody, request: Request) -> dict:
    who = _principal(request)
    return change_email_for(
        request.app,
        request.app.state.directory,
        who,
        body.password,
        body.email,
        request.app.state.settings.frontend_origin,
    )


@router.post("/delete")
def delete(body: DeleteAccountBody, request: Request, response: Response) -> dict:
    if body.confirm is not True:
        raise ApiError(400, "Confirm to delete this account.")
    who = _principal(request)
    delete_account_for(
        request.app.state.directory,
        who,
        email=body.email,
        password=body.password,
        app=request.app,
        keep_review=body.keep_review is True,
    )
    sign_out(request.app, request.app.state.directory, who.sid)
    clear_session_cookie(response, request.app.state.settings)
    return {"deleted": True}


@router.get("/availability")
def availability(request: Request) -> dict:
    """How this process can sign someone in.

    hosted: Supabase. local: the account file. unconfigured: neither.
    The login card is only for unconfigured. Hosted Streamlit does not show it,
    and a local file can still sign in.
    """
    if request.app.state.directory is not None:
        return {"mode": "hosted"}
    if getattr(request.app.state, "accounts_path", None) is not None:
        return {"mode": "local"}
    return {"mode": "unconfigured"}


@router.get("/google")
def google(request: Request) -> dict:
    return google_start(request.app.state.directory)


@router.post("/google/id-token")
def google_id(body: GoogleIdTokenBody, request: Request, response: Response) -> dict:
    """The ID token was issued to riorunning.com. The cookie matches email sign-in."""
    outcome = google_id_token(request.app.state.directory, body.token, body.nonce)
    set_session_cookie(response, request.app.state.settings, outcome["sid"], outcome["issued"])
    return {
        "email": outcome.get("email") or "",
        "display_name": outcome.get("display_name") or "",
        "kind": "hosted",
        "username": outcome.get("username") or "",
        "needs_username": outcome.get("needs_username") is True,
    }


@router.get("/google/callback")
def google_callback(request: Request, code: str = "", flow: str = ""):
    try:
        outcome = google_finish(request.app.state.directory, code, flow)
    except ApiError:
        if _json(request):
            raise
        return RedirectResponse(_front(request, "error"), status_code=302)
    response_body = {
        "email": outcome.get("email") or "",
        "display_name": outcome.get("display_name") or "",
        "kind": "hosted",
        "redirect_uri": outcome.get("redirect_uri") or "",
        "username": outcome.get("username") or "",
        "needs_username": outcome.get("needs_username") is True,
    }
    if _json(request):
        from fastapi.responses import JSONResponse

        ready = JSONResponse(response_body)
        set_session_cookie(ready, request.app.state.settings, outcome["sid"], outcome["issued"])
        return ready
    ready = RedirectResponse(_front(request, "connected"), status_code=302)
    set_session_cookie(ready, request.app.state.settings, outcome["sid"], outcome["issued"])
    return ready


username_router = APIRouter(tags=["username"])


def _username_args(request: Request) -> dict:
    who = _principal(request)
    return {
        "kind": who.kind,
        "user_id": who.user_id,
        "email": who.email,
        "token": who.token or "",
        "directory": request.app.state.directory,
        "accounts_path": request.app.state.accounts_path,
    }


@username_router.get("/username")
def read_username(request: Request) -> dict:
    """This account's handle. Stays open when reviews are off."""
    from api.username_flow import read_state

    state = read_state(**_username_args(request))
    state["needs_username"] = state.get("username") == ""
    return state


@username_router.put("/username")
def put_username(body: UsernameBody, request: Request) -> dict:
    """Replace this account's handle. One change every 30 days."""
    from api.username_flow import reject_banned, write_username

    reject_banned(dict(body.model_extra or {}))
    return write_username(body.username, **_username_args(request))
