# season.py — 800 m season from start date to goal date. Rules only.

"""Season sequencer v0.1. 800 m only.

Inputs are the current 800 time, the start date, the goal 800 time, and the
goal date. The plan is an ordered list of sessions. Each session has a week
number, a day of the week, a calendar date, a frozen template id, reason
codes, and the target outcome that counts as a hit.

start_date is the first day of training. Each session is dated from that day
and its day of the week. Week 1 is the Sunday–Saturday week that contains
start_date, and days before start_date are left out. The last week is the
Sunday–Saturday week that contains the goal date, and days after the goal
date are left out. The 800 m race is the only session on the goal date.
A smaller race replaces one other day. The season rules still measure the
workout that day replaced, and adapt() leaves the race on that day.
An accepted coach main race is seated on that same 800, so taper and peak
follow it. A meet, a practice, and a travel day are calendar facts.

Quality days use the locked 800 m capacity weights. The phase menu is the
allowed set. The six-day week places Tuesday and Thursday quality, one
Saturday long run, and three aer_5000 recovery days. With no usual long
run saved, Saturday starts at 9.5 km. A saved usual can start as low as
5 km. It steps up 500 m a week to 20 km. The 10% distance cap counts
every planned work meter. Current weekly km on Start is the week-1 baseline.
Hard distance, the meters in anaerobic and neuromuscular sessions
(max velocity, speed, race readiness, speed endurance, anaerobic capacity),
rises by at most about 20%, or by 400 m from a low week. Threshold and
aerobic power stay quality work and do not count against that meter cap.
That rise does not break the 10% total. Quality stays at two hard days.
When a quality day has more than one eligible template, the higher
primary-capacity weight wins, and that session records capacity_weight. The hard-distance cap may shorten that
pair, and the week then records hard_session_cap.
Phase 8 keeps the easy days and a short weekend run. The first taper
week keeps about 58% of the last training week's work. The race week
keeps about 40%. Quality templates are not scaled.

No model. No spend. Prose spend stays capped at $25 in engines/explain.py.
This file does not write the exam file.
"""

from __future__ import annotations

import copy
import logging
import math
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

_LOG = logging.getLogger("rio.season")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.ledger import ONTOLOGY_VERSION, load_paper
from engines.prescribe import load_menu, plan_taper_volume, taper_aerobic_meters
from engines.time_parse import require_800

# Season rows this file writes. The ledger constant stays v0.1.
SEASON_ONTOLOGY = "rio/v0.3"
_SEASON_VERSIONS = frozenset({ONTOLOGY_VERSION, SEASON_ONTOLOGY})

# new * 10 <= previous * 11  is a rise of at most 10%.
_RISE_NUM = 11
_RISE_DEN = 10
# new * 5 <= previous * 6  is a rise of at most about 20%.
# A low week may also add 400 m. The ceiling is the larger of the two.
_HARD_RISE_NUM = 6
_HARD_RISE_DEN = 5
_HARD_DISTANCE_STEP = 400
# Anaerobic / neuromuscular families. Threshold and aerobic power are quality
# sessions, but they are not priced by this meter cap.
_ANAEROBIC_HARD_FAMILIES = frozenset(
    {
        "max_velocity",
        "speed",
        "race_readiness",
        "speed_endurance",
        "anaerobic_capacity",
    }
)
# Current weekly distance on Start. Blank is no baseline.
_WEEKLY_KM_MIN = 1
_WEEKLY_KM_MAX = 200

# Saturday long run, shortest to longest. 500 m apart. Frozen menu ids.
# No usual long run starts at 9.5 km. The ladder itself runs 5–20 km.
# Later training weeks step one rung up, hold at 20 km, or step one rung
# down on an easy week. They do not go below 5 km.
_LONG_FLOOR = 5000
_LONG_DEFAULT = 9500
_LONG_MAX = 20000
_LONG_STEP = 500
_LONG_MIN = _LONG_FLOOR
# Chase's mile, stated as 1.609 km, and 6 miles stated as 9.656 km.
_MILE_M = 1609
_SIX_MILES_M = 9656
_LONG_LADDER = tuple(
    f"aer_{meters}_r0_x1" for meters in range(_LONG_FLOOR, _LONG_MAX + 1, _LONG_STEP)
)
_LONG_INDEX = {template_id: index for index, template_id in enumerate(_LONG_LADDER)}
_LONG_RUNS = _LONG_LADDER

# Easy days the 10% rule may insert. They are frozen menu ids.
_HOLDS = ("aer_4000_r0_x1", "aer_5000_r0_x1", "aer_10000_r0_x1")

# Phases 1–7 are six sessions. Friday is the off day. Sunday, Monday, and
# Wednesday are the three easy runs. Tuesday and Thursday are quality.
# Saturday is the long run.
_WEEK_DAYS = (
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
)
_EASY_DAYS = ("Sunday", "Monday", "Wednesday")
_QUALITY_DAYS = ("Tuesday", "Thursday")
_LONG_DAY = "Saturday"
_RECOVERY_ID = "aer_5000_r0_x1"
_STANDARD_DAYS = (
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Saturday",
)

# Phase 8 is the last 14 days (two whole weeks) when the season has them.
# One week is the taper when the season is one week, or eight weeks. Eight
# weeks is one week in every phase, so the second taper week would skip one.
# The taper keeps the easy days and a short weekend run. Friday can hold a
# fourth easy day when a week has more than the usual three.
_PHASE_8_WEEKS = 2
# One not-hitting mark slides one phase boundary one week later. One
# smashing mark skips one boundary one week earlier. Three is the cap
# for each direction. Phase 8 is not a week either move can take.
SLIDE_CAP_WEEKS = 3
MOVED_BACK_ONE_WEEK = "moved_back_one_week"
SKIPPED_AHEAD_ONE_WEEK = "skipped_ahead_one_week"
MARK_IGNORED = "mark_ignored"
COLLAPSED_PHASE = "moved_back_one_phase"
_SLIDE_CODES = (MOVED_BACK_ONE_WEEK, SKIPPED_AHEAD_ONE_WEEK)
_TAPER_EASY_DAYS = ("Sunday", "Monday", "Wednesday", "Friday")

# The start page offers these three lengths. Each Sunday opens that many
# Sunday–Saturday weeks through the week that contains the race.
SEASON_START_WEEKS = (24, 16, 8)
SEASON_START_REASON = "season_start_sunday"

# Caps before extra weeks rotate through phases 1–4. From eight weeks up,
# phases 1–4 take leftover weeks before phases 5–7. A shorter season fills
# 7, then 6, then 5, and compresses phases 1–4 first.
_LATE_CAPS = ((7, 2), (6, 3), (5, 3))
_EARLY_CAPS = ((1, 4), (2, 3), (3, 3), (4, 3))

_PHASE_MENU = {
    1: (
        "aer_8000_r0_x1",
        "aer_10000_r0_x1",
        "mv_60_r120_x10",
        "spd_150_r150_x8",
    ),
    2: (
        "aer_8000_r0_x1",
        "spd_150_r150_x8",
        "mv_80_r180_x8",
    ),
    3: (
        "thr_1000_r60_x5",
        "thr_1200_r60_x4",
        "ap_600_r75_x6",
        "aer_8000_r0_x1",
    ),
    4: (
        "se_300_r75_x8",
        "ap_600_r75_x6",
        "aer_8000_r0_x1",
        "spd_150_r150_x8",
    ),
    5: (
        "se_400_r90_x6",
        "se_500_r120_x4",
        "ap_800_r90_x5",
        "ap_700_r90_x5",
    ),
    6: (
        "an_600_r180_x3",
        "an_400_r45_x6",
        "se_400_r90_x6",
        "spd_150_r150_x8",
    ),
    7: (
        "rr_400_r240_x2",
        "rr_300_r180_x3",
        "se_400_r90_x6",
    ),
    8: (
        "rr_200_r180_x4",
        "rr_300_r180_x3",
        "rr_800_r0_x1",
        "mv_60_r120_x10",
    ),
}

# Primary families, then secondary. Aerobic dose is 0. Every other family
# on the menu is dose 1, so hard-session load is the count of those sessions.
_PRIMARY = {
    1: {"aerobic"},
    2: {"aerobic"},
    3: {"threshold", "aerobic_power"},
    4: {"speed_endurance", "aerobic_power"},
    5: {"speed_endurance", "aerobic_power"},
    6: {"anaerobic_capacity"},
    7: {"race_readiness"},
    8: {"race_readiness", "max_velocity"},
}
_SECONDARY = {
    1: {"max_velocity", "speed"},
    2: {"max_velocity", "speed"},
    3: {"aerobic", "speed"},
    4: {"aerobic", "speed"},
    5: {"speed"},
    6: {"speed_endurance", "speed"},
    7: {"speed_endurance", "speed"},
    8: set(),
}

_PRIORITY = {
    "speed_endurance": "priority_speed_endurance",
    "aerobic_power": "priority_aerobic_power",
    "anaerobic_capacity": "priority_anaerobic_capacity",
}

# Locked 800 m weights from rio/v0.1/event_weights.yml. They sum to 1.
_LOCKED_800_WEIGHTS = {
    "speed_endurance": 0.28,
    "anaerobic_capacity": 0.18,
    "speed": 0.16,
    "aerobic_power": 0.16,
    "max_velocity": 0.10,
    "threshold": 0.07,
    "aerobic": 0.03,
    "race_readiness": 0.02,
}
_WEIGHTS_PATH = ROOT / "rio" / "v0.1" / "event_weights.yml"
_CACHED_WEIGHTS: dict[str, float] | None = None

# Same-weight templates keep the existing week-index rotation.
# Weight does not choose among them.
_SAME_WEIGHT_ORDER = {
    (3, "threshold"): ("thr_1000_r60_x5", "thr_1200_r60_x4"),
    (5, "speed_endurance"): (
        "se_400_r90_x6",
        "se_500_r120_x4",
        "se_400_r90_x6",
        "se_500_r120_x4",
    ),
    (5, "aerobic_power"): (
        "ap_800_r90_x5",
        "ap_700_r90_x5",
        "ap_700_r90_x5",
        "ap_800_r90_x5",
    ),
    (6, "anaerobic_capacity"): ("an_400_r45_x6", "an_600_r180_x3"),
    (8, "race_readiness"): ("rr_300_r180_x3", "rr_200_r180_x4"),
}

# One step along the frozen menu. Used only when a phase cannot move.
_HARDER = {
    "mv_60_r120_x10": "mv_80_r180_x8",
    "thr_1200_r60_x4": "thr_1000_r60_x5",
    "ap_600_r75_x6": "ap_700_r90_x5",
    "ap_700_r90_x5": "ap_800_r90_x5",
    "se_300_r75_x8": "se_400_r90_x6",
    "se_400_r90_x6": "se_500_r120_x4",
    "an_600_r180_x3": "an_400_r45_x6",
    "rr_200_r180_x4": "rr_300_r180_x3",
    "rr_300_r180_x3": "rr_400_r240_x2",
}
_REASON_ORDER = (
    "phase_1",
    "phase_2",
    "phase_3",
    "phase_4",
    "phase_5",
    "phase_6",
    "phase_7",
    "phase_8",
    "phase_primary",
    "phase_secondary",
    "weekly_aerobic_long_run",
    "priority_speed_endurance",
    "priority_aerobic_power",
    "priority_anaerobic_capacity",
    "capacity_weight",
    "ten_percent_hold",
    "ten_percent_easier_template",
    "weekly_distance_cap",
    "hard_session_cap",
    "week_1_current_volume",
    "extra_easy_day",
    "extra_easy_week",
    "harder_template",
    "moved_back_one_phase",
    "moved_back_one_week",
    "advanced_one_phase",
    "skipped_ahead_one_week",
    "mark_ignored",
    "phase_8_freshness",
    "phase_8_no_hard_se_or_an",
    "taper_volume",
    "race_on_goal_date",
    "race_adjusted_to_goal_date",
    "race_adjustment_bound",
    "race_adjust_swapped",
    "smaller_race",
    "coach_session_locked",
    "adapt_locked_day",
    "adapt_race_day",
    "adapt_typed_result",
    "eased_one_step",
    "missed_moved",
)

# A coach pick stores coach_session_locked on that session. adapt() then
# leaves the day written and names which check held.
LOCK_REASON = "coach_session_locked"
ADAPT_LOCKED_DAY = "adapt_locked_day"
ADAPT_RACE_DAY = "adapt_race_day"
ADAPT_TYPED_RESULT = "adapt_typed_result"
_HOLD_REASONS = (ADAPT_LOCKED_DAY, ADAPT_RACE_DAY, ADAPT_TYPED_RESULT)

# On the session a smaller race writes. The operation codes stay off this list.
SMALLER_RACE = "smaller_race"
# A new main race inside this many days is the taper, and it is refused.
# Day 15 is the first day that can hold a new 800. The race day counts as day 0.
MAIN_RACE_TAPER_DAYS = 15
MAIN_RACE_REBUILT = "main_race_rebuilt"
MAIN_RACE_BLOCKED = "main_race_inside_taper"
MAIN_RACE_BOUND = "main_race_bound"
MAIN_RACE_REFUSED = "main_race_refused"
_SMALLER_TEMPLATE = re.compile(r"^rr_(\d+)_r0_x1$")
_RACE_SCORE = ("score", "probability", "readiness", "readiness_score")
_RACE_DAY = "rr_800_r0_x1"
_STRAVA_RESULT_KEYS = frozenset({
    "laps",
    "streams",
    "gps",
    "latlng",
    "polyline",
    "sample_hr",
    "sample_time",
    "average_hr",
    "max_hr",
    "heart_rate",
    "distance_m",
    "pace",
    "pace_s_per_km",
    "moving_seconds",
    "elapsed_seconds",
    "sport_type",
    "work_m",
    "matched",
    "strava_id",
})

_SESSION_FIELDS = (
    "week_number",
    "day_of_week",
    "date",
    "template_id",
    "reason_codes",
    "target_outcome",
)

_OUTCOMES = {
    "aer_4000_r0_x1": "Hit: one continuous very easy run. Truly easy.",
    "aer_5000_r0_x1": "Hit: one continuous easy run, talkable the whole way.",
    "aer_8000_r0_x1": "Hit: one continuous easy run, talkable, with no pace chase.",
    "aer_9500_r0_x1": "Hit: one continuous easy run, talkable.",
    "aer_10000_r0_x1": "Hit: one continuous easy run, talkable.",
    "aer_10500_r0_x1": "Hit: one continuous easy run, talkable.",
    "aer_11000_r0_x1": "Hit: one continuous easy run, talkable.",
    "aer_11500_r0_x1": "Hit: one continuous easy run, talkable.",
    "aer_12000_r0_x1": (
        "Hit: one continuous easy 12 km, still talkable, not a long threshold."
    ),
    "aer_12500_r0_x1": (
        "Hit: one continuous easy 12.5 km, still talkable, not a long threshold."
    ),
    "aer_13000_r0_x1": (
        "Hit: one continuous easy 13 km, still talkable, not a long threshold."
    ),
    "aer_13500_r0_x1": (
        "Hit: one continuous easy 13.5 km, still talkable, not a long threshold."
    ),
    "aer_14000_r0_x1": (
        "Hit: one continuous easy 14 km, still talkable, not a long threshold."
    ),
    "aer_14500_r0_x1": (
        "Hit: one continuous easy 14.5 km, still talkable, not a long threshold."
    ),
    "aer_15000_r0_x1": (
        "Hit: one continuous easy 15 km, still talkable, not a long threshold."
    ),
    "mv_60_r120_x10": (
        "Hit: fast reps at {pace}, the short-rep goal pace for {goal}, from a rolling start. "
        "Form holds. Stop the set if form breaks."
    ),
    "mv_80_r180_x8": (
        "Hit: short fast reps at {pace}, the short-rep goal pace for {goal}, with full recovery. "
        "Form holds."
    ),
    "spd_150_r150_x8": (
        "Hit: reps at {pace} or faster, the short-rep goal pace for {goal}, and rest stays long."
    ),
    "thr_1000_r60_x5": (
        "Hit: comfortably hard, on the threshold line, not goal 800 pace ({goal})."
    ),
    "thr_1200_r60_x4": (
        "Hit: comfortably hard cruise reps on the threshold line, not a quality 800 day."
    ),
    "ap_600_r75_x6": (
        "Hit: strong reps on the aerobic-power line, slower than goal 800 pace ({goal}). "
        "Breathing is the limiter."
    ),
    "ap_700_r90_x5": (
        "Hit: strong aerobic reps on the aerobic-power line, not goal 800 pace ({goal})."
    ),
    "ap_800_r90_x5": (
        "Hit: strong reps on the aerobic-power line, clearly slower than goal 800 pace ({goal}). "
        "Not a race."
    ),
    "se_300_r75_x8": (
        "Hit: reps near goal 800 pace ({goal}), rest kept, last reps honest."
    ),
    "se_400_r90_x6": "Hit: reps near goal 800 pace ({goal}) with the rest kept.",
    "se_500_r120_x4": "Hit: reps near goal 800 pace ({goal}). Four reps is the cap.",
    "an_600_r180_x3": "Hit: hard reps completed with the full rest, under control.",
    "an_400_r45_x6": (
        "Hit: broken 800s near goal 800 pace ({goal}) or faster, short rest kept."
    ),
    "rr_200_r180_x4": (
        "Hit: four short reps at goal 800 pace ({goal}) with long rest. Sharp, not a fitness session."
    ),
    "rr_300_r180_x3": "Hit: three reps at goal 800 pace ({goal}), then stop.",
    "rr_400_r240_x2": (
        "Hit: two reps at goal 800 pace ({goal}) feel repeatable. Not a 6 × 400."
    ),
    "rr_800_r0_x1": "Hit: the 800 m race is run on pace for {goal}. Next day is easy or off.",
}

for _meters in (5500, 6000, 6500, 7000, 7500, 8500, 9000):
    _km = _meters / 1000
    _label = f"{int(_km)} km" if _km == int(_km) else f"{_km:.1f} km"
    _OUTCOMES.setdefault(
        f"aer_{_meters}_r0_x1",
        f"Hit: one continuous easy {_label}, talkable.",
    )
for _meters in range(15500, _LONG_MAX + 1, _LONG_STEP):
    _km = _meters / 1000
    _label = f"{int(_km)} km" if _km == int(_km) else f"{_km:.1f} km"
    _OUTCOMES[f"aer_{_meters}_r0_x1"] = (
        f"Hit: one continuous easy {_label}, still talkable, not a long threshold."
    )
del _meters, _km, _label

_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_WORK = re.compile(r"_(\d+)_r\d+_x(\d+)$")
_PHASE_CODE = re.compile(r"^phase_([1-8])$")
# Hits write the athlete's goal, as "(2:05.0)" or, on the race, "for 2:05.0".
_GOAL_IN_TEXT = re.compile(
    r"(?:\(|\bfor )([0-9]+:[0-9]{2}(?:\.[0-9]+)?)\)?"
)

_BANNED_PHASE_8 = {"speed_endurance", "anaerobic_capacity"}
_RACE_SHARPEN = "rr_400_r240_x2"
_RACE_SE = "se_400_r90_x6"


def season_length_weeks(start_date, goal_date) -> int:
    """Sunday–Saturday weeks from the start week through the goal week."""
    start = _as_date(start_date, "start_date")
    goal = _as_date(goal_date, "goal_date")
    if goal < start:
        raise ValueError("goal_date is before start_date")
    start_week = _sunday_on_or_before(start)
    goal_week = _sunday_on_or_before(goal)
    return (goal_week - start_week).days // 7 + 1


