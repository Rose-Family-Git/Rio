# reviews_store.py — one review row per account. The service role writes it.

"""Memory, a sealed local record, or the reviews table.

A refused write never reaches this module. The row holds the account id,
the text, the reason code, the kept flag, the time, and the self-reported
800. Email, the form token, and a captcha payload stay off the row.
The log stores a reason code and no body.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone

from api.errors import ApiError
from api.identity import Principal
from api.username_flow import read_state
from ui.access import viewer_is_admin
from ui.accounts import AccountError, last_key, read_record, record_keys, write_record
from ui.cloud_store import CloudAuthError, MemoryDirectory
from ui.past_seasons import KEY_PREFIX
from ui.review_limits import claim_post, release_account, release_post
from ui.review_prompt import PROMPT_SOURCES, clean_stars
from ui.reviews import (
    HOLD_REFUSED,
    LIMIT_REFUSED,
    MEDICAL,
    PR_LABEL,
    KEEP_FAILED,
    PUBLISHED,
    REASONS,
    REASON_REFUSED,
    REPLY_LABEL,
    REPLY_LIMIT,
    REPLY_REFUSED,
    REPLY_STORED,
    REPORT_DUPLICATE,
    REPORT_NOTED,
    REVALIDATE_HEADER,
    REVIEW_DELETED,
    REVIEW_KEPT_USER_CLEARED,
    REVIEW_MISSING,
    REVIEW_PUBLISHED,
    REVIEW_REMOVED_WITH_PROFILE,
    RULE_VERSION,
    STORE_CODES,
    days_left,
    evaluate_reply,
    hold_medical,
    message_for,
    parse_pr,
    reason_ok,
    review_visible,
    revalidate_request,
    revalidate_secret,
    visibility_code,
)

REVIEW_RECORD = "rio.api.reviews.v1"
_SELECT = "id,user_id,body,reason_code,kept,created_at,pr_text,pr_label,stars,prompt_source"
_PUBLIC_SELECT = "id,user_id,body,created_at,pr_text,pr_label,reason_code,stars"
_UNAVAILABLE = "Reviews could not be saved. Run migration 030."
_PUBLIC_UNAVAILABLE = "Reviews could not be loaded. Run migration 030."
_STARS_UNAVAILABLE = "Reviews could not be loaded. Run migration 038."
_STARS_SAVE_UNAVAILABLE = "Reviews could not be saved. Run migration 038."
PUBLIC_PAGE_SIZE = 20
PUBLIC_SORTS = ("newest", "oldest", "fastest", "slowest")
_REVIEW_ID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)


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


def public_reviews(directory, *, sort: object = "newest", page: object = "1") -> dict:
    """Published reviews that still have a username. Held and removed rows stay out.

    The service role reads. A null user id has no username, so a kept review
    is off this list. The 800 is labeled self-reported. It is not a mark.
    """
    chosen = sort if isinstance(sort, str) and sort in PUBLIC_SORTS else "newest"
    number = _page_number(page)
    ordered = _order_public(_collect_public(directory), chosen)
    start = (number - 1) * PUBLIC_PAGE_SIZE
    window = ordered[start : start + PUBLIC_PAGE_SIZE]
    founder_ids = _founder_ids(directory, [str(row.get("user_id") or "") for row in window])
    replies = _reply_bodies(directory, [str(row.get("id") or "") for row in window])
    return {
        "reviews": [
            _public_view(
                row,
                founder=str(row.get("user_id") or "") in founder_ids,
                reply=replies.get(str(row.get("id") or "")),
            )
            for row in window
        ],
        "total": len(ordered),
        "page": number,
        "page_size": PUBLIC_PAGE_SIZE,
        "sort": chosen,
    }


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
    stars: object = None,
    prompt_source: object = None,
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
            _stamp_prompt(row, stars, prompt_source, keep=False)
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
            row["pr_label"] = PR_LABEL if pr else ""
            row["reason_code"] = reason_code
            _stamp_prompt(row, stars, prompt_source, keep=True)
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


def begin_account_delete_review(directory, user_id: str, *, keep: bool) -> dict | None:
    """Mark a hosted review kept and clear its 800 before the profile goes.

    The default is to remove the review, so keep false changes nothing here.
    The profile-delete trigger then deletes that row. A memory directory
    settles in finish_account_delete_review, after the account is gone.
    A missing review is not an error. A failed keep stops the account delete.
    """
    if keep is not True or not isinstance(user_id, str) or not user_id or directory is None:
        return None
    if not _supabase(directory):
        return None
    try:
        row = _hosted_row(directory, user_id)
    except ApiError as exc:
        raise ApiError(400, KEEP_FAILED) from exc
    if row is None:
        return None
    pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
    previous = {"pr_text": pr, "pr_label": PR_LABEL if pr else ""}
    try:
        _service(directory).table("reviews").update(
            {"kept": True, "pr_text": None, "pr_label": None}
        ).eq("user_id", user_id).execute()
    except Exception as exc:
        raise ApiError(400, KEEP_FAILED) from exc
    return previous


def undo_account_delete_review(directory, user_id: str, restore: dict | None) -> None:
    """Put kept and the 800 back when the account delete did not finish."""
    if not isinstance(restore, dict) or not isinstance(user_id, str) or not user_id:
        return
    if not _supabase(directory):
        return
    pr = restore.get("pr_text") if isinstance(restore.get("pr_text"), str) else ""
    pr = pr.strip()
    payload = {
        "kept": False,
        "pr_text": pr or None,
        "pr_label": PR_LABEL if pr else None,
    }
    try:
        _service(directory).table("reviews").update(payload).eq("user_id", user_id).execute()
    except Exception:
        return


def finish_account_delete_review(directory, user_id: str, *, keep: bool) -> str | None:
    """Drop the public cache. On the memory stand-in, apply the profile trigger.

    A hosted database already ran reviews_on_profile_delete. This does not
    write the review text into the log. The username row is removed, so the
    handle is free. A kept review stays with no account and no 800.
    """
    note_revalidate(directory)
    if not isinstance(directory, MemoryDirectory) or not isinstance(user_id, str) or not user_id:
        return None
    names = getattr(directory, "api_usernames", None)
    if isinstance(names, dict):
        names.pop(user_id, None)
    release_account(directory, user_id)
    reports = getattr(directory, "api_review_reports", None)
    if isinstance(reports, list):
        for item in reports:
            if isinstance(item, dict) and item.get("reporter_id") == user_id:
                item["reporter_id"] = None
    bag = getattr(directory, "api_reviews", None)
    if not isinstance(bag, dict):
        return None
    row = bag.pop(user_id, None)
    if not isinstance(row, dict):
        return None
    review_id = str(row.get("id") or "") or None
    if keep is True:
        kept = dict(row)
        kept["kept"] = True
        kept["user_id"] = None
        kept["pr_text"] = ""
        kept["pr_label"] = ""
        kept["pr_seconds"] = ""
        kept.pop("username", None)
        bag[review_id or "kept-" + user_id] = kept
        _memory_log(directory).append(
            {
                "review_id": review_id,
                "actor_id": None,
                "reason_code": REVIEW_KEPT_USER_CLEARED,
            }
        )
        return REVIEW_KEPT_USER_CLEARED
    _memory_log(directory).append(
        {
            "review_id": None,
            "actor_id": None,
            "reason_code": REVIEW_REMOVED_WITH_PROFILE,
        }
    )
    return REVIEW_REMOVED_WITH_PROFILE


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
        _drop_reply(directory, review_id)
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


def report_review(principal: Principal, directory, review_id: object, reason_code: object) -> str:
    """Store one report from this signed-in account.

    The review row is not changed. A second report from the same account
    adds nothing. The report count is not a visibility input.
    """
    code = _chosen(reason_code)
    found = _require_review(directory, review_id)
    try:
        if _report_exists(directory, str(found["id"]), principal.user_id):
            return REPORT_DUPLICATE
        inserted = _insert_report(directory, str(found["id"]), principal.user_id, code)
        return REPORT_NOTED if inserted else REPORT_DUPLICATE
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def hold_review(principal: Principal, directory, review_id: object, reason_code: object) -> str:
    """Hold this review for a reason on REASONS. One log line, no body.

    Medical applies only while REVIEWS_HOLD_MEDICAL is on. A report count
    is not read. The stored code is not published, so the row is not public.
    """
    code = _chosen(reason_code)
    found = _require_review(directory, review_id)
    if code == MEDICAL and not hold_medical():
        raise ApiError(400, message_for(HOLD_REFUSED), reason_code=HOLD_REFUSED)
    stored = visibility_code(code)
    try:
        _set_reason(directory, found, stored)
        _log(principal, directory, str(found["id"]), code)
        note_revalidate(directory)
        return code
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def admin_queue(directory, *, now: datetime | None = None) -> dict:
    """Held reviews for the admin queue. A published row stays off this list.

    The service role reads. Email and the account id stay off each item.
    days_left is a count. This read does not write a log line.
    """
    items = [_queue_item(row, now) for row in _collect_held(directory)]
    items.sort(key=lambda item: (item["days_left"], item["created_at"], item["id"]))
    return {"reviews": items, "total": len(items)}


def publish_review(principal: Principal, directory, review_id: object) -> str:
    """Publish a held review. One log line, no body.

    A row that is already published stays, and that call writes no log line.
    """
    found = _require_review(directory, review_id)
    if review_visible(found.get("reason_code")):
        return PUBLISHED
    try:
        _set_reason(directory, found, PUBLISHED)
        _log(principal, directory, str(found["id"]), REVIEW_PUBLISHED)
        note_revalidate(directory)
        return REVIEW_PUBLISHED
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def remove_review_for_reason(principal: Principal, directory, review_id: object, reason_code: object) -> str:
    """Remove this review and write one log line with the reason. No body."""
    code = _chosen(reason_code)
    found = _require_review(directory, review_id)
    try:
        review_id = str(found["id"])
        _log(principal, directory, review_id, code)
        _remove_found(directory, found)
        _drop_reply(directory, review_id)
        note_revalidate(directory)
        return code
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def save_reply(principal: Principal, directory, review_id: object, body: object) -> str:
    """Store one owner reply under a published review.

    A link, an email address, a phone number, or an abuse-list match stores
    nothing and leaves the review where it is. A second reply stores nothing.
    The log records reply_stored and no body. The label is not stored.
    """
    found = _require_review(directory, review_id)
    if not review_visible(found.get("reason_code")):
        raise ApiError(400, message_for(REPLY_REFUSED), reason_code=REPLY_REFUSED)
    code, text = evaluate_reply(body)
    if code != REPLY_STORED:
        raise ApiError(400, message_for(code), reason_code=code)
    key = str(found.get("id") or "")
    try:
        if _reply_exists(directory, key):
            raise ApiError(400, message_for(REPLY_LIMIT), reason_code=REPLY_LIMIT)
        _insert_reply(principal, directory, key, text)
        _log(principal, directory, key, REPLY_STORED)
        note_revalidate(directory)
        return REPLY_STORED
    except ApiError:
        raise
    except CloudAuthError as exc:
        raise ApiError(401, str(exc)) from exc
    except AccountError as exc:
        raise ApiError(401, str(exc)) from exc


def note_revalidate(directory) -> None:
    """Drop the cached landing section when the revalidate secret is set.

    The secret stays on the server. A missing secret skips the drop and
    still keeps the row. The browser does not receive the secret.
    """
    secret = revalidate_secret()
    if not secret or directory is None:
        return
    current = getattr(directory, "reviews_revalidate_n", 0)
    try:
        count = int(current)
    except (TypeError, ValueError):
        count = 0
    setattr(directory, "reviews_revalidate_n", count + 1)
    send_revalidate(secret)


def send_revalidate(secret: str) -> None:
    """Ask the Next app to drop the landing cache. A failure stays quiet.

    The row is already stored. The secret is the header value. A redirect
    is not followed, so the header is not sent to another host.
    """
    built = revalidate_request(secret)
    if built is None:
        return
    url, header = built
    try:
        import httpx

        httpx.post(
            url,
            content=b"",
            headers={REVALIDATE_HEADER: header},
            timeout=3.0,
            follow_redirects=False,
        )
    except Exception:
        return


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
        "pr_label": PR_LABEL if pr else "",
        "pr_seconds": seconds,
        "created_at": _stamp(row.get("created_at")),
        "reason_code": str(row.get("reason_code") or ""),
        "rule_version": RULE_VERSION,
        "stars": clean_stars(row.get("stars")),
    }


def _collect_public(directory) -> list[dict]:
    if directory is None:
        return []
    if _memory(directory):
        return _memory_public(directory)
    return _hosted_public(directory)


def _memory_public(directory) -> list[dict]:
    bag = getattr(directory, "api_reviews", None)
    names = getattr(directory, "api_usernames", None)
    if not isinstance(bag, dict):
        return []
    if not isinstance(names, dict):
        names = {}
    rows: list[dict] = []
    for key, row in bag.items():
        if not isinstance(row, dict) or not review_visible(row.get("reason_code")):
            continue
        if "user_id" in row and not row.get("user_id"):
            continue
        user_id = str(row.get("user_id") or key or "")
        built = _from_stored(row, _handle(names.get(user_id)))
        if built is not None:
            rows.append(built)
    return rows


def _hosted_public(directory) -> list[dict]:
    client = _service(directory)
    try:
        found = client.table("reviews").select(_PUBLIC_SELECT).eq("reason_code", PUBLISHED).execute()
    except Exception as exc:
        raise ApiError(503, _load_unavailable(exc, public=True)) from exc
    stored = []
    ids: list[str] = []
    for row in _rows(found):
        if not review_visible(row.get("reason_code")):
            continue
        user_id = row.get("user_id")
        if not user_id:
            continue
        ids.append(str(user_id))
        stored.append(row)
    try:
        names = _hosted_usernames(client, ids)
    except Exception as exc:
        raise ApiError(503, _PUBLIC_UNAVAILABLE) from exc
    rows: list[dict] = []
    for row in stored:
        built = _from_stored(row, names.get(str(row.get("user_id") or ""), ""))
        if built is not None:
            rows.append(built)
    return rows


def _hosted_usernames(client, user_ids: list[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    unique = list(dict.fromkeys(user_ids))
    for start in range(0, len(unique), 80):
        chunk = unique[start : start + 80]
        if not chunk:
            continue
        result = client.table("usernames").select("user_id,username").in_("user_id", chunk).execute()
        for row in _rows(result):
            user_id = str(row.get("user_id") or "")
            handle = _handle(row.get("username"))
            if user_id and handle:
                found[user_id] = handle
    return found


def _from_stored(row: dict, username: str) -> dict | None:
    handle = username.strip()
    body = row.get("body") if isinstance(row.get("body"), str) else ""
    body = body.strip()
    if not handle or not body or "@" in handle:
        return None
    pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
    if not pr and isinstance(row.get("pr"), str):
        pr = row["pr"]
    user_id = row.get("user_id")
    return {
        "id": str(row.get("id") or ""),
        "user_id": "" if user_id is None else str(user_id),
        "username": handle,
        "body": body,
        "created_at": _stamp(row.get("created_at")),
        "pr": pr.strip(),
        "pr_seconds_n": _pace(row),
        "stars": clean_stars(row.get("stars")),
    }


def _public_view(row: dict, *, founder: bool, reply: str | None) -> dict:
    """One public review. The account id stays off it. The reply label is fixed."""
    shown = {
        "username": row["username"],
        "body": row["body"],
        "created_at": row["created_at"],
        "pr": row["pr"],
        "pr_label": PR_LABEL if row.get("pr") else "",
        "founder": founder,
        "reply": None,
        "stars": clean_stars(row.get("stars")),
    }
    if reply:
        shown["reply"] = {"body": reply, "label": REPLY_LABEL}
    return shown


def _order_public(rows: list[dict], sort: str) -> list[dict]:
    if sort == "oldest":
        return sorted(rows, key=lambda row: (row["created_at"], row["username"]))
    if sort == "fastest":
        return sorted(rows, key=lambda row: (row["pr_seconds_n"] is None, row["pr_seconds_n"] or 0, row["created_at"], row["username"]))
    if sort == "slowest":
        return sorted(
            rows,
            key=lambda row: (row["pr_seconds_n"] is None, -(row["pr_seconds_n"] or 0), row["created_at"], row["username"]),
        )
    return sorted(rows, key=lambda row: (row["created_at"], row["username"]), reverse=True)


def _pace(row: dict) -> int | None:
    raw = row.get("pr_seconds")
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    if isinstance(raw, str) and raw.isdigit():
        return int(raw)
    text = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
    if not text and isinstance(row.get("pr"), str):
        text = row["pr"]
    if not text:
        return None
    try:
        _shown, seconds = parse_pr(text)
    except Exception:
        return None
    if isinstance(seconds, str) and seconds.isdigit():
        return int(seconds)
    return None


def _handle(value: object) -> str:
    if isinstance(value, dict):
        value = value.get("username")
    if not isinstance(value, str):
        return ""
    return value.strip()


def _page_number(value: object) -> int:
    if isinstance(value, bool):
        return 1
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and value.isdigit():
        number = int(value)
    else:
        return 1
    if number < 1:
        return 1
    if number > 10000:
        return 10000
    return number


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
        "pr_label": PR_LABEL if pr else "",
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
        **_pr_columns(row),
        **_prompt_columns(row),
    }
    try:
        result = _service(directory).table("reviews").insert(payload).execute()
    except Exception as exc:
        if _unique(exc):
            raise ApiError(400, message_for(LIMIT_REFUSED), reason_code=LIMIT_REFUSED) from exc
        raise ApiError(503, _save_unavailable(exc)) from exc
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
        **_pr_columns(row),
        **_prompt_columns(row),
    }
    try:
        _service(directory).table("reviews").update(payload).eq("user_id", principal.user_id).execute()
    except Exception as exc:
        raise ApiError(503, _save_unavailable(exc)) from exc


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
        raise ApiError(503, _load_unavailable(exc, public=True)) from exc
    rows = _rows(found)
    if not rows:
        return None
    row = dict(rows[0])
    row["user_id"] = user_id
    pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
    row["pr_seconds"] = _seconds(pr)
    row["pr_label"] = PR_LABEL if pr else ""
    return row


def _chosen(reason_code: object) -> str:
    """A reason from REASONS, or a refusal. Nothing is written on a refusal."""
    if isinstance(reason_code, str):
        reason_code = reason_code.strip()
    if not reason_ok(reason_code):
        raise ApiError(400, message_for(REASON_REFUSED), reason_code=REASON_REFUSED)
    return str(reason_code)


def _require_review(directory, review_id: object) -> dict:
    if directory is None or (not _memory(directory) and not _hosted_ready(directory)):
        raise ApiError(503, _UNAVAILABLE)
    found = find_review(directory, review_id)
    if found is None:
        raise ApiError(400, "You do not have a review to change.", reason_code=REVIEW_MISSING)
    return found


def find_review(directory, review_id: object) -> dict | None:
    """The row for this id, or None. The lookup does not change the row."""
    if not isinstance(review_id, str) or not _REVIEW_ID.match(review_id):
        return None
    if directory is None:
        return None
    if _memory(directory):
        for row in _memory_bag(directory).values():
            if isinstance(row, dict) and str(row.get("id") or "") == review_id:
                return dict(row)
        return None
    if not _hosted_ready(directory):
        return None
    try:
        found = (
            _service(directory)
            .table("reviews")
            .select(_SELECT)
            .eq("id", review_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc
    rows = _rows(found)
    if not rows:
        return None
    row = dict(rows[0])
    return row


def _set_reason(directory, row: dict, reason_code: str) -> None:
    """Store the visibility code. The body is left as it was."""
    if reason_code not in STORE_CODES and reason_code not in REASONS:
        raise ApiError(400, message_for(reason_code), reason_code=reason_code)
    user_id = str(row.get("user_id") or "")
    review_id = str(row.get("id") or "")
    if _memory(directory):
        current = _memory_bag(directory).get(user_id)
        if not isinstance(current, dict) or str(current.get("id") or "") != review_id:
            raise ApiError(400, "You do not have a review to change.", reason_code=REVIEW_MISSING)
        updated = dict(current)
        updated["reason_code"] = reason_code
        _memory_bag(directory)[user_id] = updated
        return
    try:
        _service(directory).table("reviews").update({"reason_code": reason_code}).eq("id", review_id).execute()
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc


def _remove_found(directory, row: dict) -> None:
    user_id = str(row.get("user_id") or "")
    review_id = str(row.get("id") or "")
    release_account(directory, user_id)
    if _memory(directory):
        current = _memory_bag(directory).get(user_id)
        if isinstance(current, dict) and str(current.get("id") or "") == review_id:
            _memory_bag(directory).pop(user_id, None)
        return
    try:
        _service(directory).table("reviews").delete().eq("id", review_id).execute()
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc


def _report_exists(directory, review_id: str, reporter_id: str) -> bool:
    if _memory(directory):
        for item in _memory_reports(directory):
            if item.get("review_id") == review_id and item.get("reporter_id") == reporter_id:
                return True
        return False
    try:
        found = (
            _service(directory)
            .table("review_reports")
            .select("id")
            .eq("review_id", review_id)
            .eq("reporter_id", reporter_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc
    return bool(_rows(found))


def _insert_report(directory, review_id: str, reporter_id: str, reason_code: str) -> bool:
    """A reason code only. The review text is not copied onto the report.

    False when this account already reported this review.
    """
    if _memory(directory):
        _memory_reports(directory).append(
            {
                "id": str(uuid.uuid4()),
                "review_id": review_id,
                "reporter_id": reporter_id,
                "reason_code": reason_code,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        return True
    try:
        _service(directory).table("review_reports").insert(
            {
                "review_id": review_id,
                "reporter_id": reporter_id,
                "reason_code": reason_code,
            }
        ).execute()
    except Exception as exc:
        if _unique(exc):
            return False
        raise ApiError(503, _UNAVAILABLE) from exc
    return True


def _founder_ids(directory, user_ids: list[str]) -> set[str]:
    """Account ids whose email is the founder. The email is not returned."""
    unique = [item for item in dict.fromkeys(user_ids) if item]
    if not unique or directory is None:
        return set()
    if _memory(directory):
        users = getattr(directory, "users", None)
        if not isinstance(users, dict):
            return set()
        return {
            user_id
            for user_id in unique
            if isinstance(users.get(user_id), dict) and viewer_is_admin(users[user_id].get("email"))
        }
    if not _hosted_ready(directory):
        return set()
    found: set[str] = set()
    try:
        client = _service(directory)
        for start in range(0, len(unique), 80):
            chunk = unique[start : start + 80]
            result = client.table("profiles").select("id,email").in_("id", chunk).execute()
            for row in _rows(result):
                user_id = str(row.get("id") or "")
                if user_id and viewer_is_admin(row.get("email")):
                    found.add(user_id)
    except Exception as exc:
        raise ApiError(503, _PUBLIC_UNAVAILABLE) from exc
    return found


def _reply_bodies(directory, review_ids: list[str]) -> dict[str, str]:
    """Reply text that can be shown. A link is left out. The label is not read."""
    unique = [item for item in dict.fromkeys(review_ids) if item]
    if not unique or directory is None:
        return {}
    if _memory(directory):
        bag = getattr(directory, "api_review_replies", None)
        if not isinstance(bag, dict):
            return {}
        found: dict[str, str] = {}
        for review_id in unique:
            body = _visible_reply(bag.get(review_id))
            if body:
                found[review_id] = body
        return found
    if not _hosted_ready(directory):
        return {}
    found = {}
    try:
        client = _service(directory)
        for start in range(0, len(unique), 80):
            chunk = unique[start : start + 80]
            result = client.table("review_replies").select("review_id,body").in_("review_id", chunk).execute()
            for row in _rows(result):
                review_id = str(row.get("review_id") or "")
                body = _visible_reply(row)
                if review_id and body:
                    found[review_id] = body
    except Exception as exc:
        raise ApiError(503, _PUBLIC_UNAVAILABLE) from exc
    return found


def _visible_reply(row: object) -> str:
    """Reply text that passed the reply rules. A link returns empty."""
    if not isinstance(row, dict):
        return ""
    code, text = evaluate_reply(row.get("body"))
    if code != REPLY_STORED:
        return ""
    return text


def _reply_exists(directory, review_id: str) -> bool:
    if not review_id or directory is None:
        return False
    if _memory(directory):
        bag = getattr(directory, "api_review_replies", None)
        return isinstance(bag, dict) and review_id in bag
    if not _hosted_ready(directory):
        return False
    try:
        found = (
            _service(directory)
            .table("review_replies")
            .select("id")
            .eq("review_id", review_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc
    return bool(_rows(found))


def _insert_reply(principal: Principal, directory, review_id: str, body: str) -> None:
    """The reply row is the review, the author, and the text. No email."""
    if directory is not None and _memory(directory):
        bag = _memory_replies(directory)
        if review_id in bag:
            raise ApiError(400, message_for(REPLY_LIMIT), reason_code=REPLY_LIMIT)
        bag[review_id] = {
            "review_id": review_id,
            "author_id": principal.user_id,
            "body": body,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        return
    if directory is None or not _hosted_ready(directory):
        raise ApiError(503, _UNAVAILABLE)
    try:
        _service(directory).table("review_replies").insert(
            {
                "review_id": review_id,
                "author_id": principal.user_id,
                "body": body,
            }
        ).execute()
    except Exception as exc:
        if _unique(exc):
            raise ApiError(400, message_for(REPLY_LIMIT), reason_code=REPLY_LIMIT) from exc
        raise ApiError(503, _UNAVAILABLE) from exc


def _drop_reply(directory, review_id: str) -> None:
    """Remove the reply with its review. Hosted rows also cascade."""
    if not review_id or directory is None:
        return
    if _memory(directory):
        bag = getattr(directory, "api_review_replies", None)
        if isinstance(bag, dict):
            bag.pop(review_id, None)
        return
    if not _hosted_ready(directory):
        return
    try:
        _service(directory).table("review_replies").delete().eq("review_id", review_id).execute()
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc


def _memory_replies(directory) -> dict:
    found = getattr(directory, "api_review_replies", None)
    if not isinstance(found, dict):
        found = {}
        setattr(directory, "api_review_replies", found)
    return found


def _memory_reports(directory) -> list:
    found = getattr(directory, "api_review_reports", None)
    if not isinstance(found, list):
        found = []
        setattr(directory, "api_review_reports", found)
    return found


def _supabase(directory) -> bool:
    """True for the hosted client. The memory stand-in has no profile trigger."""
    if directory is None or isinstance(directory, MemoryDirectory):
        return False
    key = getattr(directory, "service_key", "")
    return isinstance(key, str) and bool(key.strip()) and hasattr(directory, "_client")


def _hosted_ready(directory) -> bool:
    key = getattr(directory, "service_key", "")
    return isinstance(key, str) and bool(key.strip()) and hasattr(directory, "_client")


def _collect_held(directory) -> list[dict]:
    """Rows that are not published. A missing store is an empty queue."""
    if directory is None:
        return []
    if _memory(directory):
        return _memory_held(directory)
    if not _hosted_ready(directory):
        return []
    return _hosted_held(directory)


def _memory_held(directory) -> list[dict]:
    bag = getattr(directory, "api_reviews", None)
    names = getattr(directory, "api_usernames", None)
    if not isinstance(bag, dict):
        return []
    if not isinstance(names, dict):
        names = {}
    rows: list[dict] = []
    for key, row in bag.items():
        if not isinstance(row, dict) or review_visible(row.get("reason_code")):
            continue
        user_id = str(row.get("user_id") or key or "")
        copied = dict(row)
        copied["username"] = _handle(names.get(user_id))
        rows.append(copied)
    return rows


def _hosted_held(directory) -> list[dict]:
    client = _service(directory)
    try:
        found = client.table("reviews").select(_SELECT).neq("reason_code", PUBLISHED).execute()
    except Exception as exc:
        raise ApiError(503, _PUBLIC_UNAVAILABLE) from exc
    stored: list[dict] = []
    ids: list[str] = []
    for row in _rows(found):
        if review_visible(row.get("reason_code")):
            continue
        user_id = row.get("user_id")
        if user_id:
            ids.append(str(user_id))
        stored.append(row)
    try:
        names = _hosted_usernames(client, ids)
    except Exception as exc:
        raise ApiError(503, _PUBLIC_UNAVAILABLE) from exc
    rows: list[dict] = []
    for row in stored:
        copied = dict(row)
        copied["username"] = names.get(str(row.get("user_id") or ""), "")
        rows.append(copied)
    return rows


def _queue_item(row: dict, now: datetime | None) -> dict:
    """One queue row. The account id and the email stay off it."""
    body = row.get("body") if isinstance(row.get("body"), str) else ""
    pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
    if not pr and isinstance(row.get("pr"), str):
        pr = row["pr"]
    username = row.get("username") if isinstance(row.get("username"), str) else ""
    if "@" in username:
        username = ""
    return {
        "id": str(row.get("id") or ""),
        "username": username.strip(),
        "body": body.strip(),
        "pr": pr.strip(),
        "pr_label": PR_LABEL,
        "reason_code": str(row.get("reason_code") or ""),
        "created_at": _stamp(row.get("created_at")),
        "days_left": days_left(row.get("created_at"), now),
    }


def _log(principal: Principal, directory, review_id: str, reason_code: str) -> None:
    """A reason code only. The review text is not copied here."""
    allowed = reason_code in STORE_CODES or reason_code in REASONS
    if reason_code not in (REVIEW_DELETED, REVIEW_PUBLISHED, REPLY_STORED) and not allowed:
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


def _stamp_prompt(row: dict, stars: object, prompt_source: object, *, keep: bool) -> None:
    """Store a 1–5 count and a prompt source. Neither one changes the reason code.

    An empty source on an edit leaves the stored source in place.
    A count outside 1–5 on an edit leaves the stored count in place.
    """
    counted = clean_stars(stars)
    if counted is not None or not keep:
        row["stars"] = counted
    source = prompt_source if isinstance(prompt_source, str) and prompt_source in PROMPT_SOURCES else ""
    if source or not keep:
        row["prompt_source"] = source


def _prompt_columns(row: dict) -> dict:
    """SQL stores a star count and a source, or null. The public read keeps stars."""
    stars = clean_stars(row.get("stars"))
    source = row.get("prompt_source") if isinstance(row.get("prompt_source"), str) else ""
    if source not in PROMPT_SOURCES:
        source = ""
    return {"stars": stars, "prompt_source": source or None}


def _pr_columns(row: dict) -> dict:
    """SQL stores a clock with its label, or neither. An empty string is not a clock."""
    pr = row.get("pr_text") if isinstance(row.get("pr_text"), str) else ""
    if not pr:
        return {"pr_text": None, "pr_label": None}
    return {"pr_text": pr, "pr_label": PR_LABEL}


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


def _missing_stars(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "stars" in text and (
        "column" in text or "does not exist" in text or "could not find" in text or "schema cache" in text
    )


def _load_unavailable(exc: BaseException, *, public: bool) -> str:
    if _missing_stars(exc):
        return _STARS_UNAVAILABLE
    return _PUBLIC_UNAVAILABLE if public else "Reviews could not be loaded. Run migration 030."


def _save_unavailable(exc: BaseException) -> str:
    if _missing_stars(exc):
        return _STARS_SAVE_UNAVAILABLE
    return _UNAVAILABLE


def _unique(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "23505" in text or "duplicate key" in text or "reviews_user_id" in text
