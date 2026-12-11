# review_prompt_store.py — the prompt row, and star counts by source.

"""The prompt row is one account. The skew read is counts only.

Dates come from the plan's start and goal. Marks, actuals, and session
results are not read. A star count is stored on the review and does not
change the review's reason code. The public page does not receive it.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

from api.errors import ApiError
from ui.cloud_store import MemoryDirectory
from ui.review_prompt import (
    OPT_OUT,
    PROMPT_ACTION_REFUSED,
    PROMPT_ASK,
    PROMPT_OPTED_OUT,
    PROMPT_RECENT,
    PROMPT_SHOWN,
    PROMPT_SOURCES,
    SHOWN,
    as_utc_date,
    calendar_for,
    clean_source,
    message_for,
    occasion_for,
    pick_span,
    prompted_today,
    should_prompt,
    skew_report,
    standing_requested,
)
from ui.reviews import reviews_enabled
from ui.reviews_store import _memory, _rows, _service

_UNAVAILABLE = "The review prompt could not be saved. Run migration 038."
_SKEW_UNAVAILABLE = "Review sources could not be loaded. Run migration 038."


def prompt_today(principal, directory) -> date:
    """Today in the saved zone. A missing zone uses the UTC date."""
    from api.season_service import viewer

    try:
        resolved = viewer(principal, directory)
    except ApiError:
        raise
    except Exception:
        resolved = None
    today = resolved.get("today") if isinstance(resolved, dict) else None
    if type(today) is date:
        return today
    return datetime.now(timezone.utc).date()


def prompt_status(principal, directory, *, standing: object, today: date | None = None) -> dict:
    """Whether the card should ask. This read writes nothing."""
    moment = today if type(today) is date else prompt_today(principal, directory)
    facts = _facts(principal, directory, standing=standing_requested(standing), today=moment)
    ask, code = should_prompt(
        enabled=facts["enabled"],
        week=facts["week"],
        occasion=facts["occasion"],
        prompted_on=facts["prompted_on"],
        opted_out=facts["opted_out"],
        today=moment,
    )
    if prompted_today(facts["prompted_on"], moment) and code == PROMPT_ASK:
        # Already recorded today. A refresh does not ask a second time.
        ask, code = False, PROMPT_RECENT
    return _reply(ask, code, facts["occasion"] if ask else "")


def prompt_action(
    principal,
    directory,
    *,
    action: object,
    standing: object,
    today: date | None = None,
) -> dict:
    """Record the card, or don't ask again. A bad action writes nothing."""
    moment = today if type(today) is date else prompt_today(principal, directory)
    if not reviews_enabled():
        return _reply(False, "reviews_disabled", "")
    name = action.strip() if isinstance(action, str) else ""
    if name not in (SHOWN, OPT_OUT):
        raise ApiError(400, message_for(PROMPT_ACTION_REFUSED), reason_code=PROMPT_ACTION_REFUSED)
    current = _load(principal, directory)
    if name == OPT_OUT:
        prompted = current["prompted_on"] or moment
        _save(
            principal,
            directory,
            prompted_on=prompted,
            opted_out=True,
            source=current["source"],
        )
        return _reply(False, PROMPT_OPTED_OUT, "")
    facts = _facts(principal, directory, standing=standing_requested(standing), today=moment)
    if facts["opted_out"]:
        return _reply(False, PROMPT_OPTED_OUT, "")
    if prompted_today(facts["prompted_on"], moment):
        return _reply(False, PROMPT_SHOWN, facts["source"])
    ask, code = should_prompt(
        enabled=True,
        week=facts["week"],
        occasion=facts["occasion"],
        prompted_on=facts["prompted_on"],
        opted_out=False,
        today=moment,
    )
    if not ask:
        return _reply(False, code, "")
    _save(
        principal,
        directory,
        prompted_on=moment,
        opted_out=False,
        source=facts["occasion"],
    )
    return _reply(False, PROMPT_SHOWN, facts["occasion"])


def prompt_skew(directory) -> dict:
    """Star counts by source. Sources under 30 have no distribution."""
    if not reviews_enabled():
        raise ApiError(404, message_for("reviews_disabled"), reason_code="reviews_disabled")
    return skew_report(_skew_rows(directory))


def _facts(principal, directory, *, standing: bool, today: date) -> dict:
    state = _load(principal, directory)
    span = _span(principal, directory, today)
    week = None
    block_finished = False
    season_ended = False
    if span is not None:
        found = calendar_for(start=span[0], goal=span[1], today=today)
        week = found["week"]
        block_finished = bool(found["block_finished"])
        season_ended = bool(found["season_ended"])
    occasion = occasion_for(
        season_ended=season_ended,
        block_finished=block_finished,
        standing_link=standing,
    )
    return {
        "enabled": reviews_enabled(),
        "week": week,
        "occasion": occasion,
        "prompted_on": state["prompted_on"],
        "opted_out": state["opted_out"],
        "source": state["source"],
        "block_finished": block_finished,
        "season_ended": season_ended,
    }


def _reply(ask: bool, code: str, source: str) -> dict:
    return {
        "ask": ask is True,
        "reason_code": code,
        "source": source if source in PROMPT_SOURCES else "",
        "detail": message_for(code),
    }


