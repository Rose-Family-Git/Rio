# test_race_week.py — the goal-race checklist on Today.

"""Shows from D−7 through D0. Ticks persist. The day after, it is gone.

Clock times replace "minutes before" once a start time is stored.
A smaller race is not on this card. No score is stored.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.insight_flow import reject_score
from api.main import create_app
from engines.season import adapt, sequence
from engines.warmup import RACE_WARMUP_MINUTES
from services.season_commit import adapt_from_result
from ui.cloud_store import MemoryDirectory
from ui.race_week import (
    EVENT,
    MORNING_MINUTES,
    REASON_CODES,
    START_HINT,
    apply_race_checklist,
    race_week_view,
)
from ui.settings import local_today

GOAL = date(2026, 12, 12)
ORIGIN = "http://localhost:3000"


def _view(today: date, stored: object = None, goal: date = GOAL):
    return race_week_view(today, goal, stored)


def _ids(view: dict) -> list[str]:
    return [item["id"] for item in view["items"]]


def _item(view: dict, item_id: str) -> dict:
    return next(item for item in view["items"] if item["id"] == item_id)


def test_morning_minutes_match_the_race_warmup() -> None:
    if MORNING_MINUTES != RACE_WARMUP_MINUTES:
        raise AssertionError((MORNING_MINUTES, RACE_WARMUP_MINUTES))


def test_the_card_shows_from_seven_days_out_through_race_day() -> None:
    early = _view(GOAL - timedelta(days=8))
    opening = _view(GOAL - timedelta(days=7))
    eve = _view(GOAL - timedelta(days=1))
    race = _view(GOAL)
    after = _view(GOAL + timedelta(days=1))
    if early["visible"] or early["offset"] != -8 or "race_checklist_before" not in early["reason_codes"]:
        raise AssertionError(early)
    if not opening["visible"] or opening["offset"] != -7 or opening["label"] != "7 days to the race":
        raise AssertionError(opening)
    if "race_checklist_window" not in opening["reason_codes"] or "race_checklist_goal" not in opening["reason_codes"]:
        raise AssertionError(opening["reason_codes"])
    if not eve["visible"] or eve["label"] != "1 day to the race":
        raise AssertionError(eve)
    if not race["visible"] or race["offset"] != 0 or race["label"] != "Race day" or race["event"] != EVENT:
        raise AssertionError(race)
    if after["visible"] or after["offset"] != 1 or after["items"] or "race_checklist_after" not in after["reason_codes"]:
        raise AssertionError(after)
    if any(code not in REASON_CODES for code in early["reason_codes"] + after["reason_codes"]):
        raise AssertionError("a reason code is outside the list")


def test_ticks_persist_and_a_smaller_race_is_not_this_card() -> None:
    """Stored ticks for another date, and a races list, do not mark the goal race."""
    other = {"goal_date": "2026-12-01", "ticks": ["kit"], "races": [{"name": "club 400"}]}
    blank = _view(GOAL, other)
    if any(item["ticked"] for item in blank["items"]):
        raise AssertionError(blank["items"])
    first = apply_race_checklist({"sessions": []}, GOAL, GOAL - timedelta(days=3), {"id": "meal", "ticked": True, "note": "ignored"})
    if not first["ok"] or first["reason_code"] != "race_checklist_ticked":
        raise AssertionError(first)
    stored = first["plan"]["race_checklist"]
    if stored != {"goal_date": "2026-12-12", "ticks": ["meal"]}:
        raise AssertionError(stored)
    if "note" in stored or "score" in stored:
        raise AssertionError(stored)
    again = apply_race_checklist(first["plan"], GOAL, GOAL, {"id": "meal", "ticked": True})
    if again["changed"] or again["plan"]["race_checklist"]["ticks"] != ["meal"]:
        raise AssertionError(again)
    kit = apply_race_checklist(again["plan"], GOAL, GOAL, {"id": "kit", "ticked": True})
    if kit["plan"]["race_checklist"]["ticks"] != ["kit", "meal"]:
        raise AssertionError(kit["plan"]["race_checklist"])
    off = apply_race_checklist(kit["plan"], GOAL, GOAL, {"id": "meal", "ticked": False})
    if off["reason_code"] != "race_checklist_unticked" or off["plan"]["race_checklist"]["ticks"] != ["kit"]:
        raise AssertionError(off)
    shown = race_week_view(GOAL, GOAL, off["plan"]["race_checklist"])
    if not _item(shown, "kit")["ticked"] or _item(shown, "meal")["ticked"]:
        raise AssertionError(shown["items"])
    # The caller's plan is not edited.
    if first["plan"]["race_checklist"]["ticks"] != ["meal"]:
        raise AssertionError(first["plan"])


def test_clock_times_appear_once_a_start_time_is_known() -> None:
    waiting = _view(GOAL)
    if _item(waiting, "jog")["when"] != "45 min before" or waiting["start_hint"] != START_HINT:
        raise AssertionError(waiting)
    if "race_checklist_clock_waiting" not in waiting["reason_codes"]:
        raise AssertionError(waiting["reason_codes"])
    saved = apply_race_checklist({}, GOAL, GOAL - timedelta(days=2), {"start_time": "10:00"})
    if saved["reason_code"] != "race_checklist_start" or saved["plan"]["race_checklist"]["start_time"] != "10:00":
        raise AssertionError(saved)
    view = saved["view"]
    if _item(view, "jog")["when"] != "09:15" or _item(view, "line")["when"] != "09:55":
        raise AssertionError(view["items"])
    if view["start_hint"] or "race_checklist_clock" not in view["reason_codes"]:
        raise AssertionError(view)
    short = apply_race_checklist(saved["plan"], GOAL, GOAL, {"start_time": "9:05"})
    if short["plan"]["race_checklist"]["start_time"] != "09:05":
        raise AssertionError(short["plan"]["race_checklist"])
    wrapped = apply_race_checklist({}, GOAL, GOAL, {"start_time": "00:20"})
    if _item(wrapped["view"], "jog")["when"] != "23:35":
        raise AssertionError(wrapped["view"]["items"])
    cleared = apply_race_checklist(saved["plan"], GOAL, GOAL, {"start_time": ""})
    if cleared["reason_code"] != "race_checklist_start_cleared" or "start_time" in cleared["plan"]["race_checklist"]:
        raise AssertionError(cleared)
    if _item(cleared["view"], "jog")["when"] != "45 min before":
        raise AssertionError(cleared["view"])


def test_a_closed_day_and_a_score_store_nothing() -> None:
    plan = {"race_checklist": {"goal_date": "2026-12-12", "ticks": ["kit"], "start_time": "10:00"}}
    closed = apply_race_checklist(plan, GOAL, GOAL + timedelta(days=1), {"id": "meal", "ticked": True})
    early = apply_race_checklist(plan, GOAL, GOAL - timedelta(days=8), {"id": "meal", "ticked": True})
    if closed["ok"] or closed["reason_code"] != "race_checklist_closed" or closed["changed"]:
        raise AssertionError(closed)
    if early["reason_code"] != "race_checklist_closed" or plan["race_checklist"]["ticks"] != ["kit"]:
        raise AssertionError(early)
    unknown = apply_race_checklist(plan, GOAL, GOAL, {"id": "bib", "ticked": True})
    if unknown["reason_code"] != "race_checklist_unknown" or unknown["changed"]:
        raise AssertionError(unknown)
    for payload in (
        {"score": 1, "id": "kit", "ticked": True},
        {"probability": 0.2},
        {"readiness": 1},
        {"id": "kit", "ticked": True, "start_time": "10:00"},
        {"start_time": "25:00"},
        {},
    ):
        refused = apply_race_checklist(plan, GOAL, GOAL, payload)
        if refused["ok"] or refused["reason_code"] != "race_checklist_refused" or refused["changed"]:
            raise AssertionError((payload, refused))
    if plan["race_checklist"]["ticks"] != ["kit"]:
        raise AssertionError(plan)


def test_adapt_keeps_the_checklist_and_drops_a_score() -> None:
    plan = sequence("2:02.9", date(2026, 4, 19), "1:55.0", date(2027, 3, 19))
    plan["race_checklist"] = {"goal_date": "2027-03-19", "ticks": ["kit"], "start_time": "10:00"}
    held = adapt(plan, 1, "on_track")
    if held["race_checklist"] != plan["race_checklist"] or held["race_checklist"] is plan["race_checklist"]:
        raise AssertionError("on_track did not keep a separate checklist")
    moved = adapt(plan, 1, "not_hitting")
    if moved["race_checklist"] != plan["race_checklist"]:
        raise AssertionError(moved.get("race_checklist"))
    if plan["race_checklist"]["ticks"] != ["kit"]:
        raise AssertionError("adapt edited the caller's checklist")
    scored = dict(plan)
    scored["race_checklist"] = {"probability": 0.2, "ticks": ["kit"]}
    dropped = adapt(scored, 1, "on_track")
    if "race_checklist" in dropped:
        raise AssertionError(dropped["race_checklist"])
    bases: dict = {}
    live = dict(plan)
    first = adapt_from_result(live, 1, "on_track", bases, {})
    if first["race_checklist"]["ticks"] != ["kit"]:
        raise AssertionError(first.get("race_checklist"))
    live = dict(first)
    live["race_checklist"] = {"goal_date": "2027-03-19", "ticks": ["kit", "meal"], "start_time": "10:00"}
    second = adapt_from_result(live, 1, "on_track", bases, {})
    if second["race_checklist"]["ticks"] != ["kit", "meal"]:
        raise AssertionError(second.get("race_checklist"))


def _client(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _season(client: TestClient, goal: date, today: date) -> None:
    response = client.post(
        "/seasons",
        json={
            "current_time": "2:02.9",
            "start_date": (today - timedelta(days=21)).isoformat(),
            "goal_time": "1:55.0",
            "goal_date": goal.isoformat(),
        },
    )
    if response.status_code != 200:
        raise AssertionError(response.text)


def test_home_shows_the_list_and_the_tick_route_persists() -> None:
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
    _season(client, today - timedelta(days=1), today)
    gone = client.get("/home")
    if gone.status_code != 200 or gone.json().get("season") is not None or gone.json().get("race_week") is not None:
        raise AssertionError(gone.text)
    _season(client, today, today)
    home = client.get("/home").json()
    card = home["race_week"]
    if not card["visible"] or card["offset"] != 0 or card["label"] != "Race day":
        raise AssertionError(card)
    jog = _item(card, "jog")
    if jog["when"] != "45 min before" or jog["ticked"]:
        raise AssertionError(jog)
    reject_score(home)
    ticked = client.post("/seasons/current/race-checklist", json={"id": "kit", "ticked": True})
    if ticked.status_code != 200 or ticked.json()["reason_code"] != "race_checklist_ticked":
        raise AssertionError(ticked.text)
    if not _item(ticked.json(), "kit")["ticked"]:
        raise AssertionError(ticked.text)
    again = client.get("/home").json()["race_week"]
    if not _item(again, "kit")["ticked"] or _item(again, "meal")["ticked"]:
        raise AssertionError(again)
    stored = client.get("/seasons/current").json()["plan"]["race_checklist"]
    if stored["ticks"] != ["kit"] or stored["goal_date"] != today.isoformat():
        raise AssertionError(stored)
    reject_score(stored)
    clock = client.post("/seasons/current/race-checklist", json={"start_time": "10:00"})
    if clock.status_code != 200 or _item(clock.json(), "jog")["when"] != "09:15":
        raise AssertionError(clock.text)
    seen = client.get("/home").json()["race_week"]
    if _item(seen, "jog")["when"] != "09:15" or not _item(seen, "kit")["ticked"]:
        raise AssertionError(seen)
    cleared = client.post("/seasons/current/race-checklist", json={"start_time": ""})
    if cleared.status_code != 200 or _item(cleared.json(), "drills")["when"] != "30 min before":
        raise AssertionError(cleared.text)
    refused = client.post("/seasons/current/race-checklist", json={"id": "kit", "ticked": False, "score": 1})
    if refused.status_code != 400 or refused.json().get("reason_code") != "race_checklist_refused":
        raise AssertionError(refused.text)
    if client.get("/seasons/current").json()["plan"]["race_checklist"]["ticks"] != ["kit"]:
        raise AssertionError("a score changed the ticks")
    current = client.get("/seasons/current").json()
    session = next(
        row
        for row in current["plan"]["sessions"]
        if row.get("day_of_week") == "Tuesday"
        and str(row.get("template_id") or "")
        and not str(row["template_id"]).startswith("aer_")
        and row["template_id"] != "rr_800_r0_x1"
    )
    from ui.result import day_targets, goal_seconds

    inputs = current["inputs"]
    goal_seconds_value = goal_seconds(inputs["goal_time"])
    shown = day_targets(
        session["template_id"],
        goal_seconds_value,
        goal_mark=inputs["goal_time"],
        current=inputs["current_time"],
        start=inputs["start_date"],
        goal_date=inputs["goal_date"],
        on=session["date"],
    )
    if not shown:
        raise AssertionError(session["template_id"])
    marked = client.post(
        "/seasons/current/results",
        json={"date": session["date"], "text": f"{round(float(shown[0]), 1)}"},
    )
    if marked.status_code != 200 or not marked.json().get("marks"):
        raise AssertionError(marked.text)
    if client.get("/seasons/current").json()["plan"]["race_checklist"]["ticks"] != ["kit"]:
        raise AssertionError("a mark dropped the ticks")
    _season(client, today + timedelta(days=8), today)
    before = client.get("/home").json()
    if before["season"]["inputs"]["goal_date"] != (today + timedelta(days=8)).isoformat():
        raise AssertionError(before["season"]["inputs"])
    if before["race_week"]["visible"] or "race_checklist_before" not in before["race_week"]["reason_codes"]:
        raise AssertionError(before["race_week"])
    closed = client.post("/seasons/current/race-checklist", json={"id": "kit", "ticked": True})
    if closed.status_code != 400 or closed.json().get("reason_code") != "race_checklist_closed":
        raise AssertionError(closed.text)
    _season(client, today + timedelta(days=7), today)
    opening = client.get("/home").json()["race_week"]
    if not opening["visible"] or opening["offset"] != -7:
        raise AssertionError(opening)
