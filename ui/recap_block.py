# recap_block.py — block recap and season recap. Rules only.

"""One phase is a block. The season is every plan week.

Counts come from ui/recap.py. Went well and to watch come from
ui/week_review.py. Race days stay out of those counts. A saved 800
race time is one fact line.

A rio record counts. A row the runner confirmed counts. An unconfirmed
Strava fill does not, and a Strava-derived distance does not. The same
records return the same lines.

No model. The lines do not carry a score, a percent, a probability,
or a readiness value.
"""

from __future__ import annotations

import re
from datetime import date

from engines.activity_source import (
    REASON_STRAVA_EXCLUDED,
    rio_record,
    strava_activity,
    strava_derived,
    strava_left_out,
    unconfirmed_result,
)
from engines.progress import phase_for_week, plan_week
from ui.activities import with_matched_distances
from ui.counting import counts_toward_number
from ui.progress import MARKS, week_meters
from ui.recap import recap_view
from ui.week_review import is_race_day, week_review

BLOCK = "recap_block"
SEASON = "recap_season"
PHASE_REFUSED = "recap_phase_refused"

_CLOCK = re.compile(r"^(?:\d{1,2}:\d{2}(?:\.\d+)?|\d+(?:\.\d+)?)$")
_PHASE_CODE = re.compile(r"^phase_([1-8])$")
_BANNED_WORD = re.compile(r"\b(?:score|percent|probability|readiness|grade)\b", re.IGNORECASE)
_BANNED_KEY = ("score", "percent", "probability", "readiness", "readiness_score", "grade")


def recap_report(
    *,
    sessions: list | None = None,
    actuals: dict | None = None,
    marks: dict | None = None,
    activities: list | None = None,
    bikes: list | None = None,
    distances: dict | None = None,
    targets: dict | None = None,
    today: date | None = None,
    start: date | None = None,
    goal: date | None = None,
    length: int | None = None,
    phase: int | None = None,
    race_dates: object = None,
    current_time: str | None = None,
    goal_time: str | None = None,
) -> dict:
    """The block that contains today, or `phase`, and the whole season.

    `phase` outside 1–8 refuses the block and still returns the season.
    Omitting `targets` builds them from the goal clocks when those clocks
    are present. An empty plan is a zero recap, and it is stable.
    """
    rows = [session for session in sessions or [] if isinstance(session, dict)]
    stored = _marks(marks)
    visible = _visible_actuals(actuals)
    dates = _race_dates(race_dates)
    counted = _distances(distances, activities)
    clocks = targets if isinstance(targets, dict) else _targets(
        rows,
        dates,
        current_time=current_time,
        goal_time=goal_time,
        start=start,
        goal=goal,
        actuals=actuals,
        activities=activities,
    )
    weeks = _weeks(rows, length, start, goal)
    phases = {week: _phase_of(week, rows, start, goal) for week in weeks}
    phases = {week: number for week, number in phases.items() if number is not None}
    chosen, refused = _choose_phase(phase, phases, weeks, today, start)
    block_weeks = [] if refused or chosen is None else [week for week in weeks if phases.get(week) == chosen]
    season_part = _part(
        kind=SEASON,
        weeks=weeks,
        phase_line="Season.",
        rows=rows,
        dates=dates,
        actuals=visible,
        marks=stored,
        distances=counted,
        activities=activities,
        bikes=bikes,
        targets=clocks,
        today=today,
        start=start,
    )
    if refused:
        block_part = _empty_block(PHASE_REFUSED)
    else:
        label = f"Phase {chosen}." if chosen is not None else ""
        block_part = _part(
            kind=BLOCK,
            weeks=block_weeks,
            phase_line=label,
            rows=rows,
            dates=dates,
            actuals=visible,
            marks=stored,
            distances=counted,
            activities=activities,
            bikes=bikes,
            targets=clocks,
            today=today,
            start=start,
        )
        if chosen is not None:
            block_part["phase"] = chosen
    season_part.pop("phase", None)
    body = {"block": block_part, "season": season_part, "reason_codes": _merge(block_part, season_part)}
    if _left_out(activities, bikes, actuals):
        for part in (block_part, season_part):
            if REASON_STRAVA_EXCLUDED not in part["reason_codes"]:
                part["reason_codes"].append(REASON_STRAVA_EXCLUDED)
        if REASON_STRAVA_EXCLUDED not in body["reason_codes"]:
            body["reason_codes"].append(REASON_STRAVA_EXCLUDED)
    return _scrub(body)


