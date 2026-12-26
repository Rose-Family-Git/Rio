# test_v8_prescribed_season.py — Rio's own quality sessions classify as written.

"""Synthetic season laps only. Printed targets come from workout_times."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.classify import classify
from engines.pace import family_fraction, parse_mark, workout_recipe, workout_times
from engines.pace_config import get_pace_config
from engines.season import sequence
from ui.season_efforts import pace_kwargs_for

START = date(2026, 12, 13)
GOAL_DATE = date(2027, 3, 19)
CURRENT = "2:02.9"
GOAL = "1:55.0"
TT_DAY = date(2026, 12, 20)
ATHLETE = {"profile_mark": CURRENT}
PREFIX = {
    "mv": "max_velocity",
    "spd": "speed",
    "rr": "race_readiness",
    "se": "speed_endurance",
    "an": "anaerobic_capacity",
    "ap": "aerobic_power",
    "thr": "threshold",
}


def _plan():
    return sequence(CURRENT, START.isoformat(), GOAL, GOAL_DATE.isoformat())


def _quality_sessions(plan: dict) -> list[dict]:
    found = []
    for session in plan["sessions"]:
        template = session["template_id"]
        if template.startswith("aer_") or template == "rr_800_r0_x1":
            continue
        found.append(session)
    return found


def _efforts(after_tt: bool, day: date) -> list[dict]:
    if not after_tt or day < TT_DAY:
        return []
    return [
        {
            "on": TT_DAY.isoformat(),
            "seconds": 120.0,
            "distance_m": 800,
            "kind": "time_trial",
            "source": "rio",
        }
    ]


def _athlete(after_tt: bool, day: date) -> dict:
    who = dict(ATHLETE)
    efforts = _efforts(after_tt, day)
    if efforts:
        who["efforts"] = efforts
    return who


def _context(day: date, after_tt: bool) -> dict:
    efforts = _efforts(after_tt, day)
    kwargs = pace_kwargs_for(
        start_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DATE,
        on=day,
        efforts=efforts,
    )
    return {
        "goal_mark": GOAL,
        "current_mark": CURRENT,
        "start_date": START.isoformat(),
        "goal_date": GOAL_DATE.isoformat(),
        "pace_in_use_seconds": kwargs.get("pace_in_use_seconds"),
        "date": day.isoformat(),
    }


def _laps_for(template_id: str, day: date, after_tt: bool) -> list[dict]:
    ctx = _context(day, after_tt)
    times = workout_times(
        template_id,
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DATE,
        on=day,
        pace_in_use_seconds=ctx.get("pace_in_use_seconds"),
    )
    if times is None:
        raise AssertionError(template_id)
    recipe = workout_recipe(template_id)
    rest = times["rest_seconds"]
    laps = []
    for index, rep in enumerate(times["reps"]):
        laps.append(
            {
                "distance_m": rep["meters"],
                "seconds": float(rep["seconds"]),
                "rest_s": 0 if index == len(times["reps"]) - 1 else rest,
            }
        )
    if recipe is None or len(laps) != len(recipe["distances"]):
        raise AssertionError((template_id, laps, recipe))
    return laps


def _classify_session(session: dict, *, planned: bool, after_tt: bool) -> dict:
    day = date.fromisoformat(session["date"])
    payload = {"laps": _laps_for(session["template_id"], day, after_tt), **_context(day, after_tt)}
    if planned:
        payload["planned_template_id"] = session["template_id"]
    return classify(payload, _athlete(after_tt, day), day)


def _expected(template_id: str) -> str:
    return PREFIX[template_id.split("_", 1)[0]]


def _assert_season(*, planned: bool, after_tt: bool) -> list[tuple]:
    sessions = _quality_sessions(_plan())
    if len(sessions) != 27:
        raise AssertionError(len(sessions))
    misses = []
    for session in sessions:
        result = _classify_session(session, planned=planned, after_tt=after_tt)
        want = _expected(session["template_id"])
        if result["family"] != want:
            misses.append((session["date"], session["template_id"], result["family"], want, result["reason_codes"]))
        if "score" in result or "probability" in result or "readiness" in result:
            raise AssertionError(result)
    return misses


def test_prescribed_season_matches_with_the_planned_template() -> None:
    misses = _assert_season(planned=True, after_tt=False)
    if misses:
        raise AssertionError(misses)


def test_prescribed_season_matches_without_the_planned_template() -> None:
    misses = _assert_season(planned=False, after_tt=False)
    if misses:
        raise AssertionError(misses)


def test_prescribed_season_after_a_two_minute_trial_with_plan() -> None:
    misses = _assert_season(planned=True, after_tt=True)
    if misses:
        raise AssertionError(misses)


def test_prescribed_season_after_a_two_minute_trial_without_plan() -> None:
    misses = _assert_season(planned=False, after_tt=True)
    if misses:
        raise AssertionError(misses)


def _day_session(template_id: str) -> dict:
    for session in _quality_sessions(_plan()):
        if session["template_id"] == template_id:
            return session
    raise AssertionError(template_id)


def _payload_on(template_id: str, laps: list[dict]) -> tuple[dict, dict, date]:
    session = _day_session(template_id)
    day = date.fromisoformat(session["date"])
    payload = {"laps": laps, "planned_template_id": template_id, **_context(day, False)}
    return payload, _athlete(False, day), day


def test_speed_day_jog_is_not_speed() -> None:
    session = _day_session("spd_150_r150_x8")
    day = date.fromisoformat(session["date"])
    laps = []
    for index in range(8):
        laps.append({"distance_m": 150, "seconds": 60.0, "rest_s": 0 if index == 7 else 150})
    payload, athlete, on = _payload_on("spd_150_r150_x8", laps)
    result = classify(payload, athlete, on)
    if result["family"] == "speed":
        raise AssertionError(result)


def test_ap_day_at_threshold_is_not_aerobic_power() -> None:
    session = _day_session("ap_600_r75_x6")
    day = date.fromisoformat(session["date"])
    line = family_fraction("thr", parse_mark(CURRENT))
    seconds = float(parse_mark(CURRENT) * line * 600 / 800)
    laps = [{"distance_m": 600, "seconds": seconds, "rest_s": 0 if index == 5 else 75} for index in range(6)]
    payload, athlete, on = _payload_on("ap_600_r75_x6", laps)
    result = classify(payload, athlete, on)
    if result["family"] == "aerobic_power":
        raise AssertionError(result)


def test_ap_day_at_anaerobic_pace_is_not_aerobic_power() -> None:
    band = float(get_pace_config().bands["anaerobic"])
    seconds = float(600 * float(parse_mark(CURRENT)) / 800 * band)
    laps = [{"distance_m": 600, "seconds": seconds, "rest_s": 0 if index == 5 else 75} for index in range(6)]
    payload, athlete, on = _payload_on("ap_600_r75_x6", laps)
    result = classify(payload, athlete, on)
    if result["family"] == "aerobic_power":
        raise AssertionError(result)
    if result["family"] not in ("anaerobic_capacity", "unsure"):
        raise AssertionError(result)


def test_rr_day_much_slower_is_not_race_readiness() -> None:
    session = _day_session("rr_300_r180_x3")
    day = date.fromisoformat(session["date"])
    laps = _laps_for("rr_300_r180_x3", day, False)
    slow = []
    for index, lap in enumerate(laps):
        slow.append({**lap, "seconds": lap["seconds"] * 1.10})
    payload, athlete, on = _payload_on("rr_300_r180_x3", slow)
    result = classify(payload, athlete, on)
    if result["family"] == "race_readiness":
        raise AssertionError(result)


def test_race_pace_300s_with_short_rest_are_speed_endurance() -> None:
    ref = parse_mark(CURRENT)
    seconds = float(300 * ref / 800)
    laps = [{"distance_m": 300, "seconds": seconds, "rest_s": 0 if index == 5 else 90} for index in range(6)]
    result = classify({"laps": laps, "date": "2026-12-15", **_context(date(2026, 12, 15), False)}, ATHLETE, date(2026, 12, 15))
    if result["family"] != "speed_endurance":
        raise AssertionError(result)


def test_max_velocity_day_stays_max_velocity() -> None:
    session = _day_session("mv_60_r120_x10")
    day = date.fromisoformat(session["date"])
    ref = parse_mark(CURRENT)
    band = float(get_pace_config().bands["max_velocity"])
    seconds = float(150 * float(parse_mark(GOAL)) / 800 * band)
    laps = [{"distance_m": 150, "seconds": seconds, "rest_s": 0 if index == 7 else 90} for index in range(8)]
    payload = {"laps": laps, "planned_template_id": "mv_60_r120_x10", **_context(day, False)}
    result = classify(payload, _athlete(False, day), day)
    if result["family"] != "max_velocity":
        raise AssertionError(result)


def test_wrong_distance_on_an_ap_day_is_not_forced() -> None:
    session = _day_session("ap_600_r75_x6")
    day = date.fromisoformat(session["date"])
    laps = [{"distance_m": 200, "seconds": 40.0, "rest_s": 0 if index == 5 else 75} for index in range(6)]
    payload, athlete, on = _payload_on("ap_600_r75_x6", laps)
    result = classify(payload, athlete, on)
    if result["family"] == "aerobic_power":
        raise AssertionError(result)


def test_rr_150_on_target_is_race_readiness() -> None:
    day = date(2027, 2, 25)
    times = workout_times(
        "rr_150_r180_x4",
        current_mark=CURRENT,
        goal_mark=GOAL,
        start=START,
        goal_date=GOAL_DATE,
        on=day,
        pace_in_use_seconds=_context(day, False).get("pace_in_use_seconds"),
    )
    if times is None:
        raise AssertionError("rr_150_r180_x4")
    laps = []
    for index, rep in enumerate(times["reps"]):
        laps.append(
            {
                "distance_m": rep["meters"],
                "seconds": float(rep["seconds"]),
                "rest_s": 0 if index == len(times["reps"]) - 1 else times["rest_seconds"],
            }
        )
    payload = {"laps": laps, **_context(day, False)}
    result = classify(payload, ATHLETE, day)
    if result["family"] != "race_readiness":
        raise AssertionError(result)
