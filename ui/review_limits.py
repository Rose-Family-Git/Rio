# review_limits.py — one post per account, a hidden field, and a 4 second fill.

"""Supabase holds the post count. A restart and a second instance read it.

The hidden field is rio_hp_field. A filled value is refused. The form token is
signed with REVIEWS_FORM_SECRET from the environment. A post that arrives
less than 4 seconds after that signature is refused. The counter key is
the account id. The client address is not read. No captcha script is loaded.
"""

from __future__ import annotations

import json
import re
import threading

from api.errors import ApiError
from ui.accounts import AccountError, last_key, read_record, write_record
from ui.cloud_store import MemoryDirectory
from ui.reviews import TOKEN_TTL

HIDDEN_FIELD = "rio_hp_field"
HIDDEN_FIELD_LEGACY = "website"
HIDDEN_REFUSED = "hidden_refused"
FILL_REFUSED = "fill_refused"
POSTS = "posts"
POST_CAP = 1
MIN_FILL_SECONDS = 4
COUNTER_RECORD = "rio.api.review_counters.v1"
COUNTER_UNAVAILABLE = "Reviews could not be saved. Run migration 029."

_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_ROW_LOCKS: dict[int, threading.Lock] = {}


class CounterLedger:
    """A shared map of (account, name) to a count. The map is not copied."""

    def __init__(self, rows: dict[tuple[str, str], int]) -> None:
        self.rows = rows

    def bump(self, user_id: str, name: str) -> int | None:
        """Add one and return the new count. A bad name writes nothing."""
        if not isinstance(user_id, str) or not user_id or _NAME.fullmatch(name) is None:
            return None
        key = (user_id, name)
        with _rows_lock(self.rows):
            current = _whole(self.rows.get(key, 0))
            nxt = current + 1
            self.rows[key] = nxt
            return nxt

    def read(self, user_id: str, name: str) -> int:
        """The stored count, or 0 when this account has no row."""
        if not isinstance(user_id, str) or not user_id or _NAME.fullmatch(name) is None:
            return 0
        return _whole(self.rows.get((user_id, name), 0))

    def clear(self, user_id: str, name: str) -> None:
        """Remove this account's count. The other accounts stay."""
        if not isinstance(user_id, str) or not user_id or _NAME.fullmatch(name) is None:
            return
        with _rows_lock(self.rows):
            self.rows.pop((user_id, name), None)


def hidden_filled(value: object) -> bool:
    """True when the hidden field has any character. An empty string is empty."""
    if value is None:
        return False
    if not isinstance(value, str):
        return True
    return value != ""


def fill_too_fast(token: object, *, now: int) -> bool:
    """True when the post is under 4 seconds from the signed issue time.

    The issue time is the signed expiry minus the token life. A post at
    4 seconds is allowed. A token whose expiry cannot be read is refused.
    """
    issued = issued_at(token)
    if issued is None:
        return True
    return now - issued < MIN_FILL_SECONDS


def issued_at(token: object) -> int | None:
    """The signed issue time, or None when the token has no expiry."""
    if not isinstance(token, str) or token.count(".") != 1:
        return None
    expiry_text, _digest = token.split(".", 1)
    if not expiry_text.isdigit():
        return None
    return int(expiry_text) - TOKEN_TTL


def count_from_rpc(data: object) -> int | None:
    """The bigint from bump_counter. None when the call did not count."""
    if isinstance(data, bool) or data is None:
        return None
    if isinstance(data, int):
        return data if data >= 0 else None
    if isinstance(data, str) and data.isdigit():
        return int(data)
    if isinstance(data, list) and len(data) == 1:
        return count_from_rpc(data[0])
    if isinstance(data, dict):
        for key in ("bump_counter", "n"):
            if key in data:
                return count_from_rpc(data[key])
    return None


def claim_post(principal, directory) -> int:
    """Add one to this account's post count. The count stays in the shared store."""
    counted = _bump(principal, directory)
    if counted is None:
        raise ApiError(503, COUNTER_UNAVAILABLE)
    return counted


def release_post(principal, directory) -> None:
    """Clear this account's post count. A missing count stays missing."""
    _clear(principal, directory)


def release_account(directory, user_id: object) -> None:
    """Clear the post count for this account id. A missing count stays missing.

    An admin removal names the review's account, which is not the caller.
    """
    if not isinstance(user_id, str) or not user_id or directory is None:
        return
    if isinstance(directory, MemoryDirectory):
        CounterLedger(_memory_rows(directory)).clear(user_id, POSTS)
        return
    _remote_clear(directory, user_id)


