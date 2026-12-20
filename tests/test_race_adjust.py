# test_race_adjust.py — one swap a week for two non-taper weeks, then undo.

"""Behind splits swap one phase-menu template in each of the next two
non-taper weeks. Taper, caps, a done day, a lock, and a race day stay.
No splits only re-anchors the 800. Keep my plan puts the plan back.
"""

from __future__ import annotations

import json
import os
import sys
from copy import deepcopy
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.insight_flow import reject_score
from api.main import create_app
from api.team_store import CONSENT_VERSION, NOTICE_TEXT
from engines.season import (
    LOCK_REASON,
    check_season,
    replay_stored_season,
    sequence,
    templates_for_phase_day,
    work_meters,
)
from engines.season import _family_of
from ui.cloud_store import MemoryDirectory
from ui.ease import EASED
from ui.race_adjust import BOUND, HELD, KEEP, SWAPPED, TIME_ONLY, apply_race_adjustment
from ui.races import add_race
from ui.settings import local_today

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
CURRENT = "2:02.9"
GOAL_TIME = "1:55.0"
RACE_DAY = "2027-01-23"
RACE_TODAY = date(2027, 1, 23)
TAPER_DAY = "2027-03-06"
SLOW = "28.4 / 59.9 / 1:32.1 / 2:04.2"
ON_TRACK = "26.3 / 55.5 / 1:25.3 / 1:55.0"
AHEAD = "23.7 / 50.0 / 1:16.8 / 1:43.5"
_BANNED = ("score", "probability", "readiness", "readiness_score", "mark")
_PRIVATE = ("session_undo", "hard_day_noted", "race_adjust_undo")


def _plan() -> dict:
    return sequence(CURRENT, START, GOAL_TIME, GOAL)