def phase_lengths(weeks: int) -> list[int]:
    """Eight week-counts, phase 1 first.

    Phase 8 is one taper week when the season is one week or eight weeks,
    and the final two weeks otherwise. From eight weeks up, phases 1–7
    each get a week. Weeks still left stretch phases 1–4 up to their caps,
    then phases 5–7. Anything past the caps rotates through phases 1–4.
    A shorter season fills the taper, then phases 7, 6, and 5, and
    compresses phases 1–4.
    """
    if isinstance(weeks, bool) or not isinstance(weeks, int):
        raise ValueError("weeks is not a whole number")
    if weeks < 0:
        raise ValueError("weeks is negative")
    lengths = [0, 0, 0, 0, 0, 0, 0, 0]
    if weeks == 0:
        return lengths
    if weeks >= 8:
        taper = 1 if weeks == 8 else _PHASE_8_WEEKS
        lengths = [1, 1, 1, 1, 1, 1, 1, taper]
        rest = weeks - 7 - taper
        rest = _fill_caps(lengths, rest, _EARLY_CAPS)
        rest = _fill_caps(lengths, rest, _LATE_CAPS)
        _rotate_early(lengths, rest)
        return lengths
    lengths[7] = 1 if weeks == 1 else _PHASE_8_WEEKS
    rest = weeks - lengths[7]
    rest = _fill_caps(lengths, rest, _LATE_CAPS)
    rest = _fill_caps(lengths, rest, _EARLY_CAPS)
    _rotate_early(lengths, rest)
    return lengths


def season_start_sundays(race_date) -> list[dict]:
    """Three Sunday starts for one race date.

    The lengths are 24, 16, and 8 weeks. Each start is the Sunday that
    opens that many Sunday–Saturday weeks, through the week that contains
    the race. ``season_length_weeks`` of that pair is the length, and
    ``phase_lengths`` of that length is the phase table. The reason code
    is ``season_start_sunday``. A date that cannot hold those Sundays
    raises ValueError. This does not build a plan.
    """
    goal = _as_date(race_date, "goal_date")
    try:
        goal_week = _sunday_on_or_before(goal)
    except OverflowError as exc:
        raise ValueError("start_date is not a calendar date") from exc
    options = []
    for weeks in SEASON_START_WEEKS:
        try:
            start = goal_week - timedelta(days=(weeks - 1) * 7)
        except OverflowError as exc:
            raise ValueError("start_date is not a calendar date") from exc
        counted = season_length_weeks(start, goal)
        lengths = phase_lengths(counted)
        if (
            _weekday_name(start) != "Sunday"
            or counted != weeks
            or lengths != phase_lengths(weeks)
            or sum(lengths) != weeks
        ):
            raise ValueError("start week does not match phase_lengths")
        options.append(
            {
                "weeks": weeks,
                "start_date": start.isoformat(),
                "goal_date": goal.isoformat(),
                "phase_lengths": list(lengths),
                "reason_code": SEASON_START_REASON,
            }
        )
    return options


def _fill_caps(lengths: list[int], rest: int, caps: tuple[tuple[int, int], ...]) -> int:
    """Add weeks up to each cap, in the order given. Returns weeks still left."""
    for phase, cap in caps:
        take = min(cap - lengths[phase - 1], rest)
        lengths[phase - 1] += take
        rest -= take
    return rest


def _rotate_early(lengths: list[int], rest: int) -> None:
    """Give leftover weeks to phases 1–4, one phase at a time."""
    index = 0
    while rest:
        lengths[index % 4] += 1
        rest -= 1
        index += 1


def coerce_weekly_km(weekly_km: object) -> int | float | None:
    """Kilometers, or None when Start left the field blank.

    One decimal place. The range is 1 to 200 km. A whole number stays an int.
    """
    if weekly_km is None:
        return None
    if isinstance(weekly_km, bool) or not isinstance(weekly_km, (int, float)):
        raise ValueError("weekly_km is not a distance")
    if isinstance(weekly_km, float) and not math.isfinite(weekly_km):
        raise ValueError("weekly_km is not a distance")
    scaled = round(float(weekly_km) * 10)
    if abs(float(weekly_km) * 10 - scaled) > 1e-6:
        raise ValueError("Current weekly distance uses one decimal place.")
    if scaled < _WEEKLY_KM_MIN * 10 or scaled > _WEEKLY_KM_MAX * 10:
        raise ValueError("Current weekly distance is between 1 and 200 km.")
    if scaled % 10 == 0:
        return scaled // 10
    return scaled / 10


def weekly_km_meters(weekly_km: object) -> int | None:
    """Meters for the week-1 baseline. None when Start left the field blank."""
    km = coerce_weekly_km(weekly_km)
    if km is None:
        return None
    return int(round(float(km) * 1000))


def sequence(current_time, start_date, goal_time, goal_date, long_start_m=None, weekly_km=None) -> dict:
    """Build the season.

    The current time and the goal time are 800 m marks. They do not change
    which template is chosen. The goal time is what "hit" is measured against
    when the template is written against goal pace.

    long_start_m is the week-1 Saturday rung in meters. None is 9.5 km.
    The value is stored on the plan so a later replay builds the same ladder.

    weekly_km is the current weekly distance from Start, in kilometers.
    None leaves week 1 without a previous week. A number is the baseline
    week 1 may rise from, by at most 10% of total distance.

    The race is rr_800_r0_x1 on the goal date, on that date's weekday, and
    it carries race_on_goal_date. It is the only session that day. Days
    after the goal date are left out.
    """
    _parse_time(current_time, "current_time")
    goal = _parse_time(goal_time, "goal_time")
    start = _as_date(start_date, "start_date")
    goal_day = _as_date(goal_date, "goal_date")
    weeks = season_length_weeks(start, goal_day)
    menu = _menu()
    phases = _expand(phase_lengths(weeks))
    rung = _coerce_start_rung(long_start_m)
    km = coerce_weekly_km(weekly_km)
    built = _assemble(phases, menu, long_start_m=rung, weekly_km_m=weekly_km_meters(km))
    sessions = _seat_race(_sessions(built, goal, menu, start), start, goal_day)
    plan = {
        "ontology_version": SEASON_ONTOLOGY,
        "season_length_weeks": weeks,
        "start_date": start.isoformat(),
        "goal_date": goal_day.isoformat(),
        "long_run_start_m": rung,
        "sessions": sessions,
    }
    if km is not None:
        plan["weekly_km"] = km
    _check(plan, menu)
    _check_phases(plan, phases)
    return plan


def adapt(
    plan: dict,
    week_number: int,
    outcome,
    *,
    typed_dates=None,
    race_dates=None,
) -> dict:
    """Apply one week of active adaptation to the weeks after `week_number`.

    On track leaves the rest of the plan as written. Not hitting slides one
    phase boundary one week later (`_slide_back`). Smashing skips one boundary
    one week earlier. Each direction stops after `SLIDE_CAP_WEEKS` (3). The
    taper, phase 8, never gains or loses a week. The judged week stays as
    written. The 10% rule still applies to the days that do change. The
    caller's plan is not changed. When the plan stores a goal date, the race
    stays on that date.

    Inside the one week that is rebuilt, a locked day, a race day, and a day
    with a typed result stay as written. A locked day carries
    `coach_session_locked`. A race day is `rr_800_r0_x1`, or a date in
    `race_dates` or on the plan's `coach_race_dates`. A typed result is a
    date in `typed_dates` or on the plan's `typed_result_dates`. The kept
    session gains `adapt_locked_day`, `adapt_race_day`, or
    `adapt_typed_result`. When that day is both locked and a race day, the
    race day stays and the reason is `adapt_race_day`. A smaller race is
    put back on its day after the rebuild, on top of the workout the rules
    measured, and a lock on that day still leaves the race with
    `adapt_race_day`. A race-readiness workout that is not the race
    stays eligible for the rebuild.

    A valid outcome in any week of a plan that already checks out does not
    raise. A slide that cannot be checked is left unapplied, so a result in
    the last weeks still saves.
    """
    menu = _menu()
    _check(plan, menu)
    copied = _copy_plan(plan)
    weeks = copied["season_length_weeks"]
    if isinstance(week_number, bool) or not isinstance(week_number, int):
        raise ValueError("week_number is not a whole number")
    if weeks == 0:
        return copied
    if not 1 <= week_number <= weeks:
        raise ValueError("week_number is outside the season")
    judgment = _judgment(outcome)
    if judgment == "on_track":
        return copied
    typed = _date_set(typed_dates) | _date_set(copied.get("typed_result_dates"))
    races = _date_set(race_dates) | _date_set(copied.get("coach_race_dates"))
    try:
        updated = _slide_plan(copied, week_number, judgment, menu, typed, races)
    except (ValueError, KeyError, TypeError):
        return copied
    if updated is None:
        return copied
    return updated


def copy_adapt_log(plan: object) -> list[dict]:
    """Week and reason code for each slide already applied.

    A bad entry is left out. The list is a new one. The caller's plan is
    not edited. Nothing here is a score.
    """
    if not isinstance(plan, dict):
        return []
    raw = plan.get("adapt_log")
    if not isinstance(raw, list):
        return []
    found: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        week = item.get("week")
        code = item.get("code")
        if isinstance(week, bool) or not isinstance(week, int) or week < 1:
            continue
        if code not in _SLIDE_CODES:
            continue
        entry = {"week": week, "code": code}
        moved = item.get("moved_week")
        if isinstance(moved, int) and not isinstance(moved, bool) and moved >= 1:
            entry["moved_week"] = moved
        found.append(entry)
    return found


def copy_ignored_weeks(plan: object) -> list[int]:
    """Week numbers left out of a replay. A bad entry is left out.

    The list is a new one. The caller's plan is not edited.
    """
    if not isinstance(plan, dict):
        return []
    raw = plan.get("ignored_weeks")
    if not isinstance(raw, list):
        return []
    found: list[int] = []
    seen: set[int] = set()
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, int) or item < 1 or item in seen:
            continue
        seen.add(item)
        found.append(item)
    return found


def season_collapsed(plan: object) -> bool:
    """True when a stored season still has the old whole-phase shift."""
    if not isinstance(plan, dict):
        return False
    sessions = plan.get("sessions")
    if not isinstance(sessions, list):
        return False
    for session in sessions:
        if not isinstance(session, dict):
            continue
        codes = session.get("reason_codes")
        if isinstance(codes, list) and COLLAPSED_PHASE in codes:
            return True
    return False


def collapse_already_replayed(plan: object) -> bool:
    """True after the one-time rebuild of a collapsed season has been stored."""
    if not isinstance(plan, dict):
        return False
    text = plan.get("collapse_replayed_on")
    return isinstance(text, str) and bool(text.strip())


def moving_week(plan: object, week_number: object) -> int | None:
    """The judged week that moved `week_number`, or None when this week did not move."""
    if isinstance(week_number, bool) or not isinstance(week_number, int) or week_number < 1:
        return None
    for item in copy_adapt_log(plan):
        if item.get("moved_week") != week_number:
            continue
        judged = item.get("week")
        if isinstance(judged, int) and not isinstance(judged, bool):
            return judged
    return None


def keep_replay_fields(source: dict, updated: dict) -> None:
    """Copy ignore, collapse, coach locks, and rio's saved sessions onto a rebuilt plan.

    The caller is not edited. A missing key is left off the rebuild.
    `race_repaired_on` stays with the athlete when later weeks change.
    A session on `source` that carries `coach_session_locked` is put back
    on that date, and `rio_picks` is copied with it.
    """
    if not isinstance(updated, dict) or not isinstance(source, dict):
        return
    ignored = copy_ignored_weeks(source)
    if ignored:
        updated["ignored_weeks"] = ignored
    replayed = source.get("collapse_replayed_on")
    if isinstance(replayed, str) and replayed.strip():
        updated["collapse_replayed_on"] = replayed.strip()
    repaired = source.get("race_repaired_on")
    if isinstance(repaired, str) and repaired.strip():
        updated["race_repaired_on"] = repaired.strip()
    _keep_coach_replay(source, updated)


def _slide_plan(
    copied: dict,
    week_number: int,
    judgment: str,
    menu,
    typed_dates: set[str] | None = None,
    race_dates: set[str] | None = None,
) -> dict | None:
    """One boundary move, or None when this week does not slide.

    A week already in `adapt_log` does not slide again. The cap is counted
    separately for each direction.
    """
    log = copy_adapt_log(copied)
    if any(item["week"] == week_number for item in log):
        return None
    code = MOVED_BACK_ONE_WEEK if judgment == "not_hitting" else SKIPPED_AHEAD_ONE_WEEK
    used = sum(1 for item in log if item["code"] == code)
    if used >= SLIDE_CAP_WEEKS:
        return None
    phases = _phases_from(copied)
    before = list(phases)
    if judgment == "not_hitting":
        changed = _slide_back(phases, week_number)
    else:
        changed = _skip_ahead(phases, week_number)
    if changed is None:
        return None
    updated = _replace_one_week(
        copied,
        phases,
        changed,
        code,
        menu,
        typed_dates or set(),
        race_dates or set(),
    )
    _check(updated, menu)
    after = _phases_from(updated)
    if not _one_boundary_by_one_week(before, after):
        return None
    if not any(
        code in session["reason_codes"]
        for session in updated["sessions"]
        if session["week_number"] == changed + 1
    ):
        return None
    updated["adapt_log"] = log + [
        {"week": week_number, "code": code, "moved_week": changed + 1}
    ]
    return updated


def _slide_back(phases: list[int], judged_week: int) -> int | None:
    """Move the next legal boundary one week later.

    `judged_week` is 1-based. The week that changes is after that week.
    The phase that gives the week keeps at least one week. Phase 8 is
    not that phase. Returns the 0-based index that changed, or None.
    """
    return _move_one_boundary(phases, judged_week, later=True)


def _skip_ahead(phases: list[int], judged_week: int) -> int | None:
    """Move the next legal boundary one week earlier. The taper stays."""
    return _move_one_boundary(phases, judged_week, later=False)


def _move_one_boundary(phases: list[int], judged_week: int, later: bool) -> int | None:
    """Move one future boundary by one week. Mutates `phases` when it moves."""
    future = judged_week
    if future >= len(phases):
        return None
    counts = [0] * 9
    for phase in phases:
        if 1 <= phase <= 8:
            counts[phase] += 1
    for index in range(len(phases) - 1):
        left = phases[index]
        right = phases[index + 1]
        if left == right or not (1 <= left <= 7) or not (1 <= right <= 7):
            continue
        if later:
            change = index + 1
            donor = right
            taken = left
        else:
            change = index
            donor = left
            taken = right
        if change < future or counts[donor] < 2:
            continue
        phases[change] = taken
        return change
    return None


def _boundary_indexes(phases: list[int]) -> list[int]:
    """0-based index of each week that starts a different phase from the week before."""
    return [
        index
        for index in range(1, len(phases))
        if phases[index] != phases[index - 1]
    ]


def _one_boundary_by_one_week(before: list[int], after: list[int]) -> bool:
    """True when one boundary moved by one week and every phase is still there.

    Phase 8 keeps the same weeks. A phase that was present is still present.
    """
    if len(before) != len(after):
        return False
    if [index for index, phase in enumerate(before) if phase == 8] != [
        index for index, phase in enumerate(after) if phase == 8
    ]:
        return False
    before_set = {phase for phase in before if phase}
    after_set = {phase for phase in after if phase}
    if before_set != after_set:
        return False
    old = _boundary_indexes(before)
    new = _boundary_indexes(after)
    if len(old) != len(new):
        return False
    moved = [(left, right) for left, right in zip(old, new) if left != right]
    if len(moved) != 1:
        return False
    return abs(moved[0][0] - moved[0][1]) == 1


def _replace_one_week(
    copied: dict,
    phases: list[int],
    changed: int,
    code: str,
    menu,
    typed_dates: set[str] | None = None,
    race_dates: set[str] | None = None,
) -> dict:
    """Rebuild only the week whose phase moved. Every other week stays written.

    The new week is built against the weeks already on the plan. The taper
    is one of the weeks that stay. The caller's plan is not edited.
    """
    goal = _goal_from(copied)
    start = _as_date(copied["start_date"], "start_date")
    rung = _coerce_start_rung(copied.get("long_run_start_m"))
    km = coerce_weekly_km(copied.get("weekly_km"))
    built = _assemble(
        phases,
        menu,
        locked=_weeks_of(copied)[:changed],
        hooks={changed: code},
        long_start_m=rung,
        weekly_km_m=weekly_km_meters(km),
    )
    fresh = _sessions([built[changed]], goal, menu, start, first_week=changed + 1)
    fresh = _keep_written_days(
        copied["sessions"],
        fresh,
        typed_dates or set(),
        race_dates or set(),
    )
    if not fresh or fresh[0]["week_number"] != changed + 1:
        raise ValueError("the slide week has no session")
    number = changed + 1
    sessions: list[dict] = []
    inserted = False
    for session in copied["sessions"]:
        if session["week_number"] == number:
            if not inserted:
                sessions.extend(fresh)
                inserted = True
            continue
        sessions.append(session)
    if not inserted:
        raise ValueError("the slide week is not in the season")
    updated = {
        "ontology_version": SEASON_ONTOLOGY,
        "season_length_weeks": copied["season_length_weeks"],
        "start_date": copied["start_date"],
        "long_run_start_m": rung,
        "sessions": sessions,
    }
    if km is not None:
        updated["weekly_km"] = km
    goal_text = copied.get("goal_date")
    if isinstance(goal_text, str) and goal_text.strip():
        updated["goal_date"] = _as_date(goal_text, "goal_date").isoformat()
    repaired_on = copied.get("race_repaired_on")
    if isinstance(repaired_on, str) and repaired_on.strip():
        updated["race_repaired_on"] = repaired_on.strip()
    keep_race_checklist(copied, updated)
    keep_replay_fields(copied, updated)
    keep_races(copied, updated)
    keep_calendar_facts(copied, updated)
    _prefer_race_over_lock(copied.get("sessions") or [], updated, number)
    _stamp_mark_ignored(updated, set(copy_ignored_weeks(updated)))
    return updated


def repair_stored_race(
    plan: dict,
    goal_date,
    *,
    today: date,
    explicit: bool = False,
    refuse_goal_time: bool = False,
) -> tuple[dict, str]:
    """Move one stored `rr_800_r0_x1` onto the goal date.

    The caller's plan is not edited. Weeks before `today` keep every session
    except the race, when the race itself sat in one of those weeks. No other
    session changes template. The race keeps its target outcome, so the goal
    time stays. A second race is not added.

    `moved` means the race date changed and `race_repaired_on` is `today`.
    `bound` means an explicit request changed no template and no date, and
    the race session includes `race_adjustment_bound`. `same` means the stored
    plan is returned unchanged.
    """
    if not isinstance(plan, dict) or type(today) is not date:
        return plan, "same"
    sessions = plan.get("sessions")
    if not isinstance(sessions, list) or not sessions:
        return plan, "same"
    try:
        start = _as_date(plan.get("start_date"), "start_date")
        goal_day = _as_date(goal_date, "goal_date")
    except ValueError:
        return plan, "same"
    races = [
        session
        for session in sessions
        if isinstance(session, dict) and session.get("template_id") == "rr_800_r0_x1"
    ]
    if goal_day < start or refuse_goal_time or len(races) != 1:
        return _bound_race(plan, explicit)
    race = races[0]
    goal_iso = goal_day.isoformat()
    on_goal = (
        str(race.get("date") or "") == goal_iso
        and str(race.get("day_of_week") or "") == _weekday_name(goal_day)
    )
    if on_goal:
        synced = _sync_goal_length(plan, start, goal_day)
        if synced is not plan:
            return synced, "moved"
        if not explicit:
            return plan, "same"
        return _bound_race(plan, True)
    try:
        repaired = _move_race(plan, start, goal_day, today)
        _check_race_repair(plan, repaired, start, goal_day, today)
    except (ValueError, KeyError, TypeError) as caught:
        _LOG.warning(
            "repair_stored_race fell back to bound race goal=%s today=%s error=%s",
            goal_day.isoformat(),
            today.isoformat(),
            caught,
        )
        return _bound_race(plan, explicit)
    return repaired, "moved"


