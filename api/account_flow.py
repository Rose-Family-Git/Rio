# account_flow.py — create, reset, change, and delete for the Next app.

"""Hosted calls go through the directory. Local calls use the account file.

Google uses the same directory.google_url and exchange_code the Streamlit
callback already uses. The redirect defaults to the Next app's /auth/callback.
"""

from __future__ import annotations

import os
import time
from urllib.parse import parse_qs, urlparse

from api.errors import ApiError
from api.identity import Principal, update_local_session
from ui.accounts import (
    AccountError,
    authenticate,
    change_email,
    change_password,
    create_account,
    delete_account,
    delete_exact,
    record_keys,
)
from ui.cloud_config import app_url
from ui.cloud_store import (
    ACCOUNTS_UNAVAILABLE,
    CONFIRM_INVALID,
    RESEND_SENT,
    RESET_SENT,
    SIGNUP_CONFIRM,
    CloudAuthError,
    MemoryDirectory,
    _is_absent_account,
)
GOOGLE_REDIRECT_ENV = "RIO_GOOGLE_REDIRECT_URI"


def google_redirect_uri() -> str:
    """Where Supabase sends the browser after Google.

    RIO_GOOGLE_REDIRECT_URI wins. Otherwise the Next callback on
    RIO_FRONTEND_ORIGIN. An unset origin uses http://localhost:3000.
    A value that is not an http origin falls back to the Streamlit root.
    """
    raw = os.environ.get(GOOGLE_REDIRECT_ENV, "").strip()
    if raw:
        return raw
    origin = os.environ.get("RIO_FRONTEND_ORIGIN", "http://localhost:3000").strip().rstrip("/")
    if origin.startswith("http://") or origin.startswith("https://"):
        return origin + "/auth/callback"
    return app_url().rstrip("/") + "/"


def service_key_for(directory) -> str:
    """The server key for admin deletes. The memory stand-in accepts any non-empty key."""
    if directory is None:
        return ""
    found = getattr(directory, "service_key", None)
    if isinstance(found, str) and found.strip():
        return found
    if isinstance(directory, MemoryDirectory):
        return "memory-service"
    return ""


def _rate(message: str) -> bool:
    text = message.lower()
    return "too many" in text or "wait a few minutes" in text


def raise_auth(exc: CloudAuthError | AccountError) -> None:
    message = str(exc)
    if _rate(message):
        raise ApiError(429, message) from exc
    raise ApiError(400, message) from exc


def open_hosted(directory, session: dict) -> tuple[str, int]:
    """Store the tokens and return the cookie id. The session is not the cookie."""
    if not isinstance(session, dict) or not session.get("access_token"):
        raise CloudAuthError("Sign in again.")
    issued = int(time.time())
    record = {
        "access_token": session.get("access_token"),
        "refresh_token": session.get("refresh_token") or "",
        "user_id": session.get("user_id") or "",
        "email": session.get("email") or "",
        "display_name": session.get("display_name") or "",
        "issued_at": issued,
    }
    sid = directory.save_hosted_session(record)
    return sid, issued


LIVE_SITE = "https://www.riorunning.com"

# The apex redirect drops the fragment. The old Vercel hosts still serve this
# build. Auth mail for any of them opens the live site.
_MAIL_ON_LIVE_SITE = frozenset(
    {
        "https://www.riorunning.com",
        "http://www.riorunning.com",
        "https://riorunning.com",
        "http://riorunning.com",
        "https://rio-one-mocha.vercel.app",
        "http://rio-one-mocha.vercel.app",
        "https://rio-rio-44fa.vercel.app",
        "http://rio-rio-44fa.vercel.app",
    }
)


def mail_origin(origin: str) -> str:
    """The Next origin the API puts in auth mail. No path and no trailing slash.

    The public site, the apex, and the old Vercel hosts all open the live
    site. A laptop origin is left as given.
    """
    text = origin.strip().rstrip("/")
    if text.lower() in _MAIL_ON_LIVE_SITE:
        return LIVE_SITE
    return text


def reset_redirect_url(origin: str) -> str:
    """Password reset mail opens the page where the new password is saved.

    /reset-password is the same form, for a link that was already sent.
    Streamlit keeps its own link.
    """
    return mail_origin(origin) + "/update-password"


def confirm_redirect_url(origin: str) -> str:
    """Signup and email-change mail open the Next confirm page.

    Streamlit's own sign-up does not use this. It still opens RIO_APP_URL.
    """
    return mail_origin(origin) + "/confirm"


