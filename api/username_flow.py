# username_flow.py — one public handle per account.

"""Read and replace the handle. Rules stay in ui/usernames.py.

The save order is username_invalid, username_reserved, username_refused,
abuse_refused, username_taken, username_cooldown, username_set. A list hit
and a taken handle write nothing. A different handle within 30 days of the
last change writes nothing. The same handle is not a change.

The account name is not this handle. Callers that greet the athlete use
the handle, then the preferred nickname, and leave the account name out.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from api.errors import ApiError
from ui.accounts import local_username_rows, set_local_username
from ui.usernames import (
    USERNAME_INVALID,
    USERNAME_SET,
    USERNAME_TAKEN,
    check_shape,
    reason_for,
    REFUSED_MESSAGE,
)

USERNAME_COOLDOWN = "username_cooldown"
CHANGE_AFTER = timedelta(days=30)
_BANNED = ("score", "probability", "readiness", "readiness_score")

INVALID_MESSAGE = "Use 1 to 40 letters and digits, and include a letter."
TAKEN_MESSAGE = "That username is not available."
SAVED_MESSAGE = "Username saved."
_UNAVAILABLE = "A username could not be saved."


def reject_banned(body: object) -> None:
    """A score, probability, or readiness key is refused. Nothing is stored."""
    if not isinstance(body, dict):
        return
    if any(key in body for key in _BANNED):
        raise ApiError(400, "A plan with a score is rejected.")


def message_for(code: str, *, next_change_on: str | None = None) -> str:
    if code == USERNAME_INVALID:
        return INVALID_MESSAGE
    if code in ("username_reserved", "username_refused", "abuse_refused", USERNAME_TAKEN):
        return REFUSED_MESSAGE if code != USERNAME_TAKEN else TAKEN_MESSAGE
    if code == USERNAME_COOLDOWN and next_change_on:
        return f"You can change your username again on {next_change_on}."
    if code == USERNAME_COOLDOWN:
        return "You can change your username again in 30 days."
    if code == USERNAME_SET:
        return SAVED_MESSAGE
    return _UNAVAILABLE


def read_state(
    *,
    kind: str,
    user_id: str,
    email: str,
    token: str,
    directory,
    accounts_path: Path | None,
    now: datetime | None = None,
) -> dict:
    """This account's handle. An empty username means none is set."""
    moment = _now(now)
    try:
        row = _row(kind, user_id, email, token, directory, accounts_path)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc
    return _view(row, moment)


def write_username(
    candidate: object,
    *,
    kind: str,
    user_id: str,
    email: str,
    token: str,
    directory,
    accounts_path: Path | None,
    now: datetime | None = None,
) -> dict:
    """Apply the save order. A refusal writes nothing."""
    moment = _now(now)
    try:
        row = _row(kind, user_id, email, token, directory, accounts_path)
        code = _judge(candidate, kind, user_id, email, token, directory, accounts_path)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc
    if code != USERNAME_SET:
        raise ApiError(400, message_for(code), reason_code=code)
    stored = check_shape(candidate)
    if stored is None:
        raise ApiError(400, INVALID_MESSAGE, reason_code=USERNAME_INVALID)
    current = "" if row is None else str(row.get("username") or "")
    if current and current == stored:
        view = _view(row, moment)
        view["reason_code"] = USERNAME_SET
        view["message"] = SAVED_MESSAGE
        return view
    blocked, opens = _cooldown(None if row is None else row.get("updated_at"), moment)
    if current and blocked:
        raise ApiError(
            400,
            message_for(USERNAME_COOLDOWN, next_change_on=opens),
            reason_code=USERNAME_COOLDOWN,
        )
    stamp = moment.isoformat()
    try:
        _put(kind, user_id, email, token, directory, accounts_path, stored, stamp)
        saved = _row(kind, user_id, email, token, directory, accounts_path)
    except ApiError:
        raise
    except Exception as exc:
        if _unique(exc):
            raise ApiError(400, TAKEN_MESSAGE, reason_code=USERNAME_TAKEN) from exc
        raise ApiError(503, _UNAVAILABLE) from exc
    view = _view(saved or {"username": stored, "updated_at": stamp}, moment)
    view["reason_code"] = USERNAME_SET
    view["message"] = SAVED_MESSAGE
    return view


def judge_new(candidate: object, *, directory, accounts_path: Path | None, kind: str) -> str:
    """The save code for a handle that no account holds yet. This does not write."""
    return _judge(candidate, kind, "", "", "", directory, accounts_path)


def apply_pending(directory, session: dict) -> None:
    """Set the handle chosen at sign-up once this account can write.

    A handle that is already stored stays. A bad pending value is left unused.
    """
    if directory is None or not isinstance(session, dict):
        return
    pending = session.get("username_pending")
    if not isinstance(pending, str) or not pending.strip():
        return
    user_id = str(session.get("user_id") or "")
    token = str(session.get("access_token") or "")
    email = str(session.get("email") or "")
    if not user_id or not token:
        return
    try:
        current = read_state(
            kind="hosted",
            user_id=user_id,
            email=email,
            token=token,
            directory=directory,
            accounts_path=None,
        )
    except ApiError:
        return
    if current.get("username"):
        return
    try:
        write_username(
            pending,
            kind="hosted",
            user_id=user_id,
            email=email,
            token=token,
            directory=directory,
            accounts_path=None,
        )
    except ApiError:
        return