def _bound_race(plan: dict, explicit: bool) -> tuple[dict, str]:
    """An explicit request that cannot move the race stamps the bound code."""
    if not explicit:
        return plan, "same"
    try:
        copied = _copy_plan(plan)
    except (ValueError, KeyError, TypeError):
        return plan, "same"
    stamped = False
    for session in copied["sessions"]:
        if session.get("template_id") != "rr_800_r0_x1":
            continue
        codes = list(session["reason_codes"])
        if "race_adjustment_bound" in codes:
            continue
        session["reason_codes"] = _ordered(codes + ["race_adjustment_bound"])
        stamped = True
    if not stamped:
        return plan, "same"
    return copied, "bound"


def _move_race(plan: dict, start: date, goal_day: date, today: date) -> dict:
    """One race on the goal date. Earlier weeks stay, aside from that race."""
    copied = _copy_plan(plan)
    cutoff = 1 if today < start else _week_number_of(start, today)
    source = next(
        session for session in copied["sessions"] if session["template_id"] == "rr_800_r0_x1"
    )
    frozen: list[dict] = []
    movable: list[dict] = []
    for session in copied["sessions"]:
        week = session["week_number"]
        past = isinstance(week, int) and not isinstance(week, bool) and week < cutoff
        if past and session["template_id"] != "rr_800_r0_x1":
            frozen.append(session)
        else:
            movable.append(session)
    kept: list[dict] = []
    for session in movable:
        if session["template_id"] == "rr_800_r0_x1":
            continue
        day = date.fromisoformat(session["date"])
        if day < start or day > goal_day:
            continue
        if day == goal_day:
            continue
        if session["template_id"] != _template_on(plan, session["date"]):
            raise ValueError("a repair changed another session")
        kept.append(session)
    seated = {
        "week_number": _week_number_of(start, goal_day),
        "day_of_week": _weekday_name(goal_day),
        "date": goal_day.isoformat(),
        "template_id": "rr_800_r0_x1",
        "reason_codes": _ordered(
            list(source["reason_codes"]) + ["race_on_goal_date", "race_adjusted_to_goal_date"]
        ),
        "target_outcome": source["target_outcome"],
    }
    if seated["target_outcome"] != source["target_outcome"]:
        raise ValueError("a repair changed the goal time")
    sessions = frozen + kept + [seated]
    sessions.sort(key=lambda session: (session["date"], session["template_id"]))
    numbers = sorted(
        {
            session["week_number"]
            for session in sessions
            if isinstance(session["week_number"], int) and not isinstance(session["week_number"], bool)
        }
    )
    if not numbers:
        raise ValueError("season has no race")
    if numbers != list(range(numbers[0], numbers[-1] + 1)):
        raise ValueError("a repair left a gap in the weeks")
    copied["sessions"] = sessions
    copied["season_length_weeks"] = max(numbers[-1], season_length_weeks(start, goal_day))
    copied["goal_date"] = goal_day.isoformat()
    copied["race_repaired_on"] = today.isoformat()
    races = [session for session in sessions if session["template_id"] == "rr_800_r0_x1"]
    if len(races) != 1 or races[0]["date"] != goal_day.isoformat():
        raise ValueError("a repair did not leave one race on the goal date")
    return copied


def _sync_goal_length(plan: dict, start: date, goal_day: date) -> dict:
    """Keep season_length_weeks aligned with the goal date when the race is already seated.

    A broken length (bool, missing, or not a positive int) stays broken so Home
    can still show the em-dash state.
    """
    expected = season_length_weeks(start, goal_day)
    stored = plan.get("season_length_weeks")
    if isinstance(stored, bool) or not isinstance(stored, int) or stored <= 0:
        return plan
    goal_iso = goal_day.isoformat()
    if stored == expected and plan.get("goal_date") == goal_iso:
        return plan
    copied = _copy_plan(plan)
    copied["season_length_weeks"] = expected
    copied["goal_date"] = goal_iso
    return copied


def _frozen_week(session: dict, cutoff: int) -> bool:
    week = session.get("week_number")
    return isinstance(week, int) and not isinstance(week, bool) and week < cutoff


def _check_race_repair(before: dict, repaired: dict, start: date, goal_day: date, today: date) -> None:
    """Race-day invariants only. A frozen past week is not rechecked against a newer menu."""
    sessions = repaired.get("sessions")
    if not isinstance(sessions, list):
        raise ValueError("a repair did not leave one race on the goal date")
    races = [
        session
        for session in sessions
        if isinstance(session, dict) and session.get("template_id") == "rr_800_r0_x1"
    ]
    if len(races) != 1:
        raise ValueError("a repair did not leave one race on the goal date")
    race = races[0]
    if str(race.get("date") or "") != goal_day.isoformat():
        raise ValueError("a repair did not leave one race on the goal date")
    if str(race.get("day_of_week") or "") != _weekday_name(goal_day):
        raise ValueError("a repair did not leave one race on the goal date")
    if int(race.get("week_number") or 0) != _week_number_of(start, goal_day):
        raise ValueError("a repair did not leave one race on the goal date")
    for session in sessions:
        if not isinstance(session, dict):
            continue
        day = str(session.get("date") or "")
        if day > goal_day.isoformat():
            raise ValueError("a repair left a session after the goal date")
    cutoff = 1 if today < start else _week_number_of(start, today)
    before_sessions = before.get("sessions") if isinstance(before.get("sessions"), list) else []
    def _frozen_key(session: dict) -> tuple:
        codes = session.get("reason_codes")
        return (
            session.get("week_number"),
            session.get("day_of_week"),
            session.get("date"),
            session.get("template_id"),
            tuple(codes) if isinstance(codes, list) else (),
            session.get("target_outcome"),
        )

    frozen_before = [
        _frozen_key(session)
        for session in before_sessions
        if isinstance(session, dict)
        and _frozen_week(session, cutoff)
        and session.get("template_id") != "rr_800_r0_x1"
    ]
    frozen_after = [
        _frozen_key(session)
        for session in sessions
        if isinstance(session, dict)
        and _frozen_week(session, cutoff)
        and session.get("template_id") != "rr_800_r0_x1"
    ]
    if frozen_before != frozen_after:
        raise ValueError("a repair changed a frozen past week")
    expected = season_length_weeks(start, goal_day)
    stored = repaired.get("season_length_weeks")
    if stored != expected:
        raise ValueError("a repair left season_length_weeks off the goal date")
    if repaired.get("goal_date") != goal_day.isoformat():
        raise ValueError("a repair left goal_date off the stored goal")


def _template_on(plan: dict, day: str) -> str:
    for session in plan.get("sessions") or []:
        if isinstance(session, dict) and session.get("date") == day:
            return str(session.get("template_id") or "")
    raise ValueError("a repair added a session")


def _main_result(
    reason_code: str,
    detail: str,
    plan: dict,
    *,
    ok: bool,
    changed: bool,
    kept_through_week: int = 0,
) -> dict:
    return {
        "ok": ok,
        "changed": changed,
        "reason_code": reason_code,
        "detail": detail,
        "plan": plan,
        "kept_through_week": kept_through_week,
    }


def rebuild_main_race(plan: dict, goal_date, *, today: date) -> dict:
    """Move the taper and the 800 onto a new goal date. Past weeks stay.

    F2 is the taper placement: phase 8 is built from the weeks already
    stored, through the same cut `_assemble` uses. F3 seats `rr_800_r0_x1`
    on the new goal date. Weeks before the week that contains `today` are
    copied as stored. The caller's plan is not edited.

    A goal fewer than 15 days after today is inside the taper and is
    refused. The same goal date changes nothing.
    """
    if not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        return _main_result(MAIN_RACE_REFUSED, "Enter the race date.", plan if isinstance(plan, dict) else {}, ok=False, changed=False)
    if any(key in plan for key in _RACE_SCORE):
        return _main_result(MAIN_RACE_REFUSED, "A plan with a score is rejected.", plan, ok=False, changed=False)
    if type(today) is not date:
        return _main_result(MAIN_RACE_REFUSED, "Enter the race date.", plan, ok=False, changed=False)
    try:
        start = _as_date(plan.get("start_date"), "start_date")
        goal_day = _as_date(goal_date, "goal_date")
    except ValueError:
        return _main_result(MAIN_RACE_REFUSED, "Enter the race date.", plan, ok=False, changed=False)
    if goal_day < start:
        return _main_result(MAIN_RACE_REFUSED, "Enter the race date.", plan, ok=False, changed=False)
    current = _race_iso(plan)
    if current == goal_day.isoformat():
        return _main_result(MAIN_RACE_BOUND, "That date is already the 800.", plan, ok=True, changed=False)
    if (goal_day - today).days < MAIN_RACE_TAPER_DAYS:
        return _main_result(
            MAIN_RACE_BLOCKED,
            "A main race inside the 15-day taper stays off the plan.",
            plan,
            ok=False,
            changed=False,
        )
    races = [
        session
        for session in plan["sessions"]
        if isinstance(session, dict) and session.get("template_id") == _RACE_DAY
    ]
    if len(races) != 1:
        return _main_result(MAIN_RACE_REFUSED, "That date could not move the taper.", plan, ok=False, changed=False)
    try:
        race_on = date.fromisoformat(str(races[0].get("date")))
    except ValueError:
        return _main_result(MAIN_RACE_REFUSED, "That date could not move the taper.", plan, ok=False, changed=False)
    if race_on < today:
        return _main_result(MAIN_RACE_REFUSED, "That race has already been run.", plan, ok=False, changed=False)
    cutoff = 1 if today < start else _week_number_of(start, today)
    try:
        weeks = season_length_weeks(start, goal_day)
        if weeks < cutoff - 1:
            raise ValueError("season is shorter than the weeks already run")
        goal_text = _goal_from(plan)
        menu = _menu()
        phases = _expand(phase_lengths(weeks))
        # F2. Past weeks stay locked so the new taper is cut from them.
        locked = _weeks_of(plan)[: cutoff - 1]
        built = _assemble(
            phases,
            menu,
            locked=locked,
            long_start_m=plan.get("long_run_start_m"),
            weekly_km_m=weekly_km_meters(plan.get("weekly_km")),
        )
        future = _sessions(built[cutoff - 1 :], goal_text, menu, start, first_week=cutoff)
        past = [
            copy_session(session)
            for session in plan["sessions"]
            if isinstance(session, dict)
            and session.get("week_number") < cutoff
            and session.get("template_id") != _RACE_DAY
        ]
        # F3. One race on the new goal date. Days after that date are left out.
        seated = _seat_race(past + future, start, goal_day)
    except (ValueError, KeyError, TypeError):
        return _main_result(MAIN_RACE_REFUSED, "That date could not move the taper.", plan, ok=False, changed=False)
    for session in seated:
        if session.get("template_id") != _RACE_DAY:
            continue
        codes = list(session["reason_codes"])
        if "race_adjusted_to_goal_date" not in codes:
            session["reason_codes"] = _ordered(codes + ["race_adjusted_to_goal_date"])
    goal_iso = goal_day.isoformat()
    dates = {session["date"] for session in seated if isinstance(session, dict)}
    kept_rows = []
    for item in plan.get("races") or []:
        if not isinstance(item, dict):
            continue
        day = item.get("date")
        if not isinstance(day, str) or day == goal_iso or day not in dates:
            continue
        kept_rows.append(copy.deepcopy(item))
    numbers = [
        session["week_number"]
        for session in seated
        if isinstance(session.get("week_number"), int) and not isinstance(session.get("week_number"), bool)
    ]
    updated = {
        "ontology_version": SEASON_ONTOLOGY,
        "season_length_weeks": max(numbers) if numbers else weeks,
        "start_date": start.isoformat(),
        "goal_date": goal_iso,
        "sessions": seated,
    }
    rung = plan.get("long_run_start_m")
    if isinstance(rung, int) and not isinstance(rung, bool):
        updated["long_run_start_m"] = rung
    if "weekly_km" in plan:
        km = coerce_weekly_km(plan.get("weekly_km"))
        if km is not None:
            updated["weekly_km"] = km
    if kept_rows:
        updated["races"] = kept_rows
        _reseat_races(updated)
    before = {
        session["date"]: session
        for session in updated["sessions"]
        if isinstance(session, dict) and isinstance(session.get("date"), str)
    }
    keep_replay_fields(plan, updated)
    _restore_taper_and_race(before, updated)
    for number in sorted({session.get("week_number") for session in updated["sessions"]}):
        if isinstance(number, int) and not isinstance(number, bool) and number >= cutoff:
            _prefer_race_over_lock(plan.get("sessions") or [], updated, number)
    keep_race_checklist(plan, updated)
    keep_calendar_facts(plan, updated)
    log = [item for item in copy_adapt_log(plan) if item["week"] < cutoff]
    if log:
        updated["adapt_log"] = log
    try:
        _check(updated, _menu())
    except (ValueError, KeyError, TypeError):
        return _main_result(MAIN_RACE_REFUSED, "That date could not move the taper.", plan, ok=False, changed=False)
    return _main_result(
        MAIN_RACE_REBUILT,
        "",
        updated,
        ok=True,
        changed=True,
        kept_through_week=cutoff - 1,
    )


def _restore_taper_and_race(before: dict, updated: dict) -> None:
    """Put the new taper and the 800 back if a lock wrote over them.

    A lock on the race day stays named, and the reason is adapt_race_day.
    A lock on a taper day does not replace the taper session.
    """
    sessions = updated.get("sessions")
    if not isinstance(sessions, list):
        return
    restored = []
    for session in sessions:
        if not isinstance(session, dict):
            restored.append(session)
            continue
        prior = before.get(session.get("date"))
        if not isinstance(prior, dict):
            restored.append(session)
            continue
        prior_codes = prior.get("reason_codes") or []
        if prior.get("template_id") != _RACE_DAY and "taper_volume" not in prior_codes:
            restored.append(session)
            continue
        try:
            kept = copy_session(prior)
        except (KeyError, TypeError, ValueError):
            restored.append(session)
            continue
        if prior.get("template_id") == _RACE_DAY:
            live = session.get("reason_codes") or []
            if LOCK_REASON in live or LOCK_REASON in prior_codes:
                merged = list(kept["reason_codes"])
                if LOCK_REASON not in merged:
                    merged.append(LOCK_REASON)
                if ADAPT_RACE_DAY not in merged:
                    merged.append(ADAPT_RACE_DAY)
                kept["reason_codes"] = _ordered(merged)
        restored.append(kept)
    updated["sessions"] = restored


def _race_iso(plan: dict) -> str:
    sessions = plan.get("sessions")
    if not isinstance(sessions, list):
        return ""
    for session in sessions:
        if isinstance(session, dict) and session.get("template_id") == "rr_800_r0_x1":
            text = session.get("date")
            return text if isinstance(text, str) else ""
    return ""


# Calendar facts. `event` is a placed coach event whose name is not one of
# the three named kinds. None of them change a session.
CALENDAR_FACT_KINDS = ("meet", "practice", "travel", "event")


def main_race_follows(plan: object, goal_date) -> bool:
    """True when the seated 800, the taper, and the season length match this date.

    Taper and peak already follow that 800. An accepted coach main race
    uses this check before it asks `rebuild_main_race` to seat the same date.
    """
    if not isinstance(plan, dict) or not isinstance(plan.get("sessions"), list):
        return False
    try:
        start = _as_date(plan.get("start_date"), "start_date")
        goal_day = _as_date(goal_date, "goal_date")
        weeks = season_length_weeks(start, goal_day)
    except ValueError:
        return False
    if _race_iso(plan) != goal_day.isoformat() or plan.get("goal_date") != goal_day.isoformat():
        return False
    if plan.get("season_length_weeks") != weeks:
        return False
    races = [
        session
        for session in plan["sessions"]
        if isinstance(session, dict) and session.get("template_id") == _RACE_DAY
    ]
    if len(races) != 1 or races[0].get("day_of_week") != _weekday_name(goal_day):
        return False
    taper = [
        session.get("date")
        for session in plan["sessions"]
        if isinstance(session, dict)
        and isinstance(session.get("reason_codes"), list)
        and "taper_volume" in session["reason_codes"]
        and isinstance(session.get("date"), str)
    ]
    if taper and max(taper) != goal_day.isoformat():
        return False
    return True


def season_race_reader(plan: object) -> dict:
    """The races taper and peak follow, plus smaller races and calendar facts.

    `date` is the seated 800. An accepted coach main race is fed by seating
    that 800, so this is the same date taper and peak already use. Smaller
    races are the N44 rows, including a coach race seated the same way.
    `peak` is the training week with the most work meters. Ties take the
    later week. A smaller race counts the workout it replaced. Calendar
    facts are not races.
    """
    empty = {"date": "", "taper": [], "peak": None, "smaller": [], "facts": []}
    if not isinstance(plan, dict):
        return empty
    taper = sorted(
        {
            session.get("date")
            for session in plan.get("sessions") or []
            if isinstance(session, dict)
            and isinstance(session.get("reason_codes"), list)
            and "taper_volume" in session["reason_codes"]
            and isinstance(session.get("date"), str)
        }
    )
    smaller = []
    copied = _copy_race_rows(plan.get("races"))
    if copied:
        for row in copied:
            item = {"id": row["id"], "date": row["date"], "meters": row["meters"]}
            if isinstance(row.get("name"), str):
                item["name"] = row["name"]
            if isinstance(row.get("coach_event_id"), str):
                item["coach_event_id"] = row["coach_event_id"]
            smaller.append(item)
    return {
        "date": _race_iso(plan),
        "taper": taper,
        "peak": _peak_week(plan),
        "smaller": smaller,
        "facts": _public_facts(plan.get("calendar_facts")),
    }


def _peak_week(plan: dict) -> dict | None:
    """The training week with the most work meters. Phase 8 is the taper."""
    sessions = plan.get("sessions")
    if not isinstance(sessions, list):
        return None
    replaced = _replaced_templates(plan)
    by_week: dict[int, dict] = {}
    for session in sessions:
        if not isinstance(session, dict):
            continue
        number = session.get("week_number")
        if isinstance(number, bool) or not isinstance(number, int):
            continue
        codes = session.get("reason_codes")
        if not isinstance(codes, list):
            codes = []
        if "taper_volume" in codes or "phase_8" in codes:
            continue
        day = session.get("date")
        template = replaced.get(day) if isinstance(day, str) else None
        if not isinstance(template, str) or not template:
            template = session.get("template_id")
        if not isinstance(template, str):
            continue
        try:
            meters = work_meters(template)
        except (TypeError, ValueError):
            continue
        bucket = by_week.setdefault(number, {"meters": 0, "date": ""})
        bucket["meters"] += meters
        if isinstance(day, str) and day > bucket["date"]:
            bucket["date"] = day
    if not by_week:
        return None
    number = max(by_week, key=lambda week: (by_week[week]["meters"], week))
    return {"week": number, "meters": by_week[number]["meters"], "date": by_week[number]["date"]}