def _bytes(plan: object) -> bytes:
    return json.dumps(plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _week(plan: dict, number: int) -> list[dict]:
    return [session for session in plan["sessions"] if session["week_number"] == number]


def _ids(plan: dict, number: int) -> list[tuple]:
    return [(session["date"], session["template_id"]) for session in _week(plan, number)]


def _swapped(plan: dict) -> list[dict]:
    return [
        session
        for session in plan["sessions"]
        if SWAPPED in session["reason_codes"]
    ]


def _banned(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _BANNED:
                raise AssertionError(key)
            _banned(item)
        return
    if isinstance(value, list):
        for item in value:
            _banned(item)


def _meters(plan: dict, number: int) -> tuple[int, int, int]:
    total = 0
    hard_m = 0
    hard = 0
    for session in _week(plan, number):
        meters = work_meters(session["template_id"])
        total += meters
        if _family_of(session["template_id"]) != "aerobic":
            hard_m += meters
            hard += 1
    return total, hard_m, hard


def _phase(session: dict) -> int:
    for code in session["reason_codes"]:
        if code.startswith("phase_") and code[6:].isdigit():
            return int(code[6:])
    raise AssertionError(session["reason_codes"])


def test_one_swap_per_week_and_the_third_week_stays() -> None:
    plan = _plan()
    before = deepcopy(plan)
    race_day = "2026-10-25"
    race_today = date(2026, 10, 25)
    result = apply_race_adjustment(plan, race_day, GOAL_TIME, SLOW, None, race_today)
    if plan != before:
        raise AssertionError("the caller's plan was edited")
    if not result["changed"] or result["reason_code"] != SWAPPED:
        raise AssertionError(result["reason_code"])
    if result["weeks"] != [29, 30]:
        raise AssertionError(result["weeks"])
    _banned(result)
    found = _swapped(result["plan"])
    by_week: dict[int, list] = {}
    for session in found:
        by_week.setdefault(session["week_number"], []).append(session)
    if sorted(by_week) != [29, 30]:
        raise AssertionError(sorted(by_week))
    for week, rows in by_week.items():
        if len(rows) != 1:
            raise AssertionError((week, rows))
        session = rows[0]
        phase = _phase(session)
        menu = templates_for_phase_day(phase, session["day_of_week"])
        if session["template_id"] not in menu:
            raise AssertionError((session["template_id"], menu))
        prior = next(item for item in result["swaps"] if item["date"] == session["date"])
        if work_meters(session["template_id"]) > work_meters(prior["from_template"]):
            raise AssertionError(prior)
    if _ids(result["plan"], 31) != _ids(plan, 31):
        raise AssertionError("a third week changed")
    later = apply_race_adjustment(plan, "2026-11-01", GOAL_TIME, SLOW, None, date(2026, 11, 1))
    if not any(swap["week"] == 31 for swap in later["swaps"]):
        raise AssertionError("week 31 could not swap, so the cap was not shown")
    if _ids(result["plan"], 47) != _ids(plan, 47) or _ids(result["plan"], 48) != _ids(plan, 48):
        raise AssertionError("the taper changed")
    check_season(result["plan"])
    again = apply_race_adjustment(result["plan"], race_day, GOAL_TIME, SLOW, None, race_today)
    if again["changed"] or again["reason_code"] != BOUND or _swapped(again["plan"]) != found:
        raise AssertionError("a repeat tap swapped again")


def test_taper_weeks_are_not_swapped() -> None:
    plan = _plan()
    result = apply_race_adjustment(plan, TAPER_DAY, GOAL_TIME, SLOW, None, date(2027, 3, 6))
    if result["changed"] or result["reason_code"] != BOUND or result["swaps"]:
        raise AssertionError(result["reason_code"])
    if _ids(result["plan"], 47) != _ids(plan, 47) or _ids(result["plan"], 48) != _ids(plan, 48):
        raise AssertionError("a taper week changed")
    if _swapped(result["plan"]):
        raise AssertionError("taper wrote a swap")


def test_caps_hold_when_the_only_shorter_template_breaks_the_season() -> None:
    plan = _plan()
    result = apply_race_adjustment(plan, "2027-02-20", GOAL_TIME, SLOW, None, date(2027, 2, 20))
    if result["weeks"] != [45, 46]:
        raise AssertionError(result["weeks"])
    check_season(result["plan"] if result["changed"] else plan)
    for number in range(1, plan["season_length_weeks"] + 1):
        if number not in {session["week_number"] for session in plan["sessions"]}:
            continue
        old = _meters(plan, number)
        new = _meters(result["plan"], number)
        if new[0] > old[0] or new[1] > old[1] or new[2] > old[2]:
            raise AssertionError((number, old, new))
    for session in result["plan"]["sessions"]:
        if session["template_id"] == "rr_400_r240_x2":
            mates = _ids(result["plan"], session["week_number"])
            if any(template_id == "se_400_r90_x6" for _day, template_id in mates):
                raise AssertionError("rr_400 stayed paired with se_400")
    # The easier rung of se_500 raises meters, so that step is not the swap.
    for swap in result["swaps"]:
        if swap["from_template"] == "se_500_r120_x4" and swap["template_id"] == "se_400_r90_x6":
            raise AssertionError(swap)


def test_on_track_ahead_and_no_splits_do_not_swap() -> None:
    plan = _plan()
    held = apply_race_adjustment(plan, RACE_DAY, GOAL_TIME, ON_TRACK, None, RACE_TODAY)
    ahead = apply_race_adjustment(plan, RACE_DAY, GOAL_TIME, AHEAD, None, RACE_TODAY)
    plain = apply_race_adjustment(plan, RACE_DAY, GOAL_TIME, None, None, RACE_TODAY)
    blank = apply_race_adjustment(plan, RACE_DAY, GOAL_TIME, "", None, RACE_TODAY)
    strava = apply_race_adjustment(
        plan,
        RACE_DAY,
        GOAL_TIME,
        {"strava_id": "1", "laps": [SLOW]},
        None,
        RACE_TODAY,
    )
    if held["reason_code"] != HELD or held["changed"] or held["plan"] is not plan:
        raise AssertionError(held["reason_code"])
    if ahead["reason_code"] != HELD or ahead["changed"]:
        raise AssertionError(ahead["reason_code"])
    for result in (plain, blank, strava):
        if result["reason_code"] != TIME_ONLY or result["changed"] or result["swaps"]:
            raise AssertionError(result["reason_code"])
        if result["plan"] is not plan:
            raise AssertionError("no splits built a new plan")
    _banned(held)
    _banned(plain)


def test_a_done_day_a_lock_and_a_race_day_stay() -> None:
    plan = _plan()
    tuesday = next(session for session in plan["sessions"] if session["date"] == "2027-01-26")
    locked = deepcopy(plan)
    for session in locked["sessions"]:
        if session["date"] == tuesday["date"]:
            session["reason_codes"] = list(session["reason_codes"]) + [LOCK_REASON]
    held = apply_race_adjustment(locked, RACE_DAY, GOAL_TIME, SLOW, None, RACE_TODAY)
    stayed = next(session for session in held["plan"]["sessions"] if session["date"] == tuesday["date"])
    if stayed["template_id"] != tuesday["template_id"] or SWAPPED in stayed["reason_codes"]:
        raise AssertionError("a coach lock was swapped")
    done = {tuesday["date"]: {"template_id": tuesday["template_id"], "completed": True}}
    skipped = apply_race_adjustment(plan, RACE_DAY, GOAL_TIME, SLOW, done, RACE_TODAY)
    if any(swap["date"] == tuesday["date"] for swap in skipped["swaps"]):
        raise AssertionError("a done session was swapped")
    raced = add_race(plan, {"date": tuesday["date"], "meters": 400})
    if not raced["ok"]:
        raise AssertionError(raced["reason_code"])
    adjusted = apply_race_adjustment(raced["plan"], RACE_DAY, GOAL_TIME, SLOW, None, RACE_TODAY)
    race_row = next(session for session in adjusted["plan"]["sessions"] if session["date"] == tuesday["date"])
    if race_row["template_id"] != "rr_400_r0_x1" or SWAPPED in race_row["reason_codes"]:
        raise AssertionError(race_row)
    goal = next(session for session in adjusted["plan"]["sessions"] if session["template_id"] == "rr_800_r0_x1")
    if goal["date"] != GOAL.isoformat() or SWAPPED in goal["reason_codes"]:
        raise AssertionError(goal)
    _banned(adjusted)


def test_keep_my_plan_restores_the_plan_and_a_repeat_does_not() -> None:
    directory, client, original = _open()
    today = date.fromisoformat(client.get("/seasons/current").json()["today"])
    plan = client.get("/seasons/current").json()["plan"]
    saturday = _saturday(plan, today)
    added = client.post("/seasons/current/races", json={"date": saturday, "meters": 400})
    if added.status_code != 200:
        raise AssertionError(added.text)
    seeded = added.json()
    before = _bytes(seeded["plan"])
    _public_ok(seeded["plan"])
    first = client.post(
        "/seasons/current/race-adjustment",
        json={"date": saturday, "splits": SLOW},
    )
    if first.status_code != 200:
        raise AssertionError(first.text)
    body = first.json()
    reject_score(body)
    _public_ok(body["plan"])
    _banned(body)
    if body["reason_code"] != SWAPPED or body["committed"] is not True:
        raise AssertionError(body["reason_code"])
    if body.get("keep") != KEEP:
        raise AssertionError(body.get("keep"))
    if _bytes(body["plan"]) == before:
        raise AssertionError("the adjustment did not change the plan")
    swapped = [
        session
        for session in body["plan"]["sessions"]
        if SWAPPED in session.get("reason_codes", [])
    ]
    weeks = {session["week_number"] for session in swapped}
    if len(swapped) != len(weeks) or len(weeks) > 2 or not weeks:
        raise AssertionError(weeks)
    stored = _stored(directory)
    if "race_adjust_undo" not in stored or "session_undo" in body["plan"]:
        raise AssertionError("the undo snapshot leaked or was not stored")
    repeat = client.post(
        "/seasons/current/race-adjustment",
        json={"date": saturday, "splits": SLOW},
    )
    if repeat.status_code != 200 or repeat.json().get("committed") is not False:
        raise AssertionError(repeat.text)
    if repeat.json().get("reason_code") != BOUND or repeat.json().get("keep") != KEEP:
        raise AssertionError(repeat.json().get("reason_code"))
    if _bytes(repeat.json()["plan"]) != _bytes(body["plan"]):
        raise AssertionError("a repeat tap changed the plan")
    if _note_rows(directory):
        raise AssertionError("the adjustment wrote a coach note")
    kept = client.post("/seasons/current/race-adjustment", json={"keep": KEEP})
    if kept.status_code != 200 or kept.json().get("reason_code") != "race_adjust_kept":
        raise AssertionError(kept.text)
    if _bytes(kept.json()["plan"]) != before:
        raise AssertionError("Keep my plan did not restore the plan")
    _public_ok(kept.json()["plan"])
    if "race_adjust_undo" in _stored(directory):
        raise AssertionError("undo left the snapshot on the plan")
    if _note_rows(directory):
        raise AssertionError("undo wrote a coach note")
    late = _stored(directory)
    # The snapshot is gone. A second keep is the day-passed refusal once we
    # put an old snapshot back, and the restored plan stays.
    late["race_adjust_undo"] = {
        "on": "1999-01-01",
        "race_date": saturday,
        "plan": json.loads(before),
    }
    refused = client.post("/seasons/current/race-adjustment", json={"keep": KEEP})
    if refused.status_code != 400 or refused.json().get("reason_code") != "race_adjust_undo_refused":
        raise AssertionError(refused.text)
    if "only available the same day" not in refused.json().get("detail", ""):
        raise AssertionError(refused.text)
    current = client.get("/seasons/current")
    if current.status_code != 200 or _bytes(current.json()["plan"]) != before:
        raise AssertionError("a late keep changed the plan")
    _public_ok(current.json()["plan"])


def test_no_splits_reanchors_the_800_and_leaves_the_plan() -> None:
    _directory, client, original = _open()
    race = next(session for session in original["sessions"] if session["template_id"] == "rr_800_r0_x1")
    before = _bytes(original)
    saved = client.post(
        "/seasons/current/race-adjustment",
        json={"date": race["date"], "time": "1:40.0"},
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    body = saved.json()
    reject_score(body)
    _public_ok(body["plan"])
    if body["reason_code"] != TIME_ONLY or "race_anchor_1pct" not in body["reason_codes"]:
        raise AssertionError(body.get("reason_codes"))
    if _bytes(body["plan"]) != before:
        raise AssertionError("a time with no splits changed the plan")
    if body.get("keep"):
        raise AssertionError("a time-only re-anchor offered undo")
    row = body["actuals"].get(race["date"])
    if not isinstance(row, dict) or row.get("committed") is not True or row.get("meters") != 800:
        raise AssertionError(row)
    if "mark" in row or body.get("marks"):
        raise AssertionError("a race time marked the day")
    _banned(row)
    taper = [session for session in body["plan"]["sessions"] if "taper_volume" in session["reason_codes"]]
    original_taper = [session for session in original["sessions"] if "taper_volume" in session["reason_codes"]]
    if taper != original_taper:
        raise AssertionError("the taper changed")


def test_a_score_or_a_mark_on_the_body_is_refused() -> None:
    _directory, client, original = _open()
    race = next(session for session in original["sessions"] if session["template_id"] == "rr_800_r0_x1")
    before = _bytes(original)
    for key in _BANNED:
        refused = client.post(
            "/seasons/current/race-adjustment",
            json={"date": race["date"], "time": "1:40.0", key: 1},
        )
        if refused.status_code != 400:
            raise AssertionError((key, refused.text))
    other = next(session for session in original["sessions"] if session["day_of_week"] == "Tuesday")
    missed = client.post("/seasons/current/race-adjustment", json={"date": other["date"], "splits": SLOW})
    if missed.status_code != 400 or missed.json().get("reason_code") != "race_adjust_refused":
        raise AssertionError(missed.text)
    current = client.get("/seasons/current")
    if _bytes(current.json()["plan"]) != before:
        raise AssertionError("a refused adjustment changed the plan")


def test_keep_does_not_drop_the_missed_session_undo() -> None:
    directory, client, original = _open()
    today = date.fromisoformat(client.get("/seasons/current").json()["today"])
    thursday = next(
        session
        for session in original["sessions"]
        if session["day_of_week"] == "Thursday" and session["template_id"] == "mv_80_r180_x8"
    )
    eased = client.post("/seasons/current/too-hard", json={"date": thursday["date"]})
    if eased.status_code != 200 or eased.json().get("reason_code") != EASED:
        raise AssertionError(eased.text)
    undo = deepcopy(_stored(directory).get("session_undo"))
    if not isinstance(undo, dict):
        raise AssertionError("too hard did not store undo")
    saturday = _saturday(eased.json()["plan"], today)
    added = client.post("/seasons/current/races", json={"date": saturday, "meters": 300})
    if added.status_code != 200:
        raise AssertionError(added.text)
    adjusted = client.post(
        "/seasons/current/race-adjustment",
        json={"date": saturday, "splits": SLOW},
    )
    if adjusted.status_code != 200 or adjusted.json().get("reason_code") != SWAPPED:
        raise AssertionError(adjusted.text)
    if _stored(directory).get("session_undo") != undo:
        raise AssertionError("the race adjustment replaced the missed-session undo")
    kept = client.post("/seasons/current/race-adjustment", json={"keep": True})
    if kept.status_code != 200 or _bytes(kept.json()["plan"]) != _bytes(added.json()["plan"]):
        raise AssertionError("Keep my plan did not return the eased plan")
    if _stored(directory).get("session_undo") != undo:
        raise AssertionError("Keep my plan dropped the missed-session undo")
    restored = client.post("/seasons/current/undo", json={})
    if restored.status_code != 200 or restored.json().get("reason_code") != "undo_restored":
        raise AssertionError(restored.text)
    if _bytes(restored.json()["plan"]) != _bytes(original):
        raise AssertionError("the missed-session undo did not restore the original plan")


def test_undo_does_not_write_a_second_coach_note() -> None:
    directory, athlete, _coach, coach_id, plan = _team()
    tuesday = next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == "Tuesday" and not str(session["template_id"]).startswith("aer_")
    )
    moved = athlete.post("/seasons/current/move", json={"date": tuesday["date"]})
    if moved.status_code != 200:
        raise AssertionError(moved.text)
    if _note_count(directory, coach_id) != 1:
        raise AssertionError("the hard day did not write its one note")
    today = date.fromisoformat(athlete.get("/seasons/current").json()["today"])
    saturday = _saturday(moved.json()["plan"], today)
    added = athlete.post("/seasons/current/races", json={"date": saturday, "meters": 400})
    if added.status_code != 200:
        raise AssertionError(added.text)
    adjusted = athlete.post(
        "/seasons/current/race-adjustment",
        json={"date": saturday, "splits": SLOW},
    )
    if adjusted.status_code != 200 or adjusted.json().get("reason_code") != SWAPPED:
        raise AssertionError(adjusted.text)
    kept = athlete.post("/seasons/current/race-adjustment", json={"keep": KEEP})
    if kept.status_code != 200:
        raise AssertionError(kept.text)
    if _note_count(directory, coach_id) != 1:
        raise AssertionError("undo wrote another coach note")


def test_the_private_snapshot_stays_out_of_replay_and_the_digest() -> None:
    plan = _plan()
    plan["race_adjust_undo"] = {
        "on": RACE_DAY,
        "race_date": RACE_DAY,
        "plan": {"leak": "race_adjust_undo"},
    }
    plan["session_undo"] = {"on": RACE_DAY, "plan": {}, "actuals": {}}
    replayed = replay_stored_season(
        plan,
        (CURRENT, START.isoformat(), GOAL_TIME, GOAL.isoformat()),
        {},
        ignored=None,
        today=RACE_TODAY,
        stamp_collapse=False,
    )
    text = json.dumps(replayed)
    if "race_adjust_undo" in text or "session_undo" in text or "leak" in text:
        raise AssertionError("replay kept a private snapshot")
    import scripts.weekly_digest as digest

    lines = digest._race_lines(plan, RACE_TODAY) + digest._pick_lines(plan, RACE_TODAY)
    if "race_adjust_undo" in "\n".join(lines) or "leak" in "\n".join(lines):
        raise AssertionError("the digest included the snapshot")


def _saturday(plan: dict, today: date) -> str:
    """A Saturday whose next non-taper weeks still swap on this today."""
    chosen = None
    for session in plan["sessions"]:
        if session.get("day_of_week") != "Saturday":
            continue
        if session.get("template_id") == "rr_800_r0_x1":
            continue
        day = session["date"]
        result = apply_race_adjustment(plan, day, GOAL_TIME, SLOW, None, today)
        weeks = {swap["week"] for swap in result["swaps"]}
        if result["changed"] and weeks:
            chosen = day
            if len(weeks) == 2:
                return day
    if chosen is None:
        raise AssertionError((today.isoformat(), "no week after a Saturday can swap"))
    return chosen


def _public_ok(plan: dict) -> None:
    for key in _PRIVATE:
        if key in plan:
            raise AssertionError(key)
    _banned(plan)


def _open() -> tuple[MemoryDirectory, TestClient, dict]:
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=directory, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    zone = client.patch("/settings", json={"timezone": "UTC"})
    if zone.status_code != 200:
        raise AssertionError(zone.text)
    today = local_today("UTC")
    opened = client.post(
        "/seasons",
        json={
            "current_time": CURRENT,
            "start_date": START.isoformat(),
            "goal_time": GOAL_TIME,
            "goal_date": GOAL.isoformat(),
        },
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    if today < START or today > GOAL:
        raise AssertionError(today.isoformat())
    return directory, client, opened.json()["plan"]


def _stored(directory: MemoryDirectory) -> dict:
    user_id = directory.by_email["ada@example.com"]
    return directory.plans[user_id][-1]["plan"]


def _note_rows(directory: MemoryDirectory) -> list:
    teams = getattr(directory, "api_teams", None)
    if not isinstance(teams, dict):
        return []
    rows = teams.get("notices")
    return rows if isinstance(rows, list) else []


def _teams_on() -> None:
    os.environ["RIO_FEATURE_TEAMS"] = "true"
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)


def _note_count(directory: MemoryDirectory, coach_id: str) -> int:
    rows = [
        row
        for row in _note_rows(directory)
        if (row.get("recipient_id") or row.get("athlete_id")) == coach_id
        and row.get("reason_code") == "coach_hard_day_missed"
    ]
    for row in rows:
        if row.get("body") != NOTICE_TEXT["coach_hard_day_missed"]:
            raise AssertionError(row)
    return len(rows)


def _team() -> tuple[MemoryDirectory, TestClient, TestClient, str, dict]:
    _teams_on()
    directory = MemoryDirectory()
    directory.sign_up("coach@example.com", "correct-horse", "Coach")
    directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
    coach_id = directory.by_email["coach@example.com"]
    app = create_app(directory=directory, frontend_origin="http://localhost:3000", load_env=False)
    coach = TestClient(app, base_url="https://testserver")
    signed = coach.post("/auth/sign-in", json={"email": "coach@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    opened = coach.post("/teams", json={"adult": True})
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    code = coach.post(f"/teams/{opened.json()['team_id']}/invites").json()["code"]
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    athlete = TestClient(app, base_url="https://testserver")
    ada = athlete.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if ada.status_code != 200:
        raise AssertionError(ada.text)
    joined = athlete.post(
        "/teams/join",
        json={"code": code, "adult": True, "consent_version": CONSENT_VERSION},
    )
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    zone = athlete.patch("/settings", json={"timezone": "UTC"})
    if zone.status_code != 200:
        raise AssertionError(zone.text)
    season = athlete.post(
        "/seasons",
        json={
            "current_time": CURRENT,
            "start_date": START.isoformat(),
            "goal_time": GOAL_TIME,
            "goal_date": GOAL.isoformat(),
        },
    )
    if season.status_code != 200:
        raise AssertionError(season.text)
    return directory, athlete, coach, coach_id, season.json()["plan"]
