# reviews_store.py — one review row per account. The service role writes it.

"""Memory, a sealed local record, or the reviews table.

A refused write never reaches this module. The row holds the account id,
the text, the reason code, the kept flag, the time, and the self-reported
800. Email, the form token, and a captcha payload stay off the row.
The log stores a reason code and no body.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from api.errors import ApiError
from api.identity import Principal
from api.username_flow import read_state
from ui.accounts import AccountError, last_key, read_record, record_keys, write_record
from ui.cloud_store import CloudAuthError, MemoryDirectory
from ui.past_seasons import KEY_PREFIX
from ui.review_limits import claim_post, release_post
from ui.reviews import (
    LIMIT_REFUSED,
    PR_LABEL,
    REVIEW_DELETED,
    REVIEW_MISSING,
    RULE_VERSION,
    STORE_CODES,
    message_for,
    revalidate_secret,
)

REVIEW_RECORD = "rio.api.reviews.v1"
_SELECT = "id,body,reason_code,kept,created_at,pr_text,pr_label"
_UNAVAILABLE = "Reviews could not be saved. Run migration 030."


def account_facts(principal: Principal, directory) -> dict:
    """Eligibility facts for this account. This does not write a review."""
    try:
        return {
            "email_confirmed": _confirmed(principal, directory),
            "used_rio": _used(principal, directory),
            "username": _username(principal, directory),
            "has_review": load_row(principal, directory) is not None,
        }
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def load_review(principal: Principal, directory) -> dict | None:
    """This account's review for the form, or None. The account id stays off it."""
    try:
        return _view(load_row(principal, directory))
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def save_review(
    principal: Principal,
    directory,
    *,
    body: str,
    pr: str,
    pr_seconds: str,
    reason_code: str,
    editing: bool,
) -> dict:
    """Insert or replace this account's one review. A second insert writes nothing."""
    if reason_code not in STORE_CODES:
        raise ApiError(400, message_for(reason_code), reason_code=reason_code)
    try:
        current = load_row(principal, directory)
        if current is not None and not editing:
            raise ApiError(400, message_for(LIMIT_REFUSED), reason_code=LIMIT_REFUSED)
        if current is None and editing:
            raise ApiError(400, "You do not have a review to edit.", reason_code=REVIEW_MISSING)
        if current is None:
            counted = claim_post(principal, directory)
            if counted != 1:
                raise ApiError(400, message_for(LIMIT_REFUSED), reason_code=LIMIT_REFUSED)
            row = _new_row(principal.user_id, body, pr, pr_seconds, reason_code)
            try:
                _insert(principal, directory, row)
            except ApiError:
                _release_unwritten(principal, directory)
                raise
            _log(principal, directory, row["id"], reason_code)
        else:
            row = dict(current)
            row["body"] = body
            row["pr_text"] = pr
            row["pr_seconds"] = pr_seconds
            row["pr_label"] = PR_LABEL
            row["reason_code"] = reason_code
            _replace(principal, directory, row)
            _log(principal, directory, str(row.get("id") or ""), reason_code)
        note_revalidate(directory)
        viewed = _view(row)
        if viewed is None:
            raise ApiError(503, _UNAVAILABLE)
        return viewed
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def delete_review(principal: Principal, directory) -> None:
    """Remove this account's review. The log records the reason and no body."""
    try:
        current = load_row(principal, directory)
        if current is None:
            raise ApiError(400, "You do not have a review to delete.", reason_code=REVIEW_MISSING)
        release_post(principal, directory)
        review_id = str(current.get("id") or "")
        _log(principal, directory, review_id, REVIEW_DELETED)
        _remove(principal, directory)
        note_revalidate(directory)
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def _release_unwritten(principal: Principal, directory) -> None:
    """Give the count back when the insert did not leave a row."""
    try:
        if load_row(principal, directory) is not None:
            return
        release_post(principal, directory)
    except ApiError:
        return


def note_revalidate(directory) -> None:
    """Count a cache drop when the revalidate secret is set.

    The secret stays on the server. The public page that reads the drop
    is a later PR. A missing secret skips the count and still keeps the row.
    """
    if not revalidate_secret() or directory is None:
        return
    current = getattr(directory, "reviews_revalidate_n", 0)
    try:
        count = int(current)
    except (TypeError, ValueError):
        count = 0
    setattr(directory, "reviews_revalidate_n", count + 1)


