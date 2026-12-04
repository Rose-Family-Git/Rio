# test_pace.py — split math and the weekly correction. New tests only.

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace import (
    FAMILY_FRACTION,
    WEEKLY_CAP,
    PaceLog,
    parse_mark,
    project_800,
    workout_times,
)

START = date(2026, 1, 1)
GOAL_DAY = date(2026, 1, 11)
MID = date(2026, 1, 6)
CURRENT = "2:00.0"
GOAL = "1:50.0"


def _project(on: date, logs=None):
    return project_800(
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DAY,
        on=on,
        logs=logs,
    )


def _workout(template: str, on: date, logs=None):
    return workout_times(
        template,
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DAY,
        on=on,
        logs=logs,
    )


def test_marks_and_a_straight_line_with_no_logs() -> None:
    """No logs stay on the line from the current 800 to the goal."""
    if parse_mark("2:02.9") != Decimal("122.9"):
        raise AssertionError(parse_mark("2:02.9"))
    if parse_mark("1:55.0") != Decimal("115.0"):
        raise AssertionError(parse_mark("1:55.0"))
    if parse_mark("1:55") != Decimal("115"):
        raise AssertionError(parse_mark("1:55"))
    for bad in ("", "fast", "1:5", None, "0:00.0"):
        try:
            parse_mark(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    at_start = _project(START)
    if at_start["scheduled_seconds"] != Decimal("120") or at_start["status"] != "on track":
        raise AssertionError(at_start)
    if at_start["factor"] != 1 or at_start["effective_seconds"] != Decimal("120"):
        raise AssertionError(at_start)
    before = _project(date(2025, 12, 1))
    if before["scheduled_seconds"] != Decimal("120"):
        raise AssertionError(before)
    mid = _project(MID)
    if mid["scheduled_seconds"] != Decimal("115") or mid["status"] != "on track":
        raise AssertionError(mid)
    if mid["effective_seconds"] != Decimal("115"):
        raise AssertionError(mid)
    again = _project(MID)
    if again != mid:
        raise AssertionError("the same inputs did not match")
    if _project(MID, None) != mid:
        raise AssertionError("missing logs were not the same as no logs")


def test_the_goal_date_and_after_it_stay_on_the_goal() -> None:
    """Once the goal date has arrived, the schedule does not keep stepping."""
    on_goal = _project(GOAL_DAY)
    if on_goal["scheduled_seconds"] != Decimal("110") or on_goal["status"] != "on track":
        raise AssertionError(on_goal)
    later = _project(date(2026, 2, 1))
    if later["scheduled_seconds"] != Decimal("110") or later["factor"] != 1:
        raise AssertionError(later)
    if later["status"] != "on track":
        raise AssertionError(later)
    same_day = project_800(
        current_mark=GOAL,
        goal_mark=GOAL,
        start=GOAL_DAY,
        goal_date=START,
        on=date(2026, 3, 1),
    )
    if same_day["scheduled_seconds"] != Decimal("110") or same_day["status"] != "on track":
        raise AssertionError(same_day)


def test_a_faster_log_tightens_and_a_slower_log_eases() -> None:
    """Each ISO week can move the 800 by at most the weekly log share."""
    from engines.pace_config import get_pace_config

    if WEEKLY_CAP != get_pace_config().weekly_log_cap:
        raise AssertionError(WEEKLY_CAP)
    fast = PaceLog(date(2026, 1, 3), 10, target_seconds=20)
    ahead = _project(MID, [fast])
    if ahead["factor"] != Decimal("0.99") or ahead["status"] != "ahead":
        raise AssertionError(ahead)
    if ahead["effective_seconds"] != Decimal("115") * Decimal("0.99"):
        raise AssertionError(ahead["effective_seconds"])
    if ahead["effective_seconds"] >= ahead["scheduled_seconds"]:
        raise AssertionError("a fast log did not tighten the 800")
    slow = PaceLog(date(2026, 1, 3), 40, target_seconds=20)
    behind = _project(MID, [slow])
    if behind["factor"] != Decimal("1.01") or behind["status"] != "behind":
        raise AssertionError(behind)
    if behind["effective_seconds"] != Decimal("115") * Decimal("1.01"):
        raise AssertionError(behind)
    # A second result in that same week does not stack another percent.
    stacked = _project(
        MID,
        [fast, PaceLog(date(2026, 1, 4), 10, target_seconds=20)],
    )
    if stacked["factor"] != Decimal("0.99"):
        raise AssertionError(stacked["factor"])
    # The next week has a fresh one percent.
    two = _project(
        date(2026, 1, 13),
        [fast, PaceLog(date(2026, 1, 12), 10, target_seconds=20)],
    )
    if two["factor"] != Decimal("0.99") * Decimal("0.99") or two["status"] != "ahead":
        raise AssertionError(two)
    # A result does not change the day it was logged.
    same = _project(date(2026, 1, 3), [fast])
    if same["factor"] != 1 or same["status"] != "on track":
        raise AssertionError(same)
    # Order does not matter. A blank or useless log is ignored.
    flipped = _project(
        MID,
        [
            PaceLog(date(2026, 1, 4), 0, target_seconds=20),
            PaceLog(date(2026, 1, 3), 10, target_seconds=20),
            PaceLog(date(2026, 1, 2), -1, template_id="not-a-session"),
        ],
    )
    if flipped["factor"] != ahead["factor"]:
        raise AssertionError(flipped)


def test_a_fast_log_still_applies_after_the_goal_date() -> None:
    """Past the goal date the schedule is the goal, then the logs correct it."""
    log = PaceLog(date(2026, 1, 20), 40, target_seconds=20)
    found = _project(date(2026, 2, 1), [log])
    if found["scheduled_seconds"] != Decimal("110"):
        raise AssertionError(found)
    if found["factor"] != Decimal("1.01") or found["status"] != "behind":
        raise AssertionError(found)
    if found["effective_seconds"] != Decimal("110") * Decimal("1.01"):
        raise AssertionError(found)


def test_rep_splits_tolerance_and_block() -> None:
    """Flat reps, a pyramid, a ladder, and one block time."""
    from engines.pace_config import get_pace_config

    if FAMILY_FRACTION["spd"] != get_pace_config().multipliers["spd"]:
        raise AssertionError(FAMILY_FRACTION["spd"])
    speed = _workout("spd_150_r150_x8", START)
    if speed is None:
        raise AssertionError("150s were not a workout")
    if speed["line"] != "8 × 150 m @ 19.8 s, 150 s rest":
        raise AssertionError(speed["line"])
    if speed["tolerance"] != "19.6-20.0 s":
        raise AssertionError(speed["tolerance"])
    if speed["block"] != "20:08.4" or speed["block_seconds"] != Decimal("1208.4"):
        raise AssertionError((speed["block"], speed["block_seconds"]))
    if speed["reason_codes"] != ["pace_short_rep_goal"]:
        raise AssertionError(speed["reason_codes"])
    if speed["status"] != "on track":
        raise AssertionError(speed["status"])
    again = _workout("spd_150_r150_x8", START)
    if again != speed:
        raise AssertionError("the rep times were not stable")
    tightened = _workout(
        "se_400_r90_x6",
        MID,
        [PaceLog(date(2026, 1, 3), 10, target_seconds=20)],
    )
    plain = _workout("se_400_r90_x6", MID)
    if tightened is None or plain is None or tightened["status"] != "ahead":
        raise AssertionError(tightened)
    if Decimal(tightened["reps"][0]["seconds"]) >= Decimal(plain["reps"][0]["seconds"]):
        raise AssertionError("a fast log did not tighten the rep")
    held = _workout(
        "spd_150_r150_x8",
        MID,
        [PaceLog(date(2026, 1, 3), 10, target_seconds=20)],
    )
    if held is None or held["reps"][0]["seconds"] != speed["reps"][0]["seconds"]:
        raise AssertionError("a short rep left the goal-pace table")
    pyramid = _workout("se_py_200to400_r90_x5", START)
    if pyramid is None:
        raise AssertionError("the pyramid was dropped")
    meters = [row["meters"] for row in pyramid["reps"]]
    if meters != [200, 300, 400, 300, 200]:
        raise AssertionError(meters)
    if "90 s rest" not in pyramid["line"] or "200 m @ 30.9 s" not in pyramid["line"]:
        raise AssertionError(pyramid["line"])
    ladder = _workout("thr_up_800to1600_r60_x3", START)
    if ladder is None or [row["meters"] for row in ladder["reps"]] != [800, 1200, 1600]:
        raise AssertionError(ladder)
    easy = _workout("aer_4000_r0_x1", START)
    if easy is None or easy["line"] != "1 × 4000 m @ 15:30.0":
        raise AssertionError(easy)
    if "rest" in easy["line"]:
        raise AssertionError(easy["line"])
    if workout_times(
        "not-a-session",
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DAY,
        on=START,
    ) is not None:
        raise AssertionError("an unknown id grew a time")


# Page 16 worked table. Rep tenths at that 800, with the goal equal to it.
_WORKED = {
    "1:45": {"thr1000": "175.5", "ap800": "129.3", "spd150": "18.9", "mv60": "6.5", "rr200": "26.3"},
    "1:55": {"thr1000": "190.9", "ap800": "140.6", "spd150": "20.7", "mv60": "7.1", "rr200": "28.8"},
    "2:03": {"thr1000": "203.1", "ap800": "149.5", "spd150": "22.1", "mv60": "7.6", "rr200": "30.8"},
    "2:15": {"thr1000": "221.1", "ap800": "162.7", "spd150": "24.3", "mv60": "8.3", "rr200": "33.8"},
    "2:30": {"thr1000": "243.1", "ap800": "178.8", "spd150": "27.0", "mv60": "9.2", "rr200": "37.5"},
    "3:00": {"thr1000": "285.6", "ap800": "209.8", "spd150": "32.4", "mv60": "11.1", "rr200": "45.0"},
    "4:00": {"thr1000": "364.6", "ap800": "267.1", "spd150": "43.2", "mv60": "14.8", "rr200": "60.0"},
}
_WORKED_IDS = {
    "thr1000": "thr_1000_r60_x5",
    "ap800": "ap_800_r90_x5",
    "spd150": "spd_150_r150_x8",
    "mv60": "mv_60_r120_x10",
    "rr200": "rr_200_r180_x4",
}


def _at_mark(template: str, mark: str):
    day = date(2026, 6, 1)
    return workout_times(
        template,
        current_mark=mark,
        goal_mark=mark,
        start=day,
        goal_date=day,
        on=day,
    )


def test_the_worked_table_and_the_line_order() -> None:
    """The page 16 times, easy at one cutoff, and aerobic power faster throughout."""
    from engines.pace import family_fraction
    from engines.pace_config import get_pace_config

    pace = get_pace_config()
    for mark, row in _WORKED.items():
        for key, template in _WORKED_IDS.items():
            found = _at_mark(template, mark)
            if found is None:
                raise AssertionError((mark, template))
            if found["reps"][0]["seconds"] != Decimal(row[key]):
                raise AssertionError((mark, key, found["reps"][0]["seconds"], row[key]))
        if family_fraction("aer", parse_mark(mark)) != pace.easy_cutoff:
            raise AssertionError(mark)
        threshold = _at_mark("thr_1000_r60_x5", mark)
        power = _at_mark("ap_1000_r120_x4", mark)
        if power["reps"][0]["seconds"] >= threshold["reps"][0]["seconds"]:
            raise AssertionError(mark)
        if threshold["reason_codes"] != ["pace_line_threshold"]:
            raise AssertionError(threshold["reason_codes"])
        if power["reason_codes"] != ["pace_line_aerobic_power"]:
            raise AssertionError(power["reason_codes"])
    for seconds in range(pace.plausible_min, pace.plausible_max + 1):
        if family_fraction("ap", seconds) >= family_fraction("thr", seconds):
            raise AssertionError(seconds)
        if family_fraction("aer", seconds) != pace.easy_cutoff:
            raise AssertionError(seconds)
    early = workout_times(
        "spd_150_r150_x8",
        current_mark="2:30",
        goal_mark="1:55",
        start=date(2026, 1, 1),
        goal_date=date(2026, 6, 1),
        on=date(2026, 1, 1),
    )
    if early is None or format(early["reps"][0]["seconds"], "f") != _WORKED["1:55"]["spd150"]:
        raise AssertionError(early["reps"][0]["seconds"] if early else None)
    held = workout_times(
        "rr_800_r0_x1",
        current_mark="2:00.0",
        goal_mark="2:00.0",
        start=date(2026, 1, 1),
        goal_date=date(2026, 1, 1),
        on=date(2026, 1, 1),
        anchor_seconds=Decimal(200),
    )
    if held is None or held["reps"][0]["seconds"] != Decimal("180.0"):
        raise AssertionError(held)
    if held["reason_codes"] != ["pace_race_rep_floor_0_90"]:
        raise AssertionError(held["reason_codes"])


def main() -> None:
    test_marks_and_a_straight_line_with_no_logs()
    test_the_goal_date_and_after_it_stay_on_the_goal()
    test_a_faster_log_tightens_and_a_slower_log_eases()
    test_a_fast_log_still_applies_after_the_goal_date()
    test_rep_splits_tolerance_and_block()
    test_the_worked_table_and_the_line_order()
    print("pace ok")


if __name__ == "__main__":
    main()
