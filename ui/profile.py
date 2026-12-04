# profile.py — the four Start values. A goal time can stay in this browser.

"""Profile reads the plan Start already stored.

The current 800 time, the start date, the goal 800 time, and the goal date
are shown as stored. A saved goal time replaces the displayed goal on this
browser only. Nothing here builds a season.

No model. No spend.
"""

from __future__ import annotations

import json

from engines.time_parse import TimeError, require_800

# The sentence Start uses when the field is not a clock. The range has its own.
_INVALID = "goal_time is not an 800 time"
_PREFIX = "rio.profile.v1"


def profile_fields(
    current_time: object,
    start_date: object,
    goal_time: object,
    goal_date: object,
) -> list[tuple[str, str]]:
    """The four stored values, in Start order."""
    return [
        ("Current 800 time", _text(current_time)),
        ("Start date", _text(start_date)),
        ("Goal 800m time", _text(goal_time)),
        ("Goal date", _text(goal_date)),
    ]


def shown_goal(start_goal: object, saved: object) -> str:
    """The saved goal when this browser has one. Otherwise the Start value."""
    text = clean_goal(saved)
    if text is not None:
        return text
    if isinstance(start_goal, str) and start_goal.strip():
        return start_goal.strip()
    return "—"


def clean_goal(value: object) -> str | None:
    """The 800 text that was read, or None. Blank, 1:75, and zero are not times."""
    try:
        return require_800(value, invalid_message=_INVALID).text
    except TimeError:
        return None


def goal_error(value: object) -> str | None:
    """The refusal sentence, or None when the text is an 800 time."""
    try:
        require_800(value, invalid_message=_INVALID)
    except TimeError as exc:
        return str(exc)
    return None


def profile_key(inputs: tuple[str, str, str, str]) -> str:
    """One browser key for this plan. The saved goal is not part of the key."""
    return _PREFIX + "\n" + "\n".join(inputs)


def dump_goal(goal_time: str) -> str:
    """The goal time only. Anything else stays off this browser's record."""
    text = require_800(goal_time, invalid_message=_INVALID).text
    return json.dumps({"goal_time": text}, separators=(",", ":"), sort_keys=True)


def load_goal(raw: object) -> str | None:
    """The saved goal time, or None when this browser has none."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return clean_goal(parsed.get("goal_time"))


def _text(value: object) -> str:
    if not isinstance(value, str):
        return "—"
    text = value.strip()
    return text or "—"