def load_row(principal: Principal, directory) -> dict | None:
    """The stored row, including the account id. Callers that reply use _view."""
    if principal.kind == "local" or directory is None:
        return _local_row(principal)
    if _memory(directory):
        found = _memory_bag(directory).get(principal.user_id)
        return dict(found) if isinstance(found, dict) else None
    return _hosted_row(directory, principal.user_id)


def _view(row: dict | None) -> dict | None:
    if not isinstance(row, dict):
        return None
    pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
    seconds = row.get("pr_seconds") if isinstance(row.get("pr_seconds"), str) else ""
    return {
        "id": str(row.get("id") or ""),
        "body": str(row.get("body") or ""),
        "pr": pr,
        "pr_label": PR_LABEL,
        "pr_seconds": seconds,
        "created_at": _stamp(row.get("created_at")),
        "reason_code": str(row.get("reason_code") or ""),
        "rule_version": RULE_VERSION,
    }


def _new_row(user_id: str, body: str, pr: str, pr_seconds: str, reason_code: str) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "body": body,
        "reason_code": reason_code,
        "kept": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "pr_text": pr,
        "pr_seconds": pr_seconds,
        "pr_label": PR_LABEL,
    }


def _confirmed(principal: Principal, directory) -> bool:
    """A local file has no confirmation mail, so that account counts as confirmed."""
    if principal.kind == "local" or directory is None:
        return True
    if _memory(directory):
        user = directory.users.get(principal.user_id)
        return bool(isinstance(user, dict) and user.get("email_confirmed_at"))
    found = directory.verified_user(principal.token)
    if not isinstance(found, dict):
        return False
    return bool(found.get("email_confirmed_at"))


def _used(principal: Principal, directory) -> bool:
    """True when this account has a stored season or a logged result."""
    if principal.kind == "local" or directory is None:
        keys = record_keys(principal.accounts_path, principal.email, principal.seal, KEY_PREFIX)
        if keys is None:
            raise ApiError(401, "Sign in again.")
        return len(keys) > 0
    if _memory(directory):
        plans = directory.plans.get(principal.user_id)
        results = directory.results.get(principal.user_id)
        return _nonempty(plans) or _nonempty(results)
    client = _service(directory)
    for table in ("plans", "results"):
        found = client.table(table).select("id").eq("user_id", principal.user_id).limit(1).execute()
        if _rows(found):
            return True
    return False


def _username(principal: Principal, directory) -> str:
    state = read_state(
        kind=principal.kind,
        user_id=principal.user_id,
        email=principal.email,
        token=principal.token or "",
        directory=directory,
        accounts_path=principal.accounts_path,
    )
    handle = state.get("username") if isinstance(state, dict) else ""
    return handle if isinstance(handle, str) else ""


def _memory(directory) -> bool:
    return isinstance(directory, MemoryDirectory)


def _memory_bag(directory) -> dict:
    bag = getattr(directory, "api_reviews", None)
    if not isinstance(bag, dict):
        bag = {}
        setattr(directory, "api_reviews", bag)
    return bag


def _memory_log(directory) -> list:
    found = getattr(directory, "api_review_log", None)
    if not isinstance(found, list):
        found = []
        setattr(directory, "api_review_log", found)
    return found


def _insert(principal: Principal, directory, row: dict) -> None:
    if principal.kind == "local" or directory is None:
        _local_write(principal, row)
        return
    if _memory(directory):
        _memory_bag(directory)[principal.user_id] = dict(row)
        return
    payload = {
        "id": row["id"],
        "user_id": principal.user_id,
        "body": row["body"],
        "reason_code": row["reason_code"],
        "kept": False,
        "pr_text": row["pr_text"],
        "pr_label": PR_LABEL,
    }
    try:
        result = _service(directory).table("reviews").insert(payload).execute()
    except Exception as exc:
        if _unique(exc):
            raise ApiError(400, message_for(LIMIT_REFUSED), reason_code=LIMIT_REFUSED) from exc
        raise ApiError(503, _UNAVAILABLE) from exc
    stored = _rows(result)
    if stored:
        row["id"] = str(stored[0].get("id") or row["id"])
        stamped = _stamp(stored[0].get("created_at"))
        if stamped:
            row["created_at"] = stamped


def _replace(principal: Principal, directory, row: dict) -> None:
    if principal.kind == "local" or directory is None:
        _local_write(principal, row)
        return
    if _memory(directory):
        _memory_bag(directory)[principal.user_id] = dict(row)
        return
    payload = {
        "body": row["body"],
        "reason_code": row["reason_code"],
        "pr_text": row["pr_text"],
        "pr_label": PR_LABEL,
    }
    try:
        _service(directory).table("reviews").update(payload).eq("user_id", principal.user_id).execute()
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc


def _remove(principal: Principal, directory) -> None:
    if principal.kind == "local" or directory is None:
        _local_write(principal, None)
        return
    if _memory(directory):
        _memory_bag(directory).pop(principal.user_id, None)
        return
    try:
        _service(directory).table("reviews").delete().eq("user_id", principal.user_id).execute()
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc


def _hosted_row(directory, user_id: str) -> dict | None:
    try:
        found = (
            _service(directory)
            .table("reviews")
            .select(_SELECT)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        raise ApiError(503, "Reviews could not be loaded. Run migration 030.") from exc
    rows = _rows(found)
    if not rows:
        return None
    row = dict(rows[0])
    row["user_id"] = user_id
    pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
    row["pr_seconds"] = _seconds(pr)
    row["pr_label"] = PR_LABEL
    return row


def _log(principal: Principal, directory, review_id: str, reason_code: str) -> None:
    """A reason code only. The review text is not copied here."""
    if reason_code not in STORE_CODES and reason_code != REVIEW_DELETED:
        return
    entry = {"review_id": review_id, "actor_id": principal.user_id, "reason_code": reason_code}
    if principal.kind == "local" or directory is None or _memory(directory):
        if directory is not None and _memory(directory):
            _memory_log(directory).append(entry)
        elif principal.kind == "local" or directory is None:
            _local_log(principal, entry)
        return
    try:
        _service(directory).table("review_log").insert(
            {
                "review_id": review_id or None,
                "actor_id": principal.user_id,
                "reason_code": reason_code,
            }
        ).execute()
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc


def _service(directory):
    key = getattr(directory, "service_key", "")
    if not isinstance(key, str) or not key.strip() or not hasattr(directory, "_client"):
        raise ApiError(503, _UNAVAILABLE)
    return directory._client(key)


def _local_state(principal: Principal) -> dict:
    raw = read_record(principal.accounts_path, principal.email, principal.seal, REVIEW_RECORD)
    if not isinstance(raw, str) or not raw.strip():
        return {"review": None, "log": []}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {"review": None, "log": []}
    if not isinstance(parsed, dict):
        return {"review": None, "log": []}
    review = parsed.get("review")
    log = parsed.get("log")
    return {
        "review": review if isinstance(review, dict) else None,
        "log": [item for item in log if isinstance(item, dict)] if isinstance(log, list) else [],
    }


def _local_row(principal: Principal) -> dict | None:
    review = _local_state(principal).get("review")
    return dict(review) if isinstance(review, dict) else None


def _local_write(principal: Principal, row: dict | None) -> None:
    state = _local_state(principal)
    state["review"] = row
    _local_save(principal, state)


def _local_log(principal: Principal, entry: dict) -> None:
    state = _local_state(principal)
    log = state.get("log")
    if not isinstance(log, list):
        log = []
    log.append(entry)
    state["log"] = log
    _local_save(principal, state)


def _local_save(principal: Principal, state: dict) -> None:
    review = state.get("review") if isinstance(state.get("review"), dict) else None
    log = []
    for item in state.get("log") or []:
        if not isinstance(item, dict):
            continue
        log.append(
            {
                "review_id": str(item.get("review_id") or ""),
                "actor_id": str(item.get("actor_id") or ""),
                "reason_code": str(item.get("reason_code") or ""),
            }
        )
    body = json.dumps({"review": review, "log": log}, separators=(",", ":"), sort_keys=True)
    previous = last_key(principal.accounts_path, principal.email, principal.seal)
    write_record(principal.accounts_path, principal.email, principal.seal, REVIEW_RECORD, body)
    if isinstance(previous, str) and previous and previous != REVIEW_RECORD:
        kept = read_record(principal.accounts_path, principal.email, principal.seal, previous)
        if isinstance(kept, str) and kept:
            write_record(principal.accounts_path, principal.email, principal.seal, previous, kept)


def _seconds(pr: str) -> str:
    if not pr:
        return ""
    try:
        from ui.reviews import parse_pr

        _text, seconds = parse_pr(pr)
    except Exception:
        return ""
    return seconds


def _rows(result) -> list[dict]:
    data = getattr(result, "data", None)
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    return []


def _nonempty(value: object) -> bool:
    return isinstance(value, list) and len(value) > 0


def _stamp(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if value is None:
        return ""
    return str(value)


def _unique(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "23505" in text or "duplicate key" in text or "reviews_user_id" in text
