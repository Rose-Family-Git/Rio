# test_progress.py — a season week is done, current, or upcoming.

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from types import SimpleNamespace

from api.screens import plan_view
from engines.progress import phase_for_week
from engines.season import phase_lengths, season_length_weeks, sequence
from engines.explain import SPEND_CAP_MICRO_USD
from ui.progress import (
    days_label,
    days_remaining,
    heart_rate_chart,
    matched_heart_rates,
    phase_label,
    progress_weeks,
    volume_chart,
    week_phase,
    week_status,
    week_sunday,
)

START = date(2026, 4, 19)
GOAL_DAY = date(2027, 3, 19)
TODAY = date(2026, 10, 22)


def test_current_wins_over_a_mark() -> None:
    """The week that contains today stays current after a mark."""
    if date(2026, 4, 19).weekday() != 6:
        raise AssertionError("19 Apr 2026 is not a Sunday")
    if week_status(start=START, week_number=1, today=date(2026, 4, 19), marked=False) != "current":
        raise AssertionError("the opening Sunday is not current")
    if week_status(start=START, week_number=1, today=date(2026, 4, 25), marked=True) != "current":
        raise AssertionError("a marked Saturday left the current week")
    if week_status(start=START, week_number=2, today=date(2026, 4, 19), marked=False) != "upcoming":
        raise AssertionError("the next week is not upcoming")
    if week_status(start=START, week_number=2, today=date(2026, 4, 19), marked=True) != "done":
        raise AssertionError("a mark on a later week is not done")
    if week_status(start=START, week_number=1, today=date(2026, 4, 26), marked=True) != "done":
        raise AssertionError("a marked week before today is not done")
    if week_status(start=START, week_number=1, today=date(2026, 4, 26), marked=False) is not None:
        raise AssertionError("an unmarked past week was given a status")


def test_a_midweek_start_uses_the_sunday() -> None:
    """Week 1 is the Sunday–Saturday week that contains the start date."""
    start = date(2026, 4, 22)
    if week_status(start=start, week_number=1, today=date(2026, 4, 19), marked=False) != "current":
        raise AssertionError("the Sunday before a Wednesday start is outside week 1")
    if week_status(start=start, week_number=1, today=date(2026, 4, 18), marked=False) != "upcoming":
        raise AssertionError("the day before that Sunday was not upcoming")


def test_days_remaining_stop_at_the_goal() -> None:
    span = (GOAL_DAY - TODAY).days
    if days_remaining(GOAL_DAY, TODAY) != span or span <= 0:
        raise AssertionError("days remaining are not the days until the goal")
    if days_remaining(TODAY, TODAY) != 0 or days_remaining(date(2026, 10, 21), TODAY) != 0:
        raise AssertionError("a reached goal still had days remaining")
    if days_label(1) != "1 day to goal" or days_label(span) != f"{span} days to goal":
        raise AssertionError("the countdown label changed")
    if days_label(0) != "0 days to goal":
        raise AssertionError("zero days was not plural")
    if days_label(None) != "—":
        raise AssertionError("a blank countdown was not an em dash")


