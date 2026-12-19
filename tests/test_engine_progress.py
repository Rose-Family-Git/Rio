# test_engine_progress.py — plan weeks, today's 800, anchor, nudge, hold.

"""Table-driven checks for the PA2 and N46 progress rules.

Times are synthetic. The caller's list is not reordered. No network.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.pace import scheduled_seconds
from engines.pace_config import get_pace_config
from engines.progress import (
    ANCHOR_WINDOW_DAYS,
    CEILING_PER_WEEK,
    FLAT_HOLD_DAYS,
    NO_WORKOUT_DAYS,
    ONTOLOGY_VERSION,
    RACE_ANCHOR_CAP,
    RACE_REANCHOR,
    REASON_ORDER,
    Effort,
    phase_7_week,
    phase_for_week,
    plan_week,
    progress,
    today_800,
)
from engines.season import sequence

START = date(2026, 4, 19)  # Sunday
GOAL_8 = START + timedelta(days=56)
MARK = "2:00.0"  # 120 s
GOAL_MARK = "1:50.0"  # 110 s
START_S = Decimal(120)
GOAL_S = Decimal(110)
KEYS = {
    "ontology_version",
    "plan_week",
    "phase",
    "phase_7_week",
    "today_800_seconds",
    "anchor_seconds",
    "pace_in_use_seconds",
    "anchor_on",
    "held_at_goal",
    "reason_codes",
}


def _day(offset: int) -> date:
    return START + timedelta(days=offset)


def _effort(offset: int, seconds, kind: str, source: str = "rio", meters: int = 800) -> Effort:
    return Effort(_day(offset), seconds, kind, source, meters)


def _at(
    offset: int,
    efforts=None,
    *,
    start: date = START,
    goal: date = GOAL_8,
    race_reanchor: bool = False,
    start_mark: str = MARK,
    goal_mark: str = GOAL_MARK,
) -> dict:
    return progress(
        start_mark=start_mark,
        goal_mark=goal_mark,
        start=start,
        goal_date=goal,
        on=_day(offset) if isinstance(offset, int) else offset,
        efforts=efforts,
        race_reanchor=race_reanchor,
    )


def _expect(found: dict, **expected) -> None:
    if set(found) != KEYS:
        raise AssertionError(sorted(set(found) ^ KEYS))
    if found["ontology_version"] != ONTOLOGY_VERSION:
        raise AssertionError(found["ontology_version"])
    for key in ("score", "probability", "readiness", "readiness_score"):
        if key in found:
            raise AssertionError(key)
    for code in found["reason_codes"]:
        if code not in REASON_ORDER:
            raise AssertionError(code)
    if found["reason_codes"] != sorted(found["reason_codes"], key=REASON_ORDER.index):
        raise AssertionError(found["reason_codes"])
    for key, value in expected.items():
        if found[key] != value:
            raise AssertionError(f"{key}: {found[key]!r} != {value!r}")


def test_constants_match_the_contract() -> None:
    """The window, the ceiling, and the hold are the pace file, not a second copy."""
    pace = get_pace_config()
    if ONTOLOGY_VERSION != pace.ontology_version:
        raise AssertionError(ONTOLOGY_VERSION)
    if CEILING_PER_WEEK != pace.ceiling_per_week:
        raise AssertionError(CEILING_PER_WEEK)
    if FLAT_HOLD_DAYS != pace.flat_hold_days or NO_WORKOUT_DAYS != pace.flat_hold_days:
        raise AssertionError((FLAT_HOLD_DAYS, NO_WORKOUT_DAYS))
    if ANCHOR_WINDOW_DAYS != pace.anchor["window_days"]:
        raise AssertionError(ANCHOR_WINDOW_DAYS)
    if RACE_REANCHOR is not False:
        raise AssertionError("race re-anchoring is on before NF-14")


def test_plan_week_counting() -> None:
    """Week 1 is the Sunday–Saturday week that contains the start date."""
    wednesday = date(2026, 4, 22)
    rows = (
        (START, START, 1),
        (START, _day(6), 1),
        (START, _day(7), 2),
        (START, _day(-1), 0),
        (wednesday, date(2026, 4, 19), 1),
        (wednesday, date(2026, 4, 18), 0),
        (wednesday, wednesday, 1),
        (wednesday, date(2026, 4, 26), 2),
    )
    for start, on, week in rows:
        found = plan_week(start, on)
        if found != week:
            raise AssertionError((start, on, found, week))
    long_goal = START + timedelta(days=47 * 7)
    plan = sequence(MARK, START, GOAL_MARK, long_goal)
    if plan["season_length_weeks"] != 48:
        raise AssertionError(plan["season_length_weeks"])
    seen = set()
    for session in plan["sessions"]:
        day = date.fromisoformat(session["date"])
        week = plan_week(START, day)
        if week != session["week_number"]:
            raise AssertionError((session["date"], week, session["week_number"]))
        phase = phase_for_week(START, long_goal, week)
        if f"phase_{phase}" not in session["reason_codes"]:
            raise AssertionError((session["date"], phase, session["reason_codes"]))
        seen.add(week)
    if seen != set(range(1, 49)):
        raise AssertionError(sorted(seen))
    partial = sequence(MARK, wednesday, GOAL_MARK, wednesday + timedelta(days=56))
    for session in partial["sessions"]:
        day = date.fromisoformat(session["date"])
        if plan_week(wednesday, day) != session["week_number"]:
            raise AssertionError((session["date"], session["week_number"]))
        phase = phase_for_week(wednesday, wednesday + timedelta(days=56), session["week_number"])
        if f"phase_{phase}" not in session["reason_codes"]:
            raise AssertionError(session["reason_codes"])


def test_today_800_reaches_the_goal_at_phase_7() -> None:
    """N46. Week 1 is the start point. Phase 7 opens on the goal and holds.

    The goal below is the Sunday nine plan weeks out. Phase 7 is still week 7.
    A straight line to the goal date is still short of the goal that Sunday.
    """
    if phase_7_week(START, GOAL_8) != 7:
        raise AssertionError(phase_7_week(START, GOAL_8))
    opening = _day(42)
    old = scheduled_seconds(START_S, GOAL_S, START, GOAL_8, opening)
    if old != Decimal("112.5"):
        raise AssertionError(old)
    rows = (
        {
            "offset": 0,
            "today": START_S,
            "week": 1,
            "phase": 1,
            "held": False,
            "codes": ["progress_week_1_start_point", "pace_anchor_profile_mark"],
        },
        {
            "offset": 6,
            "today": START_S,
            "week": 1,
            "phase": 1,
            "held": False,
            "codes": ["progress_week_1_start_point", "pace_anchor_profile_mark"],
        },
        {
            "offset": 7,
            "today": Decimal(355) / Decimal(3),
            "week": 2,
            "phase": 2,
            "held": False,
            "codes": ["progress_path_to_goal", "pace_anchor_profile_mark"],
        },
        {
            "offset": 21,
            "today": Decimal(115),
            "week": 4,
            "phase": 4,
            "held": False,
            "codes": ["progress_path_to_goal", "pace_anchor_profile_mark"],
        },
        {
            "offset": 27,
            "today": Decimal(115),
            "week": 4,
            "phase": 4,
            "held": False,
            "codes": ["progress_path_to_goal", "pace_anchor_profile_mark"],
        },
        {
            "offset": 42,
            "today": GOAL_S,
            "week": 7,
            "phase": 7,
            "held": True,
            "codes": ["progress_held_at_goal", "pace_anchor_profile_mark"],
        },
        {
            "offset": 48,
            "today": GOAL_S,
            "week": 7,
            "phase": 7,
            "held": True,
            "codes": ["progress_held_at_goal", "pace_anchor_profile_mark"],
        },
        {
            "offset": 49,
            "today": GOAL_S,
            "week": 8,
            "phase": 8,
            "held": True,
            "codes": ["progress_held_at_goal", "pace_anchor_profile_mark"],
        },
        {
            "offset": 56,
            "today": GOAL_S,
            "week": 9,
            "phase": 8,
            "held": True,
            "codes": ["progress_held_at_goal", "pace_anchor_profile_mark"],
        },
    )
    for row in rows:
        found = _at(row["offset"])
        if found["today_800_seconds"] == old and row["offset"] == 42:
            raise AssertionError("phase 7 still follows the goal-date line")
        _expect(
            found,
            plan_week=row["week"],
            phase=row["phase"],
            phase_7_week=7,
            today_800_seconds=row["today"],
            anchor_seconds=START_S,
            pace_in_use_seconds=START_S,
            anchor_on=None,
            held_at_goal=row["held"],
            reason_codes=row["codes"],
        )
        again = today_800(MARK, GOAL_MARK, START, GOAL_8, _day(row["offset"]))
        if again != row["today"]:
            raise AssertionError((row["offset"], again))
    if _at(21)["today_800_seconds"] != _at(27)["today_800_seconds"]:
        raise AssertionError("a plan week did not share one 800")
    long_goal = START + timedelta(days=47 * 7)
    if phase_7_week(START, long_goal) != 45:
        raise AssertionError(phase_7_week(START, long_goal))
    week_44 = START + timedelta(days=43 * 7)
    week_45 = START + timedelta(days=44 * 7)
    before = _at((week_44 - START).days, goal=long_goal)
    arrived = _at((week_45 - START).days, goal=long_goal)
    if before["today_800_seconds"] != Decimal(4850) / Decimal(44):
        raise AssertionError(before["today_800_seconds"])
    if not START_S > before["today_800_seconds"] > GOAL_S:
        raise AssertionError("the week before phase 7 was not still on the path")
    if before["reason_codes"] != ["progress_path_to_goal", "pace_anchor_profile_mark"]:
        raise AssertionError(before["reason_codes"])
    _expect(
        arrived,
        plan_week=45,
        phase=7,
        phase_7_week=45,
        today_800_seconds=GOAL_S,
        held_at_goal=True,
        reason_codes=["progress_held_at_goal", "pace_anchor_profile_mark"],
    )
    later = _at((week_45 - START).days + 7, goal=long_goal)
    if later["today_800_seconds"] != GOAL_S or later["held_at_goal"] is not True:
        raise AssertionError(later["today_800_seconds"])
    taper = _at(0, goal=START + timedelta(days=7))
    _expect(
        taper,
        plan_week=1,
        phase=8,
        phase_7_week=None,
        today_800_seconds=GOAL_S,
        held_at_goal=True,
        reason_codes=["progress_held_at_goal", "pace_anchor_profile_mark"],
    )
    early = _at(0, goal=START + timedelta(days=21))
    if early["phase_7_week"] != 1 or early["today_800_seconds"] != GOAL_S:
        raise AssertionError((early["phase_7_week"], early["today_800_seconds"]))
    if early["reason_codes"][0] != "progress_held_at_goal":
        raise AssertionError(early["reason_codes"])
    before_plan = _at(-1)
    _expect(
        before_plan,
        plan_week=0,
        phase=None,
        today_800_seconds=START_S,
        pace_in_use_seconds=START_S,
        held_at_goal=False,
        reason_codes=["progress_before_plan", "pace_anchor_profile_mark"],
    )
    wednesday = date(2026, 4, 22)
    opener = progress(
        start_mark=MARK,
        goal_mark=GOAL_MARK,
        start=wednesday,
        goal_date=wednesday + timedelta(days=56),
        on=START,
    )
    _expect(
        opener,
        plan_week=1,
        phase=1,
        phase_7_week=7,
        today_800_seconds=START_S,
        pace_in_use_seconds=START_S,
        held_at_goal=False,
        reason_codes=["progress_week_1_start_point", "pace_anchor_profile_mark"],
    )


def test_anchor_uses_a_rio_owned_800_and_nothing_else() -> None:
    """Fastest time trial in 56 days, else the Profile mark.

    Strava and typed reps are never proof. A race waits for NF-14.
    The same time keeps the later day. Day 55 still counts. Day 56 does not.
    """
    proof = _effort(0, 110, "time_trial")
    on_time = _at(0, [proof])
    _expect(
        on_time,
        anchor_seconds=Decimal(110),
        pace_in_use_seconds=Decimal(110),
        anchor_on=_day(0),
        today_800_seconds=START_S,
        reason_codes=[
            "progress_week_1_start_point",
            "pace_anchor_rio_800",
            "progress_reset_proven_800",
        ],
    )
    still = _at(55, [proof])
    if still["anchor_seconds"] != Decimal(110) or still["anchor_on"] != _day(0):
        raise AssertionError((still["anchor_seconds"], still["anchor_on"]))
    aged = _at(56, [proof])
    _expect(
        aged,
        anchor_seconds=START_S,
        pace_in_use_seconds=Decimal(110),
        anchor_on=None,
        reason_codes=[
            "progress_held_at_goal",
            "pace_anchor_profile_mark",
            "progress_no_decay",
        ],
    )
    confirmed = _at(0, [_effort(0, 110, "time_trial", "runner_confirmed")])
    if confirmed["anchor_seconds"] != Decimal(110) or confirmed["pace_in_use_seconds"] != Decimal(110):
        raise AssertionError(confirmed["anchor_seconds"])
    later = _at(
        30,
        [_effort(22, Decimal("119.4"), "time_trial"), _effort(30, Decimal("119.4"), "time_trial")],
    )
    if later["anchor_on"] != _day(30) or later["anchor_seconds"] != Decimal("119.4"):
        raise AssertionError((later["anchor_on"], later["anchor_seconds"]))
    if "progress_reset_proven_800" in later["reason_codes"]:
        raise AssertionError(later["reason_codes"])
    rows = (
        {
            "name": "strava",
            "efforts": [_effort(22, 100, "time_trial", "strava")],
            "anchor": START_S,
            "pace": START_S,
            "on": None,
            "codes": [
                "progress_path_to_goal",
                "pace_anchor_profile_mark",
                "pace_strava_excluded",
            ],
        },
        {
            "name": "typed rep",
            "efforts": [_effort(22, 30, "typed_rep")],
            "anchor": START_S,
            "pace": START_S,
            "on": None,
            "codes": [
                "progress_path_to_goal",
                "pace_anchor_profile_mark",
                "progress_typed_rep_excluded",
            ],
        },
        {
            "name": "race off",
            "efforts": [_effort(22, 100, "race")],
            "anchor": START_S,
            "pace": START_S,
            "on": None,
            "codes": [
                "progress_path_to_goal",
                "pace_anchor_profile_mark",
                "progress_race_reanchor_off",
            ],
        },
        {
            "name": "race on",
            "efforts": [_effort(22, 100, "race")],
            "anchor": Decimal(100),
            "pace": Decimal("119.4"),
            "on": _day(22),
            "race": True,
            "codes": [
                "progress_path_to_goal",
                "pace_anchor_rio_800",
                "progress_reset_proven_800",
                "pace_ceiling_0_5pct",
            ],
        },
        {
            "name": "shorter race",
            "efforts": [_effort(22, 50, "race", meters=400)],
            "anchor": START_S,
            "pace": START_S,
            "on": None,
            "race": True,
            "codes": ["progress_path_to_goal", "pace_anchor_profile_mark"],
        },
        {
            "name": "support",
            "efforts": [_effort(22, 50, "support", meters=3000)],
            "anchor": START_S,
            "pace": START_S,
            "on": None,
            "codes": [
                "progress_path_to_goal",
                "pace_anchor_profile_mark",
                "pace_support_domain",
            ],
        },
    )
    for row in rows:
        found = _at(22, row["efforts"], race_reanchor=row.get("race", False))
        _expect(
            found,
            anchor_seconds=row["anchor"],
            pace_in_use_seconds=row["pace"],
            anchor_on=row["on"],
            reason_codes=row["codes"],
        )
    mixed = _at(
        22,
        [
            _effort(22, 100, "time_trial", "strava"),
            _effort(22, 90, "typed_rep"),
            _effort(22, 105, "race"),
            _effort(22, 115, "time_trial"),
            _effort(22, 50, "support"),
        ],
    )
    _expect(
        mixed,
        anchor_seconds=Decimal(115),
        pace_in_use_seconds=Decimal(115),
        anchor_on=_day(22),
        reason_codes=[
            "progress_path_to_goal",
            "pace_anchor_rio_800",
            "pace_strava_excluded",
            "progress_typed_rep_excluded",
            "progress_race_reanchor_off",
            "progress_reset_proven_800",
            "pace_support_domain",
        ],
    )
    future = _at(0, [_effort(30, 100, "time_trial")])
    if future["anchor_seconds"] != START_S or future["anchor_on"] is not None:
        raise AssertionError(future["anchor_seconds"])
    early = Effort(START - timedelta(days=55), 112, "time_trial")
    counted = _at(0, [early])
    if counted["anchor_on"] != early.on or counted["pace_in_use_seconds"] != Decimal(112):
        raise AssertionError((counted["anchor_on"], counted["pace_in_use_seconds"]))
    missed = _at(0, [Effort(START - timedelta(days=56), 112, "time_trial")])
    if missed["anchor_seconds"] != START_S or missed["anchor_on"] is not None:
        raise AssertionError(missed["anchor_seconds"])


def test_weekly_nudge_flat_hold_and_reset() -> None:
    """0.5 percent a week, then 21 days flat. No decay.

    ENG-01: a newly proven rio-owned 800 is adopted in full on its proof
    date and does not start a new hold. A committed race still takes the
    0.5% ceiling. The hold that starts on day D ends on day D+21.
    """
    fast = [_effort(22, 100, "time_trial")]
    nudged = _at(22, fast)
    _expect(
        nudged,
        anchor_seconds=Decimal(100),
        pace_in_use_seconds=Decimal(100),
        anchor_on=_day(22),
        today_800_seconds=Decimal(115),
        reason_codes=[
            "progress_path_to_goal",
            "pace_anchor_rio_800",
            "progress_reset_proven_800",
        ],
    )
    if "pace_ceiling_0_5pct" in nudged["reason_codes"]:
        raise AssertionError("a proven 800 was cut to the weekly ceiling")
    inside = _at(22, [_effort(22, Decimal("119.76"), "time_trial")])
    _expect(
        inside,
        pace_in_use_seconds=Decimal("119.76"),
        reason_codes=[
            "progress_path_to_goal",
            "pace_anchor_rio_800",
            "progress_reset_proven_800",
        ],
    )
    waiting = _at(10, [_effort(10, 100, "time_trial")])
    _expect(
        waiting,
        anchor_seconds=Decimal(100),
        pace_in_use_seconds=Decimal(100),
        reason_codes=[
            "progress_path_to_goal",
            "pace_anchor_rio_800",
            "progress_reset_proven_800",
        ],
    )
    last_hold = _at(21, [_effort(10, 100, "time_trial")])
    if last_hold["pace_in_use_seconds"] != Decimal(100):
        raise AssertionError(last_hold["pace_in_use_seconds"])
    released = _at(22, [_effort(10, 100, "time_trial")])
    if released["pace_in_use_seconds"] != Decimal(100):
        raise AssertionError(released["pace_in_use_seconds"])
    quiet = _at(44, fast)
    _expect(
        quiet,
        pace_in_use_seconds=Decimal(100),
        anchor_seconds=Decimal(100),
        held_at_goal=True,
        reason_codes=[
            "progress_held_at_goal",
            "pace_anchor_rio_800",
        ],
    )
    if quiet["pace_in_use_seconds"] > nudged["pace_in_use_seconds"]:
        raise AssertionError("a gap with no workout made the pace slower")
    trained = _at(44, fast + [_effort(30, 50, "support", meters=3000)])
    if trained["pace_in_use_seconds"] != Decimal(100):
        raise AssertionError(trained["pace_in_use_seconds"])
    if trained["pace_in_use_seconds"] <= Decimal(50):
        raise AssertionError("support spent the ceiling")
    during = _at(30, fast + [_effort(30, 50, "support", meters=3000)])
    if during["pace_in_use_seconds"] != Decimal(100):
        raise AssertionError(during["pace_in_use_seconds"])
    if "pace_support_domain" not in during["reason_codes"]:
        raise AssertionError(during["reason_codes"])
    second = _at(22, [_effort(0, 115, "time_trial"), _effort(22, 100, "time_trial")])
    _expect(
        second,
        anchor_seconds=Decimal(100),
        pace_in_use_seconds=Decimal(100),
        anchor_on=_day(22),
        reason_codes=[
            "progress_path_to_goal",
            "pace_anchor_rio_800",
            "progress_reset_proven_800",
        ],
    )
    first = _at(0, [_effort(0, 115, "time_trial")])
    if first["pace_in_use_seconds"] != Decimal(115):
        raise AssertionError(first["pace_in_use_seconds"])
    if "pace_ceiling_0_5pct" in first["reason_codes"]:
        raise AssertionError(first["reason_codes"])
    workout = _at(44, fast + [_effort(30, 1800, "workout", meters=5000)])
    if workout["pace_in_use_seconds"] != Decimal(100):
        raise AssertionError(workout["pace_in_use_seconds"])
    if "progress_reset_proven_800" in workout["reason_codes"]:
        raise AssertionError(workout["reason_codes"])


def test_the_same_inputs_match_and_the_list_stays_put() -> None:
    efforts = [
        _effort(22, 100, "time_trial"),
        {"on": "2026-05-11", "seconds": "nope", "kind": "time_trial"},
        "not-an-effort",
        _effort(40, 90, "typed_rep"),
    ]
    order = list(efforts)
    found = _at(22, efforts)
    flipped = _at(22, list(reversed(efforts)))
    if found != flipped:
        raise AssertionError((found, flipped))
    if efforts != order:
        raise AssertionError("efforts were reordered")
    if _at(22, None) != _at(22, []):
        raise AssertionError("no efforts and an empty list differed")
    plain = _at(4)
    if plain != _at(4):
        raise AssertionError("the same day did not match")
    try:
        progress(
            start_mark="fast",
            goal_mark=GOAL_MARK,
            start=START,
            goal_date=GOAL_8,
            on=START,
        )
    except ValueError as exc:
        if "start_mark" not in str(exc):
            raise AssertionError(exc) from exc
    else:
        raise AssertionError("a bad mark was accepted")
    try:
        progress(
            start_mark=MARK,
            goal_mark=GOAL_MARK,
            start=GOAL_8,
            goal_date=START,
            on=START,
        )
    except ValueError as exc:
        if "goal_date" not in str(exc):
            raise AssertionError(exc) from exc
    else:
        raise AssertionError("a reversed season was accepted")
    stamped = progress(
        start_mark=MARK,
        goal_mark=GOAL_MARK,
        start=datetime(2026, 4, 19, 9, 30),
        goal_date="2026-06-14",
        on="2026-04-19",
    )
    if stamped["plan_week"] != 1 or stamped["today_800_seconds"] != START_S:
        raise AssertionError(stamped["today_800_seconds"])


def test_a_committed_800_moves_the_anchor_by_at_most_one_percent_a_week() -> None:
    """NF-14. The switch stays off. A committed 800 spends the 1% cap.

    A shorter race is not proof and is not a personal best. A second ISO
    week can spend another 1%. The pace in use still keeps its own ceiling.
    """
    from engines.pace_config import get_pace_config
    from engines.progress import personal_bests

    if RACE_REANCHOR is not False:
        raise AssertionError("uncommitted races became proof")
    if RACE_ANCHOR_CAP != get_pace_config().weekly_log_cap or RACE_ANCHOR_CAP != Decimal("0.01"):
        raise AssertionError(RACE_ANCHOR_CAP)
    race = Effort(_day(22), Decimal(100), "race", "rio", 800, committed=True)
    found = _at(22, [race])
    _expect(
        found,
        anchor_seconds=Decimal("118.8"),
        pace_in_use_seconds=Decimal("119.4"),
        anchor_on=_day(22),
        reason_codes=[
            "progress_path_to_goal",
            "pace_anchor_rio_800",
            "race_anchor_1pct",
            "progress_reset_proven_800",
            "pace_ceiling_0_5pct",
        ],
    )
    again = Effort(_day(29), Decimal(100), "race", "rio", 800, committed=True)
    later = _at(29, [race, again])
    if later["anchor_seconds"] != Decimal("118.8") * Decimal("0.99"):
        raise AssertionError(later["anchor_seconds"])
    close = Effort(_day(22), Decimal(119), "race", "rio", 800, committed=True)
    within = _at(22, [close])
    if within["anchor_seconds"] != Decimal(119) or "race_anchor_1pct" in within["reason_codes"]:
        raise AssertionError((within["anchor_seconds"], within["reason_codes"]))
    short = Effort(_day(22), Decimal(50), "race", "rio", 400, committed=True)
    left = _at(22, [short])
    if left["anchor_seconds"] != START_S or left["anchor_on"] is not None:
        raise AssertionError(left["anchor_seconds"])
    bests = personal_bests([race, short, _effort(22, 30, "typed_rep"), _effort(10, 115, "time_trial")])
    if [item["kind"] for item in bests] != ["race", "time_trial"]:
        raise AssertionError(bests)
    if bests[0]["seconds"] != Decimal(100) or bests[0]["on"] != _day(22).isoformat():
        raise AssertionError(bests)
    for key in ("score", "probability", "readiness", "readiness_score"):
        if key in found or any(key in item for item in bests):
            raise AssertionError(key)


def test_a_proven_800_is_adopted_in_full_and_the_hold_ends_on_day_21() -> None:
    """ENG-01 M1. A 2:00.0 trial after 2:02.9 is 120.0 on the proof date.

    The old ceiling left 122.29. A hold that starts on day D ends on D+21,
    so since == 21 no longer holds. A committed race faster by more than
    1% in one ISO week still moves the anchor by at most 1%.
    """
    trial = progress(
        start_mark="2:02.9",
        goal_mark="1:55.0",
        start=START,
        goal_date=GOAL_8,
        on=_day(22),
        efforts=[Effort(_day(22), "2:00.0", "time_trial")],
    )
    if trial["pace_in_use_seconds"] != Decimal("120.0"):
        raise AssertionError(trial["pace_in_use_seconds"])
    confirmed = progress(
        start_mark="2:02.9",
        goal_mark="1:55.0",
        start=START,
        goal_date=GOAL_8,
        on=_day(22),
        efforts=[Effort(_day(22), "2:00.0", "time_trial", "runner_confirmed")],
    )
    if confirmed["pace_in_use_seconds"] != Decimal("120.0"):
        raise AssertionError(confirmed["pace_in_use_seconds"])
    race = Effort(_day(5), Decimal(100), "race", "rio", 800, committed=True)
    held = _at(20, [race])
    if held["pace_in_use_seconds"] != START_S or "pace_flat_hold_21d" not in held["reason_codes"]:
        raise AssertionError(held)
    opened = _at(21, [race])
    if "pace_flat_hold_21d" in opened["reason_codes"]:
        raise AssertionError(opened["reason_codes"])
    if opened["pace_in_use_seconds"] != Decimal("119.4"):
        raise AssertionError(opened["pace_in_use_seconds"])
    capped = _at(22, [Effort(_day(22), Decimal(100), "race", "rio", 800, committed=True)])
    if capped["anchor_seconds"] != Decimal("118.8"):
        raise AssertionError(capped["anchor_seconds"])
    if "race_anchor_1pct" not in capped["reason_codes"]:
        raise AssertionError(capped["reason_codes"])
    slower = _at(30, [Effort(_day(22), Decimal(100), "time_trial"), Effort(_day(30), Decimal(130), "time_trial")])
    if slower["pace_in_use_seconds"] != Decimal(100):
        raise AssertionError(slower["pace_in_use_seconds"])


def test_a_workout_duration_is_not_an_800_mark() -> None:
    """ENG-01 M1. 25:00 is 1500 s. 1:55.0 is still a mark."""
    found = progress(
        start_mark="1:55.0",
        goal_mark=GOAL_MARK,
        start=START,
        goal_date=GOAL_8,
        on=START,
        efforts=[{"on": START.isoformat(), "seconds": "25:00", "kind": "workout", "meters": 5000}],
    )
    if found["today_800_seconds"] != Decimal("115.0"):
        raise AssertionError(found["today_800_seconds"])
    rows = progress(
        start_mark=MARK,
        goal_mark=GOAL_MARK,
        start=START,
        goal_date=GOAL_8,
        on=_day(22),
        efforts=[{"on": _day(22).isoformat(), "seconds": "25:00", "kind": "workout", "meters": 5000}],
    )
    if rows["pace_in_use_seconds"] != START_S:
        raise AssertionError(rows["pace_in_use_seconds"])
    from engines.progress import _rows

    parsed = _rows([{"on": START.isoformat(), "seconds": "25:00", "kind": "workout", "meters": 5000}])
    if len(parsed) != 1 or parsed[0].seconds != Decimal(1500):
        raise AssertionError(parsed)
    marked = _rows([{"on": START.isoformat(), "seconds": "1:55.0", "kind": "time_trial"}])
    if len(marked) != 1 or marked[0].seconds != Decimal("115.0"):
        raise AssertionError(marked)