def greeting_name(principal, directory, preferred: object) -> tuple[str, str]:
    """The greeting and the handle. The account name is not either one.

    The handle wins. A preferred nickname is next. A blank pair is Welcome back.
    A read failure is a blank pair, so Home still opens.
    """
    try:
        state = read_state(
            kind=str(getattr(principal, "kind", "") or ""),
            user_id=str(getattr(principal, "user_id", "") or ""),
            email=str(getattr(principal, "email", "") or ""),
            token=str(getattr(principal, "token", "") or ""),
            directory=directory,
            accounts_path=getattr(principal, "accounts_path", None),
        )
    except ApiError:
        state = {"username": ""}
    handle = str(state.get("username") or "")
    if isinstance(preferred, str) and preferred.strip():
        return " ".join(preferred.split()), handle
    if handle:
        return handle, handle
    return "", handle


def _judge(
    candidate: object,
    kind: str,
    user_id: str,
    email: str,
    token: str,
    directory,
    accounts_path: Path | None,
) -> str:
    if check_shape(candidate) is None:
        return USERNAME_INVALID
    held = _held(kind, user_id, email, token, directory, accounts_path)
    return reason_for(candidate, held)


def _held(
    kind: str,
    user_id: str,
    email: str,
    _token: str,
    directory,
    accounts_path: Path | None,
) -> list[str]:
    if kind == "local" or directory is None:
        if accounts_path is None:
            return []
        owner = email or user_id
        return [
            row["username"]
            for row in local_username_rows(accounts_path)
            if row.get("email") != owner
        ]
    if _hosted(directory):
        return _hosted_held(directory, user_id)
    owner = user_id
    bag = _memory(directory)
    return [
        str(row.get("username") or "")
        for uid, row in bag.items()
        if uid != owner and isinstance(row, dict) and row.get("username")
    ]


def _hosted_held(directory, user_id: str) -> list[str]:
    """Handles held by someone else. The service role can see them. RLS cannot."""
    service = getattr(directory, "service_key", "") or ""
    if not isinstance(service, str) or not service.strip():
        return []
    client = directory._client(service)
    found = client.table("usernames").select("user_id,username").execute()
    rows = _data(found)
    held: list[str] = []
    for row in rows:
        if str(row.get("user_id") or "") == user_id:
            continue
        handle = row.get("username")
        if isinstance(handle, str) and handle:
            held.append(handle)
    return held


def _row(kind, user_id, email, token, directory, accounts_path) -> dict | None:
    if kind == "local" or directory is None:
        if accounts_path is None:
            return None
        owner = email or user_id
        for row in local_username_rows(accounts_path):
            if row.get("email") == owner:
                return row
        return None
    if _hosted(directory):
        return _hosted_row(directory, user_id, token)
    found = _memory(directory).get(user_id)
    if isinstance(found, dict):
        return found
    return None


def _put(kind, user_id, email, token, directory, accounts_path, username: str, stamp: str) -> None:
    if kind == "local" or directory is None:
        if accounts_path is None:
            raise ApiError(503, _UNAVAILABLE)
        set_local_username(accounts_path, email or user_id, username, stamp)
        return
    if _hosted(directory):
        _hosted_put(directory, user_id, token, username)
        return
    _memory(directory)[user_id] = {"username": username, "updated_at": stamp}


def _hosted(directory) -> bool:
    return directory is not None and hasattr(directory, "_user_client") and hasattr(directory, "_client")


def _memory(directory) -> dict:
    bag = getattr(directory, "api_usernames", None)
    if not isinstance(bag, dict):
        bag = {}
        setattr(directory, "api_usernames", bag)
    return bag


def _hosted_row(directory, user_id: str, token: str) -> dict | None:
    client = directory._user_client(token)
    found = (
        client.table("usernames")
        .select("username,updated_at")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    rows = _data(found)
    if not rows:
        return None
    return rows[0]


def _hosted_put(directory, user_id: str, token: str, username: str) -> None:
    client = directory._user_client(token)
    current = _hosted_row(directory, user_id, token)
    payload = {"user_id": user_id, "username": username, "username_key": username}
    table = client.table("usernames")
    if current is None:
        table.insert(payload).execute()
        return
    table.update({"username": username, "username_key": username}).eq("user_id", user_id).execute()


def _view(row: dict | None, now: datetime) -> dict:
    handle = ""
    updated = None
    if isinstance(row, dict):
        found = row.get("username")
        handle = found if isinstance(found, str) else ""
        updated = row.get("updated_at")
    blocked, opens = (False, None)
    if handle:
        blocked, opens = _cooldown(updated, now)
    return {
        "username": handle,
        "can_change": not blocked,
        "next_change_on": opens,
    }


def _cooldown(updated_at: object, now: datetime) -> tuple[bool, str | None]:
    moment = _moment(updated_at)
    if moment is None:
        return False, None
    opens = moment + CHANGE_AFTER
    if now >= opens:
        return False, None
    return True, opens.date().isoformat()


def _moment(value: object) -> datetime | None:
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            moment = datetime.fromisoformat(text)
        except ValueError:
            return None
    else:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _now(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _data(response: object) -> list[dict]:
    data = getattr(response, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    return []


def _unique(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "23505" in text or "duplicate key" in text or "usernames_username_key" in text