def test_rows_keep_season_order() -> None:
    """Marks and today come from the stored plan. Phase comes from the season dates."""
    sessions = [
        {"week_number": 1, "reason_codes": ["phase_1", "phase_primary"]},
        {"week_number": 2, "reason_codes": ["phase_4", "phase_2"]},
        {"week_number": True, "reason_codes": ["phase_8"]},
    ]
    rows = progress_weeks(
        start=START,
        goal=date(2026, 5, 17),
        length=3,
        sessions=sessions,
        marks={1: "on_track", 3: "smashing", 4: "not_hitting"},
        today=date(2026, 4, 26),
    )
    if [row["week"] for row in rows] != [1, 2, 3]:
        raise AssertionError("weeks were not 1..length in order")
    if [row["status"] for row in rows] != ["done", "current", "done"]:
        raise AssertionError(f"statuses were {[row['status'] for row in rows]}")
    expected = [str(phase_for_week(START, date(2026, 5, 17), week)) for week in (1, 2, 3)]
    if [row["phase"] for row in rows] != expected:
        raise AssertionError(f"phases were {[row['phase'] for row in rows]}")
    if [row["days_remaining"] for row in rows] != [None, 21, None]:
        raise AssertionError(
            f"days remaining were {[row['days_remaining'] for row in rows]}"
        )
    if phase_label([{"reason_codes": ["phase_8"]}]) != "8":
        raise AssertionError("phase 8 was not read")
    blank = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=2,
        sessions=[],
        marks=None,
        today=date(2026, 4, 10),
    )
    if [row["status"] for row in blank] != ["upcoming", "upcoming"]:
        raise AssertionError("a season before today was not upcoming")
    opening = days_remaining(GOAL_DAY, week_sunday(START, 1) + timedelta(days=6))
    if blank[0]["days_remaining"] != opening or blank[1]["days_remaining"] != opening - 7:
        raise AssertionError("upcoming weeks did not count down from each Saturday")
    if progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=0,
        sessions=sessions,
        marks={},
        today=TODAY,
    ):
        raise AssertionError("an empty season produced weeks")


def test_volume_uses_loaded_distance() -> None:
    """A loaded day contributes that distance. A day with no file contributes 0.

    A week with no file shows 0 m. Template meters are not used.
    """
    sessions = [
        {
            "week_number": 1,
            "date": "2026-04-21",
            "template_id": "se_400_r90_x6",
            "reason_codes": ["phase_1"],
        },
        {
            "week_number": 1,
            "date": "2026-04-23",
            "template_id": "se_400_r90_x6",
            "reason_codes": ["phase_1"],
        },
        {
            "week_number": 2,
            "date": "2026-04-28",
            "template_id": "se_400_r90_x6",
            "reason_codes": ["phase_2"],
        },
    ]
    plain = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=2,
        sessions=sessions,
        marks={},
        today=date(2026, 4, 10),
    )
    if plain[0]["volume"] != "0 m" or plain[1]["volume"] != "0 m":
        raise AssertionError((plain[0]["volume"], plain[1]["volume"]))
    if plain[0]["meters"] != 0 or plain[1]["meters"] != 0:
        raise AssertionError((plain[0]["meters"], plain[1]["meters"]))
    loaded = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=2,
        sessions=sessions,
        marks={},
        today=date(2026, 4, 10),
        distances={"2026-04-21": 5600, "2026-04-23": 1000, "1999-01-01": 9},
    )
    if loaded[0]["volume"] != "6,600 m" or loaded[1]["volume"] != "0 m":
        raise AssertionError((loaded[0]["volume"], loaded[1]["volume"]))
    if loaded[0]["meters"] != 6600 or loaded[1]["meters"] != 0:
        raise AssertionError((loaded[0]["meters"], loaded[1]["meters"]))
    partial = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=2,
        sessions=sessions,
        marks={},
        today=date(2026, 4, 10),
        distances={"2026-04-21": 5600, "2026-04-23": None, "1999-01-01": 9},
    )
    if partial[0]["volume"] != "5,600 m" or partial[1]["volume"] != "0 m":
        raise AssertionError((partial[0]["volume"], partial[1]["volume"]))
    broken = [
        {
            "week_number": 1,
            "date": "2026-04-21",
            "template_id": "se_400_r90_x6",
        },
        {
            "week_number": 1,
            "date": "2026-04-23",
            "template_id": "no_distance",
        },
    ]
    cleared = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=1,
        sessions=broken,
        marks={},
        today=date(2026, 4, 10),
    )
    if cleared[0]["volume"] != "0 m":
        raise AssertionError(cleared[0]["volume"])
    one_file = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=1,
        sessions=broken,
        marks={},
        today=date(2026, 4, 10),
        distances={"2026-04-23": 1000},
    )
    if one_file[0]["volume"] != "1,000 m":
        raise AssertionError(one_file[0]["volume"])
    still_open = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=1,
        sessions=broken,
        marks={},
        today=date(2026, 4, 10),
        distances={"2026-04-21": 1000},
    )
    if still_open[0]["volume"] != "1,000 m":
        raise AssertionError(still_open[0]["volume"])
    if "probability" in loaded[0] or "readiness" in loaded[0]:
        raise AssertionError("a score was added to a week")
    source = (ROOT / "ui" / "streamlit_app.py").read_text(encoding="utf-8")
    start = source.index("def page_progress(")
    end = source.index("\ndef page_weekly(")
    page = source[start:end]
    if "loaded_distances(" not in page or "distances=" not in page:
        raise AssertionError("progress ignores loaded Intervals files")
    if "rio-progress-volume" not in source:
        raise AssertionError("progress does not show the distance")
    if "urlopen" in page or "fetch_activity" in page or "explain(" in page:
        raise AssertionError("progress calls the network or the model")
    progress_source = (ROOT / "ui" / "progress.py").read_text(encoding="utf-8")
    if "work_meters" in progress_source or "from engines.explain" in progress_source:
        raise AssertionError("volume uses template meters")