def _part(
    *,
    kind: str,
    weeks: list[int],
    phase_line: str,
    rows: list[dict],
    dates: set[str],
    actuals: dict,
    marks: dict,
    distances: dict,
    activities: list | None,
    bikes: list | None,
    targets: dict,
    today: date | None,
    start: date | None,
) -> dict:
    non_race = [session for session in rows if not is_race_day(session, dates)]
    week_set = set(weeks)
    entries = []
    went: list[str] = []
    watch: list[str] = []
    codes = [kind]
    done = 0
    total = 0
    volume = 0
    marked = 0
    for week in weeks:
        scope = [session for session in non_race if session.get("week_number") == week]
        view = recap_view(
            week=week,
            sessions=non_race,
            actuals=actuals,
            marks=marks,
            distances=distances,
        )
        review = week_review(
            week=week,
            sessions=non_race,
            actuals=actuals,
            activities=activities,
            bikes=bikes,
            targets=targets,
            today=today,
            start=start,
        )
        week_done = _done_of(view.get("completed"))
        week_volume = week_meters(scope, distances)
        week_marked = marks.get(week) in MARKS
        done += week_done
        total += len(scope)
        volume += week_volume
        if week_marked:
            marked += 1
        for code in review.get("reason_codes") or []:
            if isinstance(code, str) and code not in codes:
                codes.append(code)
        went.extend(_lines(review.get("went_well")))
        watch.extend(_lines(review.get("to_watch")))
        entries.append(
            {
                "week": week,
                "recap": {
                    "completed": view.get("completed"),
                    "marks": view.get("marks"),
                    "volume": view.get("volume"),
                    "next": view.get("next"),
                },
                "review": {
                    "shown": review.get("shown") is True,
                    "went_well": _lines(review.get("went_well")),
                    "to_watch": _lines(review.get("to_watch")),
                    "unknown": review.get("unknown") is True,
                    "reason_codes": [code for code in review.get("reason_codes") or [] if isinstance(code, str)],
                },
                "include": _include(review, week_done, week_marked, week_volume),
            }
        )
    facts = _race_facts(rows, actuals, week_set)
    lines = _summary(phase_line, weeks, done, total, volume, marked)
    lines.extend(facts)
    for entry in entries:
        if not entry["include"]:
            continue
        week = entry["week"]
        recap = entry["recap"]
        lines.extend(
            [
                f"Week {week}: {_sentence(recap['completed'])}",
                f"Week {week} marks: {_sentence(recap['marks'])}",
                f"Week {week} volume: {_sentence(recap['volume'])}",
                f"Week {week}: {_sentence(recap['next'])}",
            ]
        )
        review = entry["review"]
        if review.get("unknown") is True:
            lines.append(f"Week {week}: no results recorded yet.")
        else:
            went = [item for item in review.get("went_well") or [] if item and item != "Unknown"]
            watch = [item for item in review.get("to_watch") or [] if item and item != "Unknown"]
            if went:
                lines.append(f"Week {week} went well: {' '.join(_sentence(item) for item in went)}")
            if watch:
                lines.append(f"Week {week} to watch: {' '.join(_sentence(item) for item in watch)}")
    shown = []
    for entry in entries:
        public = {
            "week": entry["week"],
            "recap": entry["recap"],
            "review": entry["review"],
        }
        shown.append(public)
    return {
        "phase": None,
        "week_numbers": list(weeks),
        "entries": shown,
        "lines": [line for line in lines if _public_line(line)],
        "went_well": [line for line in went if _public_line(line)],
        "to_watch": [line for line in watch if _public_line(line)],
        "numbers": {
            "sessions_done": done,
            "sessions": total,
            "volume_m": volume,
            "weeks_marked": marked,
        },
        "reason_codes": codes,
    }


def _empty_block(code: str) -> dict:
    return {
        "phase": None,
        "week_numbers": [],
        "entries": [],
        "lines": [],
        "went_well": [],
        "to_watch": [],
        "numbers": {"sessions_done": 0, "sessions": 0, "volume_m": 0, "weeks_marked": 0},
        "reason_codes": [code],
    }


