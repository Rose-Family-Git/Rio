# review_prompt.py — when to ask for a review. Rules only. No model call.

"""Ask after a finished block, at season end, or from the standing link.

Never in week 1. At most once per 30 days. Don't ask again stays off.
The decision reads the calendar and the prompt row. It does not read
how a session went: no result, no pace, no splits, and no mark.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from engines.progress import plan_week
from engines.season import phase_lengths, season_length_weeks
from ui.reviews import REVIEWS_DISABLED

PROMPT_GAP_DAYS = 30
SKEW_MINIMUM = 30

BLOCK = "block"
SEASON_END = "season_end"
STANDING_LINK = "standing_link"
PROMPT_SOURCES = (BLOCK, SEASON_END, STANDING_LINK)

PROMPT_ASK = "prompt_ask"
PROMPT_WEEK_ONE = "prompt_week_one"
PROMPT_RECENT = "prompt_recent"
PROMPT_OPTED_OUT = "prompt_opted_out"
PROMPT_NO_OCCASION = "prompt_no_occasion"
PROMPT_SHOWN = "prompt_shown"
PROMPT_ACTION_REFUSED = "prompt_action_refused"
PROMPT_SKEW = "prompt_skew"

SHOWN = "shown"
OPT_OUT = "opt_out"
PROMPT_ACTIONS = (SHOWN, OPT_OUT)

_MESSAGES = {
    REVIEWS_DISABLED: "Not found.",
    PROMPT_ASK: "A short review helps other runners. It is optional.",
    PROMPT_WEEK_ONE: "Reviews wait until after week 1.",
    PROMPT_RECENT: "A review was already asked in the last 30 days.",
    PROMPT_OPTED_OUT: "Don't ask again is on.",
    PROMPT_NO_OCCASION: "There is no review prompt right now.",
    PROMPT_SHOWN: "The review prompt is recorded.",
    PROMPT_ACTION_REFUSED: "That prompt action is not one of the prompt actions.",
    PROMPT_SKEW: "Star counts by prompt source.",
}


def message_for(code: str) -> str:
    """The sentence for this prompt code."""
    return _MESSAGES.get(code, "That review prompt could not be saved.")


def clean_stars(value: object) -> int | None:
    """1 to 5, or None. A star count does not change a reason code."""
    if type(value) is int and 1 <= value <= 5:
        return value
    return None


def clean_source(value: object) -> str:
    """One prompt source, or empty. Anything else is not a source."""
    if isinstance(value, str) and value in PROMPT_SOURCES:
        return value
    return ""


def standing_requested(value: object) -> bool:
    """True when this request came from the standing link."""
    if not isinstance(value, str):
        return False
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def should_prompt(
    *,
    enabled: bool,
    week: object,
    occasion: object,
    prompted_on: date | None,
    opted_out: bool,
    today: date,
) -> tuple[bool, str]:
    """Whether to ask, and the first rule that decided.

    Order is reviews_disabled, prompt_opted_out, prompt_week_one,
    prompt_recent, prompt_no_occasion, prompt_ask. A prompt already
    recorded today is not recent: that same day stays prompt_ask so
    the card can record itself once. The next day starts the 30-day wait.
    Week 1 never asks, including from the standing link.
    """
    if not enabled:
        return False, REVIEWS_DISABLED
    if opted_out:
        return False, PROMPT_OPTED_OUT
    if type(week) is int and week == 1:
        return False, PROMPT_WEEK_ONE
    if (
        isinstance(prompted_on, date)
        and type(prompted_on) is date
        and type(today) is date
        and prompted_on != today
        and (today - prompted_on).days < PROMPT_GAP_DAYS
    ):
        return False, PROMPT_RECENT
    if occasion not in PROMPT_SOURCES:
        return False, PROMPT_NO_OCCASION
    return True, PROMPT_ASK


def occasion_for(*, season_ended: bool, block_finished: bool, standing_link: bool) -> str:
    """The occasion for this request. The standing link wins when it was used.

    Season end wins over a finished block. Neither one reads a session result.
    """
    if standing_link:
        return STANDING_LINK
    if season_ended:
        return SEASON_END
    if block_finished:
        return BLOCK
    return ""


def calendar_for(*, start: date, goal: date, today: date) -> dict:
    """Week, a finished block, and season end. Dates only.

    A block is finished when today sits in a later phase than one that
    has already ended. Season end is the goal date and every day after it.
    Marks, actuals, and session results are not inputs.
    """
    empty = {"week": None, "block_finished": False, "season_ended": False}
    if type(start) is not date or type(goal) is not date or type(today) is not date:
        return empty
    if goal < start:
        return empty
    try:
        length = season_length_weeks(start, goal)
        week = plan_week(start, today)
    except (TypeError, ValueError):
        return empty
    if type(week) is not int or week < 1 or type(length) is not int or length < 1:
        return empty
    season_ended = today >= goal or week > length
    in_week = week if week <= length else length
    return {
        "week": week,
        "block_finished": _block_finished(length, in_week),
        "season_ended": season_ended,
    }


def pick_span(rows: object, today: date) -> tuple[date, date] | None:
    """Start and goal from stored plan rows. Other fields are not read.

    An open season (today on or between the dates) wins. Otherwise the
    latest goal already past today, so season end can still ask.
    """
    if type(today) is not date or not isinstance(rows, list):
        return None
    parsed: list[tuple[date, date]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        start = _day(row.get("start_date"))
        goal = _day(row.get("goal_date"))
        if start is None or goal is None or goal < start:
            continue
        parsed.append((start, goal))
    if not parsed:
        return None
    open_rows = [item for item in parsed if item[0] <= today <= item[1]]
    if open_rows:
        return open_rows[-1]
    finished = [item for item in parsed if item[1] < today]
    if not finished:
        return None
    return max(finished, key=lambda item: item[1])


def skew_report(rows: object) -> dict:
    """Star counts by source. A source under 30 reviews has no distribution.

    Each row contributes only its prompt source and its star count.
    A body, a name, and a session result are not read.
    """
    buckets = {source: {star: 0 for star in range(1, 6)} for source in PROMPT_SOURCES}
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                continue
            source = clean_source(row.get("prompt_source"))
            stars = clean_stars(row.get("stars"))
            if not source or stars is None:
                continue
            buckets[source][stars] += 1
    sources = []
    for source in PROMPT_SOURCES:
        counts = buckets[source]
        total = sum(counts.values())
        item: dict = {"source": source, "count": total, "shown": total >= SKEW_MINIMUM}
        if total >= SKEW_MINIMUM:
            item["stars"] = {str(star): counts[star] for star in range(1, 6)}
        sources.append(item)
    return {"sources": sources, "minimum": SKEW_MINIMUM, "reason_code": PROMPT_SKEW}


def prompted_today(prompted_on: date | None, today: date) -> bool:
    """True when this account was already asked on this calendar day."""
    return type(prompted_on) is date and type(today) is date and prompted_on == today


def next_prompt_on(prompted_on: date) -> date:
    """The first day a new ask is allowed after this one."""
    return prompted_on + timedelta(days=PROMPT_GAP_DAYS)


def as_utc_date(value: object) -> date | None:
    """The calendar date stored for a prompt. The first 10 characters win."""
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc).date()
    if type(value) is date:
        return value
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 10:
            try:
                return date.fromisoformat(text[:10])
            except ValueError:
                return None
    return None


def _block_finished(length: int, week: int) -> bool:
    """True when `week` is after the last week of at least one phase."""
    if week < 2:
        return False
    try:
        lengths = phase_lengths(length)
    except (TypeError, ValueError):
        return False
    end = 0
    for count in lengths:
        if type(count) is not int or isinstance(count, bool) or count < 0:
            return False
        end += count
        if count > 0 and week > end:
            return True
        if week <= end:
            return False
    return False


def _day(value: object) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None
