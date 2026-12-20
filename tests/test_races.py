# test_races.py — a smaller race replaces one day, and delete restores it.

"""Adding or deleting a smaller race changes or restores only that day.

Moving one restores the old day and replaces the new day. An NF-05 replay
keeps the race row and the replaced day. A coach lock on a race day leaves
the race, with adapt_race_day. A rio run on that day does not mark the week.
The goal date stays the 800. No score is stored.
"""

from __future__ import annotations

import copy
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.insight_flow import reject_score
from api.main import create_app
from api.screens import race_day_fields
from api.season_service import OpenSeason
from engines.bike import day_kind
from engines.pace import RACE_SPLIT_TODAY
from engines.season import adapt, check_season, replay_stored_season, sequence
from services.season_commit import quality_day
from ui.auto_adapt import _quality_day as auto_quality_day
from ui.calendar import session_label
from ui.cloud_store import MemoryDirectory
from ui.no_watch import quality_day as watch_quality_day
from ui.races import REASON_CODES, add_race, delete_race, move_race
from ui.settings import local_today

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
ORIGIN = "http://localhost:3000"
INPUTS = ("2:02.9", START.isoformat(), "1:55.0", GOAL.isoformat())


def _plan() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL)


def _by_date(plan: dict) -> dict[str, dict]:
    return {session["date"]: session for session in plan["sessions"]}


def _changed(before: dict, after: dict) -> list[str]:
    left = _by_date(before)
    right = _by_date(after)
    if set(left) != set(right):
        raise AssertionError((set(left) ^ set(right), "a day was added or removed"))
    return sorted(day for day in left if left[day] != right[day])


def _tuesday(plan: dict) -> dict:
    return next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == "Tuesday" and session["week_number"] == 6
    )


def _thursday(plan: dict) -> dict:
    return next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == "Thursday" and session["week_number"] == 6
    )


def _keys(before: dict, after: dict, extra: set[str]) -> None:
    if set(after) - set(before) != extra:
        raise AssertionError((set(after) - set(before), extra))
    for key, value in before.items():
        if key == "sessions":
            continue
        if after.get(key) != value:
            raise AssertionError(key)


def test_adding_and_deleting_a_smaller_race_touches_only_that_day() -> None:
    """The acceptance check: one day changes, and delete puts that day back."""
    plan = _plan()
    snapshot = copy.deepcopy(plan)
    tuesday = _tuesday(plan)
    added = add_race(plan, {"date": tuesday["date"], "meters": 400, "name": "Club 400"})
    if plan != snapshot:
        raise AssertionError("add edited the caller's plan")
    if not added["ok"] or added["reason_code"] != "smaller_race_added" or not added["changed"]:
        raise AssertionError(added)
    if added["reason_code"] not in REASON_CODES:
        raise AssertionError(added["reason_code"])
    raced = added["plan"]
    if _changed(plan, raced) != [tuesday["date"]]:
        raise AssertionError(_changed(plan, raced))
    _keys(plan, raced, {"races"})
    day = _by_date(raced)[tuesday["date"]]
    if day["template_id"] != "rr_400_r0_x1" or "smaller_race" not in day["reason_codes"]:
        raise AssertionError(day)
    if day["target_outcome"] != "Hit: race 400 m.":
        raise AssertionError(day["target_outcome"])
    if day["week_number"] != tuesday["week_number"] or day["day_of_week"] != "Tuesday":
        raise AssertionError(day)
    row = raced["races"][0]
    if row["id"] != "r1" or row["date"] != tuesday["date"] or row["meters"] != 400 or row["name"] != "Club 400":
        raise AssertionError(row)
    if row["displaced"] != tuesday:
        raise AssertionError(row["displaced"])
    reject_score(raced)
    check_season(raced)
    if raced["ontology_version"] != plan["ontology_version"]:
        raise AssertionError(raced["ontology_version"])
    removed = delete_race(raced, "r1")
    if raced["races"][0]["displaced"] != tuesday:
        raise AssertionError("delete edited the caller's plan")
    if not removed["ok"] or removed["reason_code"] != "smaller_race_deleted" or removed["race"] is not None:
        raise AssertionError(removed)
    if removed["plan"] != plan:
        raise AssertionError(_changed(plan, removed["plan"]))
    if "races" in removed["plan"]:
        raise AssertionError(removed["plan"]["races"])


