# test_season.py — 800 m season length, phases, long run, and the 10% rule.

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.prescribe import load_menu, plan_taper_volume
from engines.season import (
    _best,
    _choose_quality,
    _ease,
    _hard_distance_fits,
    _hard_meters,
    _menu,
    _place_taper,
    adapt,
    phase_lengths,
    season_length_weeks,
    sequence,
    work_meters,
)

EXAM = ROOT / "tests" / "labeled_sessions.yml"
START = date(2026, 4, 19)
GOAL_DAY = date(2027, 3, 19)
LONG_LADDER = [f"aer_{meters}_r0_x1" for meters in range(5000, 20001, 500)]
LONG_RUNS = set(LONG_LADDER)
RECOVERY = "aer_5000_r0_x1"
WEEK_DAYS = {
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
}
STANDARD_DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Saturday"]
EASY_DAYS = ("Sunday", "Monday", "Wednesday")
QUALITY_DAYS = ("Tuesday", "Thursday")
PHASE_8 = {
    "rr_200_r180_x4",
    "rr_300_r180_x3",
    "rr_800_r0_x1",
    "mv_60_r120_x10",
}
BANNED_TAPER = ("se_", "an_")


def _weeks(plan: dict) -> list[list[dict]]:
    grouped: dict[int, list[dict]] = {}
    for session in plan["sessions"]:
        grouped.setdefault(session["week_number"], []).append(session)
    return [grouped[number] for number in range(1, plan["season_length_weeks"] + 1)]


def _phase(week: list[dict]) -> int:
    found = set()
    for session in week:
        for code in session["reason_codes"]:
            if code.startswith("phase_") and code[-1].isdigit() and len(code) == 7:
                found.add(int(code[-1]))
    if len(found) != 1:
        raise AssertionError(f"week phase codes are {found}")
    return found.pop()


def _volume(week: list[dict]) -> int:
    return sum(work_meters(session["template_id"]) for session in week)


def _hard(week: list[dict], families: dict[str, str]) -> int:
    return sum(
        1
        for session in week
        if families[session["template_id"]] != "aerobic"
    )


def _ids(plan: dict) -> list[str]:
    return [session["template_id"] for session in plan["sessions"]]


def test_lengths() -> None:
    if season_length_weeks(START, GOAL_DAY) != 48:
        raise AssertionError("19 Apr 2026 through 19 Mar 2027 is not 48 calendar weeks")
    if (GOAL_DAY - START).days != 334:
        raise AssertionError("the goal span is not 334 days")
    if phase_lengths(47) != [10, 9, 9, 9, 3, 3, 2, 2]:
        raise AssertionError(f"47 weeks allocated {phase_lengths(47)}")
    if phase_lengths(23) != [4, 3, 3, 3, 3, 3, 2, 2]:
        raise AssertionError(f"23 weeks allocated {phase_lengths(23)}")
    if phase_lengths(17) != [4, 3, 3, 2, 1, 1, 1, 2]:
        raise AssertionError(f"17 weeks allocated {phase_lengths(17)}")
    if phase_lengths(9) != [1, 1, 1, 1, 1, 1, 1, 2]:
        raise AssertionError(f"9 weeks allocated {phase_lengths(9)}")
    if phase_lengths(8) != [1, 1, 1, 1, 1, 1, 1, 1]:
        raise AssertionError(f"8 weeks allocated {phase_lengths(8)}")
    if phase_lengths(2) != [0, 0, 0, 0, 0, 0, 0, 2]:
        raise AssertionError("a two-week season is not all taper")
    if phase_lengths(1) != [0, 0, 0, 0, 0, 0, 0, 1]:
        raise AssertionError("a one-week season is not taper")
    if phase_lengths(0) != [0, 0, 0, 0, 0, 0, 0, 0]:
        raise AssertionError("an empty season allocated weeks")
    short = phase_lengths(6)
    long = phase_lengths(47)
    if sum(short[:4]) >= sum(long[:4]):
        raise AssertionError("a short season did not compress the early phases")
    if long[0] <= short[0] or long[5] != 3 or long[7] != 2:
        raise AssertionError("a long season did not stretch only the early phases")
    if sum(phase_lengths(47)) != 47:
        raise AssertionError("phase weeks do not add up")


def test_dates_and_times() -> None:
    try:
        sequence("2:02.9", GOAL_DAY, "1:55.0", START)
    except ValueError as exc:
        if "goal_date" not in str(exc):
            raise AssertionError("a reversed season was not named") from exc
    else:
        raise AssertionError("a reversed season was accepted")
    try:
        sequence("two minutes", START, "1:55.0", GOAL_DAY)
    except ValueError as exc:
        if "current_time" not in str(exc):
            raise AssertionError("a bad current time was not named") from exc
    else:
        raise AssertionError("a bad current time was accepted")
    same_week = sequence("2:02.9", START, "1:55.0", START + timedelta(days=6))
    if same_week["season_length_weeks"] != 1:
        raise AssertionError("a Saturday goal in the start week was not one week")
    race = [session for session in same_week["sessions"] if session["template_id"] == "rr_800_r0_x1"]
    if len(race) != 1 or race[0]["date"] != (START + timedelta(days=6)).isoformat():
        raise AssertionError("the race missed the Saturday goal")
    if any(session["date"] > race[0]["date"] for session in same_week["sessions"]):
        raise AssertionError("a session falls after the Saturday goal")


