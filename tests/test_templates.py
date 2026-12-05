# test_templates.py — short-rep goal pace on the menu, and the season wording.

"""Short reps use the goal-pace table from the first day.

Threshold and aerobic-power days name their lines. Easy stays the one cutoff.
Nothing here stores a score, a probability, or a readiness value.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace import short_rep_goal_pace, workout_times
from engines.pace_config import get_pace_config
from engines.prescribe import load_menu
from engines.season import sequence

START = date(2026, 1, 1)
GOAL_DAY = date(2026, 6, 1)
CURRENT = "2:30"
GOAL = "1:55"


def _times(template_id: str):
    return workout_times(
        template_id,
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DAY,
        on=START,
    )


def test_short_reps_use_the_goal_table_on_the_first_day() -> None:
    """Every max-velocity and speed recipe is already at the goal pace."""
    pace = get_pace_config()
    seen = set()
    for item in load_menu():
        template_id = item["id"]
        family = template_id.split("_", 1)[0]
        if family not in pace.short_rep_families:
            continue
        seen.add(family)
        found = _times(template_id)
        phrase = short_rep_goal_pace(template_id, GOAL)
        if found is None or not phrase:
            raise AssertionError(template_id)
        if found["reason_codes"] != ["pace_short_rep_goal"]:
            raise AssertionError((template_id, found["reason_codes"]))
        for piece in phrase.split(", "):
            if piece not in found["line"]:
                raise AssertionError((template_id, phrase, found["line"]))
        if "score" in found or "probability" in found or "readiness" in found:
            raise AssertionError(template_id)
    if seen != set(pace.short_rep_families):
        raise AssertionError(seen)


def test_lines_and_the_easy_cutoff_name_themselves() -> None:
    """Threshold, aerobic power, and easy each emit the one reason for that rule."""
    threshold = _times("thr_1000_r60_x5")
    power = _times("ap_600_r75_x6")
    easy = _times("aer_5000_r0_x1")
    if threshold is None or threshold["reason_codes"] != ["pace_progress_today_800", "pace_line_threshold"]:
        raise AssertionError(threshold)
    if power is None or power["reason_codes"] != ["pace_progress_today_800", "pace_line_aerobic_power"]:
        raise AssertionError(power)
    if easy is None or easy["reason_codes"] != ["pace_progress_today_800", "pace_easy_cutoff_1_55"]:
        raise AssertionError(easy)
    if power["fraction"] >= threshold["fraction"]:
        raise AssertionError("aerobic power was not faster than threshold")


def test_season_outcomes_say_the_goal_pace_and_the_lines() -> None:
    """The hit line carries the short-rep time, or names the line."""
    plan = sequence("2:02.9", date(2026, 4, 19), "1:55.0", date(2027, 3, 19))
    saw_speed = saw_threshold = saw_power = False
    for session in plan["sessions"]:
        text = session["target_outcome"]
        template_id = session["template_id"]
        if not text.startswith("Hit:"):
            raise AssertionError(text)
        if "score" in text or "probability" in text or "readiness" in text:
            raise AssertionError(text)
        if template_id == "spd_150_r150_x8":
            saw_speed = True
            if "20.7 s" not in text or "short-rep goal pace" not in text or "1:55.0" not in text:
                raise AssertionError(text)
        if template_id.startswith("mv_"):
            pace = short_rep_goal_pace(template_id, "1:55.0")
            if pace not in text or "short-rep goal pace" not in text:
                raise AssertionError(text)
        if template_id.startswith("thr_"):
            saw_threshold = True
            if "threshold line" not in text:
                raise AssertionError(text)
        if template_id.startswith("ap_"):
            saw_power = True
            if "aerobic-power line" not in text:
                raise AssertionError(text)
    if not (saw_speed and saw_threshold and saw_power):
        raise AssertionError((saw_speed, saw_threshold, saw_power))


def main() -> None:
    test_short_reps_use_the_goal_table_on_the_first_day()
    test_lines_and_the_easy_cutoff_name_themselves()
    test_season_outcomes_say_the_goal_pace_and_the_lines()
    print("templates ok")


if __name__ == "__main__":
    main()