def sign_up_hosted(
    directory,
    email: str,
    password: str,
    name: str,
    origin: str,
    username: str = "",
    legal_pending: bool = False,
) -> dict:
    """Create the account. A confirmation-only project returns no session.

    The confirmation link uses the Next origin. Streamlit's own sign-up
    does not pass that origin, so its mail still opens Streamlit.

    A username is checked before the account exists. When the project
    returns a session, the handle is stored then. When it only sends mail,
    the handle waits on the auth user and is stored at the next sign-in.
    """
    pending = _pending_username(directory, username)
    try:
        session = directory.sign_up(
            email,
            password,
            name,
            email_redirect_to=confirm_redirect_url(origin),
            username_pending=pending,
            legal_pending=legal_pending,
        )
    except CloudAuthError as exc:
        if str(exc) == SIGNUP_CONFIRM:
            user_id = ""
            finder = getattr(directory, "user_id_for_email", None)
            if callable(finder):
                found = finder(email)
                user_id = found if isinstance(found, str) else ""
            if legal_pending and user_id:
                from api.legal import store_pending

                store_pending(directory, user_id)
            return {
                "confirm": True,
                "message": SIGNUP_CONFIRM,
                "needs_username": pending == "",
                "user_id": user_id,
            }
        raise_auth(exc)
    if not isinstance(session, dict) or not session.get("access_token"):
        user_id = str(session.get("user_id") or "") if isinstance(session, dict) else ""
        if legal_pending and user_id:
            from api.legal import store_pending

            store_pending(directory, user_id, token=str(session.get("access_token") or "") if isinstance(session, dict) else "")
        return {
            "confirm": True,
            "message": SIGNUP_CONFIRM,
            "needs_username": pending == "",
            "user_id": user_id,
        }
    if pending:
        session["username_pending"] = pending
    try:
        sid, issued = open_hosted(directory, session)
    except CloudAuthError as exc:
        raise_auth(exc)
    handle = ""
    if pending:
        from api.username_flow import apply_pending, read_state

        apply_pending(directory, session)
        saved = read_state(
            kind="hosted",
            user_id=str(session.get("user_id") or ""),
            email=str(session.get("email") or ""),
            token=str(session.get("access_token") or ""),
            directory=directory,
            accounts_path=None,
        )
        handle = str(saved.get("username") or "")
    return {
        "confirm": False,
        "sid": sid,
        "issued": issued,
        "email": session.get("email") or "",
        "display_name": session.get("display_name") or "",
        "kind": "hosted",
        "username": handle,
        "needs_username": handle == "",
    }


def _pending_username(directory, username: str) -> str:
    """The stored handle, or empty when sign-up did not send one.

    A refused handle does not create the account.
    """
    if not isinstance(username, str) or not username.strip():
        return ""
    from api.username_flow import USERNAME_SET, judge_new, message_for

    code = judge_new(username, directory=directory, accounts_path=None, kind="hosted")
    if code != USERNAME_SET:
        raise ApiError(400, message_for(code), reason_code=code)
    from ui.usernames import check_shape

    stored = check_shape(username)
    if stored is None:
        raise ApiError(400, message_for("username_invalid"), reason_code="username_invalid")
    return stored


def forgot_password(directory, email: str, origin: str) -> dict:
    """Send the reset mail to the Next page. An unknown address gets the same sentence.

    The local account file has no directory and sends no mail. Streamlit's
    own forgot screen calls request_reset without this origin.
    """
    from ui.accounts import normalize_email

    if directory is None:
        raise ApiError(400, "Password reset is not available for this account.")
    if normalize_email(email) is None:
        raise ApiError(400, "Enter an email address.")
    try:
        directory.request_reset(email, redirect_to=reset_redirect_url(origin))
    except CloudAuthError as exc:
        # The directory already hides a missing account. This is the same
        # sentence if a stand-in still raises the raw "user not found" text.
        if _is_absent_account(exc):
            return {"ok": True, "message": RESET_SENT}
        raise_auth(exc)
    return {"ok": True, "message": RESET_SENT}


def reset_password(
    directory,
    token: str,
    password: str,
    *,
    access_token: str = "",
    refresh_token: str = "",
    recovery_type: str = "",
) -> dict:
    if directory is None:
        raise ApiError(400, "Password reset is not available for this account.")
    try:
        directory.reset_password(
            token,
            password,
            access_token=access_token,
            refresh_token=refresh_token,
            recovery_type=recovery_type,
        )
    except CloudAuthError as exc:
        raise_auth(exc)
    return {"ok": True, "message": "Password updated. Log in with the new one."}