def test_plan_rules() -> None:
    exam = EXAM.read_text(encoding="utf-8")
    menu = {template["id"]: template for template in load_menu()}
    families = {template_id: template["family"] for template_id, template in menu.items()}
    slow = sequence("2:10.0", START, "1:55.0", GOAL_DAY)
    fast = sequence("1:58.0", START, "1:50.0", GOAL_DAY)
    if _ids(slow) != _ids(sequence("2:02.9", START, "1:55.0", GOAL_DAY)):
        raise AssertionError("current time changed the templates")
    if _ids(slow) != _ids(fast):
        raise AssertionError("goal time changed the templates")
    if slow["ontology_version"] != "rio/v0.3":
        raise AssertionError("ontology_version is not rio/v0.3")
    if "probability" in slow or "readiness_score" in slow:
        raise AssertionError("the season has a score")

    weeks = _weeks(slow)
    if len(weeks) != 48:
        raise AssertionError(f"the season has {len(weeks)} weeks")
    phases = [_phase(week) for week in weeks]
    if phases != [1] * 11 + [2] * 9 + [3] * 9 + [4] * 9 + [5] * 3 + [6] * 3 + [7] * 2 + [8] * 2:
        raise AssertionError(f"phases ran {phases}")

    previous_volume = None
    previous_hard = None
    previous_hard_m = None
    long_ids: set[str] = set()
    for number, week in enumerate(weeks, start=1):
        ids = [session["template_id"] for session in week]
        for session in week:
            if tuple(session) != (
                "week_number",
                "day_of_week",
                "date",
                "template_id",
                "reason_codes",
                "target_outcome",
            ):
                raise AssertionError("session fields changed")
            named = (
                "Sunday",
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
            )
            try:
                held_day = date.fromisoformat(session["date"])
            except ValueError as exc:
                raise AssertionError("session date is not YYYY-MM-DD") from exc
            if session["date"] != held_day.isoformat():
                raise AssertionError("session date is not YYYY-MM-DD")
            if named[(held_day.weekday() + 1) % 7] != session["day_of_week"]:
                raise AssertionError(f"week {number} date does not match the day")
            if held_day < START:
                raise AssertionError("a session is before the start date")
            if session["template_id"] not in menu:
                raise AssertionError(f"{session['template_id']} left the menu")
            if not session["reason_codes"]:
                raise AssertionError(f"week {number} has no reason codes")
            if not session["target_outcome"].startswith("Hit:"):
                raise AssertionError(f"week {number} has no hit")
            if "probability" in session or "readiness_score" in session:
                raise AssertionError("a session has a score")
        phase = phases[number - 1]
        if phase < 8:
            saturday = next(session for session in week if session["day_of_week"] == "Saturday")
            if saturday["template_id"] not in LONG_RUNS:
                raise AssertionError(f"week {number} Saturday is {saturday['template_id']}")
            if "weekly_aerobic_long_run" not in saturday["reason_codes"]:
                raise AssertionError(f"week {number} long run has no reason")
            easy = [session for session in week if session["day_of_week"] in ("Sunday", "Monday", "Wednesday")]
            if any("weekly_aerobic_long_run" in session["reason_codes"] for session in easy):
                raise AssertionError(f"week {number} marked an easy day as the long run")
            long_ids.add(saturday["template_id"])
        else:
            if any(template_id.startswith(BANNED_TAPER) for template_id in ids):
                raise AssertionError(f"taper week {number} has hard specific work")
            easy = [
                session
                for session in week
                if session["day_of_week"] in EASY_DAYS and session["template_id"] != "rr_800_r0_x1"
            ]
            if any(not session["template_id"].startswith("aer_") for session in easy):
                raise AssertionError(f"taper week {number} dropped an easy day")
            if number < len(weeks) and len(easy) != 3:
                raise AssertionError(f"taper week {number} dropped an easy day")
            saturdays = [session for session in week if session["day_of_week"] == "Saturday"]
            if saturdays:
                saturday = saturdays[0]
                if saturday["template_id"] == "rr_800_r0_x1":
                    pass
                elif not saturday["template_id"].startswith("aer_"):
                    raise AssertionError(f"taper week {number} dropped the short weekend run")
                elif work_meters(saturday["template_id"]) >= 20000:
                    raise AssertionError(f"taper week {number} kept the long run")
            elif not any(session["template_id"] == "rr_800_r0_x1" for session in week):
                raise AssertionError(f"taper week {number} dropped the short weekend run")
            for session in week:
                if session["day_of_week"] not in QUALITY_DAYS:
                    continue
                if session["template_id"] not in PHASE_8:
                    raise AssertionError(f"taper week {number} changed quality intensity")
            if "phase_8_freshness" not in week[0]["reason_codes"]:
                raise AssertionError("taper week does not name freshness")
            if "taper_volume" not in week[0]["reason_codes"]:
                raise AssertionError("taper week does not name its volume")
        _assert_week_shape(number, week, phase, families)
        if "rr_400_r240_x2" in ids and "se_400_r90_x6" in ids:
            raise AssertionError(f"week {number} pairs the sharpen with 6 × 400")
        volume = _volume(week)
        hard = _hard(week, families)
        hard_m = _hard_meters([session["template_id"] for session in week], menu)
        if previous_volume is not None:
            if volume * 10 > previous_volume * 11:
                raise AssertionError(
                    f"week {number} total distance {volume} is more than 10% over {previous_volume}"
                )
            if hard * 10 > previous_hard * 11:
                raise AssertionError(
                    f"week {number} hard load {hard} is more than 10% over {previous_hard}"
                )
            if not _hard_distance_fits(hard_m, previous_hard_m):
                raise AssertionError(
                    f"week {number} hard distance {hard_m} is more than about 20% over {previous_hard_m}"
                )
        previous_volume = volume
        previous_hard = hard
        previous_hard_m = hard_m

    expected_long = {f"aer_{meters}_r0_x1" for meters in range(9500, 20001, 500)}
    if long_ids != expected_long:
        raise AssertionError(f"long runs used were {sorted(long_ids)}")
    if weeks[-1][-1]["template_id"] != "rr_800_r0_x1":
        raise AssertionError("the last session is not the 800")
    if "1:55.0" not in weeks[-1][-1]["target_outcome"]:
        raise AssertionError("the race hit does not name the goal time")
    if "1:50.0" not in _weeks(fast)[-1][-1]["target_outcome"]:
        raise AssertionError("the other goal time was not written into the hit")

    phase_4 = [week for week in weeks if _phase(week) == 4]
    if any("spd_150_r150_x8" in _id_list(week) for week in phase_4):
        raise AssertionError("phase 4 added a third hard session")
    opening = {session["day_of_week"]: session for session in phase_4[0]}
    if opening["Tuesday"]["template_id"] != "se_300_r75_x8":
        raise AssertionError("phase 4 Tuesday is not speed endurance")
    if "capacity_weight" not in opening["Tuesday"]["reason_codes"]:
        raise AssertionError("phase 4 did not record the weight choice")
    if opening["Thursday"]["template_id"] != "ap_600_r75_x6":
        raise AssertionError("phase 4 Thursday did not keep aerobic power")
    if "capacity_weight" in opening["Thursday"]["reason_codes"]:
        raise AssertionError("equal weights were marked as a weight choice")
    if any(
        session["template_id"].startswith(("se_", "an_"))
        for week in weeks
        if _phase(week) == 8
        for session in week
    ):
        raise AssertionError("phase 8 contains speed endurance or anaerobic work")

    specific = [week for week in weeks if _phase(week) in (4, 5, 6)]
    for week in specific:
        families_present = {families[session["template_id"]] for session in week}
        if not families_present & {
            "speed_endurance",
            "aerobic_power",
            "anaerobic_capacity",
        }:
            raise AssertionError(f"specific week missed the 800 priorities: {_id_list(week)}")

    if EXAM.read_text(encoding="utf-8") != exam:
        raise AssertionError("labeled_sessions.yml was changed")