def _summary(phase_line: str, weeks: list[int], done: int, total: int, volume: int, marked: int) -> list[str]:
    lines = []
    if phase_line:
        lines.append(phase_line)
    span = _span(weeks)
    if span:
        lines.append(span)
    lines.append(f"{done} of {total} sessions recorded.")
    lines.append(f"Volume {_meter_label(volume)}.")
    if marked == 1:
        lines.append("1 week marked.")
    else:
        lines.append(f"{marked} weeks marked.")
    return lines


def _span(weeks: list[int]) -> str:
    if not weeks:
        return ""
    if len(weeks) == 1:
        return f"Week {weeks[0]}."
    return f"Weeks {weeks[0]}-{weeks[-1]}."


def _meter_label(meters: int) -> str:
    return f"{meters:,} m"


def _sentence(text: object) -> str:
    """One trailing period. A value that already ends in '.' does not get another."""
    value = "" if text is None else str(text).strip()
    if value.endswith("."):
        value = value[:-1].rstrip()
    if not value:
        return ""
    return f"{value}."


def _include(review: dict, done: int, marked: bool, volume: int) -> bool:
    if done or marked or volume:
        return True
    return review.get("shown") is True


def _done_of(text: object) -> int:
    if not isinstance(text, str):
        return 0
    head, sep, _tail = text.partition(" of ")
    if sep and head.isdigit():
        return int(head)
    return 0