def change_password_for(app, directory, principal: Principal, current: str, new: str) -> dict:
    if principal.kind == "hosted":
        if directory is None or not isinstance(principal.token, str):
            raise ApiError(401, "Sign in again.")
        try:
            directory.change_password(principal.token, current, new)
        except CloudAuthError as exc:
            raise_auth(exc)
        return {"ok": True, "message": "Password updated."}
    if principal.accounts_path is None or not isinstance(principal.seal, str):
        raise ApiError(401, "Sign in again.")
    try:
        seal = change_password(
            principal.accounts_path,
            principal.email,
            principal.seal,
            current,
            new,
        )
    except AccountError as exc:
        raise_auth(exc)
    update_local_session(app, principal.sid, seal=seal)
    principal.seal = seal
    return {"ok": True, "message": "Password updated."}


def resend_confirmation(directory, email: str, origin: str) -> dict:
    """Send the signup confirmation again. A missing account gets the same sentence."""
    from ui.accounts import normalize_email

    if directory is None:
        raise ApiError(400, "Email confirmation is not available for this account.")
    if normalize_email(email) is None:
        raise ApiError(400, "Enter an email address.")
    try:
        directory.resend_signup(email, redirect_to=confirm_redirect_url(origin))
    except CloudAuthError as exc:
        if _is_absent_account(exc):
            return {"ok": True, "message": RESEND_SENT}
        raise_auth(exc)
    return {"ok": True, "message": RESEND_SENT}


def confirm_email(
    directory,
    token: str,
    *,
    access_token: str = "",
    refresh_token: str = "",
    link_type: str = "",
) -> dict:
    """Finish a signup or email-change link. The browser still has to log in."""
    if directory is None:
        raise ApiError(400, "Email confirmation is not available for this account.")
    try:
        outcome = directory.confirm_link(
            token,
            access_token=access_token,
            refresh_token=refresh_token,
            link_type=link_type,
        )
    except CloudAuthError as exc:
        raise_auth(exc)
    if not isinstance(outcome, dict):
        raise ApiError(400, CONFIRM_INVALID)
    return outcome


def change_email_for(
    app,
    directory,
    principal: Principal,
    password: str,
    new_email: str,
    origin: str,
) -> dict:
    if principal.kind == "hosted":
        if directory is None or not isinstance(principal.token, str):
            raise ApiError(401, "Sign in again.")
        try:
            updated = directory.change_email(
                principal.token,
                password,
                new_email,
                redirect_to=confirm_redirect_url(origin),
            )
        except CloudAuthError as exc:
            raise_auth(exc)
        _rewrite_hosted_email(directory, principal.sid, updated)
        principal.email = updated
        if isinstance(directory, MemoryDirectory):
            message = "Email updated."
        else:
            # Secure email change keeps the old address until the mail is confirmed.
            # profiles.email is not written here. Migration 005 locks that column.
            message = "Check your email to confirm the new address."
        return {"ok": True, "email": updated, "message": message}
    if principal.accounts_path is None or not isinstance(principal.seal, str):
        raise ApiError(401, "Sign in again.")
    try:
        updated = change_email(
            principal.accounts_path,
            principal.email,
            principal.seal,
            password,
            new_email,
        )
    except AccountError as exc:
        raise_auth(exc)
    update_local_session(app, principal.sid, email=updated)
    principal.email = updated
    return {"ok": True, "email": updated, "message": "Email updated."}


def _rewrite_hosted_email(directory, sid: str, email: str) -> None:
    try:
        row = directory.load_hosted_session(sid)
    except CloudAuthError:
        return
    if not isinstance(row, dict):
        return
    row = dict(row)
    row["email"] = email
    try:
        directory.update_hosted_session(sid, row)
    except CloudAuthError:
        return


def delete_account_for(
    directory,
    principal: Principal,
    *,
    email: str,
    password: str,
    app=None,
    keep_review: bool = False,
) -> None:
    """Remove the account. Hosted deletes use the signed-in client, then the service role.

    The local form also requires the typed email and the password. The hosted
    form in Streamlit only requires the confirm checkbox, which the route checks.
    Strava is deauthorized only after those checks pass, and before the rows go.

    keep_review starts false. False removes the review with the profile.
    True keeps the review text, clears the username and the self-reported 800,
    and leaves that review off the public page. A local file has no public review.
    """
    if principal.kind == "hosted":
        if directory is None or not isinstance(principal.token, str):
            raise ApiError(401, "Sign in again.")
        from ui.reviews_store import (
            begin_account_delete_review,
            finish_account_delete_review,
            undo_account_delete_review,
        )

        restore = begin_account_delete_review(directory, principal.user_id, keep=keep_review is True)
        key = service_key_for(directory)
        try:
            directory.delete_user(principal.token, key)
        except CloudAuthError as exc:
            undo_account_delete_review(directory, principal.user_id, restore)
            raise_auth(exc)
        finish_account_delete_review(directory, principal.user_id, keep=keep_review is True)
        return
    if keep_review:
        raise ApiError(400, "A local account has no public review to keep.")
    typed = email.strip().casefold() if isinstance(email, str) else ""
    if typed != principal.email.strip().casefold():
        raise ApiError(400, "Confirm with your email to delete this account.")
    if principal.accounts_path is None or not isinstance(principal.seal, str):
        raise ApiError(401, "Sign in again.")
    if authenticate(principal.accounts_path, principal.email, password) is None:
        try:
            delete_account(principal.accounts_path, principal.email, principal.seal, password)
        except AccountError as exc:
            raise_auth(exc)
        return
    try:
        delete_account(principal.accounts_path, principal.email, principal.seal, password)
    except AccountError as exc:
        raise_auth(exc)


