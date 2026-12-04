# test_season_start.py — three Sunday starts for one race date.

"""Any race date gives three Sunday starts.

The lengths are 24, 16, and 8 weeks. Each start opens that many
Sunday–Saturday weeks through the week of the race, and phase_lengths
of that count is the phase table. The reason code is season_start_sunday.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.season import phase_lengths, season_length_weeks, season_start_sundays

_BANNED = ("score", "probability", "readiness", "readiness_score")
_WEEKS = (24, 16, 8)
_LENGTHS = {
    24: [5, 3, 3, 3, 3, 3, 2, 2],
    16: [4, 3, 3, 1, 1, 1, 1, 2],
    8: [1, 1, 1, 1, 1, 1, 1, 1],
}


def _assert_options(race: date) -> None:
    options = season_start_sundays(race)
    if len(options) != 3:
        raise AssertionError(f"{race} returned {len(options)} starts")
    if [item["weeks"] for item in options] != list(_WEEKS):
        raise AssertionError(f"{race} weeks {[item['weeks'] for item in options]}")
    for item in options:
        if set(item) != {"weeks", "start_date", "goal_date", "phase_lengths", "reason_code"}:
            raise AssertionError(f"{race} keys {sorted(item)}")
        for banned in _BANNED:
            if banned in item:
                raise AssertionError(f"{race} stored {banned}")
        start = date.fromisoformat(item["start_date"])
        if start.weekday() != 6:
            raise AssertionError(f"{race} start {start} is not a Sunday")
        if item["goal_date"] != race.isoformat():
            raise AssertionError(f"{race} goal was rewritten")
        if item["reason_code"] != "season_start_sunday":
            raise AssertionError(f"{race} reason {item['reason_code']}")
        if season_length_weeks(start, race) != item["weeks"]:
            raise AssertionError(f"{race} {item['weeks']} weeks counted {season_length_weeks(start, race)}")
        if item["phase_lengths"] != phase_lengths(item["weeks"]):
            raise AssertionError(f"{race} phase table {item['phase_lengths']}")
        if item["phase_lengths"] != _LENGTHS[item["weeks"]]:
            raise AssertionError(f"{race} phase lengths {item['phase_lengths']}")
        if sum(item["phase_lengths"]) != item["weeks"]:
            raise AssertionError(f"{race} phases do not add up")
    starts = [item["start_date"] for item in options]
    if len(set(starts)) != 3:
        raise AssertionError(f"{race} repeated a Sunday")
    if starts != sorted(starts):
        raise AssertionError(f"{race} Sundays are not earliest first")


def test_any_race_date_gives_three_sunday_starts() -> None:
    race = date(2020, 1, 1)
    for offset in range(800):
        _assert_options(race + timedelta(days=offset))
    _assert_options(date(2024, 2, 29))
    _assert_options(date(1900, 1, 1))
    _assert_options(date(2100, 12, 31))
    _assert_options(date(1, 6, 17))


def test_one_race_week_shares_one_sunday() -> None:
    sunday = date(2026, 6, 7)
    first = season_start_sundays(sunday)
    for offset in range(1, 7):
        later = season_start_sundays(sunday + timedelta(days=offset))
        if [item["start_date"] for item in later] != [item["start_date"] for item in first]:
            raise AssertionError("a day in the same week moved the Sunday")


def test_a_date_with_no_sunday_is_refused() -> None:
    try:
        season_start_sundays(date(1, 1, 1))
    except ValueError as exc:
        if "calendar date" not in str(exc):
            raise AssertionError("an early race was not named as a date") from exc
    else:
        raise AssertionError("year 1 January was given a start")
    try:
        season_start_sundays("2023-02-29")
    except ValueError as exc:
        if "goal_date" not in str(exc):
            raise AssertionError("a bad race date was not named") from exc
    else:
        raise AssertionError("2023-02-29 was accepted")


def test_known_saturday_race() -> None:
    options = season_start_sundays(date(2027, 3, 20))
    found = {item["weeks"]: item["start_date"] for item in options}
    if found != {24: "2026-10-04", 16: "2026-11-29", 8: "2027-01-24"}:
        raise AssertionError(found)