def _load(principal, directory) -> dict:
    try:
        if principal.kind == "local" or directory is None:
            return _normalize(_local_load(principal))
        if _memory(directory):
            return _normalize(_memory_prompts(directory).get(principal.user_id))
        return _hosted_load(directory, principal.user_id)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc


def _save(principal, directory, *, prompted_on: date, opted_out: bool, source: str) -> None:
    row = {
        "prompted_on": prompted_on.isoformat(),
        "opted_out": opted_out is True,
        "source": clean_source(source),
    }
    try:
        if principal.kind == "local" or directory is None:
            _local_store(principal, row)
            return
        if _memory(directory):
            _memory_prompts(directory)[principal.user_id] = row
            return
        _hosted_save(directory, principal.user_id, row)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(503, _UNAVAILABLE) from exc


def _local_load(principal) -> dict | None:
    """This account's prompt row from the sidecar. The season file is not opened."""
    path = _prompt_file(principal)
    if path is None or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    found = data.get(_prompt_key(principal.email))
    return found if isinstance(found, dict) else None


def _local_store(principal, row: dict) -> None:
    """Write the prompt row beside the account file. The season file stays as it is."""
    path = _prompt_file(principal)
    if path is None:
        raise ApiError(503, _UNAVAILABLE)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        raw = os.read(fd, 1_000_000)
        try:
            data = json.loads(raw.decode("utf-8")) if raw.strip() else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data[_prompt_key(principal.email)] = {
            "opted_out": row["opted_out"] is True,
            "prompted_on": row["prompted_on"],
            "source": clean_source(row.get("source")),
        }
        payload = json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, payload)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _prompt_file(principal) -> Path | None:
    accounts = getattr(principal, "accounts_path", None)
    if not isinstance(accounts, Path):
        return None
    return accounts.with_name(accounts.name + ".prompts")


def _prompt_key(email: object) -> str:
    text = email.strip().casefold() if isinstance(email, str) else ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize(raw: object) -> dict:
    if not isinstance(raw, dict):
        return {"prompted_on": None, "opted_out": False, "source": ""}
    return {
        "prompted_on": as_utc_date(raw.get("prompted_on") or raw.get("prompted_at")),
        "opted_out": raw.get("opted_out") is True or raw.get("dismissed_at") not in (None, ""),
        "source": clean_source(raw.get("source")),
    }


def _memory_prompts(directory) -> dict:
    bag = getattr(directory, "api_review_prompts", None)
    if not isinstance(bag, dict):
        bag = {}
        setattr(directory, "api_review_prompts", bag)
    return bag


def _span(principal, directory, today: date) -> tuple[date, date] | None:
    return pick_span(_date_rows(principal, directory), today)


def _date_rows(principal, directory) -> list:
    """Plan rows reduced to start_date and goal_date. Nothing else is copied."""
    if principal.kind == "local" or directory is None:
        from ui.accounts import record_keys
        from ui.past_seasons import KEY_PREFIX, season_entries

        keys = record_keys(principal.accounts_path, principal.email, principal.seal, KEY_PREFIX)
        if keys is None:
            raise ApiError(401, "Sign in again.")
        return [{"start_date": item[1], "goal_date": item[3]} for item in season_entries(keys)]
    if _memory(directory):
        rows = directory.plans.get(principal.user_id)
    else:
        rows = _hosted_dates(directory, principal.user_id)
    found = []
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                continue
            found.append(
                {
                    "start_date": row.get("start_date") if isinstance(row.get("start_date"), str) else "",
                    "goal_date": row.get("goal_date") if isinstance(row.get("goal_date"), str) else "",
                }
            )
    return found


def _hosted_dates(directory, user_id: str) -> list:
    found = (
        _service(directory)
        .table("plans")
        .select("start_date,goal_date")
        .eq("user_id", user_id)
        .execute()
    )
    return _rows(found)


def _hosted_load(directory, user_id: str) -> dict:
    found = (
        _service(directory)
        .table("review_prompt_state")
        .select("prompted_at,dismissed_at,source")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    rows = _rows(found)
    if not rows:
        return _normalize(None)
    return _normalize(rows[0])


def _hosted_save(directory, user_id: str, row: dict) -> None:
    prompted = row["prompted_on"]
    payload = {
        "user_id": user_id,
        "prompted_at": f"{prompted}T00:00:00+00:00",
        "dismissed_at": f"{prompted}T00:00:00+00:00" if row["opted_out"] else None,
        "source": row["source"] or None,
    }
    _service(directory).table("review_prompt_state").upsert(payload, on_conflict="user_id").execute()


def _skew_rows(directory) -> list:
    if directory is None:
        return []
    try:
        if isinstance(directory, MemoryDirectory):
            bag = getattr(directory, "api_reviews", None)
            if not isinstance(bag, dict):
                return []
            return [
                {"prompt_source": row.get("prompt_source"), "stars": row.get("stars")}
                for row in bag.values()
                if isinstance(row, dict)
            ]
        found = _service(directory).table("reviews").select("prompt_source,stars").execute()
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(503, _SKEW_UNAVAILABLE) from exc
    return [
        {"prompt_source": row.get("prompt_source"), "stars": row.get("stars")}
        for row in _rows(found)
    ]