def _polyline(svg: str) -> list[tuple[float, float]]:
    start = svg.index('points="') + len('points="')
    end = svg.index('"', start)
    points = []
    for pair in svg[start:end].split():
        x, y = pair.split(",")
        points.append((float(x), float(y)))
    return points


def test_the_line_is_weekly_completed_distance() -> None:
    """Every week is a point. A week with no file sits on zero.

    The line uses the completed meters already on the row. It does not
    score, and it does not spend.
    """
    if SPEND_CAP_MICRO_USD != 25_000_000:
        raise AssertionError("spend cap is not $25")
    sessions = [
        {"week_number": 1, "date": "2026-04-21", "template_id": "se_400_r90_x6"},
        {"week_number": 2, "date": "2026-04-28", "template_id": "se_400_r90_x6"},
        {"week_number": 3, "date": "2026-05-05", "template_id": "se_400_r90_x6"},
    ]
    rows = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=3,
        sessions=sessions,
        marks={},
        today=date(2026, 4, 10),
        distances={"2026-04-21": 5600, "2026-05-05": 1000},
    )
    if [row["meters"] for row in rows] != [5600, 0, 1000]:
        raise AssertionError([row["meters"] for row in rows])
    svg = volume_chart(
        [row["meters"] for row in rows],
        "km",
        [row["volume"] for row in rows],
    )
    points = _polyline(svg)
    if len(points) != 3:
        raise AssertionError(points)
    if not (points[0][1] < points[2][1] < points[1][1]):
        raise AssertionError("a week with no file did not sit on zero")
    if "Volume · km" not in svg or "mileage" in svg.lower():
        raise AssertionError(svg)
    if "probability" in svg or "readiness" in svg:
        raise AssertionError("a score was drawn on the line")
    if "Week 2 · 0 m" not in svg or "Week 1 · 5,600 m" not in svg:
        raise AssertionError("a week caption was dropped")
    flat = volume_chart([0, 0, 0], "km")
    flat_points = _polyline(flat)
    if len(flat_points) != 3 or len({point[1] for point in flat_points}) != 1:
        raise AssertionError("a season with no files was not a zero line")
    if "Volume · m" not in flat or "km" in flat:
        raise AssertionError(flat)
    miles = volume_chart([1609, 0], "miles")
    if "Volume · mi" not in miles or "km" in miles or "mileage" in miles.lower():
        raise AssertionError(miles)
    if ">1</text>" not in miles or ">2</text>" not in miles:
        raise AssertionError("week numbers were dropped")
    one = volume_chart([0], "km")
    if 'points="' in one or "<circle" not in one:
        raise AssertionError("a single week with no file was not drawn at zero")
    if volume_chart([], "km") != "":
        raise AssertionError("an empty season drew a line")
    long = volume_chart([0] * 47 + [5000], "km")
    long_points = _polyline(long)
    if len(long_points) != 48 or long_points[-1][1] >= long_points[0][1]:
        raise AssertionError("a later file did not rise off zero")
    if ">1</text>" not in long or ">48</text>" not in long or ">2</text>" in long:
        raise AssertionError("week labels were not the ends of a long season")
    broken = volume_chart([1000, None, -5, True], "km")
    broken_points = _polyline(broken)
    if len(broken_points) != 4 or broken_points[0][1] >= broken_points[1][1]:
        raise AssertionError(broken_points)
    if broken_points[1][1] != broken_points[2][1] or broken_points[2][1] != broken_points[3][1]:
        raise AssertionError("an unusable week was not zero")
    page = (ROOT / "ui" / "streamlit_app.py").read_text(encoding="utf-8")
    start = page.index("def page_progress(")
    end = page.index("\ndef page_weekly(")
    body = page[start:end]
    if "volume_chart(" not in body or 'row["meters"]' not in body:
        raise AssertionError("progress does not plot the weekly distance")
    progress_source = (ROOT / "ui" / "progress.py").read_text(encoding="utf-8")
    if "from engines.explain" in progress_source or "explain(" in progress_source:
        raise AssertionError("the line started spending")
    for path in (ROOT / "engines").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "volume_chart" in text:
            raise AssertionError(f"{path.name} was changed for the line")