def _codes(week: list[dict], template_id: str) -> list[str]:
    for session in week:
        if session["template_id"] == template_id:
            return session["reason_codes"]
    raise AssertionError(f"{template_id} is missing")


def _id_list(week: list[dict]) -> list[str]:
    return [session["template_id"] for session in week]


def _assert_week_shape(number: int, week: list[dict], phase: int, families: dict) -> None:
    days = [session["day_of_week"] for session in week]
    ids = [session["template_id"] for session in week]
    if any(day not in WEEK_DAYS for day in days):
        raise AssertionError(f"week {number} has a day outside Sunday–Saturday")
    if len(days) != len(set(days)):
        raise AssertionError(f"week {number} repeats a day")
    repeated = [template_id for template_id in ids if template_id != RECOVERY]
    if len(repeated) != len(set(repeated)):
        raise AssertionError(f"week {number} repeats a template")
    if phase == 8:
        by_day = {session["day_of_week"]: session["template_id"] for session in week}
        for day in EASY_DAYS:
            template_id = by_day.get(day)
            if template_id is None or template_id == "rr_800_r0_x1":
                continue
            if not str(template_id).startswith("aer_"):
                raise AssertionError(f"taper week {number} dropped {day}")
        saturday = by_day.get("Saturday")
        if saturday is None and "rr_800_r0_x1" not in by_day.values():
            raise AssertionError(f"taper week {number} dropped Saturday")
        if saturday is not None and saturday != "rr_800_r0_x1" and not saturday.startswith("aer_"):
            raise AssertionError(f"taper week {number} dropped the short weekend run")
        if saturday is not None and saturday.startswith("aer_") and work_meters(saturday) >= 12000:
            raise AssertionError(f"taper week {number} kept a long run")
        repeated = [template_id for template_id in ids if not template_id.startswith("aer_")]
        if len(repeated) != len(set(repeated)):
            raise AssertionError(f"week {number} repeats a template")
        return
    if days != STANDARD_DAYS:
        raise AssertionError(f"week {number} days are {days}")
    by_day = {session["day_of_week"]: session["template_id"] for session in week}
    for day in EASY_DAYS:
        if by_day[day] != RECOVERY:
            raise AssertionError(f"week {number} {day} is {by_day[day]}")
    if by_day["Saturday"] not in LONG_RUNS:
        raise AssertionError(f"week {number} Saturday is {by_day['Saturday']}")
    for day in QUALITY_DAYS:
        template_id = by_day[day]
        if families[template_id] == "aerobic" or template_id in LONG_RUNS:
            raise AssertionError(f"week {number} {day} is not quality")


