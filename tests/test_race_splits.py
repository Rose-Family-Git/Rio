# test_race_splits.py — race-day 200 / 400 / 600 / finish, and a smaller race.

from __future__ import annotations

import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace import (
    PACE_ONTOLOGY_VERSION,
    RACE_SPLIT_GOAL,
    RACE_SPLIT_SHARE,
    RACE_SPLIT_TODAY,
    race_splits,
    today_800,
)
from engines.pace_config import get_pace_config

START = date(2026, 4, 19)
GOAL_DAY = START + timedelta(days=56)
LINE = "27.5 / 58.0 / 1:29.0 / 2:00.0"
CALL = "Go out in 58.0, close in 62.0."
_BANNED = ("score", "probability", "readiness", "readiness_score")


def _raises(call) -> None:
    try:
        call()
    except ValueError:
        return
    raise AssertionError("the call was accepted")


def test_share_is_the_three_cumulative_marks() -> None:
    if RACE_SPLIT_SHARE != (Decimal("0.229"), Decimal("0.483"), Decimal("0.742")):
        raise AssertionError(RACE_SPLIT_SHARE)
    codes = get_pace_config().reason_codes
    if RACE_SPLIT_GOAL not in codes or RACE_SPLIT_TODAY not in codes:
        raise AssertionError(codes)


def test_a_two_minute_goal_is_the_acceptance_line() -> None:
    """A 2:00.0 goal gives 27.5 / 58.0 / 1:29.0 / 2:00.0 and the go-out call."""
    found = race_splits("2:00.0")
    if found["line"] != LINE or found["call"] != CALL:
        raise AssertionError((found["line"], found["call"]))
    if found["clocks"] != ["27.5", "58.0", "1:29.0", "2:00.0"]:
        raise AssertionError(found["clocks"])
    if found["seconds"] != [Decimal("27.5"), Decimal("58.0"), Decimal("89.0"), Decimal("120.0")]:
        raise AssertionError(found["seconds"])
    if found["split_meters"] != [200, 400, 600, 800]:
        raise AssertionError(found["split_meters"])
    if found["go_out_seconds"] != Decimal("58.0") or found["close_seconds"] != Decimal("62.0"):
        raise AssertionError((found["go_out_seconds"], found["close_seconds"]))
    if found["basis_seconds"] != Decimal("120.0") or found["race_meters"] != 800:
        raise AssertionError((found["basis_seconds"], found["race_meters"]))
    if found["reason_codes"] != [RACE_SPLIT_GOAL]:
        raise AssertionError(found["reason_codes"])
    if found["ontology_version"] != PACE_ONTOLOGY_VERSION or PACE_ONTOLOGY_VERSION != "rio/v0.3":
        raise AssertionError(found["ontology_version"])
    for key in _BANNED:
        if key in found:
            raise AssertionError(key)
    again = race_splits("2:00.0")
    if again != found:
        raise AssertionError("the same goal moved")


def test_one_fifty_rounds_half_up() -> None:
    found = race_splits("1:50.0")
    if found["line"] != "25.2 / 53.1 / 1:21.6 / 1:50.0":
        raise AssertionError(found["line"])
    if found["call"] != "Go out in 53.1, close in 56.9.":
        raise AssertionError(found["call"])
    if found["close_seconds"] != found["seconds"][-1] - found["go_out_seconds"]:
        raise AssertionError(found)


def test_a_smaller_race_with_no_goal_uses_todays_800() -> None:
    """Week 1 is the start point, 2:00.0, not the 1:50.0 season goal."""
    season = dict(
        current_mark="2:00.0",
        season_goal="1:50.0",
        start=START,
        goal_date=GOAL_DAY,
        on=START,
    )
    scheduled = today_800("2:00.0", "1:50.0", START, GOAL_DAY, START)
    found = race_splits(meters=400, **season)
    if found["basis_seconds"] != scheduled or scheduled != Decimal("120"):
        raise AssertionError((found["basis_seconds"], scheduled))
    if found["line"] != LINE or found["call"] != CALL:
        raise AssertionError((found["line"], found["call"]))
    if found["reason_codes"] != [RACE_SPLIT_TODAY] or found["race_meters"] != 400:
        raise AssertionError(found)
    if found["line"] == race_splits("1:50.0")["line"]:
        raise AssertionError("the smaller race used the season goal")
    direct = race_splits(meters=600, today_seconds="2:00.0")
    if direct["line"] != LINE or direct["reason_codes"] != [RACE_SPLIT_TODAY]:
        raise AssertionError(direct)
    if direct["race_meters"] != 600:
        raise AssertionError(direct["race_meters"])
    named = race_splits("2:00.0", meters=400, today_seconds="1:50.0")
    if named["line"] != LINE or named["reason_codes"] != [RACE_SPLIT_GOAL]:
        raise AssertionError("a named goal was replaced")


def test_a_missing_goal_on_the_800_is_refused() -> None:
    _raises(lambda: race_splits())
    _raises(lambda: race_splits(""))
    _raises(lambda: race_splits(meters=400))
    _raises(lambda: race_splits(meters=0))
    _raises(lambda: race_splits(meters=1000))
    _raises(lambda: race_splits("2:00.0", meters=False))
    _raises(lambda: race_splits(meters=400, today_seconds="0:50.0"))
    _raises(
        lambda: race_splits(
            meters=400,
            today_seconds="2:05.0",
            current_mark="2:00.0",
            season_goal="1:50.0",
            start=START,
            goal_date=GOAL_DAY,
            on=START,
        )
    )
