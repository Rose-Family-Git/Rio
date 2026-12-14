# quick_check_routes.py — today's answer. The stored plan stays.

"""One answer for today. save_check and today_ease run on a copy.

The stored plan is not written. Sick returns the move offer and does
not move the session. A race day and a coach lock are not eased.
"""

from __future__ import annotations

import copy
import json

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError
from api.insight_flow import reject_score
from api.routes import _resolved
from api.season_service import open_season
from engines.season import typed_result_dates
from services.missed import MOVED
from ui.quick_check import REFUSED, save_check, today_ease

router = APIRouter(prefix="/quick-check", tags=["quick-check"])

# The pace line the session page shows when legs or sleep ease today.
PACE_LINE = "eased: quick check"
_EASED = frozenset({"quick_check_legs", "quick_check_sleep"})
_BANNED_KEYS = ("score", "probability", "readiness", "readiness_score", "grade", "mark")
_BANNED_TEXT = ("score", "probability", "readiness", "grade")


class CheckBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    answer: object = None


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
    snapshot = _bytes(stored)
    try:
        working = copy.deepcopy(stored)
    except (TypeError, ValueError):
        return _refused(getattr(today, "isoformat", lambda: None)())
    result = answer_today(working, today, body.answer, typed)
    if _bytes(stored) != snapshot:
        text = today.isoformat() if hasattr(today, "isoformat") else None
        return _refused(text)
    return result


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