def test_calendar_dates() -> None:
    full = sequence("2:02.9", START, "1:55.0", GOAL_DAY)
    if full["start_date"] != START.isoformat():
        raise AssertionError("start_date was not kept")
    if full["sessions"][0]["date"] != "2026-04-19":
        raise AssertionError("a Sunday start did not open on the start date")
    previous = None
    for session in full["sessions"]:
        held = date.fromisoformat(session["date"])
        if previous is not None and held <= previous:
            raise AssertionError("sessions are not in date order")
        if held > GOAL_DAY:
            raise AssertionError("a session is after the goal date")
        previous = held

    wednesday = date(2026, 4, 22)
    partial = sequence("2:02.9", wednesday, "1:55.0", GOAL_DAY)
    if partial["season_length_weeks"] != full["season_length_weeks"]:
        raise AssertionError("a mid-week start changed the season length")
    opener = _weeks(partial)[0]
    if [session["day_of_week"] for session in opener] != [
        "Wednesday",
        "Thursday",
        "Saturday",
    ]:
        raise AssertionError("week 1 kept days before the start date")
    if [session["date"] for session in opener] != [
        "2026-04-22",
        "2026-04-23",
        "2026-04-25",
    ]:
        raise AssertionError("week 1 dates are not the calendar days")
    full_weeks = _weeks(full)
    part_weeks = _weeks(partial)
    opener_by_day = {
        session["day_of_week"]: session["template_id"] for session in full_weeks[0]
    }
    for session in opener:
        if session["template_id"] != opener_by_day[session["day_of_week"]]:
            raise AssertionError("week 1 changed a template")
    for number, (whole, cut) in enumerate(zip(full_weeks, part_weeks), start=1):
        if number == 1:
            continue
        if _id_list(whole) != _id_list(cut):
            raise AssertionError(f"week {number} templates changed")
        if _phase(whole) < 8 and [session["day_of_week"] for session in cut] != STANDARD_DAYS:
            raise AssertionError(f"week {number} is not a full Sunday–Saturday week")
        sunday = START + timedelta(weeks=number - 1)
        for session in cut:
            index = (
                "Sunday",
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
            ).index(session["day_of_week"])
            if session["date"] != (sunday + timedelta(days=index)).isoformat():
                raise AssertionError(f"week {number} date does not match the day")
    if adapt(partial, 6, "on track")["sessions"] != partial["sessions"]:
        raise AssertionError("on track changed a partial first week")

    friday = date(2026, 4, 24)
    goal = friday + timedelta(days=7)
    short = sequence("2:02.9", friday, "1:55.0", goal)
    if short["season_length_weeks"] != 2:
        raise AssertionError("the next Friday was not two calendar weeks")
    opener = [session for session in short["sessions"] if session["week_number"] == 1]
    if [session["day_of_week"] for session in opener] != ["Saturday"]:
        raise AssertionError("week 1 kept a day before the start date")
    if opener[0]["date"] != "2026-04-25" or opener[0]["template_id"] != "aer_4000_r0_x1":
        raise AssertionError("the opening taper week dropped its short Saturday")
    if short["sessions"][1]["date"] != "2026-04-26":
        raise AssertionError("the next week did not open on Sunday")
    if short["sessions"][-1]["date"] != goal.isoformat() or short["sessions"][-1]["template_id"] != "rr_800_r0_x1":
        raise AssertionError("the race missed the goal date")
    for session in short["sessions"]:
        if date.fromisoformat(session["date"]) < friday:
            raise AssertionError("a taper session is before the start date")
    if adapt(short, 1, "on track")["sessions"] != short["sessions"]:
        raise AssertionError("on track changed the opening Saturday")
    moved = adapt(short, 1, "not_hitting")
    moved_opener = [session for session in moved["sessions"] if session["week_number"] == 1]
    if [session["day_of_week"] for session in moved_opener] != ["Saturday"]:
        raise AssertionError("adaptation restored days before the start date")
    if any(date.fromisoformat(session["date"]) < friday for session in moved["sessions"]):
        raise AssertionError("adaptation dated a session before the start date")


