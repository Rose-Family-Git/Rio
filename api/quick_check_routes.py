# quick_check_routes.py — today's answer, stored on the season day.

"""One answer for today. Legs and sleep ease today's stored session.
Sick returns the move offer. Fine records the choice and leaves the
session as written. Reset restores the original template.
"""

from __future__ import annotations

import copy
import json

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError
from api.insight_flow import reject_score
from api.routes import _resolved
from api.season_service import open_season, _refresh_digest, _save
from engines.season import check_season, copy_session, target_outcome, typed_result_dates
from services.missed import MOVED
from ui.ease import EASED
from ui.quick_check import REFUSED, save_check, today_ease

router = APIRouter(prefix="/quick-check", tags=["quick-check"])

PACE_LINE = "eased: quick check"
_EASED = frozenset({"quick_check_legs", "quick_check_sleep"})
_BANNED_KEYS = ("score", "probability", "readiness", "readiness_score", "grade", "mark")
_BANNED_TEXT = ("score", "probability", "readiness", "grade")


class CheckBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    answer: object = None
    reset: object = None


def answer_today(plan: object, today: object, answer: object, typed_dates: object = None) -> dict:
    """The check for this day. The caller's plan is not edited."""
    before = _bytes(plan)
    checked = save_check(plan, today, answer, typed_dates=typed_dates)
    eased = today_ease(plan, today, typed_dates=typed_dates)
    if _bytes(plan) != before:
        day = checked.get("date") if isinstance(checked, dict) else None
        return _refused(day if isinstance(day, str) else None)
    return _present(checked, eased)


@router.post("")
def post_quick_check(body: CheckBody, request: Request) -> dict:
    payload = body.model_dump()
    reject_score(payload)
    if _banned_key(payload):
        raise ApiError(400, "A plan with a score is rejected.")
    who, resolved = _resolved(request)
    today = resolved.get("today")
    if today is None:
        raise ApiError(400, "Today is not available.")
    season = open_season(who, request.app.state.directory, today, repair=False)
    typed = typed_result_dates(getattr(season, "actuals", None))
    stored = season.plan
    if payload.get("reset") is True:
        return _reset(who, request, season, today)
    try:
        working = copy.deepcopy(stored)
    except (TypeError, ValueError):
        return _refused(getattr(today, "isoformat", lambda: None)())
    result = answer_today(working, today, body.answer, typed)
    if result.get("reason_code") in _EASED and result.get("changed") is True:
        applied = _apply_ease(stored, today, result)
        if applied is None:
            return _refused(today.isoformat() if hasattr(today, "isoformat") else None)
        stored = applied
    stored = _store_choice(stored, today, body.answer, result)
    previous = season.digest
    season.plan = stored
    _refresh_digest(season)
    _save(who, request.app.state.directory, season, previous)
    return result


@router.get("")
def read_quick_check(request: Request) -> dict:
    who, resolved = _resolved(request)
    today = resolved.get("today")
    season = open_season(who, request.app.state.directory, today, repair=False)
    stored = season.plan.get("quick_check") if isinstance(season.plan, dict) else None
    if not isinstance(stored, dict):
        return {"ok": True, "stored": None}
    day = today.isoformat() if hasattr(today, "isoformat") else None
    if stored.get("date") != day:
        return {"ok": True, "stored": None}
    return {"ok": True, "stored": stored}


def _apply_ease(plan: dict, today: object, result: dict) -> dict | None:
    stepped = result.get("template_id")
    day = today.isoformat() if hasattr(today, "isoformat") else None
    if not isinstance(stepped, str) or not day:
        return None
    try:
        updated = copy.deepcopy(plan)
    except (TypeError, ValueError):
        return None
    sessions = updated.get("sessions")
    if not isinstance(sessions, list):
        return None
    goal = None
    for session in sessions:
        if isinstance(session, dict) and session.get("template_id") == "rr_800_r0_x1":
            text = session.get("target_outcome")
            if isinstance(text, str):
                goal = text
                break
    if not isinstance(goal, str):
        return None
    hit = False
    next_sessions = []
    for item in sessions:
        if not isinstance(item, dict) or item.get("date") != day:
            next_sessions.append(item)
            continue
        try:
            row = copy_session(item)
            outcome = target_outcome(stepped, _goal_clock(goal))
        except (ValueError, KeyError, TypeError):
            return None
        codes = list(row["reason_codes"])
        if EASED not in codes:
            codes.append(EASED)
        next_sessions.append(
            {
                "week_number": row["week_number"],
                "day_of_week": row["day_of_week"],
                "date": row["date"],
                "template_id": stepped,
                "reason_codes": codes,
                "target_outcome": outcome,
            }
        )
        hit = True
    if not hit:
        return None
    updated["sessions"] = next_sessions
    try:
        check_season(updated)
    except (ValueError, KeyError, TypeError):
        return None
    return updated