def _public_facts(raw: object) -> list[dict]:
    """Calendar facts safe to show. A score key drops the list."""
    if not isinstance(raw, list) or _checklist_scored(raw):
        return []
    found = []
    for item in raw:
        row = _fact_row(item)
        if row is not None:
            found.append(row)
    found.sort(key=lambda row: (row["date"], row["id"]))
    return found


def _fact_row(item: object) -> dict | None:
    if not isinstance(item, dict) or _checklist_scored(item):
        return None
    if set(item) - {"id", "date", "kind", "name"}:
        return None
    fact_id = item.get("id")
    day = item.get("date")
    kind = item.get("kind")
    name = item.get("name")
    if not isinstance(fact_id, str) or not fact_id.strip() or fact_id != fact_id.strip() or len(fact_id) > 80:
        return None
    if not isinstance(day, str) or _ISO_DAY.fullmatch(day) is None:
        return None
    if kind not in CALENDAR_FACT_KINDS:
        return None
    if not isinstance(name, str) or not name.strip() or name != name.strip() or len(name) > 80:
        return None
    return {"id": fact_id, "date": day, "kind": kind, "name": name}


def _stamp_mark_ignored(plan: dict, ignored: set[int]) -> None:
    """Name the weeks left out of this replay. The session fields stay the six."""
    if not ignored:
        return
    for session in plan["sessions"]:
        if session.get("week_number") not in ignored:
            continue
        codes = list(session["reason_codes"])
        if MARK_IGNORED in codes:
            continue
        session["reason_codes"] = _ordered(codes + [MARK_IGNORED])


def replay_stored_season(
    source: dict,
    inputs: tuple,
    marks: dict,
    *,
    ignored: list[int] | None,
    today: date,
    stamp_collapse: bool,
) -> dict:
    """Rebuild the season from the four inputs and the marks that still count.

    Weeks in `ignored` are not adapted. Their sessions include `mark_ignored`.
    The caller's plan is not edited. A collapsed season can be stamped once
    with `collapse_replayed_on`. A smaller race stays on its day.
    """
    if not isinstance(source, dict) or type(today) is not date:
        raise ValueError("replay needs a stored season")
    if not isinstance(inputs, tuple) or len(inputs) != 4:
        raise ValueError("replay needs the four season inputs")
    skip = copy_ignored_weeks({"ignored_weeks": list(ignored or [])})
    skipped = set(skip)
    long_start = source.get("long_run_start_m")
    if isinstance(long_start, bool) or not isinstance(long_start, int):
        long_start = None
    plan = sequence(*inputs, long_start_m=long_start, weekly_km=source.get("weekly_km"))
    active: list[tuple[int, str]] = []
    if isinstance(marks, dict):
        for key, outcome in marks.items():
            if isinstance(key, bool) or not isinstance(key, int) or key < 1:
                continue
            if key in skipped or outcome not in ("on_track", "not_hitting", "smashing"):
                continue
            active.append((key, outcome))
    race_dates = source.get("coach_race_dates")
    for week, outcome in sorted(active):
        plan = adapt(plan, week, outcome, race_dates=race_dates)
    _stamp_mark_ignored(plan, skipped)
    if skip:
        plan["ignored_weeks"] = skip
    if stamp_collapse:
        plan["collapse_replayed_on"] = today.isoformat()
    else:
        replayed = source.get("collapse_replayed_on")
        if isinstance(replayed, str) and replayed.strip():
            plan["collapse_replayed_on"] = replayed.strip()
    keep_race_checklist(source, plan)
    old_race = _race_iso(source)
    new_race = _race_iso(plan)
    if old_race and new_race and old_race != new_race:
        plan["race_repaired_on"] = today.isoformat()
        for session in plan["sessions"]:
            if session.get("template_id") != "rr_800_r0_x1":
                continue
            codes = list(session["reason_codes"])
            if "race_adjusted_to_goal_date" not in codes:
                session["reason_codes"] = _ordered(codes + ["race_on_goal_date", "race_adjusted_to_goal_date"])
    else:
        repaired = source.get("race_repaired_on")
        if isinstance(repaired, str) and repaired.strip():
            plan["race_repaired_on"] = repaired.strip()
    _keep_coach_replay(source, plan)
    keep_races(source, plan)
    keep_calendar_facts(source, plan)
    _stamp_mark_ignored(plan, skipped)
    _check(plan, _menu())
    return plan


def show_season(
    current_time: str,
    start_date: date,
    goal_time: str,
    goal_date: date,
) -> None:
    """Print one line per week for the four values the caller passes."""
    start = start_date
    goal_day = goal_date
    plan = sequence(current_time, start, goal_time, goal_day)
    menu = _menu()
    print(
        f"{plan['season_length_weeks']} weeks  {start.isoformat()} → {goal_day.isoformat()}"
    )
    grouped: dict[int, list[dict]] = {}
    for session in plan["sessions"]:
        grouped.setdefault(session["week_number"], []).append(session)
    for number in range(1, plan["season_length_weeks"] + 1):
        week = grouped.get(number)
        if not week:
            print(f"week {number:02d}  no session on or after {start.isoformat()}")
            continue
        ids = [session["template_id"] for session in week]
        phase = _one_phase(week, number)
        bits = [
            f"{session['date']} {session['day_of_week'][:3]} {session['template_id']}"
            for session in week
        ]
        print(
            f"week {number:02d}  phase {phase}  {_work(ids):5d} m  hard {_hard(ids, menu)}  {bits}"
        )


def _assemble(
    phases,
    menu,
    locked=None,
    hooks=None,
    rebuild_first: bool = False,
    long_start_m=None,
    weekly_km_m: int | None = None,
) -> list[dict]:
    """One dict per week: phase, ids, hold ids, and extra reason codes.

    `rebuild_first` rebuilds a calendar-cut week 1 so the 10% baseline stays
    the full week. The caller still emits the cut sessions.
    `long_start_m` is the week-1 Saturday rung. The distance cap counts every
    planned work meter. `weekly_km_m` is that baseline for week 1, in meters.
    Hard distance has no baseline until a week has been built. Current weekly
    km does not split into hard meters.
    """
    locked = list(locked or [])
    hooks = dict(hooks or {})
    rung = _coerce_start_rung(long_start_m)
    slots = _slots(phases)
    naturals = [_natural_volume(slot, menu, rung) for slot in slots]
    needs = _volume_needs(slots, menu)
    built: list[dict] = []
    prev_volume = weekly_km_m
    prev_hard = None
    prev_hard_m = None
    prev_quality: list[str] | None = None
    prev_long = None
    # Last full training week. Both taper weeks cut from this, not from each other.
    anchor_work = None
    anchor_long = None
    for index, slot in enumerate(slots):
        built_this = not (index < len(locked) and not (rebuild_first and index == 0))
        if not built_this:
            ids = list(locked[index])
            row = {
                "phase": slot["phase"],
                "ids": ids,
                "holds": set(),
                "codes": set(),
            }
        else:
            nxt = naturals[index + 1] if index + 1 < len(naturals) else None
            # A shifted phase can ask for more quality than the cap allows.
            # Step back one phase at a time until the week fits. The 10% rule
            # wins over the phase move.
            phase_try = slot["phase"]
            hook_try = hooks.get(index, "")
            need_try = needs[index]
            row = None
            while row is None:
                attempt = dict(slot)
                attempt["phase"] = phase_try
                try:
                    taper = None
                    if phase_try == 8:
                        taper = _taper_context(
                            anchor_work,
                            anchor_long,
                            rung,
                            menu,
                            bool(slot["last"]),
                        )
                    row = _build_week(
                        attempt,
                        menu,
                        prev_volume,
                        prev_hard,
                        _future_peak(naturals, phases, index),
                        hook_try,
                        nxt,
                        prev_long,
                        need_try,
                        rung,
                        taper,
                        prev_hard_m,
                        prev_quality,
                    )
                except ValueError as exc:
                    if str(exc) != "no week fits the 10% rule" or phase_try <= 1:
                        if (
                            str(exc) == "no week fits the 10% rule"
                            and index == 0
                            and weekly_km_m is not None
                        ):
                            raise ValueError(
                                "Week 1 is more than 10% above your current weekly distance."
                            ) from exc
                        raise
                    phase_try -= 1
                    hook_try = ""
                    need_try = 0
            if row["phase"] != slot["phase"]:
                # The scheduled phase did not fit the total-distance cap.
                # The lower phase is what fit. The cap wins over the phase move.
                row["codes"].add("weekly_distance_cap")
                row["codes"].add("ten_percent_easier_template")
            if index == 0 and weekly_km_m is not None:
                row["codes"].add("week_1_current_volume")
        built.append(row)
        prev_volume = _work(row["ids"])
        prev_hard = _hard(row["ids"], menu)
        prev_hard_m = _hard_meters(row["ids"], menu)
        prev_quality = _quality_ids(row["ids"], menu)
        prev_long = _long_in(row["ids"])
        if row["phase"] < 8:
            anchor_work = _work(row["ids"])
            long_id = _long_in(row["ids"])
            if long_id is not None:
                anchor_long = work_meters(long_id)
    return built


def _build_week(
    slot,
    menu,
    prev_volume,
    prev_hard,
    peak,
    hook: str,
    nxt,
    prev_long,
    need: int,
    start_rung: int = _LONG_DEFAULT,
    taper=None,
    prev_hard_m: int | None = None,
    prev_quality: list[str] | None = None,
) -> dict:
    phase = slot["phase"]
    codes: set[str] = set()
    if hook in (
        "moved_back_one_phase",
        "advanced_one_phase",
        MOVED_BACK_ONE_WEEK,
        SKIPPED_AHEAD_ONE_WEEK,
    ):
        codes.add(hook)
    if phase == 8:
        # Quality templates stay unless hard distance would rise past its cap.
        # Volume is cut on the easy days and the weekend run, so a
        # harder_template hook does not change intensity.
        ids, weighted = _natural_ids(slot, menu, taper)
        quality = _quality_ids(ids, menu)
        reserved = work_meters("rr_800_r0_x1") if "rr_800_r0_x1" in ids else 0
        limited, hard_cut = _limit_hard_distance(
            quality, phase, menu, prev_hard_m, prev_quality, reserved
        )
        if hard_cut:
            codes.add("hard_session_cap")
            weighted = _kept_weights(quality, limited, weighted, menu)
            rest = [
                template_id
                for template_id in ids
                if template_id == "rr_800_r0_x1" or _family(template_id, menu) == "aerobic"
            ]
            ids = list(limited) + rest
        if hook == "extra_easy_week" and taper is not None:
            eased = _step_down_taper(ids)
            # Skip the extra step when the next week's natural volume could
            # not return within 10%. The cap is total planned work.
            if eased != ids and _fits(eased, prev_volume, prev_hard, menu, prev_hard_m) and (
                nxt is None or nxt * _RISE_DEN <= _work(eased) * _RISE_NUM
            ):
                ids = eased
                codes.add("extra_easy_week")
        if _over_distance(ids, prev_volume):
            codes.add("weekly_distance_cap")
            codes.add("ten_percent_easier_template")
        return _pack(ids, phase, menu, codes, weighted)

    required, weighted = _natural_ids(slot, menu)
    required, dropped = _trim_hard(required, phase, menu, prev_hard)
    if dropped:
        codes.add("ten_percent_easier_template")
    quality = _cap_quality(required, phase, menu)
    # Hard distance is shortened before the long run is chosen, so the 10%
    # total is judged on the week that already fits the hard cap.
    quality, hard_cut = _limit_hard_distance(
        quality, phase, menu, prev_hard_m, prev_quality
    )
    if hard_cut:
        codes.add("hard_session_cap")
        weighted = _kept_weights(required, quality, weighted, menu)
    floor = _floor_for(peak)
    base = _work(quality) + 3 * work_meters(_RECOVERY_ID)
    target = _target_long(prev_long, base, need, start_rung)
    uncapped = list(quality) + [_RECOVERY_ID, _RECOVERY_ID, _RECOVERY_ID, target]
    if _over_distance(uncapped, prev_volume):
        codes.add("weekly_distance_cap")
        codes.add("ten_percent_easier_template")
    chosen = _best(
        quality,
        phase,
        prev_volume,
        prev_hard,
        floor,
        menu,
        prev_long,
        base,
        need,
        start_rung,
        prev_hard_m,
    )
    if hook == "harder_template":
        hardened = _harden(chosen, phase, menu, prev_volume, prev_hard, prev_hard_m)
        if hardened != chosen:
            chosen = hardened
            codes.add("harder_template")
    if hook == "extra_easy_week":
        eased = _ease(chosen, phase, menu, prev_volume, prev_hard, floor, prev_hard_m)
        # Keep the cut only when the next week can still return within 10%.
        if eased != chosen and (nxt is None or nxt * _RISE_DEN <= _work(eased) * _RISE_NUM):
            chosen = eased
            codes.add("extra_easy_week")
    return _pack(chosen, phase, menu, codes, weighted)


def _easy_ids(slot: dict, menu) -> tuple[list[str], set[str]]:
    """Phase 8 drops the longer non-race session. The race stays."""
    ids, weighted = _natural_ids(slot, menu)
    if len(ids) < 2:
        return ids, weighted
    droppable = [template_id for template_id in ids if template_id != "rr_800_r0_x1"]
    victim = max(droppable, key=work_meters)
    return [template_id for template_id in ids if template_id != victim], weighted


def _pack(ids, phase, menu, codes: set[str], weight_capacities=None) -> dict:
    placed = _place(ids, phase, menu)
    return {
        "phase": phase,
        "ids": [template_id for _, template_id in placed],
        "days": [day for day, _ in placed],
        "holds": set(),
        "codes": codes,
        "weight_capacities": set(weight_capacities or ()),
    }


def _place(ids, phase, menu) -> list[tuple[str, str]]:
    """(day_of_week, template_id) in Sunday–Saturday order."""
    if phase == 8:
        return _place_taper(ids, menu)
    quality = _quality_in(ids, menu)
    long_run = _long_in(ids)
    if long_run is None or len(quality) != 2:
        raise ValueError("week does not have two quality sessions and one long run")
    placed = {
        "Sunday": _RECOVERY_ID,
        "Monday": _RECOVERY_ID,
        "Tuesday": quality[0],
        "Wednesday": _RECOVERY_ID,
        "Thursday": quality[1],
        "Saturday": long_run,
    }
    return [(day, placed[day]) for day in _STANDARD_DAYS]


def _place_taper(ids, menu) -> list[tuple[str, str]]:
    """Easy days stay. Quality stays on Tuesday, then Thursday.

    Saturday is the short weekend run, or the race when this is race week.
    `_seat_race` then moves the race onto the goal date and drops every
    later day. Earlier aerobic ids are easy days, in Sunday–Monday–
    Wednesday–Friday order. Any easy-day count that fits the week is placed.
    """
    race = [template_id for template_id in ids if template_id == "rr_800_r0_x1"]
    quality: list[str] = []
    aerobic: list[str] = []
    for template_id in ids:
        if template_id == "rr_800_r0_x1":
            continue
        if template_id == _RECOVERY_ID or _family(template_id, menu) == "aerobic":
            aerobic.append(template_id)
            continue
        quality.append(template_id)
    weekend: list[str] = []
    if race:
        easy_ids = aerobic
    elif aerobic:
        easy_ids = aerobic[:-1]
        weekend = aerobic[-1:]
    else:
        easy_ids = []
    if len(easy_ids) > len(_TAPER_EASY_DAYS):
        raise ValueError("taper easy days do not fit the week")
    placed: dict[str, str] = {}
    for day, template_id in zip(_TAPER_EASY_DAYS, easy_ids):
        placed[day] = template_id
    for day, template_id in zip(_QUALITY_DAYS, quality):
        placed[day] = template_id
    if race:
        placed[_LONG_DAY] = race[0]
    elif weekend:
        placed[_LONG_DAY] = weekend[0]
    if not placed:
        raise ValueError("taper week has no session")
    return [(day, placed[day]) for day in _WEEK_DAYS if day in placed]


def _quality_in(ids, menu) -> list[str]:
    return [
        template_id
        for template_id in ids
        if template_id not in _LONG_RUNS and _family(template_id, menu) != "aerobic"
    ]


def _cap_quality(ids, phase, menu) -> list[str]:
    """Tuesday and Thursday. A third hard session does not fit the week."""
    quality = _quality_in(ids, menu)
    while len(quality) > 2:
        victim = _drop_one(quality, phase, menu)
        if victim is None:
            return quality[:2]
        quality.remove(victim)
    return quality


def _ease(ids, phase, menu, prev_volume, prev_hard, floor, prev_hard_m=None) -> list[str]:
    """One easier step that keeps six sessions, two quality days, and the floor.

    The long run moves one 500 m rung down. It does not go below 5 km.
    """
    chosen = list(ids)
    long_run = _long_in(chosen)
    if long_run is not None:
        lower = _lower_long(long_run)
        # 5 km is also the easy day, so that rung is already in the week.
        if lower != long_run and (lower == _RECOVERY_ID or lower not in chosen):
            trial = [lower if template_id == long_run else template_id for template_id in chosen]
            if _work(trial) >= floor and _fits(trial, prev_volume, prev_hard, menu, prev_hard_m):
                chosen = trial
    easier = {harder: prior for prior, harder in _HARDER.items()}
    for index, template_id in enumerate(list(chosen)):
        prior = easier.get(template_id)
        if not prior or prior in chosen:
            continue
        if phase == 8 and _family(prior, menu) in _BANNED_PHASE_8:
            continue
        trial = list(chosen)
        trial[index] = prior
        if _RACE_SHARPEN in trial and _RACE_SE in trial:
            continue
        if _work(trial) >= floor and _fits(trial, prev_volume, prev_hard, menu, prev_hard_m):
            return trial
    return chosen


def _best(
    required,
    phase,
    prev_volume,
    prev_hard,
    _floor,
    menu,
    prev_long,
    base: int,
    need: int,
    start_rung: int = _LONG_DEFAULT,
    prev_hard_m: int | None = None,
) -> list[str]:
    """Six-session week that keeps both quality days and fits 10%.

    The long run is the next 500 m step. It does not skip ahead. The 10%
    distance cap is total planned work meters. If that step would break the
    cap, last week's distance stays. Easing walks down one rung at a time
    and stops at 5 km.
    """
    candidates = _candidates(required, phase, prev_long, base, need, start_rung)
    legal = [
        ids
        for ids in candidates
        if _fits(ids, prev_volume, prev_hard, menu, prev_hard_m)
        and not (_RACE_SHARPEN in ids and _RACE_SE in ids)
    ]
    if not legal:
        raise ValueError("no week fits the 10% rule")
    return min(legal, key=_candidate_key)