def test_quality_weights() -> None:
    """Higher primary-capacity weight wins a quality day. Equal weights do not."""
    plan = sequence("2:02.9", START, "1:55.0", GOAL_DAY)
    weeks = _weeks(plan)
    by_phase: dict[int, list[list[dict]]] = {}
    for week in weeks:
        by_phase.setdefault(_phase(week), []).append(week)

    def day(week: list[dict], name: str) -> dict:
        for session in week:
            if session["day_of_week"] == name:
                return session
        raise AssertionError(f"{name} is missing")

    # speed 0.16 over max velocity 0.10. Thursday has nothing left to compare.
    first = by_phase[1][0]
    if day(first, "Tuesday")["template_id"] != "spd_150_r150_x8":
        raise AssertionError("phase 1 Tuesday did not prefer speed")
    if "capacity_weight" not in day(first, "Tuesday")["reason_codes"]:
        raise AssertionError("phase 1 Tuesday did not record the weight")
    if day(first, "Thursday")["template_id"] != "mv_60_r120_x10":
        raise AssertionError("phase 1 Thursday is not max velocity")
    if "capacity_weight" in day(first, "Thursday")["reason_codes"]:
        raise AssertionError("phase 1 Thursday recorded a weight it did not use")
    if "capacity_weight" in day(first, "Sunday")["reason_codes"]:
        raise AssertionError("the easy day recorded a quality-day weight")
    if "capacity_weight" in day(first, "Saturday")["reason_codes"]:
        raise AssertionError("the long run recorded a quality-day weight")

    # aerobic power 0.16 over threshold 0.07. Same-weight threshold rotation stays.
    # The anaerobic meter cap does not price this pair out.
    menu = _menu()
    slot = {"phase": 3, "index": 0, "count": 1, "last": False}
    chosen, weighted = _choose_quality(slot, menu)
    if chosen != ["ap_600_r75_x6", "thr_1000_r60_x5"] or "aerobic_power" not in weighted:
        raise AssertionError((chosen, weighted))
    if "threshold" in weighted:
        raise AssertionError("phase 3 Thursday recorded a weight it did not use")
    rotated, _rotated_weight = _choose_quality({**slot, "index": 1}, menu)
    if rotated[1] != "thr_1200_r60_x4":
        raise AssertionError(rotated)
    opening = by_phase[3][0]
    opening_ids = {session["template_id"] for session in opening}
    if "ap_600_r75_x6" not in opening_ids or "thr_1000_r60_x5" not in opening_ids:
        raise AssertionError("phase 3 did not keep the aerobic-power and threshold pair")
    if "hard_session_cap" in day(opening, "Tuesday")["reason_codes"]:
        raise AssertionError("phase 3 named the hard-distance cap without an anaerobic cut")

    # speed endurance 0.28 then aerobic power 0.16. Rotation inside the weight stays.
    fifth = [(_id_list(week)[2], _id_list(week)[4]) for week in by_phase[5]]
    if fifth != [
        ("se_400_r90_x6", "ap_800_r90_x5"),
        ("se_500_r120_x4", "ap_700_r90_x5"),
        ("se_400_r90_x6", "ap_700_r90_x5"),
    ]:
        raise AssertionError(f"phase 5 rotation changed: {fifth}")
    if "capacity_weight" not in day(by_phase[5][0], "Tuesday")["reason_codes"]:
        raise AssertionError("phase 5 Tuesday did not record the weight")
    if "capacity_weight" in day(by_phase[5][0], "Thursday")["reason_codes"]:
        raise AssertionError("phase 5 Thursday recorded a weight it did not use")

    # speed endurance 0.28, then anaerobic 0.18 over speed 0.16.
    # The anaerobic meter cap may shorten the opening pair after phase 5.
    if not any(
        session["template_id"].startswith("an_")
        for week in by_phase[6]
        for session in week
    ):
        raise AssertionError("phase 6 placed no anaerobic-capacity session")
    if any("spd_150_r150_x8" in _id_list(week) for week in by_phase[6]):
        raise AssertionError("phase 6 kept the lower-weight speed day")
    if "hard_session_cap" not in day(by_phase[6][0], "Tuesday")["reason_codes"]:
        raise AssertionError("phase 6 did not name the anaerobic hard-distance cap")
    for week in by_phase[6]:
        quality = [
            session["template_id"]
            for session in week
            if session["day_of_week"] in ("Tuesday", "Thursday")
        ]
        if len(quality) != 2:
            raise AssertionError(f"phase 6 quality count changed: {quality}")

    # Race readiness is 0.02. Speed endurance stays on both pre-comp weeks.
    # rr_400 cannot share a week with se_400.
    for week in by_phase[7]:
        ids = _id_list(week)
        if "se_400_r90_x6" not in ids or "rr_300_r180_x3" not in ids:
            raise AssertionError(f"phase 7 did not prefer speed endurance: {ids}")
        if "rr_400_r240_x2" in ids:
            raise AssertionError("phase 7 paired the sharpen with speed endurance")
        if "capacity_weight" not in day(week, "Tuesday")["reason_codes"]:
            raise AssertionError("phase 7 Tuesday did not record the weight")

    # Taper quality prefers max velocity 0.10 over race readiness 0.02.
    # The race sits on the goal date. This goal is a Friday.
    taper = by_phase[8]
    if day(taper[0], "Tuesday")["template_id"] != "mv_60_r120_x10":
        raise AssertionError("taper Tuesday did not prefer max velocity")
    if "capacity_weight" not in day(taper[0], "Tuesday")["reason_codes"]:
        raise AssertionError("taper Tuesday did not record the weight")
    if day(taper[0], "Thursday")["template_id"] != "rr_300_r180_x3":
        raise AssertionError("taper Thursday is not the race-readiness touch")
    if "capacity_weight" in day(taper[0], "Thursday")["reason_codes"]:
        raise AssertionError("taper Thursday recorded a weight it did not use")
    if day(taper[1], "Tuesday")["template_id"] != "mv_60_r120_x10":
        raise AssertionError("race week quality did not prefer max velocity")
    race = day(taper[1], "Friday")
    if race["template_id"] != "rr_800_r0_x1" or race["date"] != GOAL_DAY.isoformat():
        raise AssertionError("the race left the goal date")
    if "race_on_goal_date" not in race["reason_codes"]:
        raise AssertionError("the race did not name the goal date")
    if "capacity_weight" in race["reason_codes"]:
        raise AssertionError("the race recorded a quality-day weight")


def _saturday(week: list[dict]) -> dict:
    for session in week:
        if session["day_of_week"] == "Saturday":
            return session
    raise AssertionError("Saturday is missing")


