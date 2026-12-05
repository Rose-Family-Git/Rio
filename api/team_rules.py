# team_rules.py — athlete join, share, and leave. Rules only.

"""Coach mode stays adults only. Health shares start off.

Heart rate, injuries, and recovery routines are one health scope.
They move together because the coach read is one health flag.
A birth date is not stored. The 18+ check is a boolean.
Nothing here calls a model or writes a score, a probability, or a readiness value.
"""

from __future__ import annotations

import re
from typing import Any

from api.errors import ApiError

REASON_ADULT_REQUIRED = "team_adult_required"
REASON_JOIN_REJECTED = "team_join_rejected"
REASON_JOIN_EXPIRED = "team_join_expired"
REASON_JOIN_ACCEPTED = "team_join_accepted"
REASON_ADULT_CONFIRMED = "team_adult_confirmed"
REASON_MEMBER_JOINED = "team_member_joined"
REASON_SHARE_SET = "team_share_set"
REASON_SHARE_UNCHANGED = "team_share_unchanged"
REASON_MEMBER_LEFT = "team_member_left"
REASON_MEMBER_REMOVED = "team_member_removed"
REASON_MEMBER_ACTIVE = "team_member_active"
REASON_MEMBER_MISSING = "team_member_missing"
REASON_ALREADY_MEMBER = "team_already_member"
REASON_HEALTH_TOGETHER = "team_health_together"
REASON_SHARE_INVALID = "team_share_invalid"
REASON_CONFIRM_REQUIRED = "team_confirm_required"
REASON_COACH_REQUIRED = "team_coach_required"
REASON_INVITE_ISSUED = "team_invite_issued"
REASON_INVITE_INVALID = "team_invite_invalid"
REASON_INVITE_TAKEN = "team_invite_taken"
REASON_PROPOSAL_INVALID = "team_proposal_invalid"
REASON_MAIN_RACE_PROPOSED = "main_race_proposed"
REASON_MAIN_RACE_ACCEPTED = "main_race_accepted"
REASON_MAIN_RACE_DECLINED = "main_race_declined"
REASON_MAIN_RACE_MISSING = "main_race_missing"

CODE_RE = re.compile(r"^[A-Za-z0-9]{8}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{1,2}:\d{2}(?:\.\d{1,3})?$")

HEALTH_KEYS = ("heart_rate", "injuries", "recovery")
SHARE_KEYS = ("plan", "results", "health", *HEALTH_KEYS)

MESSAGES = {
    REASON_ADULT_REQUIRED: "Confirm you are 18 or older to join a team.",
    REASON_JOIN_REJECTED: "That code did not match a team.",
    REASON_JOIN_EXPIRED: "That code has expired.",
    REASON_JOIN_ACCEPTED: "You joined the team.",
    REASON_ALREADY_MEMBER: "You are already on a team.",
    REASON_HEALTH_TOGETHER: "Heart rate, injuries, and recovery routines stay together.",
    REASON_SHARE_INVALID: "Those share choices could not be saved.",
    REASON_CONFIRM_REQUIRED: "Confirm to continue.",
    REASON_COACH_REQUIRED: "Not found.",
    REASON_INVITE_INVALID: "Use an 8-character code.",
    REASON_INVITE_TAKEN: "That code is not available.",
    REASON_PROPOSAL_INVALID: "That proposal could not be saved.",
    REASON_MEMBER_MISSING: "You are not on a team.",
    REASON_MEMBER_LEFT: "You left the team. This takes effect the next time your coach opens it.",
    REASON_SHARE_SET: "Sharing updated.",
    REASON_SHARE_UNCHANGED: "Sharing is unchanged.",
    REASON_MAIN_RACE_MISSING: "That proposal is not pending.",
    REASON_MAIN_RACE_ACCEPTED: "You accepted the main-race change.",
    REASON_MAIN_RACE_DECLINED: "You declined the main-race change.",
    REASON_INVITE_ISSUED: "The code is ready.",
    REASON_MAIN_RACE_PROPOSED: "The proposal is waiting for the athlete.",
}


def fail(status: int, reason: str) -> None:
    raise ApiError(status, MESSAGES.get(reason, "That team update could not be saved."), reason_code=reason)