def _heart_dots(svg: str) -> list[tuple[float, float]]:
    needle = 'class="rio-heart-dot"'
    dots = []
    start = 0
    while True:
        found = svg.find(needle, start)
        if found < 0:
            break
        tag_start = svg.rfind("<circle", 0, found)
        tag_end = svg.find(">", found)
        tag = svg[tag_start:tag_end]
        cx = float(tag.split('cx="')[1].split('"')[0])
        cy = float(tag.split('cy="')[1].split('"')[0])
        dots.append((cx, cy))
        start = tag_end
    return dots


def test_heart_rate_dots_are_matched_activities() -> None:
    """One dot per matched activity with an average heart rate.

    A day with no heart rate is absent. An unmatched activity is absent.
    The dot carries the day and the value. No scores, and no spend.
    """
    if SPEND_CAP_MICRO_USD != 25_000_000:
        raise AssertionError("spend cap is not $25")
    activities = [
        {"id": "a", "date": "2026-04-21", "matched": True, "heart_rate": 151},
        {"id": "b", "date": "2026-04-23", "matched": True, "heart_rate": 148.0},
        {"id": "c", "date": "2026-04-22", "matched": True, "name": "no hr"},
        {"id": "d", "date": "2026-04-28", "matched": False, "heart_rate": 170},
        {"id": "e", "date": "2026-04-28", "matched": True, "heart_rate": 160},
        {"id": "f", "date": "2026-06-01", "matched": True, "heart_rate": 140},
        {"id": "g", "date": "2026-04-21", "matched": True, "heart_rate": 0},
        {"id": "h", "date": "2026-04-21", "matched": True, "heart_rate": True},
        {"id": "i", "date": "2026-05-05", "matched": True, "heart_rate": 141.5},
    ]
    points = matched_heart_rates(activities)
    if [row["date"] for row in points] != [
        "2026-04-21",
        "2026-04-23",
        "2026-04-28",
        "2026-05-05",
        "2026-06-01",
    ]:
        raise AssertionError(points)
    if [row["bpm"] for row in points] != [151, 148.0, 160, 141.5, 140]:
        raise AssertionError(points)
    svg = heart_rate_chart(points, start=START, weeks=3)
    dots = _heart_dots(svg)
    if len(dots) != 4:
        raise AssertionError("a day outside the season or without heart rate was drawn")
    if "2026-06-01" in svg or "· 170" in svg or "Apr 22" in svg:
        raise AssertionError("a blank day was labeled")
    if "<polyline" in svg or "<line " in svg:
        raise AssertionError("a blank day was connected")
    if not (dots[0][0] < dots[1][0] < dots[2][0] < dots[3][0]):
        raise AssertionError(dots)
    gap_day = dots[1][0] - dots[0][0]
    gap_week = dots[2][0] - dots[1][0]
    if abs(gap_day / 2 - gap_week / 5) > 1.5:
        raise AssertionError("a day with no heart rate was not left blank")
    if not (dots[2][1] < dots[0][1] < dots[1][1]):
        raise AssertionError("a higher heart rate was not higher on the chart")
    if "Tue 4/21 · 151" not in svg or "Thu 4/23 · 148" not in svg:
        raise AssertionError(svg)
    if "Tue 4/28 · 160" not in svg or "Tue 5/5 · 141.5" not in svg:
        raise AssertionError(svg)
    if "2026-04-21 · 151 bpm" not in svg:
        raise AssertionError("the heart rate value was dropped")
    if "Heart rate · bpm" not in svg or "probability" in svg or "readiness" in svg:
        raise AssertionError(svg)
    same_month = heart_rate_chart(points[:2], start=START, weeks=3)
    if "Tue 21 · 151" not in same_month or "Thu 23 · 148" not in same_month:
        raise AssertionError(same_month)
    if heart_rate_chart([], start=START, weeks=3) != "":
        raise AssertionError("no heart rates still drew a chart")
    if heart_rate_chart(points, start=START, weeks=0) != "":
        raise AssertionError("an empty season drew heart rates")
    page = (ROOT / "ui" / "streamlit_app.py").read_text(encoding="utf-8")
    start = page.index("def page_progress(")
    end = page.index("\ndef page_weekly(")
    body = page[start:end]
    if "heart_rate_chart(" not in body or "matched_heart_rates(" not in body:
        raise AssertionError("progress does not plot matched heart rates")
    if "explain(" in body or "urlopen" in body or "fetch_activity" in body:
        raise AssertionError("the heart rate chart calls the network or the model")
    progress_source = (ROOT / "ui" / "progress.py").read_text(encoding="utf-8")
    if "from engines.explain" in progress_source or "explain(" in progress_source:
        raise AssertionError("the heart rate chart started spending")
    for path in (ROOT / "engines").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "heart_rate_chart" in text or "matched_heart_rates" in text:
            raise AssertionError(f"{path.name} was changed for heart rate")