def test_a_second_race_stays_when_the_first_is_deleted() -> None:
    plan = _plan()
    tuesday = _tuesday(plan)
    thursday = _thursday(plan)
    first = add_race(plan, {"date": tuesday["date"], "meters": 400, "name": "Club 400"})
    second = add_race(first["plan"], {"date": thursday["date"], "meters": 200})
    if _changed(plan, second["plan"]) != sorted((tuesday["date"], thursday["date"])):
        raise AssertionError(_changed(plan, second["plan"]))
    if [row["id"] for row in second["plan"]["races"]] != ["r1", "r2"]:
        raise AssertionError(second["plan"]["races"])
    removed = delete_race(second["plan"], "r1")
    if _changed(plan, removed["plan"]) != [thursday["date"]]:
        raise AssertionError(_changed(plan, removed["plan"]))
    if _changed(second["plan"], removed["plan"]) != [tuesday["date"]]:
        raise AssertionError("delete changed more than the removed day")
    if _by_date(removed["plan"])[tuesday["date"]] != tuesday:
        raise AssertionError("the removed day was not restored")
    left = removed["plan"]["races"]
    if len(left) != 1 or left[0]["date"] != thursday["date"] or left[0]["meters"] != 200:
        raise AssertionError(left)


def test_move_restores_the_old_day_and_replaces_the_new_one() -> None:
    plan = _plan()
    tuesday = _tuesday(plan)
    thursday = _thursday(plan)
    added = add_race(plan, {"date": tuesday["date"], "meters": 600, "name": "Club 600"})
    same = move_race(added["plan"], "r1", {"date": tuesday["date"]})
    if same["changed"] or same["reason_code"] != "smaller_race_bound" or same["plan"] is not added["plan"]:
        raise AssertionError(same)
    moved = move_race(added["plan"], "r1", {"date": thursday["date"]})
    if not moved["ok"] or moved["reason_code"] != "smaller_race_moved":
        raise AssertionError(moved)
    if _changed(added["plan"], moved["plan"]) != sorted((tuesday["date"], thursday["date"])):
        raise AssertionError(_changed(added["plan"], moved["plan"]))
    if _changed(plan, moved["plan"]) != [thursday["date"]]:
        raise AssertionError(_changed(plan, moved["plan"]))
    if _by_date(moved["plan"])[tuesday["date"]] != tuesday:
        raise AssertionError("the old day was not restored")
    landed = _by_date(moved["plan"])[thursday["date"]]
    if landed["template_id"] != "rr_600_r0_x1" or "smaller_race" not in landed["reason_codes"]:
        raise AssertionError(landed)
    row = moved["plan"]["races"][0]
    if row["id"] != "r1" or row["date"] != thursday["date"] or row["name"] != "Club 600":
        raise AssertionError(row)
    if row["displaced"] != thursday:
        raise AssertionError(row["displaced"])
    check_season(moved["plan"])