def test_saturday_long_run_buildup() -> None:
    """9.5 km, then at most 500 m a week, hold at 20 km. Phase 8 has no long run.

    Total weekly distance may hold or step the long run down. A shorter
    Saturday is only legal when 500 m more would rise more than 10%.
    """
    menu = {template["id"] for template in load_menu()}
    if not LONG_RUNS <= menu:
        raise AssertionError("a Saturday long run is not on the frozen menu")
    if work_meters("aer_9500_r0_x1") != 9500 or work_meters("aer_20000_r0_x1") != 20000:
        raise AssertionError("work_meters did not read the long-run id")
    plan = sequence("2:02.9", START, "1:55.0", GOAL_DAY)
    weeks = _weeks(plan)
    distances: list[int] = []
    for number, week in enumerate(weeks, start=1):
        phase = _phase(week)
        saturday = _saturday(week) if any(session["day_of_week"] == "Saturday" for session in week) else None
        if phase == 8:
            if saturday and saturday["template_id"].startswith("aer_"):
                if distances and work_meters(saturday["template_id"]) >= distances[-1][0]:
                    raise AssertionError(f"taper week {number} kept a long run")
            continue
        if saturday is None:
            raise AssertionError(f"week {number} has no Saturday")
        template_id = saturday["template_id"]
        if template_id not in LONG_RUNS:
            raise AssertionError(f"week {number} Saturday is {template_id}")
        if "weekly_aerobic_long_run" not in saturday["reason_codes"]:
            raise AssertionError(f"week {number} long run has no reason")
        outcome = saturday["target_outcome"]
        if "talkable" not in outcome:
            raise AssertionError(f"week {number} outcome is {outcome}")
        meters = work_meters(template_id)
        if meters >= 12000 and "not a long threshold" not in outcome:
            raise AssertionError(f"week {number} outcome is {outcome}")
        if meters < 12000 and "not a long threshold" in outcome:
            raise AssertionError(f"week {number} outcome is {outcome}")
        ids = _id_list(week)
        if ids.count(template_id) != 1:
            raise AssertionError(f"week {number} repeats {template_id}")
        distances.append((meters, _volume(week)))
    if distances[0][0] != 9500:
        raise AssertionError(f"week 1 Saturday is {distances[0][0]} m")
    for (previous, prev_volume), (current, volume) in zip(distances, distances[1:]):
        if volume * 10 > prev_volume * 11:
            raise AssertionError(f"total distance rose from {prev_volume} to {volume}")
        if current - previous > 500:
            raise AssertionError(f"the long run jumped from {previous} to {current}")
        if current == previous + 500 or (current == previous and current == 20000):
            continue
        if (volume + 500) * 10 <= prev_volume * 11:
            raise AssertionError(f"Saturday stayed at {current} m when 500 m more fit")
    if all(meters != 20000 for meters, _volume in distances):
        raise AssertionError("a full season never reached 20 km")
    if distances[-1][0] != 20000:
        raise AssertionError("the last training week did not hold 20 km")

    wednesday = date(2026, 4, 22)
    partial = sequence("2:02.9", wednesday, "1:55.0", GOAL_DAY)
    opener = _weeks(partial)[0]
    if _saturday(opener)["template_id"] != "aer_9500_r0_x1":
        raise AssertionError("a mid-week start changed the first Saturday")

    short = sequence("2:02.9", START, "1:55.0", START + timedelta(days=21))
    short_weeks = _weeks(short)
    if _phase(short_weeks[0]) >= 8:
        raise AssertionError("a three-week season had no training week")
    if _saturday(short_weeks[0])["template_id"] != "aer_9500_r0_x1":
        raise AssertionError("a short season did not start at 9.5 km")
    if any(session["template_id"] == "aer_20000_r0_x1" for week in short_weeks for session in week):
        raise AssertionError("a three-week season jumped to 20 km")
    for week in short_weeks:
        if _phase(week) == 8 and any(
            session["day_of_week"] == "Saturday"
            and session["template_id"].startswith("aer_")
            and work_meters(session["template_id"]) >= 9500
            for session in week
        ):
            raise AssertionError("the short taper kept a long run")


def test_long_run_stays_or_steps_down_one_rung() -> None:
    """A blocked total-distance step keeps last week. An ease moves 500 m, not back to 8 km."""
    menu = _menu()
    quality = ["spd_150_r150_x8", "mv_60_r120_x10"]
    base = work_meters("spd_150_r150_x8") + work_meters("mv_60_r120_x10") + 3 * work_meters(RECOVERY)
    # Previous total is 24.5 km. 10.5 km of long does not fit. 10 km does.
    kept = _best(quality, 1, 24500, 2, 0, menu, "aer_10000_r0_x1", base, 0)
    if "aer_10500_r0_x1" in kept or "aer_12000_r0_x1" in kept:
        raise AssertionError(f"a blocked step jumped to {kept}")
    if kept.count("aer_10000_r0_x1") != 1:
        raise AssertionError(f"the week did not keep 10 km: {kept}")

    week = quality + [RECOVERY, RECOVERY, RECOVERY, "aer_12000_r0_x1"]
    eased = _ease(week, 1, menu, None, None, 0)
    if "aer_11500_r0_x1" not in eased or "aer_12000_r0_x1" in eased:
        raise AssertionError(f"ease did not step down 500 m: {eased}")
    if "aer_9500_r0_x1" in eased:
        raise AssertionError(f"ease jumped down the ladder: {eased}")
    held = _ease(week, 1, menu, None, None, 10**9)
    if "aer_12000_r0_x1" not in held:
        raise AssertionError("ease stepped down through the floor")
    one = _ease(quality + [RECOVERY, RECOVERY, RECOVERY, "aer_5500_r0_x1"], 1, menu, None, None, 0)
    if "aer_5000_r0_x1" not in one or "aer_5500_r0_x1" in one:
        raise AssertionError(f"ease did not step from 5.5 km to 5 km: {one}")
    floor = _ease(quality + [RECOVERY, RECOVERY, RECOVERY, "aer_5000_r0_x1"], 1, menu, None, None, 0)
    if floor.count("aer_5000_r0_x1") != 4:
        raise AssertionError(f"ease went below 5 km: {floor}")


