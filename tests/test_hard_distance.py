# test_hard_distance.py — MB9. Hard distance is its own cap.

"""Hard distance rises by at most about 20%, or by 400 m from a low week.

The 10% total still applies. A rise can pass one test and fail the other.
No score, no model.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.season import (
    _fits,
    _hard_distance_ceiling,
    _hard_distance_fits,
    _hard_meters,
    _limit_hard_distance,
    _menu,
    sequence,
    work_meters,
)

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
NATURAL_PHASE_3 = ["ap_600_r75_x6", "thr_1000_r60_x5"]


def _weeks(plan: dict) -> list[list[dict]]:
    grouped: dict[int, list[dict]] = {}
    for session in plan["sessions"]:
        grouped.setdefault(session["week_number"], []).append(session)
    return [grouped[number] for number in range(1, plan["season_length_weeks"] + 1) if number in grouped]


def _hard(week: list[dict], menu) -> int:
    return _hard_meters([session["template_id"] for session in week], menu)


def _total(week: list[dict]) -> int:
    return sum(work_meters(session["template_id"]) for session in week)


def test_the_ceiling_is_about_20_percent_or_400_m() -> None:
    """A low week may add 400 m. A higher week is bound by about 20%."""
    if _hard_distance_ceiling(1000) != 1400 or not _hard_distance_fits(1400, 1000):
        raise AssertionError(_hard_distance_ceiling(1000))
    if _hard_distance_fits(1401, 1000):
        raise AssertionError("1401 m is more than 400 m over a 1000 m week")
    # 20% of 1000 is 200, so the 400 m step is what lets 1400 through.
    if 1400 * 5 <= 1000 * 6:
        raise AssertionError("the low-week step was not the test that passed")
    if _hard_distance_ceiling(5000) != 6000 or not _hard_distance_fits(6000, 5000):
        raise AssertionError(_hard_distance_ceiling(5000))
    if _hard_distance_fits(6001, 5000):
        raise AssertionError("6001 m is more than about 20% over 5000 m")
    if 6000 <= 5000 + 400:
        raise AssertionError("the 20% test was not the one that passed")
    if not _hard_distance_fits(100, 5000) or not _hard_distance_fits(9000, None):
        raise AssertionError("a drop or a first week was refused")


def test_a_legal_hard_rise_still_cannot_break_the_total() -> None:
    """6000 m of hard work is about 20% over 5000. The total can still refuse it."""
    menu = _menu()
    ids = ["se_300_r75_x8", "ap_600_r75_x6", "aer_20000_r0_x1", "aer_8000_r0_x1"]
    if _hard_meters(ids, menu) != 6000 or not _hard_distance_fits(6000, 5000):
        raise AssertionError(_hard_meters(ids, menu))
    # 34000 * 10 <= 32000 * 11, and 34000 * 10 > 30000 * 11.
    if not _fits(ids, 32000, None, menu, 5000):
        raise AssertionError("a hard rise inside both caps was refused")
    if _fits(ids, 30000, None, menu, 5000):
        raise AssertionError("hard distance broke the 10% total")


def test_the_phase_3_pair_waits_until_the_cap_allows_it() -> None:
    """8600 m does not follow 1840 m. The same pair is kept once 8000 m is behind it."""
    menu = _menu()
    if _hard_meters(NATURAL_PHASE_3, menu) != 8600:
        raise AssertionError(_hard_meters(NATURAL_PHASE_3, menu))
    held, cut = _limit_hard_distance(
        NATURAL_PHASE_3,
        3,
        menu,
        1840,
        ["spd_150_r150_x8", "mv_80_r180_x8"],
    )
    if not cut or _hard_meters(held, menu) > _hard_distance_ceiling(1840):
        raise AssertionError(held)
    if set(held) == set(NATURAL_PHASE_3):
        raise AssertionError("the full phase 3 pair followed a low week")
    kept, kept_cut = _limit_hard_distance(
        list(NATURAL_PHASE_3),
        3,
        menu,
        8000,
        ["ap_600_r75_x6", "thr_1200_r60_x4"],
    )
    if kept_cut or kept != NATURAL_PHASE_3:
        raise AssertionError(kept)


def test_a_built_season_obeys_both_caps() -> None:
    """Canonical season and a short one. No score. The phase jump is named."""
    menu = _menu()
    for plan in (
        sequence("2:02.9", START, "1:55.0", GOAL),
        sequence("2:02.9", START, "1:55.0", START + timedelta(days=56)),
    ):
        if plan["ontology_version"] != "rio/v0.3":
            raise AssertionError(plan["ontology_version"])
        if "probability" in plan or "readiness" in plan or "readiness_score" in plan:
            raise AssertionError("the season stored a score")
        previous_hard = None
        previous_total = None
        named = False
        for week in _weeks(plan):
            hard = _hard(week, menu)
            total = _total(week)
            if previous_hard is not None and not _hard_distance_fits(hard, previous_hard):
                raise AssertionError((hard, previous_hard))
            if previous_total is not None and total * 10 > previous_total * 11:
                raise AssertionError((total, previous_total))
            if any("hard_session_cap" in session["reason_codes"] for session in week):
                named = True
            if any("probability" in session or "readiness_score" in session for session in week):
                raise AssertionError("a session stored a score")
            previous_hard = hard
            previous_total = total
        if not named:
            raise AssertionError("no week named the hard-distance cap")
    long_plan = sequence("2:02.9", START, "1:55.0", GOAL)
    families = {session["template_id"].split("_", 1)[0] for session in long_plan["sessions"]}
    if "thr" not in families or "ap" not in families:
        raise AssertionError(families)
