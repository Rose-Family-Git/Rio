# coach_request_store.py — coach applications. The service role writes.

"""Pending, approved, and declined coach requests.

Hosted rows live in public.coach_requests. The memory directory and a
local process keep the same rows in this process. profiles.role is not
written here. Approve uses directory.set_role, the same path as Admin.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from api.account_flow import service_key_for
from api.errors import ApiError
from ui.access import viewer_is_admin
from ui.accounts import normalize_email
from ui.cloud_store import CloudAuthError, MemoryDirectory

NAME_MAX = 80
TEAM_MAX = 80
GOALS_MAX = 2000
STATUSES = ("pending", "approved", "declined")
SUBMIT_KEYS = ("full_name", "team_or_club", "confirmed_adult_18_plus", "coaching_goals")

REASON_PENDING = "coach_request_pending"
REASON_DUPLICATE = "coach_request_duplicate"
REASON_ROLE = "coach_request_role"
REASON_INVALID = "coach_request_invalid"
REASON_MISSING = "coach_request_missing"
REASON_REVIEWED = "coach_request_reviewed"
REASON_APPROVED = "coach_request_approved"
REASON_DECLINED = "coach_request_declined"
REASON_NONE = "coach_request_none"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _rows(result) -> list:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def public_row(row: dict) -> dict:
    return {
        "id": str(row.get("id") or ""),
        "status": row.get("status") if row.get("status") in STATUSES else "pending",
        "full_name": _text(row.get("full_name")),
        "team_or_club": _text(row.get("team_or_club")),
        "confirmed_adult_18_plus": row.get("confirmed_adult_18_plus") is True,
        "coaching_goals": _text(row.get("coaching_goals")),
        "created_at": row.get("created_at") or "",
        "reviewed_at": row.get("reviewed_at"),
        "email": _text(row.get("email")),
    }


def applicant_view(row: dict | None) -> dict | None:
    if not isinstance(row, dict):
        return None
    packed = public_row(row)
    packed.pop("email", None)
    return packed


def parse_submit(payload: dict) -> dict:
    extra = [key for key in payload if key not in SUBMIT_KEYS]
    if extra:
        raise ApiError(422, "Send the coach request fields only.", reason_code=REASON_INVALID)
    name = _text(payload.get("full_name"))
    team = payload.get("team_or_club")
    team_text = "" if team is None else (_text(team) if isinstance(team, str) else None)
    goals = _text(payload.get("coaching_goals"))
    adult = payload.get("confirmed_adult_18_plus")
    if not name or len(name) > NAME_MAX:
        raise ApiError(422, "Enter your name.", reason_code=REASON_INVALID)
    if team_text is None or len(team_text) > TEAM_MAX:
        raise ApiError(422, "Team or club name is too long.", reason_code=REASON_INVALID)
    if adult is not True:
        raise ApiError(422, "Confirm you are 18 or older.", reason_code=REASON_INVALID)
    if not goals or len(goals) > GOALS_MAX:
        raise ApiError(422, "Describe your coaching goals and background.", reason_code=REASON_INVALID)
    return {
        "full_name": name,
        "team_or_club": team_text,
        "confirmed_adult_18_plus": True,
        "coaching_goals": goals,
    }


def _memory_bag(directory) -> list:
    found = getattr(directory, "coach_requests", None)
    if not isinstance(found, list):
        found = []
        directory.coach_requests = found
    return found


def _local_bag(app) -> list:
    found = getattr(app.state, "coach_requests", None)
    if not isinstance(found, list):
        found = []
        app.state.coach_requests = found
    return found


def _hosted_client(directory):
    key = service_key_for(directory)
    if directory is None or not key or isinstance(directory, MemoryDirectory):
        return None
    client = getattr(directory, "_client", None)
    if not callable(client):
        return None
    return directory._client(key)


def _role_of(directory, user_id: str) -> str:
    if directory is None:
        return "athlete"
    if isinstance(directory, MemoryDirectory):
        user = directory.users.get(user_id) if isinstance(directory.users, dict) else None
        role = user.get("role") if isinstance(user, dict) else None
        return role if role in ("athlete", "coach", "admin") else "athlete"
    key = service_key_for(directory)
    client_fn = getattr(directory, "_client", None)
    if not key or not callable(client_fn):
        return "athlete"
    try:
        rows = _rows(directory._client(key).table("profiles").select("id,role").eq("id", user_id).execute())
    except Exception:
        return "athlete"
    if not rows:
        return "athlete"
    role = rows[0].get("role")
    return role if role in ("athlete", "coach", "admin") else "athlete"


def _refuse_role(who) -> None:
    if viewer_is_admin(who.email):
        raise ApiError(409, "This account cannot apply to coach.", reason_code=REASON_ROLE)


def latest_for(app, directory, user_id: str) -> dict | None:
    rows = list_for_user(app, directory, user_id)
    if not rows:
        return None
    rows.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
    return rows[0]


def list_for_user(app, directory, user_id: str) -> list[dict]:
    client = _hosted_client(directory)
    if client is not None:
        try:
            return _rows(
                client.table("coach_requests")
                .select(
                    "id,user_id,email,full_name,team_or_club,confirmed_adult_18_plus,"
                    "coaching_goals,status,created_at,reviewed_at,reviewed_by"
                )
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:
            raise ApiError(400, "The coach request could not be read.") from exc
    bag = _memory_bag(directory) if directory is not None else _local_bag(app)
    return [row for row in bag if isinstance(row, dict) and row.get("user_id") == user_id]


def list_all(app, directory) -> list[dict]:
    client = _hosted_client(directory)
    if client is not None:
        try:
            rows = _rows(
                client.table("coach_requests")
                .select(
                    "id,user_id,email,full_name,team_or_club,confirmed_adult_18_plus,"
                    "coaching_goals,status,created_at,reviewed_at,reviewed_by"
                )
                .execute()
            )
        except Exception as exc:
            raise ApiError(400, "The coach requests could not be read.") from exc
    else:
        bag = _memory_bag(directory) if directory is not None else _local_bag(app)
        rows = [row for row in bag if isinstance(row, dict)]
    rows.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
    return rows


def _pending_for(app, directory, user_id: str) -> dict | None:
    for row in list_for_user(app, directory, user_id):
        if row.get("status") == "pending":
            return row
    return None


def create_request(app, directory, who, fields: dict) -> dict:
    _refuse_role(who)
    role = _role_of(directory, who.user_id)
    if role in ("coach", "admin"):
        raise ApiError(409, "This account cannot apply to coach.", reason_code=REASON_ROLE)
    if _pending_for(app, directory, who.user_id) is not None:
        raise ApiError(409, "A coach request is already waiting.", reason_code=REASON_DUPLICATE)
    email = normalize_email(who.email) or _text(who.email)
    row = {
        "id": str(uuid.uuid4()),
        "user_id": who.user_id,
        "email": email,
        "full_name": fields["full_name"],
        "team_or_club": fields["team_or_club"],
        "confirmed_adult_18_plus": True,
        "coaching_goals": fields["coaching_goals"],
        "status": "pending",
        "created_at": _now(),
        "reviewed_at": None,
        "reviewed_by": None,
    }
    client = _hosted_client(directory)
    if client is not None:
        try:
            stored = _rows(client.table("coach_requests").insert(row).execute())
        except Exception as exc:
            if _pending_for(app, directory, who.user_id) is not None:
                raise ApiError(409, "A coach request is already waiting.", reason_code=REASON_DUPLICATE) from exc
            raise ApiError(400, "The coach request could not be saved.") from exc
        if stored:
            return stored[0]
        return row
    bag = _memory_bag(directory) if directory is not None else _local_bag(app)
    bag.append(row)
    return row


def _find(app, directory, request_id: str) -> dict | None:
    wanted = _text(request_id)
    if not wanted:
        return None
    client = _hosted_client(directory)
    if client is not None:
        try:
            rows = _rows(client.table("coach_requests").select("*").eq("id", wanted).execute())
        except Exception:
            return None
        return rows[0] if rows else None
    bag = _memory_bag(directory) if directory is not None else _local_bag(app)
    for row in bag:
        if isinstance(row, dict) and str(row.get("id")) == wanted:
            return row
    return None


def _save_review(app, directory, row: dict, status: str, reviewer_id: str) -> dict:
    row["status"] = status
    row["reviewed_at"] = _now()
    row["reviewed_by"] = reviewer_id
    client = _hosted_client(directory)
    if client is None:
        return row
    try:
        stored = _rows(
            client.table("coach_requests")
            .update(
                {
                    "status": status,
                    "reviewed_at": row["reviewed_at"],
                    "reviewed_by": reviewer_id,
                }
            )
            .eq("id", row.get("id"))
            .eq("status", "pending")
            .execute()
        )
    except Exception as exc:
        raise ApiError(400, "The coach request could not be saved.") from exc
    return stored[0] if stored else row


def _promote(directory, user_id: str) -> None:
    role = _role_of(directory, user_id)
    if role == "admin":
        return
    if role == "coach":
        return
    key = service_key_for(directory)
    setter = getattr(directory, "set_role", None) if directory is not None else None
    if directory is None or not key or not callable(setter):
        raise ApiError(400, "Roles are set on the hosted account.", reason_code=REASON_ROLE)
    try:
        setter(user_id, "coach", key)
    except CloudAuthError as exc:
        raise ApiError(400, "This role could not be saved.", reason_code=REASON_ROLE) from exc


def review_request(app, directory, who, request_id: str, status: str) -> dict:
    row = _find(app, directory, request_id)
    if row is None:
        raise ApiError(404, "That coach request is not here.", reason_code=REASON_MISSING)
    if row.get("status") != "pending":
        raise ApiError(409, "That coach request is already reviewed.", reason_code=REASON_REVIEWED)
    if status == "approved":
        user_id = str(row.get("user_id") or "")
        email = row.get("email")
        if viewer_is_admin(email) or _role_of(directory, user_id) == "admin":
            saved = _save_review(app, directory, row, "approved", who.user_id)
            return saved
        _promote(directory, user_id)
        return _save_review(app, directory, row, "approved", who.user_id)
    return _save_review(app, directory, row, "declined", who.user_id)