def test_a_stored_plan_has_one_current_week() -> None:
    """Progress reads sequence() output. It does not build another plan."""
    plan = sequence("2:02.9", START, "1:55.0", GOAL_DAY)
    rows = progress_weeks(
        start=START,
        goal=GOAL_DAY,
        length=plan["season_length_weeks"],
        sessions=plan["sessions"],
        marks={1: "not_hitting"},
        today=TODAY,
    )
    if len(rows) != plan["season_length_weeks"] or len(rows) < 3:
        raise AssertionError("the stored season length was not kept")
    current = [row for row in rows if row["status"] == "current"]
    if len(current) != 1:
        raise AssertionError(f"{len(current)} weeks were current")
    number = current[0]["week"]
    if rows[0]["status"] != "done" or number == 1:
        raise AssertionError("the marked opening week was not done")
    previous = None
    live = current[0]["days_remaining"]
    for row in rows:
        if row["week"] < number and row["week"] != 1 and row["status"] is not None:
            raise AssertionError("an unmarked past week gained a status")
        if row["week"] > number and row["status"] != "upcoming":
            raise AssertionError("a later week was not upcoming")
        remaining = row["days_remaining"]
        if row["status"] == "current":
            if remaining != days_remaining(GOAL_DAY, TODAY):
                raise AssertionError("the current week was not the days to the goal")
        elif row["status"] == "upcoming":
            saturday = week_sunday(START, row["week"]) + timedelta(days=6)
            if remaining != days_remaining(GOAL_DAY, saturday):
                raise AssertionError("an upcoming week did not count from its Saturday")
            if previous is None and remaining >= live:
                raise AssertionError("the next week did not have fewer days than today")
            if previous is not None and remaining != max(0, previous - 7):
                raise AssertionError("upcoming days did not decrease by a week")
            previous = remaining
        elif remaining is not None:
            raise AssertionError("a finished week still had days remaining")
        if row["phase"] not in "12345678":
            raise AssertionError(f"week {row['week']} phase was {row['phase']}")
        if "probability" in row or "readiness" in row:
            raise AssertionError("a score was added to a week")