def test_the_goal_date_a_long_race_and_a_score_stay_put() -> None:
    plan = _plan()
    snapshot = copy.deepcopy(plan)
    tuesday = _tuesday(plan)
    goal = add_race(plan, {"date": GOAL.isoformat(), "meters": 400, "name": "Goal"})
    if goal["ok"] or goal["reason_code"] != "smaller_race_goal" or goal["plan"] != plan:
        raise AssertionError(goal)
    too_far = add_race(plan, {"date": tuesday["date"], "meters": 800})
    if too_far["reason_code"] != "smaller_race_refused" or too_far["changed"]:
        raise AssertionError(too_far)
    scored = add_race(plan, {"date": tuesday["date"], "meters": 400, "score": 1})
    if scored["reason_code"] != "smaller_race_refused" or scored["plan"] != plan:
        raise AssertionError(scored)
    friday = date.fromisoformat(tuesday["date"]) + timedelta(days=3)
    off = add_race(plan, {"date": friday.isoformat(), "meters": 400})
    if off["ok"] or "not in this season" not in off["detail"]:
        raise AssertionError(off)
    missing = delete_race(plan, "r9")
    if missing["reason_code"] != "smaller_race_unknown" or missing["changed"]:
        raise AssertionError(missing)
    if plan != snapshot:
        raise AssertionError("a refusal edited the plan")


def test_adapt_leaves_the_smaller_race_on_its_day() -> None:
    plan = _plan()
    tuesday = _tuesday(plan)
    placed = add_race(plan, {"date": tuesday["date"], "meters": 400})["plan"]
    held = adapt(placed, 1, "on_track")
    if held is placed or _changed(placed, held) or held["races"] != placed["races"]:
        raise AssertionError("on track rewrote the race")
    if placed["races"] != add_race(plan, {"date": tuesday["date"], "meters": 400})["plan"]["races"]:
        raise AssertionError("adapt edited the caller's races")
    slid = adapt(placed, 1, "not_hitting")
    check_season(slid)
    race = _by_date(slid)[tuesday["date"]]
    if race["template_id"] != "rr_400_r0_x1" or "smaller_race" not in race["reason_codes"]:
        raise AssertionError(race)
    week_one = [session for session in placed["sessions"] if session["week_number"] == 1]
    slid_one = [session for session in slid["sessions"] if session["week_number"] == 1]
    if week_one != slid_one:
        raise AssertionError("the judged week changed")


def test_replay_keeps_the_smaller_race_and_the_replaced_day() -> None:
    """NF-05 rebuilds from the marks and still leaves the smaller race on its day."""
    plan = _plan()
    tuesday = _tuesday(plan)
    placed = add_race(plan, {"date": tuesday["date"], "meters": 400, "name": "Club 400"})["plan"]
    today = date(2026, 6, 1)
    bare = replay_stored_season(
        plan,
        INPUTS,
        {1: "not_hitting"},
        ignored=None,
        today=today,
        stamp_collapse=False,
    )
    replayed = replay_stored_season(
        placed,
        INPUTS,
        {1: "not_hitting"},
        ignored=None,
        today=today,
        stamp_collapse=False,
    )
    if placed["races"] != add_race(plan, {"date": tuesday["date"], "meters": 400, "name": "Club 400"})["plan"]["races"]:
        raise AssertionError("replay edited the caller's races")
    if _changed(bare, replayed) != [tuesday["date"]]:
        raise AssertionError(_changed(bare, replayed))
    day = _by_date(replayed)[tuesday["date"]]
    if day["template_id"] != "rr_400_r0_x1" or "smaller_race" not in day["reason_codes"]:
        raise AssertionError(day)
    if day["target_outcome"] != "Hit: race 400 m.":
        raise AssertionError(day["target_outcome"])
    rows = replayed.get("races")
    if not isinstance(rows, list) or len(rows) != 1:
        raise AssertionError(rows)
    row = rows[0]
    if row["date"] != tuesday["date"] or row["meters"] != 400 or row["name"] != "Club 400":
        raise AssertionError(row)
    if row["displaced"] != _by_date(bare)[tuesday["date"]]:
        raise AssertionError("the replay did not keep the rebuilt day under the race")
    check_season(replayed)
    reject_score(replayed)
    restored = delete_race(replayed, row["id"])
    if not restored["ok"] or _changed(bare, restored["plan"]):
        raise AssertionError(_changed(bare, restored["plan"]))
    if "races" in restored["plan"]:
        raise AssertionError("delete after a replay left a race row")