def reset_seasons_for(principal: Principal, directory) -> None:
    """Remove stored seasons. The account stays."""
    if principal.kind == "hosted":
        if directory is None or not isinstance(principal.token, str):
            raise ApiError(401, "Sign in again.")
        try:
            directory.reset_seasons(principal.token)
        except CloudAuthError as exc:
            raise_auth(exc)
        return
    if principal.accounts_path is None or not isinstance(principal.seal, str):
        raise ApiError(401, "Sign in again.")
    path = principal.accounts_path
    email = principal.email
    seal = principal.seal
    try:
        from services.season_store import delete_local_plans

        delete_local_plans(path, email, seal)
        from api.state import STATE_PREFIX

        keys = record_keys(path, email, seal, STATE_PREFIX)
        if isinstance(keys, list) and keys:
            delete_exact(path, email, seal, keys)
    except AccountError as exc:
        raise_auth(exc)


def google_start(directory) -> dict:
    if directory is None:
        raise ApiError(503, ACCOUNTS_UNAVAILABLE)
    redirect = google_redirect_uri()
    try:
        url = directory.google_url(redirect)
    except CloudAuthError as exc:
        raise_auth(exc)
    return {"url": url, "redirect_uri": redirect}


def google_id_token(directory, token: str, nonce: str) -> dict:
    """Finish a Google Identity Services sign-in with the same session cookie."""
    if directory is None:
        raise ApiError(503, ACCOUNTS_UNAVAILABLE)
    if not _id_token_shape(token) or not _nonce_shape(nonce):
        raise ApiError(400, "Sign-in could not be finished. Try again.")
    try:
        session = directory.sign_in_with_id_token(token, nonce)
        sid, issued = open_hosted(directory, session)
    except CloudAuthError as exc:
        raise ApiError(400, str(exc)) from exc
    return _google_body(directory, session, sid, issued)


def _id_token_shape(token: str) -> bool:
    if not isinstance(token, str) or len(token) > 8192 or any(char.isspace() for char in token):
        return False
    parts = token.split(".")
    return len(parts) == 3 and all(parts)


def _nonce_shape(nonce: str) -> bool:
    if not isinstance(nonce, str) or len(nonce) < 16 or len(nonce) > 256:
        return False
    return all(char.isalnum() or char in "-_" for char in nonce)


def google_finish(directory, code: str, flow: str) -> dict:
    if directory is None:
        raise ApiError(503, ACCOUNTS_UNAVAILABLE)
    try:
        session = directory.exchange_code(code, flow or None)
        sid, issued = open_hosted(directory, session)
    except CloudAuthError as exc:
        raise ApiError(400, str(exc)) from exc
    body = _google_body(directory, session, sid, issued)
    body["redirect_uri"] = google_redirect_uri()
    return body


def _google_body(directory, session: dict, sid: str, issued: int) -> dict:
    """The Google session. A new account with no handle still needs one.

    An account that already existed is not sent through that step. The
    account name is returned for the private profile and is not a greeting.
    """
    from api.username_flow import apply_pending, read_state

    apply_pending(directory, session)
    handle = ""
    try:
        saved = read_state(
            kind="hosted",
            user_id=str(session.get("user_id") or ""),
            email=str(session.get("email") or ""),
            token=str(session.get("access_token") or ""),
            directory=directory,
            accounts_path=None,
        )
        handle = str(saved.get("username") or "")
    except ApiError:
        handle = ""
    fresh = session.get("fresh") is True
    return {
        "sid": sid,
        "issued": issued,
        "email": session.get("email") or "",
        "display_name": session.get("display_name") or "",
        "kind": "hosted",
        "username": handle,
        "needs_username": fresh and handle == "",
    }


def code_from_authorize_url(url: str) -> str:
    """The code on a memory-directory Google link. A real authorize URL has none."""
    found = parse_qs(urlparse(url).query).get("code") or []
    return found[0] if found else ""