def _dated_rows(start: date, goal: date, *, stored_phase: str | None = None) -> list[dict]:
    length = season_length_weeks(start, goal)
    sessions = []
    if stored_phase:
        sessions = [
            {"week_number": week, "reason_codes": [f"phase_{stored_phase}"]}
            for week in range(1, length + 1)
        ]
    return progress_weeks(
        start=start,
        goal=goal,
        length=length,
        sessions=sessions,
        marks=None,
        today=start,
    )


def test_progress_weeks_follow_phase_for_week() -> None:
    """The Phases bar uses the date table, even when stored codes stay on phase 1."""
    start = date(2026, 11, 8)
    goal = date(2027, 10, 31)
    rows = _dated_rows(start, goal, stored_phase="1")
    expected = [str(phase_for_week(start, goal, row["week"])) for row in rows]
    if [row["phase"] for row in rows] != expected:
        raise AssertionError([row["phase"] for row in rows])
    phases = []
    for phase in expected:
        if phase not in phases:
            phases.append(phase)
    if phases != [str(number) for number in range(1, 9)]:
        raise AssertionError(phases)
    first = [row["week"] for row in rows if row["phase"] == "1"]
    if first[0] != 1 or first != list(range(1, first[-1] + 1)):
        raise AssertionError(first)
    lengths = phase_lengths(season_length_weeks(start, goal))
    if len(first) != lengths[0]:
        raise AssertionError((len(first), lengths[0]))
    for weeks, start_day, goal_day in (
        (8, date(2026, 11, 8), date(2026, 12, 27)),
        (16, date(2026, 11, 8), date(2027, 2, 21)),
    ):
        if season_length_weeks(start_day, goal_day) != weeks:
            raise AssertionError((weeks, season_length_weeks(start_day, goal_day)))
        short = _dated_rows(start_day, goal_day, stored_phase="1")
        short_phases = [row["phase"] for row in short]
        if short_phases != [str(phase_for_week(start_day, goal_day, row["week"])) for row in short]:
            raise AssertionError(short_phases)
        if "1" not in short_phases or short_phases[-1] != "8":
            raise AssertionError(short_phases)
    if week_phase(start, goal, 1, [{"reason_codes": ["phase_8"]}]) != "1":
        raise AssertionError("a stored code overrode the date table")
    if week_phase(date(2026, 11, 8), date(2026, 11, 1), 1, [{"reason_codes": ["phase_4"]}]) != "4":
        raise AssertionError("a bad date pair did not fall back to the stored code")
    if week_phase(date(2026, 11, 8), date(2026, 11, 1), 1, []) != "—":
        raise AssertionError("a missing phase was not an em dash")


def test_plan_view_keeps_the_final_week_when_stored_length_is_stale() -> None:
    """A stored season_length_weeks that is one short still lists every goal week."""
    start = date(2026, 11, 5)
    goal = date(2027, 7, 8)
    expected = season_length_weeks(start, goal)
    plan = sequence("2:02.9", start.isoformat(), "1:55.0", goal.isoformat())
    plan["season_length_weeks"] = expected - 1
    season = SimpleNamespace(
        inputs=("2:02.9", start.isoformat(), "1:55.0", goal.isoformat()),
        plan=plan,
        marks={},
        actuals={},
        activities=[],
        notes={},
        digest="digest",
        bases={},
        base_source="empty",
        state_stored=True,
    )
    shown = plan_view(season, start, {}, None)
    weeks = [row["week"] for row in shown["weeks"]]
    if weeks != list(range(1, expected + 1)):
        raise AssertionError((expected, weeks, plan.get("season_length_weeks")))


if __name__ == "__main__":
    test_current_wins_over_a_mark()
    test_a_midweek_start_uses_the_sunday()
    test_days_remaining_stop_at_the_goal()
    test_rows_keep_season_order()
    test_volume_uses_loaded_distance()
    test_the_line_is_weekly_completed_distance()
    test_heart_rate_dots_are_matched_activities()
    test_a_stored_plan_has_one_current_week()
    test_progress_weeks_follow_phase_for_week()
    test_plan_view_keeps_the_final_week_when_stored_length_is_stale()
    print("progress ok")