def test_the_day_reads_as_a_race_and_uses_todays_800() -> None:
    plan = _plan()
    tuesday = _tuesday(plan)
    placed = add_race(plan, {"date": tuesday["date"], "meters": 400})["plan"]
    day = _by_date(placed)[tuesday["date"]]
    if session_label(day["template_id"], day["reason_codes"]) != "Race":
        raise AssertionError("the calendar left the smaller race as a workout")
    if session_label("rr_400_r240_x2") != "Race readiness":
        raise AssertionError("a race-readiness workout became Race")
    if day_kind(day) != "race" or quality_day(day) or watch_quality_day(day) or auto_quality_day(day):
        raise AssertionError((day_kind(day), quality_day(day), watch_quality_day(day), auto_quality_day(day)))
    season = OpenSeason(
        inputs=INPUTS,
        plan=placed,
        marks={},
        actuals={},
        activities=[],
        bases={},
        notes={},
        base_source="empty",
        digest="digest",
    )
    fields = race_day_fields(season, date.fromisoformat(tuesday["date"]))
    if fields["race"]["race_meters"] != 400 or RACE_SPLIT_TODAY not in fields["race"]["reason_codes"]:
        raise AssertionError(fields)
    if fields["race_today"] != fields["race"]:
        raise AssertionError("a smaller race used a different basis")
    reject_score(fields)
    easy = next(session for session in placed["sessions"] if session["template_id"].startswith("aer_"))
    if race_day_fields(season, date.fromisoformat(easy["date"])):
        raise AssertionError("an easy day grew race splits")


def _client(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def test_the_routes_persist_and_a_stale_write_does_not() -> None:
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = _client(directory)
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
            "current_time": "2:02.9",
            "start_date": (today - timedelta(days=30)).isoformat(),
            "goal_time": "1:55.0",
            "goal_date": (today + timedelta(days=70)).isoformat(),
        },
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    current = client.get("/seasons/current")
    if current.status_code != 200:
        raise AssertionError(current.text)
    body = current.json()
    plan = body["plan"]
    tuesday = (
        _tuesday(plan)
        if any(session["week_number"] == 6 and session["day_of_week"] == "Tuesday" for session in plan["sessions"])
        else next(
            session
            for session in plan["sessions"]
            if session["day_of_week"] == "Tuesday" and session["template_id"] != "rr_800_r0_x1"
        )
    )
    thursday = next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == "Thursday" and session["week_number"] == tuesday["week_number"]
    )
    added = client.post(
        "/seasons/current/races",
        json={"date": tuesday["date"], "meters": 400, "name": "Club 400"},
    )
    if added.status_code != 200 or added.json()["reason_code"] != "smaller_race_added" or added.json()["committed"] is not True:
        raise AssertionError(added.text)
    stored = added.json()["plan"]
    if _changed(plan, stored) != [tuesday["date"]]:
        raise AssertionError(_changed(plan, stored))
    reject_score(stored)
    race_id = stored["races"][0]["id"]
    stale = client.post(
        "/seasons/current/races",
        json={"date": thursday["date"], "meters": 200},
        headers={"If-Match": "not-the-digest"},
    )
    if stale.status_code != 412:
        raise AssertionError(stale.text)
    if client.get("/seasons/current").json()["plan"]["races"] != stored["races"]:
        raise AssertionError("a stale write changed the races")
    moved = client.patch(
        f"/seasons/current/races/{race_id}",
        json={"date": thursday["date"]},
        headers={"If-Match": added.json()["digest"]},
    )
    if moved.status_code != 200 or moved.json()["reason_code"] != "smaller_race_moved":
        raise AssertionError(moved.text)
    if _changed(stored, moved.json()["plan"]) != sorted((tuesday["date"], thursday["date"])):
        raise AssertionError(_changed(stored, moved.json()["plan"]))
    if _changed(plan, moved.json()["plan"]) != [thursday["date"]]:
        raise AssertionError(_changed(plan, moved.json()["plan"]))
    if _by_date(moved.json()["plan"])[tuesday["date"]] != tuesday:
        raise AssertionError("the route left the old day replaced")
    removed = client.delete(f"/seasons/current/races/{race_id}")
    if removed.status_code != 200 or removed.json()["reason_code"] != "smaller_race_deleted":
        raise AssertionError(removed.text)
    if removed.json()["plan"] != plan:
        raise AssertionError(_changed(plan, removed.json()["plan"]))
    refused = client.post(
        "/seasons/current/races",
        json={"date": plan["goal_date"], "meters": 400, "score": 1},
    )
    if refused.status_code != 400 or refused.json().get("reason_code") != "smaller_race_refused":
        raise AssertionError(refused.text)
    if client.get("/seasons/current").json()["plan"] != plan:
        raise AssertionError("a refused race changed the stored plan")


