# test_hard_distance.py — MB9. Hard distance is its own cap.

"""Anaerobic hard distance rises by at most about 20%, or by 400 m from a low week.

Threshold and aerobic power do not count toward that meter cap. The 10%
total and the two-session count still apply. No score, no model.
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
    check_season,
    sequence,
    work_meters,
)

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
SHORT_START = date(2026, 12, 13)
NATURAL_PHASE_3 = ["ap_600_r75_x6", "thr_1000_r60_x5"]
ANAEROBIC_PREFIXES = ("mv_", "spd_", "rr_", "se_", "an_")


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


def test_threshold_and_aerobic_power_do_not_count_as_hard_meters() -> None:
    """Only mv, spd, rr, se, and an count toward the anaerobic meter cap."""
    menu = _menu()
    if _hard_meters(NATURAL_PHASE_3, menu) != 0:
        raise AssertionError(_hard_meters(NATURAL_PHASE_3, menu))
    mixed = ["se_300_r75_x8", "ap_600_r75_x6"]
    if _hard_meters(mixed, menu) != 2400:
        raise AssertionError(_hard_meters(mixed, menu))
    if _hard_meters(["thr_1000_r60_x5", "spd_150_r150_x8"], menu) != 1200:
        raise AssertionError(_hard_meters(["thr_1000_r60_x5", "spd_150_r150_x8"], menu))


def test_a_legal_hard_rise_still_cannot_break_the_total() -> None:
    """6000 m of anaerobic work is about 20% over 5000. The total can still refuse it."""
    menu = _menu()
    ids = ["se_300_r75_x8", "an_400_r45_x6", "spd_150_r150_x8", "aer_20000_r0_x1", "aer_8000_r0_x1"]
    if _hard_meters(ids, menu) != 6000 or not _hard_distance_fits(6000, 5000):
        raise AssertionError(_hard_meters(ids, menu))
    # 34000 * 10 <= 31000 * 11, and 34000 * 10 > 30000 * 11.
    if not _fits(ids, 31000, None, menu, 5000):
        raise AssertionError("a hard rise inside both caps was refused")
    if _fits(ids, 30000, None, menu, 5000):
        raise AssertionError("hard distance broke the 10% total")


def test_the_phase_3_pair_is_not_priced_out_by_the_anaerobic_cap() -> None:
    """Aerobic power and threshold stay after a low anaerobic week."""
    menu = _menu()
    kept, cut = _limit_hard_distance(
        NATURAL_PHASE_3,
        3,
        menu,
        1840,
        ["spd_150_r150_x8", "mv_80_r180_x8"],
    )
    if cut or kept != NATURAL_PHASE_3:
        raise AssertionError(kept)
    anaerobic = ["se_300_r75_x8", "an_600_r180_x3"]
    held, held_cut = _limit_hard_distance(
        anaerobic,
        6,
        menu,
        1840,
        ["spd_150_r150_x8", "mv_80_r180_x8"],
    )
    if not held_cut or _hard_meters(held, menu) > _hard_distance_ceiling(1840):
        raise AssertionError(held)
    if set(held) == set(anaerobic):
        raise AssertionError("anaerobic meters jumped past the cap")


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
            quality = [
                session
                for session in week
                if session["template_id"].startswith(ANAEROBIC_PREFIXES)
                or session["template_id"].startswith(("thr_", "ap_"))
            ]
            if len(quality) > 2:
                raise AssertionError("a week placed more than two hard sessions")
            if previous_hard is not None and not _hard_distance_fits(hard, previous_hard):
                raise AssertionError((hard, previous_hard))
            if previous_total is not None and total * 10 > previous_total * 11:
                raise AssertionError((total, previous_total))
            capped = any("hard_session_cap" in session["reason_codes"] for session in week)
            if capped:
                named = True
                if (
                    previous_hard not in (None, 0)
                    and hard > _hard_distance_ceiling(previous_hard)
                ):
                    raise AssertionError("hard_session_cap fired without an anaerobic cut")
            if any("probability" in session or "readiness_score" in session for session in week):
                raise AssertionError("a session stored a score")
            previous_hard = hard
            previous_total = total
        if not named:
            raise AssertionError("no week named the hard-distance cap")
    short = sequence("2:02.9", SHORT_START, "1:55.0", GOAL)
    check_season(short)
    short_ids = [session["template_id"] for session in short["sessions"]]
    if not any(template_id.startswith("ap_") for template_id in short_ids):
        raise AssertionError("the 14-week season placed no aerobic-power session")
    if not any(template_id.startswith("thr_") for template_id in short_ids):
        raise AssertionError("the 14-week season placed no threshold session")
    allowed = []
    for session in short["sessions"]:
        prefix = session["template_id"].split("_", 1)[0]
        phase = next(code for code in session["reason_codes"] if code.startswith("phase_") and code[6:].isdigit())
        if prefix in {"ap", "thr"}:
            allowed.append((phase, prefix, session["template_id"]))
    if not any(phase == "phase_3" and prefix == "ap" for phase, prefix, _ in allowed):
        raise AssertionError(allowed)
    if not any(phase == "phase_3" and prefix == "thr" for phase, prefix, _ in allowed):
        raise AssertionError(allowed)
    long_plan = sequence("2:02.9", START, "1:55.0", GOAL)
    families = {session["template_id"].split("_", 1)[0] for session in long_plan["sessions"]}
    if "thr" not in families or "ap" not in families:
        raise AssertionError(families)