def test_seventeen_week_season() -> None:
    goal = START + timedelta(days=17 * 7)
    plan = sequence("2:02.9", START, "1:55.0", goal)
    if plan["season_length_weeks"] != 18:
        raise AssertionError("a Sunday 119 days later was not 18 calendar weeks")
    phases = [_phase(week) for week in _weeks(plan)]
    if phases != [1] * 4 + [2] * 3 + [3] * 3 + [4] * 3 + [5, 6, 7] + [8] * 2:
        raise AssertionError(f"an 18-week season skipped a phase: {phases}")
    race = [session for session in plan["sessions"] if session["template_id"] == "rr_800_r0_x1"]
    if len(race) != 1 or race[0]["date"] != goal.isoformat() or race[0]["day_of_week"] != "Sunday":
        raise AssertionError("the Sunday goal did not get the race")


def test_short_season() -> None:
    goal = START + timedelta(days=14)
    plan = sequence("2:02.9", START, "1:55.0", goal)
    weeks = _weeks(plan)
    # Sunday plus 14 days is the Sunday that opens the third week.
    if [_phase(week) for week in weeks] != [7, 8, 8]:
        raise AssertionError("14 days was not a training week and two taper weeks")
    if any(
        session["day_of_week"] == "Saturday"
        and session["template_id"].startswith("aer_")
        and work_meters(session["template_id"]) >= 9500
        for week in weeks
        if _phase(week) == 8
        for session in week
    ):
        raise AssertionError("the taper kept a long run")
    race = weeks[-1][-1]
    if race["template_id"] != "rr_800_r0_x1" or race["date"] != goal.isoformat():
        raise AssertionError("the race is not on the goal date")
    if any(session["date"] > goal.isoformat() for week in weeks for session in week):
        raise AssertionError("a session falls after the goal date")
    if _volume(weeks[-1]) * 10 > _volume(weeks[-2]) * 11:
        raise AssertionError("the race week rose more than 10%")


def test_adaptation() -> None:
    plan = sequence("2:02.9", START, "1:55.0", GOAL_DAY)
    held = adapt(plan, 10, "on track")
    if held["sessions"] != plan["sessions"]:
        raise AssertionError("on track changed the plan")
    if plan["sessions"][0]["template_id"] != sequence(
        "2:02.9", START, "1:55.0", GOAL_DAY
    )["sessions"][0]["template_id"]:
        raise AssertionError("adapt changed the caller's plan")

    moved = adapt(plan, 37, "not_hitting")
    moved_phases = [_phase(week) for week in _weeks(moved)]
    # Week 37 is a phase-4 week. One boundary moves one week later.
    # Week 39 joins phase 4. Phase 8 stays the taper, and the race stays.
    if moved_phases[37:] != [4, 4, 5, 5, 6, 6, 6, 7, 7, 8, 8]:
        raise AssertionError(f"not hitting moved to {moved_phases[37:]}")
    if any("moved_back_one_phase" in session["reason_codes"] for session in moved["sessions"]):
        raise AssertionError("not hitting still moved a whole phase")
    if not any("moved_back_one_week" in session["reason_codes"] for session in moved["sessions"]):
        raise AssertionError("not hitting did not record the one-week slide")
    if moved_phases[:37] != [_phase(week) for week in _weeks(plan)[:37]]:
        raise AssertionError("not hitting rewrote the judged weeks")
    _assert_ten_percent(moved)

    smashed = adapt(plan, 28, "Smashing")
    smashed_phases = [_phase(week) for week in _weeks(smashed)]
    # Week 28 is a phase-3 week. The next boundary moves one week earlier.
    # Week 29 joins phase 4. Phase 8 stays the last two weeks.
    if smashed_phases[28:] != [4] * 10 + [5] * 3 + [6] * 3 + [7] * 2 + [8] * 2:
        raise AssertionError(f"smashing moved to {smashed_phases[28:]}")
    if any("advanced_one_phase" in session["reason_codes"] for session in smashed["sessions"]):
        raise AssertionError("smashing still advanced a whole phase")
    if not any("skipped_ahead_one_week" in session["reason_codes"] for session in smashed["sessions"]):
        raise AssertionError("smashing did not record the one-week skip")
    _assert_ten_percent(smashed)

    same = adapt(plan, plan["season_length_weeks"], ["not hitting", "smashing"])
    if same["sessions"] != plan["sessions"]:
        raise AssertionError("the last week changed the finished season")
    race = [session for session in same["sessions"] if session["template_id"] == "rr_800_r0_x1"]
    if len(race) != 1 or race[0]["date"] != GOAL_DAY.isoformat():
        raise AssertionError("adapt moved the race off the goal date")