def _lines(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [line for line in value if isinstance(line, str)]


def _public_line(line: str) -> bool:
    return bool(line) and _BANNED_WORD.search(line) is None


def _race_facts(rows: list[dict], actuals: dict, weeks: set[int]) -> list[str]:
    found: list[tuple[str, str]] = []
    for session in rows:
        if session.get("template_id") != "rr_800_r0_x1":
            continue
        week = session.get("week_number")
        if week not in weeks:
            continue
        day = session.get("date")
        if not isinstance(day, str):
            continue
        row = actuals.get(day)
        if not isinstance(row, dict) or row.get("committed") is not True:
            continue
        if not rio_record(row):
            continue
        text = row.get("text")
        if not isinstance(text, str) or _CLOCK.fullmatch(text.strip()) is None:
            continue
        found.append((day, text.strip()))
    found.sort()
    return [f"Race time {text} on {day}." for day, text in found]


def _visible_actuals(actuals: dict | None) -> dict:
    if not isinstance(actuals, dict):
        return {}
    kept: dict = {}
    for day, row in actuals.items():
        if not isinstance(day, str) or not isinstance(row, dict):
            continue
        if unconfirmed_result(row):
            continue
        if (strava_derived(row) or strava_activity(row)) and not rio_record(row):
            continue
        kept[day] = row
    return kept


def _marks(marks: dict | None) -> dict:
    if not isinstance(marks, dict):
        return {}
    found = {}
    for key, value in marks.items():
        if isinstance(key, bool) or value not in MARKS:
            continue
        if isinstance(key, int):
            week = key
        elif isinstance(key, str) and key.isdigit():
            week = int(key)
        else:
            continue
        if week >= 1:
            found[week] = value
    return found


def _race_dates(race_dates: object) -> set[str]:
    if not isinstance(race_dates, (set, list, tuple, frozenset)):
        return set()
    return {day for day in race_dates if isinstance(day, str) and day}


def _distances(distances: dict | None, activities: list | None) -> dict:
    """File distances, then a rio or confirmed WORK distance on that date.

    A Strava-derived row is not copied. The same rows in any order return
    the same map: the last id on a date wins.
    """
    prepared = []
    for row in activities or []:
        if not isinstance(row, dict) or unconfirmed_result(row):
            continue
        if not counts_toward_number(row):
            continue
        if not rio_record(row):
            continue
        copied = dict(row)
        copied["matched"] = True
        prepared.append(copied)
    prepared.sort(key=lambda row: (str(row.get("date") or ""), str(row.get("id") or "")))
    return with_matched_distances(distances if isinstance(distances, dict) else {}, prepared)


def _targets(
    rows: list[dict],
    dates: set[str],
    *,
    current_time: str | None,
    goal_time: str | None,
    start: date | None,
    goal: date | None,
    actuals: dict | None = None,
    activities: list | None = None,
) -> dict:
    if not isinstance(goal_time, str) or not goal_time.strip():
        return {}
    if not isinstance(current_time, str) or not current_time.strip():
        return {}
    from ui.result import day_targets

    found: dict[str, list] = {}
    for session in rows:
        if is_race_day(session, dates):
            continue
        day = session.get("date")
        if not isinstance(day, str):
            continue
        try:
            on = date.fromisoformat(day[:10])
        except ValueError:
            continue
        try:
            seconds = day_targets(
                session.get("template_id"),
                goal_time.strip(),
                goal_mark=goal_time.strip(),
                on=on,
                current=current_time.strip(),
                start=start,
                goal_date=goal,
                actuals=actuals,
                activities=activities,
            )
        except (TypeError, ValueError, ArithmeticError, OverflowError):
            continue
        if isinstance(seconds, list) and seconds:
            found[day] = seconds
    return found


def _weeks(rows: list[dict], length: int | None, start: date | None, goal: date | None) -> list[int]:
    found: set[int] = set()
    for session in rows:
        number = session.get("week_number")
        if isinstance(number, int) and not isinstance(number, bool) and number >= 1:
            found.add(number)
    span = length if isinstance(length, int) and not isinstance(length, bool) and length > 0 else None
    if span is None and isinstance(start, date) and isinstance(goal, date):
        try:
            from engines.season import season_length_weeks

            span = season_length_weeks(start, goal)
        except (TypeError, ValueError):
            span = None
    if isinstance(span, int) and span > 0:
        found.update(range(1, span + 1))
    return sorted(found)


def _phase_of(week: int, rows: list[dict], start: date | None, goal: date | None) -> int | None:
    if isinstance(start, date) and isinstance(goal, date):
        try:
            number = phase_for_week(start, goal, week)
        except (TypeError, ValueError):
            number = None
        if isinstance(number, int) and not isinstance(number, bool) and 1 <= number <= 8:
            return number
    ordered = [session for session in rows if session.get("week_number") == week]
    ordered.sort(key=lambda session: str(session.get("date") or ""))
    for session in ordered:
        codes = session.get("reason_codes")
        if not isinstance(codes, list):
            continue
        for code in codes:
            if not isinstance(code, str):
                continue
            match = _PHASE_CODE.fullmatch(code)
            if match is not None:
                return int(match.group(1))
    return None


def _choose_phase(
    phase: int | None,
    phases: dict[int, int],
    weeks: list[int],
    today: date | None,
    start: date | None,
) -> tuple[int | None, bool]:
    if isinstance(phase, bool):
        return None, True
    if phase is not None:
        if not isinstance(phase, int) or phase < 1 or phase > 8:
            return None, True
        return phase, False
    week = None
    if isinstance(start, date) and isinstance(today, date):
        try:
            week = plan_week(start, today)
        except (TypeError, ValueError):
            week = None
    if isinstance(week, int) and week in phases:
        return phases[week], False
    if weeks and weeks[-1] in phases:
        return phases[weeks[-1]], False
    if phases:
        return phases[sorted(phases)[-1]], False
    return None, False


def _left_out(activities: list | None, bikes: list | None, actuals: dict | None) -> bool:
    if strava_left_out(activities) or strava_left_out(bikes):
        return True
    if not isinstance(actuals, dict):
        return False
    return any(unconfirmed_result(row) or strava_derived(row) for row in actuals.values())


def _merge(block: dict, season: dict) -> list[str]:
    found: list[str] = []
    for part in (block, season):
        for code in part.get("reason_codes") or []:
            if isinstance(code, str) and code not in found:
                found.append(code)
    return found


def _scrub(value: object) -> dict:
    if not isinstance(value, dict):
        return {}
    cleaned = {}
    for key, item in value.items():
        if key in _BANNED_KEY:
            continue
        if isinstance(item, dict):
            cleaned[key] = _scrub(item)
        elif isinstance(item, list):
            cleaned[key] = [_scrub(piece) if isinstance(piece, dict) else piece for piece in item]
        else:
            cleaned[key] = item
    return cleaned