def test_an_ignore_replay_keeps_the_smaller_race() -> None:
    """The NF-05 ignore route rebuilds the season and leaves the replaced day."""
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = _client(directory)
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
            "current_time": "2:02.9",
            "start_date": (today - timedelta(days=40)).isoformat(),
            "goal_time": "1:55.0",
            "goal_date": (today + timedelta(days=80)).isoformat(),
        },
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    current = client.get("/seasons/current")
    plan = current.json()["plan"]
    tuesday = next(
        session
        for session in plan["sessions"]
        if session["day_of_week"] == "Tuesday"
        and session["template_id"] != "rr_800_r0_x1"
        and session["week_number"] > 1
    )
    added = client.post(
        "/seasons/current/races",
        json={"date": tuesday["date"], "meters": 400, "name": "Club 400"},
    )
    if added.status_code != 200:
        raise AssertionError(added.text)
    user_id = directory.by_email["ada@example.com"]
    directory.plans[user_id][-1]["marks"] = {1: "not_hitting"}
    loaded = client.get("/seasons/current")
    if loaded.status_code != 200 or loaded.json()["plan"]["races"][0]["date"] != tuesday["date"]:
        raise AssertionError("opening the season dropped the race")
    saved = client.post(
        "/seasons/current/ignore",
        json={"week": 1},
        headers={"If-Match": loaded.json()["digest"]},
    )
    if saved.status_code != 200 or saved.json().get("committed") is not True:
        raise AssertionError(saved.text)
    replayed = saved.json()["plan"]
    day = _by_date(replayed)[tuesday["date"]]
    if day["template_id"] != "rr_400_r0_x1" or "smaller_race" not in day["reason_codes"]:
        raise AssertionError(day)
    rows = replayed.get("races")
    if not isinstance(rows, list) or len(rows) != 1 or rows[0]["date"] != tuesday["date"] or rows[0]["meters"] != 400:
        raise AssertionError(rows)
    if rows[0]["name"] != "Club 400":
        raise AssertionError(rows[0])
    reject_score(replayed)


