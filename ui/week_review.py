# week_review.py — went well / to watch for one plan week. Rules only.

"""Two lists for a week that is already finished, or for the current week
once today is after Thursday.

A split within 2% of its target went well. The 2% line stays went well.
A split more than 5% off its target is to watch. The 5% line itself is
not to watch. A split between those two lines is recorded and not listed.

A line can come from a typed result, a Done tap, a rio manual run, a bike
swap, or a row the runner confirmed. A matched Strava run does not.
An unconfirmed fill does not. The same inputs always give the same lines.
Missing data is Unknown.

Easy days add one line. Every easy day done says Easy days done (N of N).
A skip says K of N easy days done, under to watch. The line is hidden in
a taper week, and when an easy day in that week is still ahead. A matched
Strava run does not finish an easy day. A Done tap, a rio manual run, a
bike swap, a typed result, or a confirmed row does.

No model. No grade. No score.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal

from engines.activity_source import rio_record, strava_activity, strava_derived, unconfirmed_result
from ui.progress import week_sunday

CLOSE = Decimal("0.02")
WATCH = Decimal("0.05")
_SLACK = Decimal("0.000000001")
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

CLOSED = "week_review_closed"
OPEN = "week_review_open"
UNKNOWN = "week_review_unknown"
WITHIN = "week_review_within_2"
BEYOND = "week_review_beyond_5"
BETWEEN = "week_review_between"
DONE = "week_review_done"
LOGGED = "week_review_logged"
BIKE = "week_review_bike"
EASY = "week_review_easy_days"
_CODES = (CLOSED, OPEN, UNKNOWN, WITHIN, BEYOND, BETWEEN, DONE, LOGGED, BIKE, EASY)
_KIND_CODE = {
    "within": WITHIN,
    "beyond": BEYOND,
    "between": BETWEEN,
    "done": DONE,
    "logged": LOGGED,
    "bike": BIKE,
}
_RACE_TEMPLATE = "rr_800_r0_x1"
_SMALLER_RACE = re.compile(r"^rr_(\d+)_r0_x1$")


def race_dates_of(plan: object) -> set[str]:
    """Coach race dates stored on the plan. Anything else is ignored."""
    if not isinstance(plan, dict):
        return set()
    raw = plan.get("coach_race_dates")
    if not isinstance(raw, (list, tuple, set)):
        return set()
    return {day for day in raw if isinstance(day, str) and day}


def is_race_day(session: object, race_dates: object = None) -> bool:
    """True for the 800, a smaller race, or a date the coach marked as a race."""
    if not isinstance(session, dict):
        return False
    template_id = session.get("template_id")
    if template_id == _RACE_TEMPLATE:
        return True
    if isinstance(template_id, str):
        match = _SMALLER_RACE.fullmatch(template_id)
        if match is not None and 0 < int(match.group(1)) < 800:
            return True
    codes = session.get("reason_codes")
    if isinstance(codes, list) and "smaller_race" in codes:
        return True
    day = session.get("date")
    dates = race_dates if isinstance(race_dates, (set, list, tuple, frozenset)) else ()
    return isinstance(day, str) and day in dates


def rep_seconds(clock: object) -> list[float]:
    """Prescribed rep seconds, in order. An unreadable clock is empty."""
    if not isinstance(clock, dict):
        return []
    reps = clock.get("reps")
    if not isinstance(reps, list):
        return []
    found: list[float] = []
    for row in reps:
        if not isinstance(row, dict):
            continue
        number = _decimal(row.get("seconds"))
        if number is None:
            continue
        found.append(float(number))
    return found


def reviews_by_week(
    *,
    length: int,
    sessions: list,
    actuals: dict | None,
    activities: list | None,
    bikes: list | None,
    targets: dict | None,
    today: date | None,
    start: date | None,
) -> dict[str, dict]:
    """One review per plan week, keyed by the week number."""
    if isinstance(length, bool) or not isinstance(length, int) or length <= 0:
        return {}
    found: dict[str, dict] = {}
    for week in range(1, length + 1):
        found[str(week)] = week_review(
            week=week,
            sessions=sessions,
            actuals=actuals,
            activities=activities,
            bikes=bikes,
            targets=targets,
            today=today,
            start=start,
        )
    return found


def week_review(
    *,
    week: int,
    sessions: list,
    actuals: dict | None = None,
    activities: list | None = None,
    bikes: list | None = None,
    targets: dict | None = None,
    today: date | None = None,
    start: date | None = None,
) -> dict:
    """Went well, to watch, or Unknown for this week.

    A week that has not finished stays closed until Friday. Removing a
    Strava row does not change the lists. An unconfirmed fill does not
    either. Easy days done is hidden in a taper week and while an easy
    day is still ahead.
    """
    opened = _opened(start, week, today)
    if opened is False:
        return _body(shown=False, went_well=[], to_watch=[], unknown=False, codes=[CLOSED])
    rows = _week_rows(sessions, week)
    kinds = [
        _classify(session, actuals, activities, bikes, targets)
        for session in rows
    ]
    resolved = [kind for kind in kinds if kind in _KIND_CODE]
    summary = _easy_summary(rows, actuals, activities, bikes, today) if opened is True else None
    easy_done = summary[2] if summary is not None else 0
    if opened is None or (not resolved and easy_done == 0):
        return _body(shown=True, went_well=["Unknown"], to_watch=["Unknown"], unknown=True, codes=[OPEN, UNKNOWN])
    went: list[str] = []
    watch: list[str] = []
    fired = [OPEN]
    for session, kind in zip(rows, kinds):
        code = _KIND_CODE.get(kind)
        if code and code not in fired:
            fired.append(code)
        line = _line(kind, _day_name(session))
        if kind == "within" or kind in ("done", "logged", "bike"):
            if line:
                went.append(line)
        elif kind == "beyond" and line:
            watch.append(line)
    if summary is not None:
        text, complete, _done = summary
        fired.append(EASY)
        if complete:
            went.append(text)
        else:
            watch.append(text)
    return _body(shown=True, went_well=went, to_watch=watch, unknown=False, codes=fired)


def _body(*, shown: bool, went_well: list[str], to_watch: list[str], unknown: bool, codes: list[str]) -> dict:
    ordered = [code for code in _CODES if code in codes]
    return {
        "shown": shown,
        "went_well": list(went_well),
        "to_watch": list(to_watch),
        "unknown": unknown,
        "reason_codes": ordered,
    }


def _opened(start: object, week: object, today: object) -> bool | None:
    """True when the week is in the review window. False when it is early. None when a date is missing."""
    if isinstance(week, bool) or not isinstance(week, int) or week < 1:
        return False
    if not isinstance(start, date) or not isinstance(today, date):
        return None
    sunday = week_sunday(start, week)
    thursday = sunday + timedelta(days=4)
    saturday = sunday + timedelta(days=6)
    if today > saturday:
        return True
    if sunday <= today <= saturday and today > thursday:
        return True
    return False


def _week_rows(sessions: list, week: int) -> list[dict]:
    rows = [
        session
        for session in sessions or []
        if isinstance(session, dict) and session.get("week_number") == week
    ]
    rows.sort(key=lambda session: str(session.get("date") or ""))
    return rows


def _classify(
    session: dict,
    actuals: dict | None,
    activities: list | None,
    bikes: list | None,
    targets: dict | None,
) -> str:
    if is_race_day(session):
        return "skip"
    day = _day(session.get("date"))
    template = session.get("template_id")
    saved = actuals.get(day) if isinstance(actuals, dict) and day else None
    if isinstance(saved, dict) and _counting_actual(saved, template):
        splits = _split_numbers(saved.get("numbers"))
        if splits:
            return _from_splits(splits, _targets_for(targets, day))
        if saved.get("completed") is True:
            return "done"
        return "skip"
    manual = _manual_splits(activities, day)
    if manual is not None:
        if manual:
            return _from_splits(manual, _targets_for(targets, day))
        return "logged"
    if day and _bike_on(bikes, day):
        return "bike"
    return "skip"


def _easy_summary(
    rows: list[dict],
    actuals: dict | None,
    activities: list | None,
    bikes: list | None,
    today: object,
) -> tuple[str, bool, int] | None:
    """The easy-days line, whether every one is done, and how many are done.

    None in a taper week, when an easy day is still ahead, or when the
    week has no easy day. A race day and the long run are not easy days.
    """
    if _taper_week(rows) or not isinstance(today, date):
        return None
    easy = [session for session in rows if _is_easy(session)]
    if not easy or _easy_still_ahead(easy, today):
        return None
    done = sum(1 for session in easy if _easy_done(session, actuals, activities, bikes))
    total = len(easy)
    if done == total:
        return f"Easy days done ({done} of {total}).", True, done
    return f"{done} of {total} easy days done.", False, done


def _taper_week(rows: list[dict]) -> bool:
    for session in rows:
        names = _reason_names(session)
        if "taper_volume" in names or "phase_8_freshness" in names:
            return True
    return False


def _is_easy(session: dict) -> bool:
    """An easy run. The long run and a race day are not easy days."""
    if is_race_day(session):
        return False
    names = _reason_names(session)
    if "weekly_aerobic_long_run" in names:
        return False
    template = str(session.get("template_id") or "").strip()
    if template.startswith("aer_"):
        return True
    return "extra_easy_day" in names


def _easy_still_ahead(easy: list[dict], today: date) -> bool:
    """True when an easy day has not arrived, or its date cannot be read."""
    for session in easy:
        text = _day(session.get("date"))
        if not text:
            return True
        if date.fromisoformat(text) > today:
            return True
    return False


def _easy_done(
    session: dict,
    actuals: dict | None,
    activities: list | None,
    bikes: list | None,
) -> bool:
    """True when a rio record or a confirmed row finished this easy day.

    A matched Strava run does not. An unconfirmed fill does not.
    """
    day = _day(session.get("date"))
    template = session.get("template_id")
    saved = actuals.get(day) if isinstance(actuals, dict) and day else None
    if isinstance(saved, dict) and _easy_actual_done(saved, template):
        return True
    if _manual_on(activities, day):
        return True
    return bool(day) and _bike_on(bikes, day)


def _easy_actual_done(row: dict, template: object) -> bool:
    if row.get("unconfirmed") is True:
        return False
    if row.get("template_id") != template:
        return False
    if row.get("missed") is True and row.get("completed") is not True:
        return False
    derived = strava_activity(row) or strava_derived(row)
    if derived and not rio_record(row):
        return False
    if row.get("completed") is True or rio_record(row):
        return True
    if derived:
        return False
    return _typed_entry(row)


def _typed_entry(row: dict) -> bool:
    """A time or a distance the runner saved. A Strava fill is not one."""
    if _split_numbers(row.get("numbers")):
        return True
    return _decimal(row.get("distance")) is not None


def _manual_on(activities: list | None, day: str) -> bool:
    """True when this date has a rio manual run. A Strava row is not one."""
    if not day or not isinstance(activities, list):
        return False
    return any(
        isinstance(row, dict) and _day(row.get("date")) == day and _counting_activity(row)
        for row in activities
    )


def _reason_names(session: dict) -> set[str]:
    codes = session.get("reason_codes")
    if not isinstance(codes, list):
        return set()
    return {str(code) for code in codes}


def _counting_actual(row: object, template: object) -> bool:
    if not isinstance(row, dict) or row.get("unconfirmed") is True:
        return False
    if row.get("template_id") != template:
        return False
    if strava_derived(row) and not rio_record(row):
        return False
    if rio_record(row) or row.get("completed") is True:
        return True
    return bool(_split_numbers(row.get("numbers")))


def _manual_splits(activities: list | None, day: str) -> list[Decimal] | None:
    """Rep times from a rio manual run. None when that day has no such run."""
    if not day or not isinstance(activities, list):
        return None
    matched = [
        row
        for row in activities
        if isinstance(row, dict) and _day(row.get("date")) == day and _counting_activity(row)
    ]
    if not matched:
        return None
    matched.sort(key=lambda row: str(row.get("id") or ""))
    for row in matched:
        splits = _split_numbers(row.get("reps")) or _split_numbers(row.get("laps"))
        if splits:
            return splits
    return []


def _counting_activity(row: dict) -> bool:
    if unconfirmed_result(row):
        return False
    if strava_activity(row) or strava_derived(row):
        return False
    return rio_record(row)


def _bike_on(bikes: list | None, day: str) -> bool:
    if not isinstance(bikes, list):
        return False
    for row in bikes:
        if not isinstance(row, dict) or _day(row.get("date") or row.get("done_on")) != day:
            continue
        if strava_activity(row) or strava_derived(row):
            continue
        return True
    return False


def _targets_for(targets: dict | None, day: str) -> list[Decimal]:
    if not isinstance(targets, dict) or not day:
        return []
    return _split_numbers(targets.get(day))


def _from_splits(actuals: list[Decimal], targets: list[Decimal]) -> str:
    if not actuals or len(actuals) != len(targets):
        return "unresolved"
    bands = [_band(actual, target) for actual, target in zip(actuals, targets)]
    if any(band == "beyond" for band in bands):
        return "beyond"
    if all(band == "within" for band in bands):
        return "within"
    return "between"


def _band(actual: Decimal, target: Decimal) -> str:
    change = abs((actual - target) / target)
    if change <= CLOSE + _SLACK:
        return "within"
    if change > WATCH + _SLACK:
        return "beyond"
    return "between"


def _line(kind: str, day: str) -> str | None:
    who = day or "This day"
    close = _percent(CLOSE)
    watch = _percent(WATCH)
    if kind == "within":
        return f"{who} splits were within {close}."
    if kind == "beyond":
        return f"{who} splits were more than {watch} off."
    if kind == "done":
        return f"{who} was done."
    if kind == "logged":
        return f"{who} was logged."
    if kind == "bike":
        return f"{who} was a bike."
    return None


def _percent(share: Decimal) -> str:
    whole = (share * Decimal(100)).quantize(Decimal(1))
    return f"{int(whole)}%"


def _day_name(session: dict) -> str:
    name = str(session.get("day_of_week") or "").strip()
    if name:
        return name
    text = _day(session.get("date"))
    if not text:
        return ""
    try:
        return _WEEKDAYS[date.fromisoformat(text).weekday()]
    except ValueError:
        return ""


def _day(value: object) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 10:
            try:
                date.fromisoformat(text[:10])
            except ValueError:
                return ""
            return text[:10]
    return ""


def _split_numbers(value: object) -> list[Decimal]:
    if not isinstance(value, list):
        return []
    found: list[Decimal] = []
    for item in value:
        if isinstance(item, dict):
            item = item.get("elapsed_seconds", item.get("seconds"))
        number = _decimal(item)
        if number is not None:
            found.append(number)
    return found


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, (int, float)):
        number = Decimal(str(value))
    elif isinstance(value, str):
        try:
            number = Decimal(value.strip())
        except (ArithmeticError, ValueError):
            return None
    else:
        return None
    if not number.is_finite() or number <= 0:
        return None
    return number