def _goal_clock(text: str) -> str:
    import re

    match = re.search(r"(\d+:[0-5]\d(?:\.\d+)?)", text)
    return match.group(1) if match else text


def _store_choice(plan: dict, today: object, answer: object, result: dict) -> dict:
    try:
        updated = copy.deepcopy(plan)
    except (TypeError, ValueError):
        return plan
    day = today.isoformat() if hasattr(today, "isoformat") else None
    updated["quick_check"] = {
        "date": day,
        "answer": answer.strip().lower() if isinstance(answer, str) else None,
        "template_id": result.get("template_id"),
        "from_template": result.get("from_template"),
        "reason_code": result.get("reason_code"),
    }
    return updated


def _reset(who, request: Request, season, today) -> dict:
    stored = season.plan if isinstance(season.plan, dict) else {}
    check = stored.get("quick_check") if isinstance(stored.get("quick_check"), dict) else None
    day = today.isoformat() if hasattr(today, "isoformat") else None
    if not check or check.get("date") != day:
        return {"ok": True, "changed": False, "reason_code": "quick_check_reset", "date": day}
    original = check.get("from_template")
    try:
        updated = copy.deepcopy(stored)
    except (TypeError, ValueError):
        return _refused(day)
    if isinstance(original, str) and original.strip():
        sessions = []
        for item in updated.get("sessions") or []:
            if not isinstance(item, dict) or item.get("date") != day:
                sessions.append(item)
                continue
            row = dict(item)
            row["template_id"] = original
            codes = [code for code in (row.get("reason_codes") or []) if code != EASED]
            row["reason_codes"] = codes
            sessions.append(row)
        updated["sessions"] = sessions
    updated.pop("quick_check", None)
    previous = season.digest
    season.plan = updated
    _refresh_digest(season)
    _save(who, request.app.state.directory, season, previous)
    return {
        "ok": True,
        "changed": True,
        "reason_code": "quick_check_reset",
        "date": day,
        "template_id": original,
        "from_template": original,
        "offer": None,
        "pace_line": None,
    }


def _present(checked: object, eased: object) -> dict:
    if not isinstance(checked, dict):
        return _refused(None)
    reason = checked.get("reason_code")
    day = checked.get("date")
    shown = day if isinstance(day, str) else None
    if not isinstance(reason, str) or not reason.startswith("quick_check_"):
        return _refused(shown)
    changed = checked.get("changed") is True
    pace = None
    if reason in _EASED and changed and _eased_today(checked, eased):
        pace = PACE_LINE
    elif reason in _EASED:
        return _refused(shown)
    offer = _offer(checked.get("offer")) if reason == "quick_check_sick" and changed else None
    if reason == "quick_check_sick" and offer is None:
        return _refused(shown)
    body = {
        "ok": True,
        "changed": changed,
        "reason_code": reason,
        "date": shown,
        "template_id": _text(checked.get("template_id")),
        "from_template": _text(checked.get("from_template")),
        "offer": offer,
        "pace_line": pace,
    }
    if _banned_key(body) or _banned_text(body):
        return _refused(shown)
    return body


def _eased_today(checked: dict, eased: object) -> bool:
    if not isinstance(eased, dict) or eased.get("changed") is not True:
        return False
    stepped = eased.get("template_id")
    prior = checked.get("from_template")
    return isinstance(stepped, str) and stepped == checked.get("template_id") and stepped != prior


def _offer(value: object) -> dict | None:
    if not isinstance(value, dict):
        return None
    landed = value.get("to")
    weekday = value.get("day_of_week")
    reason = value.get("reason_code")
    if reason != MOVED or not isinstance(landed, str) or not isinstance(weekday, str):
        return None
    if landed == "" or weekday == "":
        return None
    return {"reason_code": reason, "to": landed, "day_of_week": weekday}


def _refused(day: str | None) -> dict:
    return {
        "ok": True,
        "changed": False,
        "reason_code": REFUSED,
        "date": day,
        "template_id": None,
        "from_template": None,
        "offer": None,
        "pace_line": None,
    }


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _bytes(plan: object) -> bytes:
    try:
        return json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
    except (TypeError, ValueError):
        return b""


def _banned_key(value: object) -> bool:
    if isinstance(value, dict):
        if any(key in value for key in _BANNED_KEYS):
            return True
        return any(_banned_key(item) for item in value.values())
    if isinstance(value, list):
        return any(_banned_key(item) for item in value)
    return False


def _banned_text(value: object) -> bool:
    if isinstance(value, str):
        lowered = value.lower()
        return any(word in lowered for word in _BANNED_TEXT)
    if isinstance(value, dict):
        return any(_banned_text(item) for item in value.values()) or any(
            _banned_text(key) for key in value
        )
    if isinstance(value, list):
        return any(_banned_text(item) for item in value)
    return False