def read_posts(principal, directory) -> int:
    """The file count or the in-memory count. A missing row is 0.

    A hosted count is the number bump_counter returns. This read does not
    call the database.
    """
    if _local(principal, directory):
        return _file_rows(principal).get(POSTS, 0)
    if isinstance(directory, MemoryDirectory):
        return CounterLedger(_memory_rows(directory)).read(principal.user_id, POSTS)
    return 0


def _bump(principal, directory) -> int | None:
    if _local(principal, directory):
        return _file_bump(principal)
    if isinstance(directory, MemoryDirectory):
        return CounterLedger(_memory_rows(directory)).bump(principal.user_id, POSTS)
    return _remote_bump(directory, principal.user_id)


def _clear(principal, directory) -> None:
    if _local(principal, directory):
        _file_clear(principal)
        return
    if isinstance(directory, MemoryDirectory):
        CounterLedger(_memory_rows(directory)).clear(principal.user_id, POSTS)
        return
    _remote_clear(directory, principal.user_id)


def _local(principal, directory) -> bool:
    return principal.kind == "local" or directory is None


def _memory_rows(directory) -> dict:
    rows = getattr(directory, "api_review_counters", None)
    if not isinstance(rows, dict):
        rows = {}
        setattr(directory, "api_review_counters", rows)
    return rows


def _file_bump(principal) -> int:
    _file_ready(principal)
    try:
        rows = _file_rows(principal)
        nxt = rows.get(POSTS, 0) + 1
        rows[POSTS] = nxt
        _file_write(principal, rows)
        return nxt
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def _file_clear(principal) -> None:
    _file_ready(principal)
    try:
        rows = _file_rows(principal)
        if POSTS not in rows:
            return
        rows.pop(POSTS, None)
        _file_write(principal, rows)
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def _file_ready(principal) -> None:
    if principal.accounts_path is None or not principal.email or not principal.seal:
        raise ApiError(401, "Sign in again.")


def _file_rows(principal) -> dict[str, int]:
    if principal.accounts_path is None:
        return {}
    try:
        raw = read_record(principal.accounts_path, principal.email, principal.seal, COUNTER_RECORD)
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return _clean_rows(parsed)


def _file_write(principal, rows: dict[str, int]) -> None:
    path = principal.accounts_path
    email = principal.email
    seal = principal.seal
    previous = last_key(path, email, seal)
    body = json.dumps(_clean_rows(rows), separators=(",", ":"), sort_keys=True)
    write_record(path, email, seal, COUNTER_RECORD, body)
    if isinstance(previous, str) and previous and previous != COUNTER_RECORD:
        kept = read_record(path, email, seal, previous)
        if isinstance(kept, str) and kept:
            write_record(path, email, seal, previous, kept)


def _remote_bump(directory, user_id: str) -> int | None:
    if not isinstance(user_id, str) or not user_id:
        return None
    try:
        result = _service(directory).rpc(
            "bump_counter",
            {"p_user_id": user_id, "p_name": POSTS},
        ).execute()
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(503, COUNTER_UNAVAILABLE) from exc
    counted = count_from_rpc(getattr(result, "data", None))
    if counted is None:
        raise ApiError(503, COUNTER_UNAVAILABLE)
    return counted


def _remote_clear(directory, user_id: str) -> None:
    if not isinstance(user_id, str) or not user_id:
        raise ApiError(503, COUNTER_UNAVAILABLE)
    try:
        (
            _service(directory)
            .table("review_counters")
            .delete()
            .eq("user_id", user_id)
            .eq("counter_name", POSTS)
            .execute()
        )
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(503, COUNTER_UNAVAILABLE) from exc


def _service(directory):
    key = getattr(directory, "service_key", "")
    if not isinstance(key, str) or not key.strip() or not hasattr(directory, "_client"):
        raise ApiError(503, COUNTER_UNAVAILABLE)
    return directory._client(key)


def _clean_rows(rows: dict) -> dict[str, int]:
    cleaned: dict[str, int] = {}
    for key, value in rows.items():
        if not isinstance(key, str) or _NAME.fullmatch(key) is None:
            continue
        whole = _whole(value)
        if whole:
            cleaned[key] = whole
    return cleaned


def _whole(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0
    return value


def _rows_lock(rows: dict) -> threading.Lock:
    key = id(rows)
    lock = _ROW_LOCKS.get(key)
    if lock is None:
        lock = threading.Lock()
        _ROW_LOCKS[key] = lock
    return lock