def test_taper_cuts_about_42_then_60_percent() -> None:
    """LF1. Easy days and a short weekend run stay. Quality reps stay.

    A full season's last training week is the baseline. The first taper week
    is cut by about 42%. The race week is cut by about 60%. Dropping the easy
    days and the weekend run was about a 96% cut.
    """
    plan = sequence("2:02.9", START, "1:55.0", GOAL_DAY)
    weeks = _weeks(plan)
    baseline = _volume(weeks[-3])
    first = _volume(weeks[-2])
    race = _volume(weeks[-1])
    first_cut = (baseline - first) / baseline
    race_cut = (baseline - race) / baseline
    if not 0.40 <= first_cut <= 0.45:
        raise AssertionError(f"first taper cut was {first_cut:.1%}, not about 42%")
    if not 0.58 <= race_cut <= 0.62:
        raise AssertionError(f"race-week cut was {race_cut:.1%}, not about 60%")
    if first_cut > 0.70 or race_cut > 0.70:
        raise AssertionError("the taper still drops almost the whole week")
    training_saturday = work_meters(_saturday(weeks[-3])["template_id"])
    weekend = _saturday(weeks[-2])
    if not weekend["template_id"].startswith("aer_"):
        raise AssertionError("the short weekend run was dropped")
    if work_meters(weekend["template_id"]) >= training_saturday:
        raise AssertionError("the weekend run was not shortened")
    race = next(session for session in weeks[-1] if session["template_id"] == "rr_800_r0_x1")
    if race["date"] != GOAL_DAY.isoformat() or race["day_of_week"] != "Friday":
        raise AssertionError("the race left the Friday goal")
    for week in weeks[-2:]:
        for day in EASY_DAYS:
            session = next(item for item in week if item["day_of_week"] == day)
            if not session["template_id"].startswith("aer_"):
                raise AssertionError(f"{day} did not stay easy")
            if "taper_volume" not in session["reason_codes"]:
                raise AssertionError(f"{day} did not record taper volume")
        tuesday = next(item for item in week if item["day_of_week"] == "Tuesday")
        if tuesday["template_id"] != "mv_60_r120_x10" or work_meters(tuesday["template_id"]) != 600:
            raise AssertionError("taper quality intensity changed")
    thursday = next(item for item in weeks[-2] if item["day_of_week"] == "Thursday")
    if thursday["template_id"] != "rr_300_r180_x3" or work_meters(thursday["template_id"]) != 900:
        raise AssertionError("taper Thursday intensity changed")


def test_taper_volume_works_for_any_session_count() -> None:
    """The cut keeps every easy day it is given. It does not assume six sessions."""
    menu = _menu()
    quality = ["mv_60_r120_x10", "rr_300_r180_x3"]
    for easy_count in (1, 2, 3, 4, 5, 6):
        baseline = easy_count * work_meters(RECOVERY) + 16000 + 1500
        planned = plan_taper_volume(
            fixed_meters=1500,
            easy_count=easy_count,
            weekend_ceiling=16000,
            baseline=baseline,
            race_week=False,
        )
        if len(planned["easy_meters"]) != easy_count:
            raise AssertionError(f"{easy_count} easy days became {planned['easy_meters']}")
        if planned["weekend_meters"] is None or planned["weekend_meters"] >= 16000:
            raise AssertionError(f"{easy_count} lost the short weekend run")
        if planned["keep_percent"] != 58:
            raise AssertionError("the first taper week is not the 42% cut")
        total = 1500 + sum(planned["easy_meters"]) + planned["weekend_meters"]
        if total <= 1500:
            raise AssertionError("the taper kept only the quality sessions")
        race = plan_taper_volume(
            fixed_meters=1400,
            easy_count=easy_count,
            weekend_ceiling=None,
            baseline=baseline,
            race_week=True,
        )
        if len(race["easy_meters"]) != easy_count or race["weekend_meters"] is not None:
            raise AssertionError(f"race week did not keep {easy_count} easy days")
        if race["keep_percent"] != 40:
            raise AssertionError("race week is not the 60% cut")
        # Two quality days, the easy days, and Saturday fill at most seven days.
        if easy_count > 4:
            continue
        ids = list(quality)
        for meters in planned["easy_meters"]:
            ids.append(f"aer_{meters}_r0_x1")
        ids.append(f"aer_{planned['weekend_meters']}_r0_x1")
        placed = _place_taper(ids, menu)
        placed_easy = [day for day, _template in placed if day in ("Sunday", "Monday", "Wednesday", "Friday")]
        if len(placed_easy) != easy_count:
            raise AssertionError(f"placement dropped an easy day from {easy_count}")
        if placed[-1] != ("Saturday", f"aer_{planned['weekend_meters']}_r0_x1"):
            raise AssertionError(f"placement dropped the weekend run: {placed}")
        if ("Tuesday", "mv_60_r120_x10") not in placed:
            raise AssertionError("placement changed the quality session")


def _assert_ten_percent(plan: dict) -> None:
    menu = {template["id"]: template["family"] for template in load_menu()}
    weeks = _weeks(plan)
    previous_volume = None
    previous_hard = None
    for number, week in enumerate(weeks, start=1):
        volume = _volume(week)
        hard = _hard(week, menu)
        if previous_volume is not None and volume * 10 > previous_volume * 11:
            raise AssertionError(f"adapted week {number} broke the volume cap")
        if previous_hard is not None and hard * 10 > previous_hard * 11:
            raise AssertionError(f"adapted week {number} broke the hard-load cap")
        phase = _phase(week)
        ids = _id_list(week)
        if phase < 8:
            saturday = next(session for session in week if session["day_of_week"] == "Saturday")
            if saturday["template_id"] not in LONG_RUNS:
                raise AssertionError(f"adapted week {number} lost its one long run")
        if phase == 8 and any(template_id.startswith(BANNED_TAPER) for template_id in ids):
            raise AssertionError("adapted taper added hard specific work")
        _assert_week_shape(number, week, phase, menu)
        for session in week:
            if session["template_id"] not in menu:
                raise AssertionError("adapt invented a template")
        previous_volume = volume
        previous_hard = hard


if __name__ == "__main__":
    test_lengths()
    test_dates_and_times()
    test_plan_rules()
    test_calendar_dates()
    test_quality_weights()
    test_saturday_long_run_buildup()
    test_long_run_stays_or_steps_down_one_rung()
    test_seventeen_week_season()
    test_short_season()
    test_adaptation()
    test_taper_cuts_about_42_then_60_percent()
    test_taper_volume_works_for_any_session_count()
    print("season ok")