def _candidates(
    required: list[str],
    phase: int,
    prev_long: str | None,
    base: int,
    need: int,
    start_rung: int = _LONG_DEFAULT,
) -> list[list[str]]:
    """Two quality sessions, three easy 5 km runs, and one long run.

    The first candidate is the 500 m step. The rest walk down to 5 km.
    Nothing above that step is offered, so a blocked step cannot skip ahead.
    """
    if phase >= 8:
        return []
    target = _target_long(prev_long, base, need, start_rung)
    found: list[list[str]] = []
    recovery = [_RECOVERY_ID, _RECOVERY_ID, _RECOVERY_ID]
    index = _LONG_INDEX[target]
    while index >= 0:
        found.append(list(required) + recovery + [_LONG_LADDER[index]])
        index -= 1
    return found


def _candidate_key(ids: list[str]) -> tuple:
    # aer_4000 is the day-after-hard row. Use it only when no other easy day fits.
    # The longer legal long run wins: the step, else last week, else one
    # rung down. A shorter rung is not preferred.
    recovery = 1 if "aer_4000_r0_x1" in ids else 0
    long_run = _long_in(ids)
    progress = -work_meters(long_run) if long_run else 0
    return (recovery, progress, len(ids), tuple(ids))


def _trim_hard(required, phase, menu, prev_hard):
    required = list(required)
    dropped = False
    while prev_hard is not None and _hard(required, menu) * _RISE_DEN > prev_hard * _RISE_NUM:
        victim = _drop_one(required, phase, menu)
        if victim is None:
            break
        required.remove(victim)
        dropped = True
    return required, dropped


def _trim(ids, phase, menu, prev_volume, prev_hard, prev_hard_m=None):
    ids = list(ids)
    dropped = False
    while ids and not _fits(ids, prev_volume, prev_hard, menu, prev_hard_m):
        victim = _drop_one(
            [template_id for template_id in ids if template_id != "rr_800_r0_x1"],
            phase,
            menu,
        )
        if victim is None or victim not in ids:
            break
        ids.remove(victim)
        dropped = True
    if phase < 8 and _long_in(ids) is None:
        starter = _LONG_LADDER[0]
        if starter not in ids and _fits(ids + [starter], prev_volume, prev_hard, menu, prev_hard_m):
            ids.append(starter)
    return ids, dropped


def _drop_one(ids: list[str], phase: int, menu) -> str | None:
    """Drop secondary work before primary, and a hold before either."""
    if not ids:
        return None
    holds = [template_id for template_id in ids if template_id in _HOLDS]
    holds = [template_id for template_id in holds if template_id not in _PHASE_MENU[phase]]
    if holds:
        return max(holds, key=work_meters)
    ranked = sorted(ids, key=lambda template_id: _keep_rank(template_id, phase, menu))
    # Never drop the last primary if a lower rank exists.
    if len(ranked) == 1:
        return None
    return ranked[0]


def _keep_rank(template_id: str, phase: int, menu) -> tuple:
    family = _family(template_id, menu)
    if family in _PRIORITY and phase >= 4:
        band = 3
    elif family in _PRIMARY[phase]:
        band = 2
    elif family in _SECONDARY[phase]:
        band = 1
    else:
        band = 0
    return (band, -work_meters(template_id), template_id)


def _harden(ids, phase, menu, prev_volume, prev_hard, prev_hard_m=None) -> list[str]:
    chosen = list(ids)
    for index, template_id in enumerate(list(chosen)):
        nxt = _HARDER.get(template_id)
        if not nxt or nxt in chosen:
            continue
        if phase == 8 and _family(nxt, menu) in _BANNED_PHASE_8:
            continue
        trial = list(chosen)
        trial[index] = nxt
        if _RACE_SHARPEN in trial and _RACE_SE in trial:
            continue
        if _fits(trial, prev_volume, prev_hard, menu, prev_hard_m):
            return trial
    return chosen


def _capacity_weights() -> dict[str, float]:
    """Locked 800 m weights. The paper file is the source."""
    global _CACHED_WEIGHTS
    if _CACHED_WEIGHTS is not None:
        return _CACHED_WEIGHTS
    paper = load_paper(_WEIGHTS_PATH)
    block = None
    for key, value in paper.items():
        if str(key).strip().strip("\"'") == "800" and isinstance(value, dict):
            block = value
            break
    if block is None:
        raise ValueError("800 m weights are missing")
    if set(block) != set(_LOCKED_800_WEIGHTS):
        raise ValueError("800 m weights are not the locked capacities")
    weights: dict[str, float] = {}
    for name, expected in _LOCKED_800_WEIGHTS.items():
        value = block[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} weight is not a number")
        if abs(float(value) - expected) > 1e-9:
            raise ValueError(f"{name} weight is not the locked value")
        weights[name] = float(value)
    if abs(sum(weights.values()) - 1) > 1e-9:
        raise ValueError("800 m weights do not sum to 1")
    _CACHED_WEIGHTS = weights
    return weights


def _stimulus(template_id: str, menu) -> str:
    """Primary capacity of a frozen template."""
    template = menu[template_id]
    stimulus = template.get("primary_stimulus") or template["family"]
    if not isinstance(stimulus, str) or not stimulus.strip():
        raise ValueError(f"{template_id} has no primary capacity")
    return stimulus.strip()


def _quality_pool(phase: int, menu) -> list[str]:
    """Phase-menu templates that can fill Tuesday or Thursday."""
    pool = []
    for template_id in _PHASE_MENU[phase]:
        if template_id in _LONG_RUNS or template_id == "rr_800_r0_x1":
            continue
        if _family(template_id, menu) == "aerobic":
            continue
        pool.append(template_id)
    return pool


def _pair_ok(ids: list[str]) -> bool:
    return not (_RACE_SHARPEN in ids and _RACE_SE in ids)


def _choose_quality(slot: dict, menu) -> tuple[list[str], set[str]]:
    """Tuesday-then-Thursday quality ids, and capacities the weight picked.

    One capacity per quality day, highest locked weight first. A second
    template of a capacity already used is only taken when nothing else
    is eligible. Equal weights do not count as a weight decision.
    """
    phase = slot["phase"]
    pool = _quality_pool(phase, menu)
    count = 1 if phase == 8 and slot["last"] else 2
    chosen: list[str] = []
    used: list[str] = []
    weighted: set[str] = set()
    for _ in range(count):
        fresh = [
            template_id
            for template_id in pool
            if template_id not in chosen
            and _stimulus(template_id, menu) not in used
            and _pair_ok(chosen + [template_id])
        ]
        eligible = fresh
        repeated = False
        if not eligible:
            eligible = [
                template_id
                for template_id in pool
                if template_id not in chosen and _pair_ok(chosen + [template_id])
            ]
            repeated = True
        if not eligible:
            break
        groups: dict[str, list[str]] = {}
        for template_id in eligible:
            groups.setdefault(_stimulus(template_id, menu), []).append(template_id)
        capacity, decided = _winning_capacity(groups, phase, menu)
        if repeated:
            # Same capacity as a day already filled. Weight did not pick it.
            decided = False
        chosen.append(_rotate(groups[capacity], slot, phase, menu))
        used.append(capacity)
        if decided:
            weighted.add(capacity)
    if len(chosen) < count:
        raise ValueError(f"phase {phase} does not have enough quality templates")
    return chosen, weighted


def _winning_capacity(groups: dict[str, list[str]], phase: int, menu) -> tuple[str, bool]:
    """Highest 800 m weight. A tie is not a weight decision."""
    weights = _capacity_weights()

    def rank_weight(capacity: str) -> float:
        if capacity not in weights:
            raise ValueError(f"{capacity} has no 800 m weight")
        return weights[capacity]

    best = max(rank_weight(capacity) for capacity in groups)
    tied = [
        capacity
        for capacity in groups
        if abs(rank_weight(capacity) - best) < 1e-9
    ]
    # capacity_weight is recorded only when one capacity is strictly heavier.
    if len(tied) == 1 and len(groups) > 1:
        return tied[0], True
    if len(tied) == 1:
        return tied[0], False
    winner = max(
        tied,
        key=lambda capacity: max(
            _keep_rank(template_id, phase, menu) for template_id in groups[capacity]
        ),
    )
    return winner, False


def _rotate(candidates: list[str], slot: dict, phase: int, menu) -> str:
    """Pick one template inside a capacity. Weight does not do this."""
    if len(candidates) == 1:
        return candidates[0]
    family = _stimulus(candidates[0], menu)
    order = _SAME_WEIGHT_ORDER.get((phase, family))
    if order is None:
        order = [template_id for template_id in _PHASE_MENU[phase] if template_id in candidates]
    else:
        order = [template_id for template_id in order if template_id in set(candidates)]
    if not order:
        order = sorted(candidates)
    return order[slot["index"] % len(order)]


def _natural_ids(slot: dict, menu, taper=None) -> tuple[list[str], set[str]]:
    """Quality templates for the week, Tuesday first, plus weight winners.

    The phase menu is the allowed set. Two quality days (one on the last
    taper week) take the higher primary-capacity weight when more than one
    template is eligible. The race is added on the last taper Saturday.
    A taper context adds the easy days and the short weekend run. The
    quality ids are not scaled, so their intensity stays.
    """
    quality, weighted = _choose_quality(slot, menu)
    ids = list(quality)
    if slot["phase"] == 8 and slot["last"]:
        ids.append("rr_800_r0_x1")
    if taper is not None and slot["phase"] == 8:
        ids = _with_taper_volume(ids, menu, taper)
    return ids, weighted


def _natural_volume(slot: dict, menu, start_rung: int = _LONG_DEFAULT) -> int:
    """Total planned work meters before the long run steps up.

    Phases 1–7 count quality reps, three easy 5 km runs, and the start rung.
    Later Saturday distance is decided week by week. Putting 20 km in here
    would make the floor preload that distance onto the early weeks.
    """
    ids, _weighted = _natural_ids(slot, menu)
    quality = _cap_quality(ids, slot["phase"], menu)
    if slot["phase"] >= 8:
        return _work(quality)
    return _work(quality) + 3 * work_meters(_RECOVERY_ID) + start_rung


def _training_base(slot: dict, menu) -> int:
    """Quality plus three easy 5 km runs. The Saturday long run is separate."""
    ids, _weighted = _natural_ids(slot, menu)
    quality = _cap_quality(ids, slot["phase"], menu)
    return _work(quality) + 3 * work_meters(_RECOVERY_ID)


def _volume_needs(slots: list[dict], menu) -> list[int]:
    """Minimum volume each week must reach so the next week can exist.

    A training week's minimum is the 9.5 km long run. The requirement
    walks backward one week at a time, and only when the next training
    week would otherwise rise more than 10%. It does not jump the first
    week to 15 km to pay for a peak many weeks later.
    """
    needs: list[int] = []
    for slot in slots:
        if slot["phase"] >= 8:
            needs.append(0)
        else:
            needs.append(_training_base(slot, menu) + work_meters(_LONG_LADDER[0]))
    for index in range(len(slots) - 2, -1, -1):
        if slots[index]["phase"] >= 8 or slots[index + 1]["phase"] >= 8:
            continue
        required = (needs[index + 1] * _RISE_DEN + _RISE_NUM - 1) // _RISE_NUM
        if required > needs[index]:
            needs[index] = required
    return needs


def _taper_context(anchor_work, anchor_long, start_rung: int, menu, race_week: bool) -> dict:
    """Pre-taper work and the long-run ceiling the short weekend run stays under."""
    if anchor_work is None:
        baseline, ceiling = _synthetic_taper_baseline(menu, start_rung)
    else:
        baseline = anchor_work
        ceiling = anchor_long if anchor_long is not None else start_rung
    return {
        "baseline": baseline,
        "weekend_ceiling": ceiling,
        "race_week": race_week,
    }


def _synthetic_taper_baseline(menu, start_rung: int) -> tuple[int, int]:
    """A training-shaped week when the season opens in the taper.

    Quality, three easy days, and the start-rung weekend run. Both taper
    weeks cut from this same total.
    """
    slot = {"phase": 8, "index": 0, "count": 1, "last": False}
    quality, _weighted = _natural_ids(slot, menu)
    baseline = _work(quality) + len(_EASY_DAYS) * work_meters(_RECOVERY_ID) + start_rung
    return baseline, start_rung


def _with_taper_volume(quality_ids: list[str], _menu, taper: dict) -> list[str]:
    """Append easy days and, except on race week, the short weekend run.

    Quality ids, including the race, stay in front so their templates do not change.
    """
    race_week = bool(taper["race_week"])
    ceiling = None if race_week else int(taper["weekend_ceiling"])
    planned = plan_taper_volume(
        fixed_meters=_work(quality_ids),
        easy_count=len(_EASY_DAYS),
        weekend_ceiling=ceiling,
        baseline=int(taper["baseline"]),
        race_week=race_week,
    )
    ids = list(quality_ids)
    for meters in planned["easy_meters"]:
        ids.append(_aerobic_template(meters))
    if planned["weekend_meters"] is not None:
        ids.append(_aerobic_template(planned["weekend_meters"]))
    return ids


def _aerobic_template(meters: int) -> str:
    return f"aer_{meters}_r0_x1"


def _lower_aerobic(meters: int) -> int:
    """The next shorter easy or weekend rung. The 4 km floor stays."""
    found = [rung for rung in taper_aerobic_meters() if rung < meters]
    if not found:
        return meters
    return found[-1]


def _step_down_taper(ids: list[str]) -> list[str]:
    """One aerobic rung down. The weekend run moves before an easy day."""
    aerobic_at = [index for index, template_id in enumerate(ids) if template_id.startswith("aer_")]
    for index in reversed(aerobic_at):
        meters = work_meters(ids[index])
        lower = _lower_aerobic(meters)
        if lower == meters:
            continue
        trial = list(ids)
        trial[index] = _aerobic_template(lower)
        return trial
    return list(ids)


def _is_long_run(template_id: str) -> bool:
    """A Saturday rung other than the easy 5 km, which is also that easy day."""
    return template_id in _LONG_INDEX and template_id != _RECOVERY_ID


def _long_in(ids) -> str | None:
    """The Saturday long run. Three easy 5 km days are not it.

    When Saturday itself is 5 km, the week holds four copies of that id.
    The first three are the easy days.
    """
    skipped = 0
    found: list[str] = []
    for template_id in ids:
        if template_id not in _LONG_INDEX:
            continue
        if template_id == _RECOVERY_ID and skipped < 3:
            skipped += 1
            continue
        found.append(template_id)
    if not found:
        return None
    return found[-1]


def _template_for(meters: int) -> str:
    return f"aer_{meters}_r0_x1"


