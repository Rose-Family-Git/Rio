# identity.py — the signed-in athlete. The cookie holds an id, not a token.

"""Hosted sign-in uses the directory. Local sign-in uses the account file.

Both set rio_hosted to an opaque rio1. id. The Supabase tokens, and the
local seal key, stay on the server. The cookie is HttpOnly, Secure, and
SameSite=Lax. Lax is what the OAuth return already relies on. Nothing
here writes localStorage.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import wraps
from pathlib import Path

from fastapi import Response

from api.settings import ApiSettings
from ui.accounts import (
    AccountError,
    authenticate,
    read_local,
)
from ui.cloud_session import cookie_max_age, hosted_hash, hosted_sid, new_hosted_sid
from ui.cloud_store import CloudAuthError, MemoryDirectory, log_hosted_session, log_session_step

# Signup leaves this value. Chase sets coach with the service role, by hand.
_PROFILE_ROLES = ("athlete", "coach", "admin")

_SESSION_SECONDS = 24 * 60 * 60


@dataclass
class Principal:
    """Who this cookie is. token is the hosted access token. seal is local."""

    kind: str
    email: str
    display_name: str
    user_id: str
    role: str
    token: str | None
    refresh: str | None
    seal: str | None
    accounts_path: Path | None
    issued_at: int
    sid: str


def _age(issued_at: int) -> int:
    remaining = cookie_max_age(issued_at)
    if remaining < 1:
        return 0
    return remaining


def set_session_cookie(response: Response, settings: ApiSettings, sid: str, issued_at: int) -> None:
    """The browser value is the id. Scripts on the page cannot read it."""
    response.set_cookie(
        key=settings.cookie_name,
        value=sid,
        max_age=_age(issued_at),
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )


def set_theme_cookie(response: Response, payload: dict) -> None:
    """A readable mirror of the saved theme so the next paint matches the account.

    Scripts read it before paint. It is not the session id, and sign-out leaves
    it so signed-out pages keep the chosen appearance.
    """
    prefs = payload.get("prefs") if isinstance(payload, dict) else None
    theme = prefs.get("theme") if isinstance(prefs, dict) else None
    if theme not in ("light", "dark", "system"):
        return
    response.set_cookie(
        key="rio_theme",
        value=theme,
        max_age=400 * 24 * 60 * 60,
        path="/",
        secure=True,
        httponly=False,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: ApiSettings) -> None:
    response.delete_cookie(
        settings.cookie_name,
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )


def _local_sessions(app) -> dict:
    bag = getattr(app.state, "local_sessions", None)
    if not isinstance(bag, dict):
        bag = {}
        app.state.local_sessions = bag
    return bag


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _known_role(value: object) -> str:
    if isinstance(value, str) and value in _PROFILE_ROLES:
        return value
    return "athlete"


def _role_from_profiles(directory, token: str, user_id: str) -> str:
    """The role column on this account's profile.

    The read uses the user token. The service role is not used. A miss
    stays athlete, which is what signup writes. A local account has no
    profile row, so the caller leaves that role athlete.
    """
    try:
        if isinstance(directory, MemoryDirectory):
            user = directory.users.get(user_id)
            if isinstance(user, dict):
                return _known_role(user.get("role"))
            return "athlete"
        client_for = getattr(directory, "_user_client", None)
        if not callable(client_for):
            return "athlete"
        client = client_for(token)
        query = client.table("profiles").select("role").eq("id", user_id)
        limit = getattr(query, "limit", None)
        if callable(limit):
            query = limit(1)
        found = _rows(query.execute())
    except Exception:
        return "athlete"
    if not found:
        return "athlete"
    return _known_role(found[0].get("role"))


def _expired(issued_at: object, *, now: int | None = None) -> bool:
    if isinstance(issued_at, bool) or not isinstance(issued_at, int):
        return True
    moment = int(time.time()) if now is None else int(now)
    return moment - issued_at >= _SESSION_SECONDS or moment < issued_at


def _remember_hosted(directory, session: dict, *, missing: str) -> tuple[str, int, dict]:
    """Store the directory session and return the opaque cookie id."""
    if not isinstance(session, dict) or not session.get("access_token"):
        raise CloudAuthError(missing)
    issued = int(time.time())
    record = {
        "access_token": session.get("access_token"),
        "refresh_token": session.get("refresh_token") or "",
        "user_id": session.get("user_id") or "",
        "email": session.get("email") or "",
        "display_name": session.get("display_name") or "",
        "issued_at": issued,
    }
    try:
        sid = directory.save_hosted_session(record)
    except CloudAuthError:
        raise
    except Exception as exc:
        log_hosted_session("save", exc, directory)
        raise CloudAuthError("Sign in again.") from exc
    return sid, issued, session


def sign_in_hosted(directory, email: str, password: str) -> tuple[str, int, dict]:
    """Directory sign-in, then an opaque session row. Tokens stay in that row."""
    session = directory.sign_in(email, password)
    from api.username_flow import apply_pending

    apply_pending(directory, session)
    from api.legal import apply_pending as apply_legal_pending
    from api.identity import Principal

    token = session.get("access_token") if isinstance(session, dict) else ""
    user_id = str(session.get("user_id") or "") if isinstance(session, dict) else ""
    if isinstance(token, str) and token and user_id:
        try:
            apply_legal_pending(
                Principal(
                    kind="hosted",
                    email=str(session.get("email") or ""),
                    display_name=str(session.get("display_name") or ""),
                    user_id=user_id,
                    role="athlete",
                    token=token,
                    refresh=None,
                    seal=None,
                    accounts_path=None,
                    issued_at=0,
                    sid="",
                ),
                directory,
            )
        except Exception:
            # Sign-in stays open. App data still fails closed until acceptance can be read.
            pass
    return _remember_hosted(directory, session, missing="Email or password does not match.")


def _remember_local(app, email: str, seal: str, name: str) -> tuple[str, int, dict]:
    """The seal stays under the cookie id. The cookie value is only the id."""
    issued = int(time.time())
    sid = new_hosted_sid()
    _local_sessions(app)[hosted_hash(sid)] = {
        "email": email,
        "seal": seal,
        "display_name": name,
        "issued_at": issued,
    }
    return sid, issued, {"email": email, "display_name": name, "user_id": email, "role": "athlete"}


def sign_in_local(app, path: Path, email: str, password: str) -> tuple[str, int, dict]:
    """The account file. The seal is stored under the cookie id, not in it."""
    found = authenticate(path, email, password)
    if found is None:
        raise AccountError("Email or password does not match.")
    cleaned, seal = found
    local = read_local(path, cleaned) or {}
    name = local.get("name") if isinstance(local.get("name"), str) else ""
    return _remember_local(app, cleaned, seal, name)


def update_local_session(app, sid: str, **fields: object) -> None:
    """Replace seal or email on this cookie. The cookie id stays."""
    row = _local_sessions(app).get(hosted_hash(sid))
    if not isinstance(row, dict):
        return
    for key, value in fields.items():
        if isinstance(value, str):
            row[key] = value


def sign_out(app, directory, sid: str | None) -> None:
    if not isinstance(sid, str) or not sid:
        return
    if directory is not None and hosted_sid(sid):
        try:
            directory.drop_hosted_session(sid)
        except CloudAuthError as exc:
            log_hosted_session("drop", exc, directory)
    _local_sessions(app).pop(hosted_hash(sid), None)


def _refresh_hosted(directory, sid: str, row: dict) -> dict | None:
    refresh = row.get("refresh_token")
    try:
        session = directory.refresh_session(refresh)
    except CloudAuthError as exc:
        log_hosted_session("refresh", exc, directory)
        return None
    if not isinstance(session, dict) or not session.get("access_token"):
        return None
    issued = row.get("issued_at")
    if isinstance(issued, str) and issued.isdigit():
        issued = int(issued)
    if isinstance(issued, bool) or not isinstance(issued, int):
        issued = int(time.time())
    updated = {
        "access_token": session.get("access_token"),
        "refresh_token": session.get("refresh_token") or refresh or "",
        "user_id": session.get("user_id") or row.get("user_id") or "",
        "email": session.get("email") or row.get("email") or "",
        "display_name": session.get("display_name") or row.get("display_name") or "",
        "issued_at": issued,
    }
    try:
        directory.update_hosted_session(sid, updated)
    except CloudAuthError as exc:
        log_hosted_session("update", exc, directory)
        return None
    return updated


def _principal_guard(read):
    """An unexpected failure signs the athlete out. The route answers 401."""

    @wraps(read)
    def wrapped(app, directory, accounts_path, raw):
        try:
            return read(app, directory, accounts_path, raw)
        except Exception as exc:
            log_hosted_session("resolve", exc, directory)
            return None

    return wrapped


@_principal_guard
def principal_from_cookie(app, directory, accounts_path: Path | None, raw: object) -> Principal | None:
    """The athlete for this cookie, or None when it is missing or expired."""
    if not hosted_sid(raw):
        return None
    sid = str(raw)
    if directory is not None:
        try:
            row = directory.load_hosted_session(sid)
        except CloudAuthError as exc:
            log_hosted_session("load", exc, directory)
            log_session_step("row load error", sid)
            return None
        if not isinstance(row, dict):
            log_session_step("row missing", sid)
            return None
        issued = row.get("issued_at")
        if isinstance(issued, str) and issued.isdigit():
            issued = int(issued)
        if _expired(issued):
            try:
                directory.drop_hosted_session(sid)
            except CloudAuthError as exc:
                log_hosted_session("drop", exc, directory)
            return None
        token = row.get("access_token")
        if not isinstance(token, str) or not token:
            log_session_step("decrypt failed or empty", sid)
            return None
        try:
            directory.user_id(token)
        except CloudAuthError:
            refreshed = _refresh_hosted(directory, sid, row)
            if refreshed is None:
                log_session_step("token rejected", sid)
                log_session_step("refresh failed", sid)
                try:
                    directory.drop_hosted_session(sid)
                except CloudAuthError as exc:
                    log_hosted_session("drop", exc, directory)
                return None
            row = refreshed
            token = str(row.get("access_token") or "")
        user_id = str(row.get("user_id") or "")
        return Principal(
            kind="hosted",
            email=str(row.get("email") or ""),
            display_name=str(row.get("display_name") or ""),
            user_id=user_id,
            role=_role_from_profiles(directory, token, user_id),
            token=token,
            refresh=str(row.get("refresh_token") or ""),
            seal=None,
            accounts_path=None,
            issued_at=int(issued),
            sid=sid,
        )
    row = _local_sessions(app).get(hosted_hash(sid))
    if not isinstance(row, dict) or accounts_path is None:
        return None
    issued = row.get("issued_at")
    if _expired(issued):
        _local_sessions(app).pop(hosted_hash(sid), None)
        return None
    email = row.get("email")
    seal = row.get("seal")
    if not isinstance(email, str) or not isinstance(seal, str):
        return None
    return Principal(
        kind="local",
        email=email,
        display_name=str(row.get("display_name") or ""),
        user_id=email,
        role="athlete",
        token=None,
        refresh=None,
        seal=seal,
        accounts_path=accounts_path,
        issued_at=int(issued),
        sid=sid,
    )