def test_a_coach_lock_and_a_race_on_the_same_day_stays() -> None:
    """COA-08. A lock and a race on one day leave the race, with adapt_race_day."""
    from engines.season import ADAPT_LOCKED_DAY, ADAPT_RACE_DAY, LOCK_REASON

    plan = _plan()
    before = {session["date"]: session["template_id"] for session in plan["sessions"]}
    week = None
    locked_day = None
    open_day = None
    for candidate in range(1, plan["season_length_weeks"]):
        moved = adapt(plan, candidate, "smashing")
        changed = [
            session
            for session in moved["sessions"]
            if session["template_id"] != before[session["date"]]
            and session["day_of_week"] in ("Tuesday", "Thursday")
        ]
        if len(changed) < 2:
            continue
        locked_try = copy.deepcopy(plan)
        held_try = _by_date(locked_try)[changed[0]["date"]]
        held_try["reason_codes"] = list(held_try["reason_codes"]) + [LOCK_REASON]
        checked = adapt(locked_try, candidate, "smashing", race_dates=[changed[0]["date"]])
        if checked["sessions"] == locked_try["sessions"]:
            continue
        week = candidate
        locked_day = changed[0]["date"]
        open_day = changed[1]["date"]
        break
    if week is None or locked_day is None or open_day is None:
        raise AssertionError("no slide changed two quality days")

    locked = copy.deepcopy(plan)
    held = _by_date(locked)[locked_day]
    held["reason_codes"] = list(held["reason_codes"]) + [LOCK_REASON]
    raced = adapt(locked, week, "smashing", race_dates=[locked_day])
    kept = _by_date(raced)[locked_day]
    if kept["template_id"] != before[locked_day]:
        raise AssertionError(kept)
    if ADAPT_RACE_DAY not in kept["reason_codes"] or ADAPT_LOCKED_DAY in kept["reason_codes"]:
        raise AssertionError(kept["reason_codes"])
    if LOCK_REASON not in kept["reason_codes"]:
        raise AssertionError(kept["reason_codes"])
    if _by_date(raced)[open_day]["template_id"] == before[open_day]:
        raise AssertionError("a race hold stopped the unlocked day")
    if any(session["template_id"] != before[session["date"]] for session in locked["sessions"]):
        raise AssertionError("adapt edited the caller's plan")

    smaller_source = copy.deepcopy(plan)
    target = _by_date(smaller_source)[locked_day]
    target["reason_codes"] = list(target["reason_codes"]) + [LOCK_REASON]
    placed = add_race(smaller_source, {"date": locked_day, "meters": 400})
    if not placed["ok"]:
        raise AssertionError(placed)
    race_plan = placed["plan"]
    race_session = _by_date(race_plan)[locked_day]
    race_session["reason_codes"] = list(race_session["reason_codes"]) + [LOCK_REASON]
    slid = adapt(race_plan, week, "smashing")
    check_season(slid)
    landed = _by_date(slid)[locked_day]
    if landed["template_id"] != "rr_400_r0_x1" or "smaller_race" not in landed["reason_codes"]:
        raise AssertionError(landed)
    if ADAPT_RACE_DAY not in landed["reason_codes"] or ADAPT_LOCKED_DAY in landed["reason_codes"]:
        raise AssertionError(landed["reason_codes"])
    if LOCK_REASON not in landed["reason_codes"]:
        raise AssertionError(landed["reason_codes"])
    if _by_date(slid)[open_day]["template_id"] == before[open_day]:
        raise AssertionError("the smaller race stopped the unlocked day")
    if race_plan["races"][0]["date"] != locked_day:
        raise AssertionError("adapt edited the caller's races")


def test_a_manual_run_on_a_smaller_race_does_not_mark_the_week() -> None:
    """TB-37. A smaller race day is not a quality day, so a rio run there sets no mark."""
    from services.season_commit import apply_activity_marks
    from ui.result import goal_seconds

    plan = _plan()
    tuesday = _tuesday(plan)
    placed = add_race(plan, {"date": tuesday["date"], "meters": 400})["plan"]
    marked = apply_activity_marks(
        placed,
        [
            {
                "id": "rio-race",
                "source": "rio",
                "reason_code": "activity_manual_run",
                "date": tuesday["date"],
                "matched": False,
                "name": "Run",
                "laps": [{"elapsed_seconds": 60}],
            }
        ],
        {},
        goal_seconds("1:55.0"),
        {},
        {},
    )
    if marked.applied or marked.marks:
        raise AssertionError((marked.applied, marked.marks))
    if _by_date(placed)[tuesday["date"]]["template_id"] != "rr_400_r0_x1":
        raise AssertionError("the manual run changed the race day")
    reject_score(placed)