def _coerce_start_rung(long_start_m: object) -> int:
    """A ladder rung. None is 9.5 km. Other values floor to 500 m, then clamp to 5–20 km."""
    if long_start_m is None:
        return _LONG_DEFAULT
    if isinstance(long_start_m, bool) or not isinstance(long_start_m, int):
        raise ValueError("long_start_m is not a whole number of meters")
    rung = (long_start_m // _LONG_STEP) * _LONG_STEP
    if rung < _LONG_FLOOR:
        return _LONG_FLOOR
    if rung > _LONG_MAX:
        return _LONG_MAX
    return rung


def _chase_target(usual_long_m: int) -> int:
    """Distance the first Saturday aims at, before the ladder clamp."""
    if usual_long_m >= _SIX_MILES_M:
        return usual_long_m - _MILE_M
    return usual_long_m


def long_run_start_meters(usual_long_m: object = None) -> int:
    """Week-1 Saturday rung from a usual long run, in meters.

    A missing usual starts at 9.5 km. A usual of 6 miles (9.656 km) or more
    starts at that usual minus 1 mile (1.609 km). A shorter usual starts at
    itself. The rung is the greatest 500 m step that does not exceed the
    target, then clamped to 5–20 km.
    """
    if usual_long_m is None:
        return _LONG_DEFAULT
    if isinstance(usual_long_m, bool) or not isinstance(usual_long_m, int):
        raise ValueError("usual_long_m is not a whole number of meters")
    if usual_long_m <= 0:
        raise ValueError("usual_long_m is not a distance")
    return _coerce_start_rung(_chase_target(usual_long_m))


def usual_long_clamp(usual_long_m: object) -> str | None:
    """'high' when the rounded target is above 20 km. The 5 km floor does not raise it."""
    if isinstance(usual_long_m, bool) or not isinstance(usual_long_m, int) or usual_long_m <= 0:
        return None
    rung = (_chase_target(usual_long_m) // _LONG_STEP) * _LONG_STEP
    if rung > _LONG_MAX:
        return "high"
    return None


def _step_long(prev_long: str | None, start_rung: int = _LONG_DEFAULT) -> str:
    """Next Saturday distance. The first training week is the start rung."""
    if prev_long not in _LONG_INDEX:
        return _LONG_LADDER[_LONG_INDEX[_template_for(start_rung)]]
    index = _LONG_INDEX[prev_long]
    return _LONG_LADDER[min(index + 1, len(_LONG_LADDER) - 1)]


def _lower_long(template_id: str) -> str:
    index = _LONG_INDEX.get(template_id)
    if index is None:
        return _LONG_LADDER[0]
    return _LONG_LADDER[max(index - 1, 0)]


def _target_long(prev_long: str | None, _base: int, _need: int, start_rung: int = _LONG_DEFAULT) -> str:
    """The next 500 m rung. A later week does not pull this one ahead."""
    return _step_long(prev_long, start_rung)


def _future_peak(naturals: list[int], phases: list[int], index: int) -> int:
    """Highest later natural volume before the taper.

    A drop is legal. It is not legal when it would make a later non-taper
    week jump more than 10%. Phase 8 is allowed to fall: freshness first.
    """
    peak = 0
    for later in range(index + 1, len(phases)):
        if phases[later] == 8:
            break
        if naturals[later] > peak:
            peak = naturals[later]
    return peak


def _floor_for(peak: int) -> int:
    if peak <= 0:
        return 0
    # Smallest volume whose 10% ceiling still reaches `peak`.
    return (peak * _RISE_DEN + _RISE_NUM - 1) // _RISE_NUM


def _sunday_on_or_before(day: date) -> date:
    """Sunday that opens the Sunday–Saturday week containing `day`."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def _session_day(start: date, week_number: int, day_name: str) -> date:
    """Calendar date of one session. Week 1 is the week that contains `start`."""
    anchor = _sunday_on_or_before(start)
    offset = (week_number - 1) * 7 + _WEEK_DAYS.index(day_name)
    return anchor + timedelta(days=offset)


def _weekday_name(day: date) -> str:
    """Sunday–Saturday name. `date.weekday` starts on Monday."""
    return _WEEK_DAYS[(day.weekday() + 1) % 7]


def _week_number_of(start: date, day: date) -> int:
    """Week number of `day` in the season that opens on `start`."""
    return (_sunday_on_or_before(day) - _sunday_on_or_before(start)).days // 7 + 1


def _seat_race(sessions: list[dict], start: date, goal_day: date) -> list[dict]:
    """Put `rr_800_r0_x1` on the goal date and drop every later day.

    The race is the only session on that date. A template that would have
    occupied the date is not placed. Days before the start date stay out,
    the same way `_sessions` already leaves them out. One race is placed.
    """
    races = [session for session in sessions if session.get("template_id") == "rr_800_r0_x1"]
    if not races:
        raise ValueError("season has no race")
    goal_iso = goal_day.isoformat()
    source = next((session for session in races if session.get("date") == goal_iso), races[-1])
    kept: list[dict] = []
    for session in sessions:
        day = date.fromisoformat(session["date"])
        if day < start or day >= goal_day:
            continue
        if session.get("template_id") == "rr_800_r0_x1":
            continue
        kept.append(session)
    seated = {
        "week_number": _week_number_of(start, goal_day),
        "day_of_week": _weekday_name(goal_day),
        "date": goal_iso,
        "template_id": "rr_800_r0_x1",
        "reason_codes": _ordered(list(source["reason_codes"]) + ["race_on_goal_date"]),
        "target_outcome": source["target_outcome"],
    }
    kept.append(seated)
    kept.sort(key=lambda session: session["date"])
    return kept


def _sessions(
    weeks: list[dict],
    goal: str,
    menu,
    start: date,
    first_week: int = 1,
) -> list[dict]:
    sessions: list[dict] = []
    for offset, week in enumerate(weeks):
        number = first_week + offset
        phase = week["phase"]
        for day, template_id in zip(week["days"], week["ids"]):
            session_day = _session_day(start, number, day)
            # Week 1 keeps only the days on or after the first day of training.
            if session_day < start:
                continue
            codes = _codes(template_id, phase, week, menu, day)
            sessions.append(
                {
                    "week_number": number,
                    "day_of_week": day,
                    "date": session_day.isoformat(),
                    "template_id": template_id,
                    "reason_codes": codes,
                    "target_outcome": _outcome(template_id, goal),
                }
            )
    return sessions


def _locked_sessions(plan: dict, through_week: int) -> list[dict]:
    return [
        {
            "week_number": session["week_number"],
            "day_of_week": session["day_of_week"],
            "date": session["date"],
            "template_id": session["template_id"],
            "reason_codes": list(session["reason_codes"]),
            "target_outcome": session["target_outcome"],
        }
        for session in plan["sessions"]
        if session["week_number"] <= through_week
    ]


def _codes(template_id: str, phase: int, week: dict, menu, day: str = "") -> list[str]:
    family = _family(template_id, menu)
    codes = [f"phase_{phase}"]
    held = template_id in week["holds"]
    if held:
        codes.append("ten_percent_hold")
        codes.append("extra_easy_day")
    elif family in _PRIMARY[phase]:
        codes.append("phase_primary")
    elif family in _SECONDARY[phase]:
        codes.append("phase_secondary")
    if day == _LONG_DAY and template_id in _LONG_INDEX and phase < 8:
        codes.append("weekly_aerobic_long_run")
    if phase >= 4 and family in _PRIORITY:
        codes.append(_PRIORITY[family])
    if _stimulus(template_id, menu) in week.get("weight_capacities", ()):
        codes.append("capacity_weight")
    if phase == 8:
        codes.append("phase_8_freshness")
        codes.append("phase_8_no_hard_se_or_an")
        codes.append("taper_volume")
    for code in week["codes"]:
        if code not in codes:
            codes.append(code)
    return _ordered(codes)


def _outcome(template_id: str, goal: str) -> str:
    text = _OUTCOMES.get(template_id)
    if text is None:
        raise ValueError(f"no target outcome for {template_id}")
    text = text.replace("{goal}", goal)
    if "{pace}" not in text:
        return text
    from engines.pace import short_rep_goal_pace

    pace = short_rep_goal_pace(template_id, goal)
    if not pace:
        raise ValueError(f"no short-rep goal pace for {template_id}")
    return text.replace("{pace}", pace)


def _allowed(template_id: str, phase: int, codes: list[str]) -> bool:
    """Phase menu, the weekly long run, the easy 5 km, or an adaptation exception."""
    if template_id == _RECOVERY_ID:
        return True
    if phase == 8:
        if template_id in _PHASE_MENU[8]:
            return True
        # Easy days and the short weekend run. Quality ids stay on the menu.
        return (
            "taper_volume" in codes
            and template_id.startswith("aer_")
            and work_meters(template_id) in taper_aerobic_meters()
        )
    if template_id in _PHASE_MENU[phase] or template_id in _LONG_RUNS:
        return True
    if template_id in _HOLDS and (
        "ten_percent_hold" in codes or "extra_easy_week" in codes
    ):
        return True
    if "harder_template" in codes and template_id in _HARDER.values():
        return True
    if "extra_easy_week" in codes and template_id in _HARDER:
        return True
    # One tap eases the next same-family session by this one rung.
    if "eased_one_step" in codes and template_id in _HARDER:
        return True
    # The hard-distance cap may place a shorter described session than the
    # phase menu's pair. The race and easy runs are not that substitution.
    if (
        "hard_session_cap" in codes
        and template_id in _OUTCOMES
        and template_id != "rr_800_r0_x1"
        and _family_of(template_id) != "aerobic"
    ):
        return True
    return False


def _over_distance(ids, prev_volume) -> bool:
    """True when total planned work rises more than 10% from the previous week."""
    if prev_volume is None:
        return False
    return _work(ids) * _RISE_DEN > prev_volume * _RISE_NUM


def _hard_meters(ids, menu) -> int:
    """Planned work meters on anaerobic and neuromuscular sessions.

    Families: max velocity, speed, race readiness, speed endurance, and
    anaerobic capacity. Threshold and aerobic power do not count here.
    """
    return sum(
        work_meters(template_id)
        for template_id in ids
        if _family(template_id, menu) in _ANAEROBIC_HARD_FAMILIES
    )


def _hard_distance_ceiling(previous: int) -> int:
    """Most hard meters the next week may use.

    About 20% is `new * 5 <= previous * 6`. A low week may also add 400 m.
    The ceiling is the larger of those two.
    """
    return max(
        (previous * _HARD_RISE_NUM) // _HARD_RISE_DEN,
        previous + _HARD_DISTANCE_STEP,
    )


def _hard_distance_fits(new: int, previous: int | None) -> bool:
    """True when hard distance stays within about 20% or 400 m.

    A missing previous week skips the test. A previous week with no
    anaerobic meters also skips it, the same way the first week does.
    A drop passes. The 10% total is a separate test and is not waived
    by this one.
    """
    if previous is None or previous == 0:
        return True
    return new <= _hard_distance_ceiling(previous)


def _quality_ids(ids, menu) -> list[str]:
    """Non-aerobic sessions other than the race. Those meters can be shortened."""
    return [
        template_id
        for template_id in ids
        if template_id != "rr_800_r0_x1" and _family(template_id, menu) != "aerobic"
    ]


def _hard_pool(phase: int, menu) -> list[str]:
    """Templates the distance cap may place. Each one already has a hit line."""
    pool = []
    for template_id in _OUTCOMES:
        if template_id == "rr_800_r0_x1" or template_id not in menu:
            continue
        family = _family(template_id, menu)
        if family == "aerobic":
            continue
        if phase == 8 and family in _BANNED_PHASE_8:
            continue
        try:
            work_meters(template_id)
        except ValueError:
            continue
        pool.append(template_id)
    pool.sort()
    return pool


def _kept_weights(original: list[str], chosen: list[str], weighted, menu) -> set[str]:
    still = set(chosen)
    kept = set()
    for template_id in original:
        stimulus = _stimulus(template_id, menu)
        if template_id in still and stimulus in weighted:
            kept.add(stimulus)
    return kept


def _order_quality(ids: list[str], menu) -> list[str]:
    """Heavier capacity on Tuesday. Meters, then the id, break a tie."""
    weights = _capacity_weights()

    def key(template_id: str) -> tuple:
        stimulus = _stimulus(template_id, menu)
        return (-weights[stimulus], -work_meters(template_id), template_id)

    return sorted(ids, key=key)


def _hard_distance_choice(quality, phase, menu, cap: int, prev_quality) -> list[str] | None:
    """Longest quality set whose anaerobic meters stay at or under `cap`.

    A set that includes a primary family is preferred when one fits. Otherwise
    a set drawn from the phase's primary and secondary families is preferred.
    The rest of the described menu fills the allowed rise until a phase
    template fits. A primary session is kept ahead of secondary work.
    """
    pool = _hard_pool(phase, menu)
    count = len(quality)
    if count == 0 or cap < 0:
        return None
    groups: list[tuple[str, ...]] = []
    if count == 1:
        for template_id in pool:
            if _hard_meters([template_id], menu) <= cap:
                groups.append((template_id,))
    else:
        for index, left in enumerate(pool):
            for right in pool[index + 1 :]:
                if not _pair_ok([left, right]):
                    continue
                if _hard_meters([left, right], menu) <= cap:
                    groups.append((left, right))
    if not groups:
        return None
    primary = _PRIMARY[phase]
    allowed = primary | _SECONDARY[phase]

    def in_families(group: tuple[str, ...], families: set[str]) -> bool:
        return all(_family(template_id, menu) in families for template_id in group)

    def has_primary(group: tuple[str, ...]) -> bool:
        return any(_family(template_id, menu) in primary for template_id in group)

    primary_groups = [group for group in groups if has_primary(group)]
    family_groups = [group for group in groups if in_families(group, allowed)]
    use = primary_groups or family_groups or groups
    weights = _capacity_weights()
    previous_ids = set(prev_quality or [])
    previous_families = {_family(template_id, menu) for template_id in previous_ids}

    def score(group: tuple[str, ...]) -> tuple:
        families = {_family(template_id, menu) for template_id in group}
        # Bring in a primary stimulus the last week did not run, once it fits.
        # Then fill the anaerobic meter cap. Threshold and aerobic-power
        # meters do not buy a longer pair. Weight breaks the rest.
        new_primary = len((families & primary) - previous_families)
        meters = _hard_meters(group, menu)
        weight = sum(weights[_stimulus(template_id, menu)] for template_id in group)
        overlap = sum(1 for template_id in group if template_id in previous_ids)
        return (new_primary, meters, weight, overlap, tuple(sorted(group)))

    return list(max(use, key=score))


def _limit_hard_distance(
    quality,
    phase,
    menu,
    prev_hard_m,
    prev_quality,
    reserved_m: int = 0,
):
    """Shorten quality work when anaerobic hard meters would rise past the cap.

    `reserved_m` stays on the week (the race). The flag is true when the
    quality ids changed. The caller still has to pass the 10% total.
    """
    quality = list(quality)
    total = _hard_meters(quality, menu) + reserved_m
    if _hard_distance_fits(total, prev_hard_m):
        return quality, False
    if prev_hard_m is None or prev_hard_m == 0:
        return quality, False
    cap = _hard_distance_ceiling(prev_hard_m) - reserved_m
    chosen = _hard_distance_choice(quality, phase, menu, cap, prev_quality)
    if chosen is None and prev_quality and len(prev_quality) == len(quality):
        if _hard_meters(prev_quality, menu) <= cap:
            chosen = list(prev_quality)
    if chosen is None or set(chosen) == set(quality):
        return quality, False
    return _order_quality(chosen, menu), True


def _fits(ids, prev_volume, prev_hard, menu, prev_hard_m=None) -> bool:
    """Total distance rises by at most 10%. Hard count and hard distance are separate.

    Total distance is every planned work meter. The hard-session count uses
    the same 10% test on the count alone. Hard distance rises by at most
    about 20%, or by 400 m from a low week, and that rise is refused when it
    would break the 10% total. A missing previous value skips that test.
    Week 1 can have a distance baseline and no hard-distance baseline.
    """
    if _over_distance(ids, prev_volume):
        return False
    if prev_hard is not None and _hard(ids, menu) * _RISE_DEN > prev_hard * _RISE_NUM:
        return False
    if not _hard_distance_fits(_hard_meters(ids, menu), prev_hard_m):
        return False
    return True


def _check(plan: dict, menu) -> None:
    if plan.get("ontology_version") not in _SEASON_VERSIONS:
        raise ValueError("ontology_version is not rio/v0.3")
    if "probability" in plan or "readiness_score" in plan:
        raise ValueError("season plan has a score")
    weeks = plan["season_length_weeks"]
    if isinstance(weeks, bool) or not isinstance(weeks, int) or weeks < 0:
        raise ValueError("season_length_weeks is not a whole number")
    start = _as_date(plan.get("start_date"), "start_date")
    raw_sessions = plan["sessions"]
    if not isinstance(raw_sessions, list):
        raise ValueError("sessions is not a list")
    sessions = _training_sessions(plan)
    seen_weeks: list[int] = []
    seen_dates: set[str] = set()
    by_week: dict[int, list[dict]] = {}
    for session in sessions:
        if tuple(session) != _SESSION_FIELDS:
            raise ValueError("session fields are not the season fields")
        if "probability" in session or "readiness_score" in session:
            raise ValueError("session has a score")
        number = session["week_number"]
        if isinstance(number, bool) or not isinstance(number, int):
            raise ValueError("week_number is not a whole number")
        template_id = session["template_id"]
        if template_id not in menu:
            raise ValueError(f"{template_id} is not in the frozen menu")
        if session["day_of_week"] not in _WEEK_DAYS:
            raise ValueError(f"week {number} day is not Sunday–Saturday")
        text = session["date"]
        if not isinstance(text, str) or _ISO_DAY.fullmatch(text) is None:
            raise ValueError("session date is not YYYY-MM-DD")
        if text in seen_dates:
            raise ValueError("a session date is repeated")
        seen_dates.add(text)
        parsed = date.fromisoformat(text)
        expected_day = _session_day(start, number, session["day_of_week"])
        if parsed != expected_day or parsed < start:
            raise ValueError(
                f"week {number} {session['day_of_week']} is not {expected_day.isoformat()}"
            )
        phase_codes = [
            code for code in session["reason_codes"] if _PHASE_CODE.fullmatch(code)
        ]
        if len(phase_codes) == 1 and not _allowed(
            template_id, int(phase_codes[0][-1]), session["reason_codes"]
        ):
            raise ValueError(
                f"week {number} uses {template_id}, which that phase does not list"
            )
        if not session["reason_codes"]:
            raise ValueError(f"{template_id} has no reason codes")
        unknown = [
            code for code in session["reason_codes"] if code not in _REASON_ORDER
        ]
        if unknown:
            raise ValueError(f"unknown reason codes: {unknown}")
        outcome = session["target_outcome"]
        if not isinstance(outcome, str) or not outcome.startswith("Hit:"):
            raise ValueError(f"{template_id} has no target outcome")
        if number not in by_week:
            seen_weeks.append(number)
            by_week[number] = []
        by_week[number].append(session)
    expected_weeks = list(range(1, weeks + 1))
    if seen_weeks != expected_weeks:
        # Week 1 can disappear when every session day is before start_date.
        opener_cut = (
            weeks >= 2
            and seen_weeks == expected_weeks[1:]
            and start > _sunday_on_or_before(start)
        )
        if not opener_cut:
            raise ValueError("weeks are not 1..season_length_weeks in order")
    previous_volume = None
    previous_hard = None
    previous_hard_m = None
    anchor_work = None
    anchor_long = None
    saw_training_fragment = False
    rung = _coerce_start_rung(plan.get("long_run_start_m") if isinstance(plan, dict) else None)
    for number in range(1, weeks + 1):
        if number not in by_week:
            continue
        rows = by_week[number]
        ids = [row["template_id"] for row in rows]
        days = [row["day_of_week"] for row in rows]
        if len(days) != len(set(days)):
            raise ValueError(f"week {number} repeats a day")
        phase = _one_phase(rows, number)
        # Easy runs may repeat. aer_5000 already does. A taper may also repeat
        # aer_4000 when more than one easy day is at the floor.
        non_recovery = [
            template_id
            for template_id in ids
            if template_id != _RECOVERY_ID and not (phase == 8 and template_id.startswith("aer_"))
        ]
        if len(non_recovery) != len(set(non_recovery)):
            raise ValueError(f"week {number} repeats a template")
        if _RACE_SHARPEN in ids and _RACE_SE in ids:
            raise ValueError(f"week {number} pairs rr_400 with se_400")
        _check_shape(number, rows, phase, menu, start)
        fragment = _opener_fragment(number, phase, rows, start)
        # A cut week 1 is not the full baseline. Later full training weeks
        # replace it. When week 1 is the only training week, the full baseline
        # was not emitted, so the meter check waits for a full week.
        if phase == 8 and not fragment and not (anchor_work is None and saw_training_fragment):
            _check_taper_cut(number, rows, menu, anchor_work, anchor_long, rung)
        volume = _work(ids)
        hard = _hard(ids, menu)
        hard_m = _hard_meters(ids, menu)
        if previous_volume is not None:
            if volume * _RISE_DEN > previous_volume * _RISE_NUM:
                raise ValueError(
                    f"week {number} total distance {volume} rises more than 10% from {previous_volume}"
                )
            if hard * _RISE_DEN > previous_hard * _RISE_NUM:
                raise ValueError(
                    f"week {number} hard load {hard} rises more than 10% from {previous_hard}"
                )
            if not _hard_distance_fits(hard_m, previous_hard_m):
                raise ValueError(
                    f"week {number} hard distance {hard_m} rises more than about 20% from {previous_hard_m}"
                )
        # The cap already bounded this week against the full opener. The days
        # before start_date are not a smaller training week.
        if fragment:
            if phase < 8:
                saw_training_fragment = True
            continue
        if phase < 8:
            anchor_work = _work(ids)
            long_id = _long_in(ids)
            if long_id is not None:
                anchor_long = work_meters(long_id)
        previous_volume = volume
        previous_hard = hard
        previous_hard_m = hard_m
    goal_text = plan.get("goal_date")
    if not isinstance(goal_text, str) or not goal_text.strip():
        return
    goal_day = _as_date(goal_text, "goal_date")
    if goal_day < start:
        raise ValueError("goal_date is before start_date")
    races = [session for session in sessions if session["template_id"] == "rr_800_r0_x1"]
    if len(races) != 1:
        raise ValueError("the season does not have one race")
    race = races[0]
    if race["date"] != goal_day.isoformat() or race["day_of_week"] != _weekday_name(goal_day):
        raise ValueError("the race is not on the goal date")
    if "race_on_goal_date" not in race["reason_codes"]:
        raise ValueError("the race does not name the goal date")
    for session in sessions:
        if date.fromisoformat(session["date"]) > goal_day:
            raise ValueError("a session is after the goal date")


def _check_taper_cut(number, rows, menu, anchor_work, anchor_long, start_rung: int) -> None:
    """The taper week is the volume rule's week, or one aerobic rung easier."""
    by_day = {row["day_of_week"]: row["template_id"] for row in rows}
    ids = [row["template_id"] for row in rows]
    race_week = any(template_id == "rr_800_r0_x1" for template_id in ids)
    if anchor_work is None:
        baseline, ceiling = _synthetic_taper_baseline(menu, start_rung)
    else:
        baseline = anchor_work
        ceiling = anchor_long if anchor_long is not None else start_rung
    # Quality meters are the ones the week was built with. A goal date can
    # remove Tuesday after the race is seated, so the emitted rows are not
    # the whole quality set.
    quality, _weighted = _natural_ids(
        {"phase": 8, "index": 0, "count": 1, "last": race_week},
        menu,
    )
    planned = plan_taper_volume(
        fixed_meters=_work(quality),
        easy_count=len(_EASY_DAYS),
        weekend_ceiling=None if race_week else ceiling,
        baseline=baseline,
        race_week=race_week,
    )
    # Days on or after the goal date are gone. Compare the easy runs and the
    # short weekend run that are still on the calendar, in weekday order.
    got: list[int] = []
    want: list[int] = []
    for index, day in enumerate(_EASY_DAYS):
        template_id = by_day.get(day)
        if not isinstance(template_id, str) or not template_id.startswith("aer_"):
            continue
        got.append(work_meters(template_id))
        want.append(planned["easy_meters"][index])
    saturday = by_day.get(_LONG_DAY)
    if isinstance(saturday, str) and _family(saturday, menu) == "aerobic":
        if planned["weekend_meters"] is None:
            raise ValueError(f"week {number} taper kept a weekend run in race week")
        got.append(work_meters(saturday))
        want.append(planned["weekend_meters"])
    elif planned["weekend_meters"] is not None and saturday is None:
        race_day = next(
            (row["day_of_week"] for row in rows if row["template_id"] == "rr_800_r0_x1"),
            None,
        )
        goal_cut = (
            race_day is not None
            and _WEEK_DAYS.index(race_day) < _WEEK_DAYS.index(_LONG_DAY)
        )
        if not goal_cut:
            raise ValueError(f"week {number} taper dropped the short weekend run")
    extra = any("extra_easy_week" in row["reason_codes"] for row in rows)
    if got == want or (extra and _taper_one_rung_easier(got, None, {"easy_meters": want, "weekend_meters": None})):
        return
    raise ValueError(f"week {number} taper volume is not the {planned['keep_percent']}% keep")


def _taper_meters_match(easy: list[int], weekend: int | None, planned: dict) -> bool:
    return easy == planned["easy_meters"] and weekend == planned["weekend_meters"]


def _taper_one_rung_easier(easy: list[int], weekend: int | None, planned: dict) -> bool:
    """Exactly one aerobic run is one rung under the taper rule."""
    actual = list(easy) + ([] if weekend is None else [weekend])
    expect = list(planned["easy_meters"]) + (
        [] if planned["weekend_meters"] is None else [planned["weekend_meters"]]
    )
    if len(actual) != len(expect):
        return False
    diffs = 0
    for got, want in zip(actual, expect):
        if got == want:
            continue
        if got == _lower_aerobic(want) and got != want:
            diffs += 1
            continue
        return False
    return diffs == 1


def _is_week_tail(days: list[str], expected: list[str]) -> bool:
    """True when `days` is `expected` with a Sunday-side prefix removed."""
    if len(days) > len(expected):
        return False
    if not days:
        return True
    return expected[-len(days) :] == days


def _tail_matches_start(
    number: int,
    days: list[str],
    expected: list[str],
    start: date,
) -> bool:
    if number != 1 or not _is_week_tail(days, expected):
        return False
    sunday = _sunday_on_or_before(start)
    kept = set(days)
    for day in expected:
        day_date = sunday + timedelta(days=_WEEK_DAYS.index(day))
        before = day_date < start
        if before and day in kept:
            return False
        if not before and day not in kept:
            return False
    return True


def _opener_fragment(number: int, phase: int, rows: list[dict], start: date) -> bool:
    """True when week 1 omits session days that fell before start_date.

    The 10% cap was applied to the full Sunday–Saturday week. The days
    before start_date are not a smaller training week, including a taper
    that still has a session on the start date itself.
    """
    if number != 1 or start <= _sunday_on_or_before(start):
        return False
    if phase < 8:
        days = [row["day_of_week"] for row in rows]
        return days != list(_STANDARD_DAYS)
    return True


def _moved_quality_ok(number: int, rows: list[dict], phase: int, menu, start: date) -> bool:
    """A missed quality day may sit on the week's empty day.

    Exactly one session carries missed_moved. It leaves one quality day
    and lands on a day the six-day week does not already use. Easy days
    stay easy. Saturday stays the long run. The other quality day stays.
    """
    if phase >= 8:
        return False
    moved = [
        row
        for row in rows
        if isinstance(row.get("reason_codes"), list) and "missed_moved" in row["reason_codes"]
    ]
    if len(moved) != 1:
        return False
    landing = moved[0]
    land_day = landing.get("day_of_week")
    if land_day not in _WEEK_DAYS or land_day in _STANDARD_DAYS:
        return False
    days = [row["day_of_week"] for row in rows]
    if len(days) != len(set(days)):
        return False
    by_day = {row["day_of_week"]: row for row in rows}
    if _LONG_DAY not in by_day or by_day[_LONG_DAY]["template_id"] not in _LONG_RUNS:
        return False
    for day in _EASY_DAYS:
        if day not in by_day:
            continue
        if by_day[day]["template_id"] != _RECOVERY_ID:
            return False
    missing = [day for day in _QUALITY_DAYS if day not in by_day]
    if len(missing) != 1:
        return False
    kept = next(day for day in _QUALITY_DAYS if day in by_day)
    kept_id = by_day[kept]["template_id"]
    land_id = landing.get("template_id")
    if not isinstance(land_id, str) or not isinstance(kept_id, str):
        return False
    if smaller_race_meters(land_id) is not None or smaller_race_meters(kept_id) is not None:
        return False
    if land_id == _RACE_DAY or kept_id == _RACE_DAY:
        return False
    codes = landing.get("reason_codes")
    if isinstance(codes, list) and SMALLER_RACE in codes:
        return False
    if _family(kept_id, menu) == "aerobic" or kept_id in _LONG_RUNS:
        return False
    if _family(land_id, menu) == "aerobic" or land_id in _LONG_RUNS:
        return False
    expected = [day for day in _STANDARD_DAYS if day != missing[0]]
    expected.append(land_day)
    expected.sort(key=_WEEK_DAYS.index)
    if days == expected:
        return True
    return _tail_matches_start(number, days, expected, start)


def _check_shape(number: int, rows: list[dict], phase: int, menu, start: date) -> None:
    """Phases 1–7 are the six-day week. Phase 8 keeps easy days.

    The non-final taper week also keeps a short weekend run. The race is
    built on Saturday, then seated on the goal date, and days after that
    date are left out. Week 1 may keep only the days on or after start_date.
    Quality templates stay on the phase 8 menu, so their intensity stays.
    """
    ids = [row["template_id"] for row in rows]
    days = [row["day_of_week"] for row in rows]
    if phase == 8:
        by_day = {row["day_of_week"]: row for row in rows}
        races = [row for row in rows if row["template_id"] == "rr_800_r0_x1"]
        for row in rows:
            template_id = row["template_id"]
            if _family(template_id, menu) in _BANNED_PHASE_8:
                raise ValueError(f"week {number} has hard work in the taper")
            if "taper_volume" not in row["reason_codes"]:
                raise ValueError(f"week {number} taper session has no taper volume")
            if _family(template_id, menu) == "aerobic":
                if work_meters(template_id) not in taper_aerobic_meters():
                    raise ValueError(f"week {number} taper run is not a menu distance")
                continue
            if template_id not in _PHASE_MENU[8]:
                raise ValueError(f"week {number} leaves the phase 8 menu")
        if races:
            race_day = races[0]["day_of_week"]
            race_index = _WEEK_DAYS.index(race_day)
            built = ["Sunday", "Monday", "Tuesday", "Wednesday", "Saturday"]
            expected = [day for day in built if _WEEK_DAYS.index(day) < race_index]
            expected.append(race_day)
            expected.sort(key=_WEEK_DAYS.index)
        else:
            expected = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Saturday"]
        if days != expected and not _tail_matches_start(number, days, expected, start):
            raise ValueError(f"week {number} taper days are {days}")
        for day in _EASY_DAYS:
            if day not in by_day or by_day[day]["template_id"] == "rr_800_r0_x1":
                continue
            if _family(by_day[day]["template_id"], menu) != "aerobic":
                raise ValueError(f"week {number} taper dropped the easy day")
        saturday = by_day.get(_LONG_DAY)
        if saturday is None:
            goal_before_saturday = bool(races) and _WEEK_DAYS.index(races[0]["day_of_week"]) < _WEEK_DAYS.index(
                _LONG_DAY
            )
            if goal_before_saturday or number == 1:
                return
            raise ValueError(f"week {number} taper dropped the weekend run")
        if races and saturday["template_id"] == "rr_800_r0_x1":
            return
        if _family(saturday["template_id"], menu) != "aerobic":
            raise ValueError(f"week {number} taper dropped the short weekend run")
        return
    expected = list(_STANDARD_DAYS)
    if days != expected and not _tail_matches_start(number, days, expected, start):
        if _moved_quality_ok(number, rows, phase, menu, start):
            return
        raise ValueError(f"week {number} days are {days}")
    by_day = {row["day_of_week"]: row["template_id"] for row in rows}
    for day in _EASY_DAYS:
        if day not in by_day:
            if number == 1 and days != expected:
                continue
            raise ValueError(f"week {number} {day} is not the easy 5 km")
        if by_day[day] != _RECOVERY_ID:
            raise ValueError(f"week {number} {day} is not the easy 5 km")
    if by_day.get(_LONG_DAY) not in _LONG_RUNS:
        raise ValueError(f"week {number} Saturday is not the long run")
    for day in _QUALITY_DAYS:
        if day not in by_day:
            if number == 1 and days != expected:
                continue
            raise ValueError(f"week {number} {day} is not a quality session")
        template_id = by_day[day]
        if template_id in _LONG_RUNS or _family(template_id, menu) == "aerobic":
            raise ValueError(f"week {number} {day} is not a quality session")


def _check_phases(plan: dict, phases: list[int]) -> None:
    for session in plan["sessions"]:
        phase = _one_phase([session], session["week_number"])
        expected = phases[session["week_number"] - 1]
        if phase != expected:
            # A lower phase is the week that fit the total-distance cap.
            held = phase < expected and "weekly_distance_cap" in session["reason_codes"]
            if not held:
                raise ValueError(
                    f"week {session['week_number']} is phase {phase}, expected {expected}"
                )


def _one_phase(rows: list[dict], number: int) -> int:
    found = []
    # A kept day can still name the phase it was written in. The week phase
    # is the phase on the days adapt was allowed to rebuild.
    active = [row for row in rows if not _session_held(row)] or list(rows)
    for row in active:
        for code in row["reason_codes"]:
            match = _PHASE_CODE.fullmatch(code)
            if match:
                found.append(int(match.group(1)))
    if len(set(found)) != 1:
        raise ValueError(f"week {number} does not have one phase")
    return found[0]


def _phases_from(plan: dict) -> list[int]:
    phases = []
    for number in range(1, plan["season_length_weeks"] + 1):
        rows = [
            session
            for session in plan["sessions"]
            if session["week_number"] == number
        ]
        if rows:
            phases.append(_one_phase(rows, number))
        else:
            phases.append(0)
    for index, phase in enumerate(phases):
        if phase != 0:
            continue
        # A whole opener can fall before start_date only in a taper week.
        if index != 0 or len(phases) < 2 or phases[1] != 8:
            raise ValueError(f"week {index + 1} has no sessions")
        phases[index] = 8
    return phases


def _weeks_of(plan: dict) -> list[list[str]]:
    """Template ids by week. A smaller race contributes the workout it replaced."""
    under = _replaced_templates(plan)
    weeks = []
    for number in range(1, plan["season_length_weeks"] + 1):
        weeks.append(
            [
                under.get(session["date"], session["template_id"])
                for session in plan["sessions"]
                if session["week_number"] == number
            ]
        )
    return weeks


def _goal_from(plan: dict) -> str:
    for session in plan["sessions"]:
        match = _GOAL_IN_TEXT.search(session["target_outcome"])
        if match:
            return match.group(1)
    raise ValueError("plan is missing the goal time")


def _judgment(outcome) -> str:
    if isinstance(outcome, (list, tuple)):
        if not outcome:
            raise ValueError("outcome is empty")
        labels = [_one_judgment(item) for item in outcome]
        if "not_hitting" in labels:
            return "not_hitting"
        if "smashing" in labels:
            return "smashing"
        return "on_track"
    return _one_judgment(outcome)


def _one_judgment(outcome) -> str:
    if not isinstance(outcome, str):
        raise ValueError("outcome is not on_track, not_hitting, or smashing")
    text = outcome.strip().lower().replace(" ", "_").replace("-", "_")
    if text not in ("on_track", "not_hitting", "smashing"):
        raise ValueError("outcome is not on_track, not_hitting, or smashing")
    return text


def _expand(lengths: list[int]) -> list[int]:
    phases: list[int] = []
    for phase, count in enumerate(lengths, start=1):
        phases.extend([phase] * count)
    return phases


def _slots(phases: list[int]) -> list[dict]:
    totals = [0, 0, 0, 0, 0, 0, 0, 0, 0]
    for phase in phases:
        totals[phase] += 1
    counts = [0, 0, 0, 0, 0, 0, 0, 0, 0]
    slots = []
    last = len(phases) - 1
    for index, phase in enumerate(phases):
        slots.append(
            {
                "phase": phase,
                "index": counts[phase],
                "count": totals[phase],
                "last": index == last,
            }
        )
        counts[phase] += 1
    return slots


_CHECKLIST_SCORE = ("score", "probability", "readiness", "readiness_score")


def _checklist_scored(value: object) -> bool:
    """True when a checklist carries a score. Strings are not scanned."""
    if isinstance(value, dict):
        if any(key in value for key in _CHECKLIST_SCORE):
            return True
        return any(_checklist_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_checklist_scored(item) for item in value)
    return False


def smaller_race_meters(template_id: object) -> int | None:
    """Meters of a smaller-race id, from 1 through 799. The 800 is the goal race."""
    if not isinstance(template_id, str):
        return None
    match = _SMALLER_TEMPLATE.fullmatch(template_id)
    if match is None:
        return None
    meters = int(match.group(1))
    if meters <= 0 or meters >= 800:
        return None
    return meters


def smaller_race_outcome(meters: int) -> str:
    """The hit line on the day a smaller race replaces."""
    return f"Hit: race {meters} m."


def smaller_race_session(source: dict, meters: int) -> dict:
    """The one session a smaller race writes. Phase stays. The workout does not."""
    codes = [code for code in source["reason_codes"] if _PHASE_CODE.fullmatch(code)]
    codes.append(SMALLER_RACE)
    return {
        "week_number": source["week_number"],
        "day_of_week": source["day_of_week"],
        "date": source["date"],
        "template_id": f"rr_{meters}_r0_x1",
        "reason_codes": _ordered(codes),
        "target_outcome": smaller_race_outcome(meters),
    }


def copy_session(session: dict) -> dict:
    """The six season fields, in order. A new reason-code list."""
    if tuple(session) != _SESSION_FIELDS:
        raise ValueError("session fields are not the season fields")
    return {
        "week_number": session["week_number"],
        "day_of_week": session["day_of_week"],
        "date": session["date"],
        "template_id": session["template_id"],
        "reason_codes": list(session["reason_codes"]),
        "target_outcome": session["target_outcome"],
    }


def check_season(plan: dict) -> None:
    """Raise ValueError when the plan is not a season. The caller's plan is not edited."""
    _check(plan, _menu())


def _race_scored(value: object) -> bool:
    """True when a race row carries a score. Strings are not scanned."""
    if isinstance(value, dict):
        if any(key in value for key in _RACE_SCORE):
            return True
        return any(_race_scored(item) for item in value.values())
    if isinstance(value, list):
        return any(_race_scored(item) for item in value)
    return False


def _copy_race_row(item: object) -> dict | None:
    """One stored race, or None when the row is not a smaller race."""
    if not isinstance(item, dict) or _race_scored(item):
        return None
    allowed = {"id", "date", "meters", "displaced", "name", "coach_event_id"}
    if set(item) - allowed:
        return None
    race_id = item.get("id")
    day = item.get("date")
    meters = item.get("meters")
    displaced = item.get("displaced")
    if not isinstance(race_id, str) or not race_id.strip() or race_id != race_id.strip() or len(race_id) > 40:
        return None
    if not isinstance(day, str) or _ISO_DAY.fullmatch(day) is None:
        return None
    if isinstance(meters, bool) or not isinstance(meters, int) or not 1 <= meters < 800:
        return None
    if not isinstance(displaced, dict):
        return None
    try:
        held = copy_session(displaced)
    except (KeyError, TypeError, ValueError):
        return None
    if held["date"] != day:
        return None
    row = {
        "id": race_id,
        "date": day,
        "meters": meters,
        "displaced": held,
    }
    name = item.get("name")
    if "name" in item:
        if not isinstance(name, str):
            return None
        text = name.strip()
        if not text or text != name or len(text) > 40:
            return None
        row["name"] = text
    coach_id = item.get("coach_event_id")
    if "coach_event_id" in item:
        if (
            not isinstance(coach_id, str)
            or not coach_id.strip()
            or coach_id != coach_id.strip()
            or len(coach_id) > 80
        ):
            return None
        row["coach_event_id"] = coach_id
    return row


def _copy_race_rows(raw: object) -> list[dict] | None:
    """None when `races` is missing. An empty list when it is empty or scored."""
    if raw is None:
        return None
    if not isinstance(raw, list) or _race_scored(raw):
        return [] if isinstance(raw, list) else None
    found: list[dict] = []
    seen_ids: set[str] = set()
    seen_dates: set[str] = set()
    for item in raw:
        row = _copy_race_row(item)
        if row is None or row["id"] in seen_ids or row["date"] in seen_dates:
            return None
        seen_ids.add(row["id"])
        seen_dates.add(row["date"])
        found.append(row)
    return found


def _session_is_smaller(session: dict, meters: object) -> bool:
    """True when this session is the race row's day, and nothing else."""
    if isinstance(meters, bool) or not isinstance(meters, int):
        return False
    if session.get("template_id") != f"rr_{meters}_r0_x1":
        return False
    codes = session.get("reason_codes")
    if not isinstance(codes, list) or SMALLER_RACE not in codes:
        return False
    return session.get("target_outcome") == smaller_race_outcome(meters)


def _replaced_templates(plan: dict) -> dict[str, str]:
    """Date to the template the smaller race replaced. An empty map when there is none."""
    found: dict[str, str] = {}
    raw = plan.get("races") if isinstance(plan, dict) else None
    if not isinstance(raw, list):
        return found
    for item in raw:
        if not isinstance(item, dict):
            continue
        day = item.get("date")
        displaced = item.get("displaced")
        if not isinstance(day, str) or not isinstance(displaced, dict):
            continue
        template_id = displaced.get("template_id")
        if isinstance(template_id, str) and template_id:
            found[day] = template_id
    return found


def _training_sessions(plan: dict) -> list[dict]:
    """Sessions the season rules measure. A smaller race measures the day it replaced."""
    raw = plan.get("races", None)
    sessions = plan["sessions"]
    if raw is None:
        for session in sessions:
            if not isinstance(session, dict):
                continue
            codes = session.get("reason_codes")
            marked = isinstance(codes, list) and SMALLER_RACE in codes
            if marked or smaller_race_meters(session.get("template_id")) is not None:
                raise ValueError("a smaller race is not on the plan")
        return sessions
    rows = _copy_race_rows(raw)
    if rows is None:
        raise ValueError("races is not a list")
    by_date = {row["date"]: row for row in rows}
    training: list[dict] = []
    seen: set[str] = set()
    for session in sessions:
        if not isinstance(session, dict):
            training.append(session)
            continue
        row = by_date.get(session.get("date"))
        if row is None:
            codes = session.get("reason_codes")
            marked = isinstance(codes, list) and SMALLER_RACE in codes
            if marked or smaller_race_meters(session.get("template_id")) is not None:
                raise ValueError("a smaller race is not on the plan")
            training.append(session)
            continue
        if tuple(session) != _SESSION_FIELDS:
            raise ValueError("session fields are not the season fields")
        if not _session_is_smaller(session, row["meters"]):
            raise ValueError("a smaller race does not replace its day")
        displaced = row["displaced"]
        if displaced["day_of_week"] != session["day_of_week"] or displaced["week_number"] != session["week_number"]:
            raise ValueError("a smaller race does not replace its day")
        seen.add(session["date"])
        training.append(displaced)
    if seen != set(by_date):
        raise ValueError("a smaller race is not on a plan day")
    return training


def _restore_races(plan: dict, only: set[str] | None = None) -> None:
    """Put the replaced workout back on each selected race day."""
    raw = plan.get("races")
    if not isinstance(raw, list):
        return
    by_date: dict[str, dict] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        if only is not None and item.get("id") not in only:
            continue
        day = item.get("date")
        displaced = item.get("displaced")
        if isinstance(day, str) and isinstance(displaced, dict):
            by_date[day] = displaced
    if not by_date:
        return
    sessions = []
    for session in plan.get("sessions") or []:
        if not isinstance(session, dict) or session.get("date") not in by_date:
            sessions.append(session)
            continue
        codes = session.get("reason_codes")
        marked = isinstance(codes, list) and SMALLER_RACE in codes
        if not marked and smaller_race_meters(session.get("template_id")) is None:
            sessions.append(session)
            continue
        try:
            sessions.append(copy_session(by_date[session["date"]]))
        except (KeyError, TypeError, ValueError):
            sessions.append(session)
    plan["sessions"] = sessions


def _reseat_races(plan: dict) -> None:
    """Put each smaller race back on its day. A rebuilt workout becomes the day underneath."""
    rows = plan.get("races")
    if not isinstance(rows, list) or not rows:
        return
    by_date = {row["date"]: row for row in rows if isinstance(row, dict) and isinstance(row.get("date"), str)}
    sessions = []
    for session in plan.get("sessions") or []:
        if not isinstance(session, dict):
            sessions.append(session)
            continue
        row = by_date.get(session.get("date"))
        if row is None:
            sessions.append(session)
            continue
        meters = row.get("meters")
        if _session_is_smaller(session, meters):
            sessions.append(session)
            continue
        try:
            row["displaced"] = copy_session(session)
            sessions.append(smaller_race_session(session, meters))
        except (KeyError, TypeError, ValueError):
            sessions.append(session)
    plan["sessions"] = sessions


def keep_races(source: dict, updated: dict) -> None:
    """Copy `races` onto a rebuilt plan and put each smaller race back on its day.

    The caller's plan is not edited. A missing list clears races on the rebuild
    and restores those days. When the rebuild already seated the same race, its
    replaced workout stays, so a slide keeps the race on top of the new week.
    """
    if not isinstance(updated, dict) or not isinstance(source, dict):
        return
    incoming = _copy_race_rows(source.get("races"))
    if not incoming:
        _restore_races(updated)
        updated.pop("races", None)
        return
    current_rows = _copy_race_rows(updated.get("races")) or []
    current = {row["id"]: row for row in current_rows}
    restore_ids = set()
    for row in current_rows:
        kept = next((item for item in incoming if item["id"] == row["id"]), None)
        if kept is None or kept["date"] != row["date"]:
            restore_ids.add(row["id"])
    if restore_ids:
        _restore_races(updated, restore_ids)
    merged = []
    for row in incoming:
        prior = current.get(row["id"])
        if prior is not None and prior["date"] == row["date"] and prior["meters"] == row["meters"]:
            row["displaced"] = prior["displaced"]
        merged.append(row)
    merged.sort(key=lambda row: (row["date"], row["id"]))
    updated["races"] = merged
    _reseat_races(updated)


def _prefer_race_over_lock(original: list, updated: dict, week_number: int) -> None:
    """A coach lock and a smaller race in the rebuilt week leave the race.

    The lock code stays on that session. The hold reason is adapt_race_day.
    Days outside the rebuilt week are left as they were.
    """
    if not isinstance(updated, dict):
        return
    sessions = updated.get("sessions")
    if not isinstance(sessions, list):
        return
    dates: set[str] = set()
    for session in original:
        if not isinstance(session, dict) or session.get("week_number") != week_number:
            continue
        codes = session.get("reason_codes")
        if not isinstance(codes, list) or LOCK_REASON not in codes or SMALLER_RACE not in codes:
            continue
        day = session.get("date")
        if isinstance(day, str):
            dates.add(day)
    if not dates:
        return
    for session in sessions:
        if not isinstance(session, dict) or session.get("date") not in dates:
            continue
        codes = [code for code in list(session.get("reason_codes") or []) if code != ADAPT_LOCKED_DAY]
        if LOCK_REASON not in codes:
            codes.append(LOCK_REASON)
        if ADAPT_RACE_DAY not in codes:
            codes.append(ADAPT_RACE_DAY)
        session["reason_codes"] = _ordered(codes)


def keep_race_checklist(source: dict, updated: dict) -> None:
    """Copy `race_checklist` onto a rebuilt plan. The caller's plan is not edited.

    A missing key is left off the rebuild. A score, probability, or readiness
    key is left off too. Ticks stay with the athlete when later weeks change.
    """
    if not isinstance(updated, dict) or not isinstance(source, dict):
        return
    raw = source.get("race_checklist")
    if not isinstance(raw, dict):
        return
    if _checklist_scored(raw):
        updated.pop("race_checklist", None)
        return
    updated["race_checklist"] = copy.deepcopy(raw)


def keep_calendar_facts(source: dict, updated: dict) -> None:
    """Copy calendar facts onto a rebuilt plan. The caller's plan is not edited.

    A missing key is left off the rebuild. A score, probability, or readiness
    key is left off too. The facts do not change a session.
    """
    if not isinstance(updated, dict) or not isinstance(source, dict):
        return
    raw = source.get("calendar_facts")
    if not isinstance(raw, list):
        return
    if _checklist_scored(raw):
        updated.pop("calendar_facts", None)
        return
    facts = _public_facts(raw)
    if facts:
        updated["calendar_facts"] = facts
    else:
        updated.pop("calendar_facts", None)


def _copy_plan(plan: dict) -> dict:
    if not isinstance(plan, dict):
        raise ValueError("plan is not a season")
    copied = {
        "ontology_version": plan.get("ontology_version"),
        "season_length_weeks": plan.get("season_length_weeks"),
        "start_date": plan.get("start_date"),
        "sessions": [
            {
                "week_number": session["week_number"],
                "day_of_week": session["day_of_week"],
                "date": session["date"],
                "template_id": session["template_id"],
                "reason_codes": list(session["reason_codes"]),
                "target_outcome": session["target_outcome"],
            }
            for session in plan["sessions"]
        ],
    }
    start = plan.get("long_run_start_m")
    if isinstance(start, int) and not isinstance(start, bool):
        copied["long_run_start_m"] = start
    if "weekly_km" in plan:
        copied["weekly_km"] = coerce_weekly_km(plan.get("weekly_km"))
    goal_text = plan.get("goal_date")
    if isinstance(goal_text, str) and goal_text.strip():
        copied["goal_date"] = goal_text.strip()
    repaired = plan.get("race_repaired_on")
    if isinstance(repaired, str) and repaired.strip():
        copied["race_repaired_on"] = repaired.strip()
    log = copy_adapt_log(plan)
    if log:
        copied["adapt_log"] = log
    keep_race_checklist(plan, copied)
    keep_replay_fields(plan, copied)
    keep_races(plan, copied)
    keep_calendar_facts(plan, copied)
    check = plan.get("quick_check")
    if isinstance(check, dict):
        copied["quick_check"] = {
            "date": check.get("date"),
            "answer": check.get("answer"),
            "template_id": check.get("template_id"),
            "from_template": check.get("from_template"),
        }
    return copied


def templates_for_phase_day(phase: int, weekday: str, *, race: bool = False) -> tuple[str, ...]:
    """Template ids the season may place on this phase and weekday.

    Tuesday and Thursday are the phase menu's quality ids. Sunday, Monday,
    and Wednesday are the easy run. Saturday is the long run, or a short
    aerobic run in the taper. The race day is only `rr_800_r0_x1`.
    prescribe() still decides which of these are legal that day.
    """
    if race:
        return (_RACE_DAY,)
    if isinstance(phase, bool) or not isinstance(phase, int) or not 1 <= phase <= 8:
        return ()
    if not isinstance(weekday, str):
        return ()
    if weekday in _QUALITY_DAYS:
        return tuple(
            template_id
            for template_id in _PHASE_MENU[phase]
            if template_id != _RACE_DAY and not template_id.startswith("aer_")
        )
    if weekday == _LONG_DAY:
        if phase == 8:
            return tuple(
                f"aer_{meters}_r0_x1"
                for meters in taper_aerobic_meters()
                if meters < _LONG_DEFAULT
            )
        return _LONG_RUNS
    if weekday in _EASY_DAYS or (phase == 8 and weekday == "Friday"):
        if phase == 8:
            return ("aer_4000_r0_x1", "aer_5000_r0_x1")
        if weekday in _EASY_DAYS:
            return (_RECOVERY_ID,)
    return ()


def target_outcome(template_id: str, goal: str) -> str:
    """The hit line for a template, including the pace rio already prints."""
    return _outcome(template_id, goal)


def typed_result_day(row: object) -> bool:
    """True when the athlete saved a time or a distance on this day.

    A Strava import is not a typed result, including one that filled the
    session boxes. An unconfirmed fill is that import. A watchless Done is
    not a typed result. A miss is not one. A week mark is not a day row,
    so it never reaches here.
    """
    if not isinstance(row, dict):
        return False
    if row.get("unconfirmed") is True:
        return False
    if row.get("completed") is True or row.get("missed") is True:
        return False
    if row.get("source") == "strava" or _strava_result(row):
        return False
    if _positive_number(row.get("numbers")):
        return True
    return _positive_number([row.get("distance")])


def typed_result_dates(actuals: object) -> list[str]:
    """ISO dates in `actuals` that are a typed result. Sorted."""
    if not isinstance(actuals, dict):
        return []
    found = []
    for key, row in actuals.items():
        if isinstance(key, str) and _ISO_DAY.fullmatch(key) and typed_result_day(row):
            found.append(key)
    return sorted(found)


def day_is_done(row: object, template_id: object = None) -> bool:
    """True when this template's day is finished.

    A watchless Done counts. A typed time or distance counts. A miss does
    not. A Strava import does not, including an unconfirmed fill. A row
    for a different template does not.
    """
    if not isinstance(row, dict):
        return False
    if template_id not in (None, "") and row.get("template_id") not in (None, "", template_id):
        return False
    if row.get("unconfirmed") is True:
        return False
    if row.get("source") == "strava" or _strava_result(row):
        return False
    if row.get("missed") is True and row.get("completed") is not True:
        return False
    if row.get("completed") is True:
        return True
    return typed_result_day(row)


def carry_session_locks(base: dict, live: dict) -> dict:
    """Copy locked sessions from `live` onto a new copy of `base`.

    Neither caller's dict is edited. A locked session is one that carries
    `coach_session_locked`. `rio_picks` and `coach_race_dates` come from
    `live` when it has them.
    """
    copied = _copy_plan(base)
    if not isinstance(live, dict):
        return copied
    locked: dict[str, dict] = {}
    sessions = live.get("sessions")
    if isinstance(sessions, list):
        for session in sessions:
            if not isinstance(session, dict):
                continue
            day = session.get("date")
            codes = session.get("reason_codes")
            if isinstance(day, str) and isinstance(codes, list) and LOCK_REASON in codes:
                locked[day] = session
    if locked:
        replaced = []
        for session in copied["sessions"]:
            prior = locked.get(session.get("date"))
            if prior is None:
                replaced.append(session)
                continue
            outcome = prior.get("target_outcome")
            codes = prior.get("reason_codes")
            template_id = prior.get("template_id")
            replaced.append(
                {
                    "week_number": session["week_number"],
                    "day_of_week": session["day_of_week"],
                    "date": session["date"],
                    "template_id": template_id if isinstance(template_id, str) and template_id else session["template_id"],
                    "reason_codes": list(codes) if isinstance(codes, list) else list(session["reason_codes"]),
                    "target_outcome": outcome if isinstance(outcome, str) and outcome else session["target_outcome"],
                }
            )
        copied["sessions"] = replaced
    _keep_coach_replay(live, copied)
    return copied


def _keep_coach_replay(source: dict, updated: dict) -> None:
    """Copy rio's saved pick, coach race dates, and locked sessions.

    The source is not edited. A rebuilt session that already carries
    `coach_session_locked` stays, so an adapt hold is not written twice.
    A replay that dropped the lock puts that session back.
    """
    if not isinstance(source, dict) or not isinstance(updated, dict):
        return
    picks = source.get("rio_picks")
    if isinstance(picks, dict):
        clean = {}
        for day, row in picks.items():
            if isinstance(day, str) and _ISO_DAY.fullmatch(day) and isinstance(row, dict):
                clean[day] = copy.deepcopy(row)
        if clean:
            updated["rio_picks"] = clean
    races = source.get("coach_race_dates")
    if isinstance(races, (list, tuple, set)):
        days = sorted({day for day in races if isinstance(day, str) and _ISO_DAY.fullmatch(day)})
        if days:
            updated["coach_race_dates"] = days
    sessions = source.get("sessions")
    fresh = updated.get("sessions")
    if not isinstance(sessions, list) or not isinstance(fresh, list):
        return
    locked: dict[str, dict] = {}
    for session in sessions:
        if not isinstance(session, dict):
            continue
        day = session.get("date")
        codes = session.get("reason_codes")
        if isinstance(day, str) and isinstance(codes, list) and LOCK_REASON in codes:
            locked[day] = session
    if not locked:
        return
    restored = []
    for session in fresh:
        if not isinstance(session, dict):
            restored.append(session)
            continue
        prior = locked.get(session.get("date"))
        codes = session.get("reason_codes")
        if prior is None or (isinstance(codes, list) and LOCK_REASON in codes):
            restored.append(session)
            continue
        prior_codes = prior.get("reason_codes")
        # A smaller race stays the race. The lock does not write the old workout back.
        if isinstance(prior_codes, list) and SMALLER_RACE in prior_codes:
            restored.append(session)
            continue
        prior_codes = list(prior_codes or [])
        if ADAPT_LOCKED_DAY not in prior_codes:
            prior_codes.append(ADAPT_LOCKED_DAY)
        template_id = prior.get("template_id")
        outcome = prior.get("target_outcome")
        restored.append(
            {
                "week_number": session.get("week_number"),
                "day_of_week": session.get("day_of_week"),
                "date": session.get("date"),
                "template_id": template_id if isinstance(template_id, str) and template_id else session.get("template_id"),
                "reason_codes": _ordered(prior_codes),
                "target_outcome": outcome if isinstance(outcome, str) and outcome.startswith("Hit:") else session.get("target_outcome"),
            }
        )
    updated["sessions"] = restored


def _keep_written_days(
    original: list[dict],
    fresh: list[dict],
    typed_dates: set[str],
    race_dates: set[str],
) -> list[dict]:
    """Put a locked, race, or typed-result day back onto the rebuilt week."""
    prior = {
        session["date"]: session
        for session in original
        if isinstance(session, dict) and isinstance(session.get("date"), str)
    }
    kept: list[dict] = []
    for session in fresh:
        source = prior.get(session.get("date"))
        reason = None if source is None else _hold_reason(source, race_dates, typed_dates)
        if source is None or reason is None:
            kept.append(session)
            continue
        kept.append(
            {
                "week_number": session["week_number"],
                "day_of_week": session["day_of_week"],
                "date": session["date"],
                "template_id": source["template_id"],
                "reason_codes": _ordered(list(source["reason_codes"]) + [reason]),
                "target_outcome": source["target_outcome"],
            }
        )
    return kept


def _hold_reason(session: dict, race_dates: set[str], typed_dates: set[str]) -> str | None:
    """Which of the three checks holds this day, if any.

    A race day wins, then a lock, then a typed result. A smaller race is
    put back after the rebuild, so this check leaves that day free.
    A race-readiness workout other than the race is not a race day.
    """
    codes = session.get("reason_codes")
    if isinstance(codes, list) and SMALLER_RACE in codes:
        return None
    day = session.get("date")
    if session.get("template_id") == _RACE_DAY or (isinstance(day, str) and day in race_dates):
        return ADAPT_RACE_DAY
    if isinstance(codes, list) and LOCK_REASON in codes:
        return ADAPT_LOCKED_DAY
    if isinstance(day, str) and day in typed_dates:
        return ADAPT_TYPED_RESULT
    return None


def _session_held(session: dict) -> bool:
    codes = session.get("reason_codes")
    if not isinstance(codes, list):
        return False
    return any(code in codes for code in _HOLD_REASONS)


def _date_set(value: object) -> set[str]:
    if isinstance(value, str):
        return {value} if _ISO_DAY.fullmatch(value) else set()
    if not isinstance(value, (list, tuple, set)):
        return set()
    return {day for day in value if isinstance(day, str) and _ISO_DAY.fullmatch(day)}


def _strava_result(row: dict) -> bool:
    if row.get("strava_id"):
        return True
    return any(key in row for key in _STRAVA_RESULT_KEYS)


def _positive_number(value: object) -> bool:
    if not isinstance(value, list):
        return False
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            continue
        if float(item) > 0:
            return True
    return False


def work_meters(template_id: str) -> int:
    """Work distance written in a frozen id: reps times the rep length."""
    match = _WORK.search(template_id)
    if match is None:
        raise ValueError(f"{template_id} has no work distance")
    return int(match.group(1)) * int(match.group(2))


def _work(ids) -> int:
    return sum(work_meters(template_id) for template_id in ids)


def _hard(ids, menu) -> int:
    return sum(1 for template_id in ids if _family(template_id, menu) != "aerobic")


def _family(template_id: str, menu) -> str:
    if template_id not in menu:
        raise ValueError(f"{template_id} is not in the frozen menu")
    return menu[template_id]["family"]


def _family_of(template_id: str) -> str:
    """Family prefix on the id, used before a menu lookup is needed."""
    prefix = template_id.split("_", 1)[0]
    names = {
        "aer": "aerobic",
        "mv": "max_velocity",
        "spd": "speed",
        "thr": "threshold",
        "ap": "aerobic_power",
        "se": "speed_endurance",
        "an": "anaerobic_capacity",
        "rr": "race_readiness",
    }
    if prefix not in names:
        raise ValueError(f"{template_id} is not in the frozen menu")
    return names[prefix]


def _ordered(codes: list[str]) -> list[str]:
    rank = {code: index for index, code in enumerate(_REASON_ORDER)}
    return sorted(set(codes), key=lambda code: rank[code])


def _menu() -> dict:
    menu = {template["id"]: template for template in load_menu()}
    for phase, templates in _PHASE_MENU.items():
        for template_id in templates:
            if template_id not in menu:
                raise ValueError(f"{template_id} is not in the frozen menu")
    for template_id in (*_LONG_RUNS, *_HOLDS, *_HARDER, *_HARDER.values()):
        if template_id not in menu:
            raise ValueError(f"{template_id} is not in the frozen menu")
    return menu


def _parse_time(value, name: str) -> str:
    """The 800 text Start wrote. `1:75` is refused. The range uses a plain sentence."""
    return require_800(value, invalid_message=f"{name} is not an 800 time").text


def _as_date(value, name: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1]
        if _ISO_DAY.fullmatch(text):
            try:
                return date.fromisoformat(text)
            except ValueError:
                raise ValueError(f"{name} is not a calendar date") from None
        if "T" in text:
            return datetime.fromisoformat(text).date()
    raise ValueError(f"{name} is not a calendar date")


if __name__ == "__main__":
    raise SystemExit(
        "Pass current_time, start_date, goal_time, and goal_date to show_season. "
        "This script does not fill in a season."
    )