def default_share() -> dict[str, bool]:
    """Plan and results on. Heart rate, injuries, and recovery off (D2)."""
    return {
        "plan": True,
        "results": True,
        "health": False,
        "heart_rate": False,
        "injuries": False,
        "recovery": False,
    }


def public_share(stored: object) -> dict[str, bool]:
    """The three health names follow the one stored health flag."""
    health = False
    plan = True
    results = True
    if isinstance(stored, dict):
        health = stored.get("health") is True
        if "plan" in stored:
            plan = stored.get("plan") is True
        if "results" in stored:
            results = stored.get("results") is True
    return {
        "plan": plan,
        "results": results,
        "health": health,
        "heart_rate": health,
        "injuries": health,
        "recovery": health,
    }


def stored_share(share: dict[str, bool]) -> dict[str, bool]:
    """The row keeps plan, results, and one health flag."""
    return {
        "plan": share["plan"] is True,
        "results": share["results"] is True,
        "health": share["health"] is True,
    }


def _bool(value: object) -> bool | None:
    if value is True or value is False:
        return value
    return None


def share_update(payload: dict, current: dict[str, bool]) -> dict[str, bool]:
    """Apply a toggle change. Mismatched health names are refused and not stored."""
    unknown = [key for key in payload if key not in SHARE_KEYS and key != "confirm"]
    for key in unknown:
        if key in {"probability", "readiness", "readiness_score", "score"}:
            fail(400, REASON_SHARE_INVALID)
    present: dict[str, bool] = {}
    for key in SHARE_KEYS:
        if key not in payload:
            continue
        parsed = _bool(payload.get(key))
        if parsed is None:
            fail(400, REASON_SHARE_INVALID)
        present[key] = parsed
    if not present:
        fail(400, REASON_SHARE_INVALID)
    health_values = [present[key] for key in ("health", *HEALTH_KEYS) if key in present]
    if health_values and any(item != health_values[0] for item in health_values):
        fail(400, REASON_HEALTH_TOGETHER)
    next_share = dict(current)
    if "plan" in present:
        next_share["plan"] = present["plan"]
    if "results" in present:
        next_share["results"] = present["results"]
    if health_values:
        on = health_values[0]
        next_share["health"] = on
        next_share["heart_rate"] = on
        next_share["injuries"] = on
        next_share["recovery"] = on
    return next_share


def join_share(payload: dict) -> dict[str, bool]:
    """The share agreed at join. Omitted health names stay off."""
    current = default_share()
    if not any(key in payload for key in SHARE_KEYS):
        return current
    return share_update(payload, current)


def adult_confirmed(payload: dict) -> bool:
    return payload.get("adult") is True


def confirmed(payload: dict) -> bool:
    return payload.get("confirm") is True


def invite_code(payload: dict) -> str:
    code = payload.get("code")
    if not isinstance(code, str):
        return ""
    return code.strip()


def code_ok(code: str) -> bool:
    return CODE_RE.fullmatch(code) is not None


def coach_heading(name: object) -> str:
    text = name.strip() if isinstance(name, str) else ""
    if not text:
        text = "your coach"
    return f"What {text} changed"


def proposal_summary(goal_time: str, goal_date: str) -> str:
    if goal_time and goal_date:
        return f"Main race {goal_time} on {goal_date}."
    if goal_date:
        return f"Main race on {goal_date}."
    if goal_time:
        return f"Main race {goal_time}."
    return "Main-race change."


def proposal_fields(payload: dict) -> tuple[str, str]:
    goal_time = payload.get("goal_time")
    goal_date = payload.get("goal_date")
    time_text = goal_time.strip() if isinstance(goal_time, str) else ""
    date_text = goal_date.strip() if isinstance(goal_date, str) else ""
    if time_text and TIME_RE.fullmatch(time_text) is None:
        fail(400, REASON_PROPOSAL_INVALID)
    if date_text and DATE_RE.fullmatch(date_text) is None:
        fail(400, REASON_PROPOSAL_INVALID)
    if len(time_text) > 16 or len(date_text) > 10:
        fail(400, REASON_PROPOSAL_INVALID)
    return time_text, date_text


def json_object(payload: object) -> dict[str, Any]:
    if not isinstance(payload, dict):
        fail(400, REASON_SHARE_INVALID)
    return payload
