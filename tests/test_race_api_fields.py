# test_race_api_fields.py — race and race_today on a race day only.

"""The session, Home, and the season body carry the two split fields on a race day.

`race` splits the season goal. `race_today` splits today's 800.
A 2:00.0 goal is 27.5 / 58.0 / 1:29.0 / 2:00.0 and the go-out call.
An easy day, a rest day, and a season read on any other day omit both keys.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.identity import Principal
from api.main import create_app
from api.prefs import account_prefs
from api.screens import home_view, plan_view, session_view
from api.season_service import OpenSeason, season_payload
from engines.pace import race_splits, rep_time_text, today_800
from engines.season import sequence
from ui.accounts import create_account

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
CURRENT = "2:10.0"
GOAL_TIME = "2:00.0"
GOAL_LINE = "27.5 / 58.0 / 1:29.0 / 2:00.0"
GOAL_CALL = "Go out in 58.0, close in 62.0."
BANNED = ("score", "probability", "readiness", "readiness_score")
RACE = "rr_800_r0_x1"
INPUTS = {
    "current_time": CURRENT,
    "start_date": START.isoformat(),
    "goal_time": GOAL_TIME,
    "goal_date": GOAL.isoformat(),
}


def _plan() -> dict:
    return sequence(CURRENT, START.isoformat(), GOAL_TIME, GOAL.isoformat())


def _season(plan: dict):
    return SimpleNamespace(
        inputs=(CURRENT, START.isoformat(), GOAL_TIME, GOAL.isoformat()),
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


def _open(plan: dict) -> OpenSeason:
    return OpenSeason(
        inputs=(CURRENT, START.isoformat(), GOAL_TIME, GOAL.isoformat()),
        plan=plan,
        marks={},
        actuals={},
        activities=[],
        bases={},
        notes={},
        base_source="empty",
        digest="digest",
    )


def _person() -> Principal:
    return Principal(
        kind="local",
        email="ada@example.com",
        display_name="Ada",
        user_id="ada@example.com",
        role="athlete",
        token=None,
        refresh=None,
        seal=None,
        accounts_path=None,
        issued_at=0,
        sid="sid",
    )


def _goal_row(row: dict) -> None:
    if row["line"] != GOAL_LINE or row["call"] != GOAL_CALL:
        raise AssertionError((row["line"], row["call"]))
    if row["clocks"] != ["27.5", "58.0", "1:29.0", "2:00.0"]:
        raise AssertionError(row["clocks"])
    if row["seconds"] != ["27.5", "58.0", "89.0", "120.0"]:
        raise AssertionError(row["seconds"])
    if row["split_meters"] != [200, 400, 600, 800] or row["race_meters"] != 800:
        raise AssertionError((row["split_meters"], row["race_meters"]))
    if row["go_out_seconds"] != "58.0" or row["close_seconds"] != "62.0":
        raise AssertionError((row["go_out_seconds"], row["close_seconds"]))
    if row["basis_seconds"] != "120.0":
        raise AssertionError(row["basis_seconds"])
    if row["reason_codes"] != ["pace_race_split_goal"] or row["ontology_version"] != "rio/v0.3":
        raise AssertionError((row["reason_codes"], row["ontology_version"]))
    for key in BANNED:
        if key in row:
            raise AssertionError(key)
    json.dumps(row)


def _today_line(on: date) -> str:
    scheduled = today_800(CURRENT, GOAL_TIME, START, GOAL, on)
    return race_splits(rep_time_text(scheduled))["line"]


def _cards(season: dict) -> list[dict]:
    rows = []
    nxt = season.get("next")
    if isinstance(nxt, dict):
        rows.append(nxt)
    for key in ("upcoming", "next_days"):
        found = season.get(key)
        if isinstance(found, list):
            rows.extend(item for item in found if isinstance(item, dict))
    return rows


def _rest_day(plan: dict) -> date:
    planned = {row["date"] for row in plan["sessions"]}
    cursor = START
    while cursor <= GOAL:
        if cursor.isoformat() not in planned:
            return cursor
        cursor += timedelta(days=1)
    raise AssertionError("the season has no rest day")


def test_the_fields_are_present_only_on_race_days() -> None:
    """A race day has both fields. Every other day omits them."""
    plan = _plan()
    season = _season(plan)
    race = next(row for row in plan["sessions"] if row["template_id"] == RACE)
    easy = next(row for row in plan["sessions"] if str(row["template_id"]).startswith("aer_"))
    if race["date"] != GOAL.isoformat():
        raise AssertionError(race["date"])
    week_one = _today_line(START)
    if week_one == GOAL_LINE:
        raise AssertionError("week 1 was already the goal")

    opened = session_view(season, race["date"], {"today": START, "prefs": {}})
    if opened is None or "race" not in opened or "race_today" not in opened:
        raise AssertionError("the race day omitted the fields")
    _goal_row(opened["race"])
    if opened["race_today"]["line"] != week_one:
        raise AssertionError(opened["race_today"])
    if opened["race_today"]["reason_codes"] != ["pace_race_split_goal"]:
        raise AssertionError(opened["race_today"]["reason_codes"])
    if "race" in opened["session"] or "race_today" in opened["session"]:
        raise AssertionError("the stored session gained race fields")

    on_the_day = session_view(season, race["date"], {"today": GOAL, "prefs": {}})
    _goal_row(on_the_day["race"])
    _goal_row(on_the_day["race_today"])

    quiet = session_view(season, easy["date"], {"today": START, "prefs": {}})
    if quiet is None or "race" in quiet or "race_today" in quiet:
        raise AssertionError("an easy day carried race fields")
    rested = session_view(season, _rest_day(plan).isoformat(), {"today": START, "prefs": {}})
    if rested is None or rested.get("rest") is not True:
        raise AssertionError(rested)
    if "race" in rested or "race_today" in rested:
        raise AssertionError("a rest day carried race fields")

    person = _person()
    early = home_view(person, None, START, season, connected=False, strava={}, just_generated=False)
    if "race" in early["season"] or "race_today" in early["season"]:
        raise AssertionError("home carried race fields before race day")
    for card in _cards(early["season"]):
        if "race" in card or "race_today" in card:
            raise AssertionError(card.get("template_id") or card.get("date"))

    raceday = home_view(person, None, GOAL, season, connected=False, strava={}, just_generated=False)
    if "race" not in raceday["season"] or "race_today" not in raceday["season"]:
        raise AssertionError("the home season body omitted race day")
    _goal_row(raceday["season"]["race"])
    _goal_row(raceday["season"]["race_today"])
    nxt = raceday["season"]["next"]
    if not isinstance(nxt, dict) or nxt.get("template_id") != RACE:
        raise AssertionError(nxt)
    _goal_row(nxt["race"])
    _goal_row(nxt["race_today"])
    for card in _cards(raceday["season"]):
        if card.get("template_id") == RACE:
            if "race" not in card or "race_today" not in card:
                raise AssertionError("a race card omitted the fields")
        elif "race" in card or "race_today" in card:
            raise AssertionError(card.get("date"))

    shown = plan_view(season, START, {}, None)
    race_rows = [row for row in shown["sessions"] if row.get("template_id") == RACE]
    others = [row for row in shown["sessions"] if row.get("template_id") != RACE]
    if len(race_rows) != 1:
        raise AssertionError(len(race_rows))
    _goal_row(race_rows[0]["race"])
    if race_rows[0]["race_today"]["line"] != week_one:
        raise AssertionError(race_rows[0]["race_today"]["line"])
    if any("race" in row or "race_today" in row for row in others):
        raise AssertionError("plan put race fields on a day that is not the race")

    resolved = account_prefs(person, None)
    stored = _open(plan)
    resolved["today"] = START
    early_body = season_payload(stored, resolved)
    if "race" in early_body or "race_today" in early_body:
        raise AssertionError("the season body had the fields off the race day")
    resolved["today"] = GOAL
    race_body = season_payload(stored, resolved)
    if "race" not in race_body or "race_today" not in race_body:
        raise AssertionError("the season body omitted race day")
    _goal_row(race_body["race"])
    _goal_row(race_body["race_today"])
    if race_splits(GOAL_TIME)["line"] != GOAL_LINE:
        raise AssertionError("the engine line drifted from the contract")


def test_the_session_route_returns_the_fields_only_for_the_race(tmp_path: Path) -> None:
    """GET /sessions and GET /home follow the same rule."""
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    client = TestClient(
        create_app(directory=None, accounts=path, frontend_origin="http://localhost:3000", load_env=False),
        base_url="https://testserver",
    )
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    generated = client.post("/seasons", json=INPUTS)
    if generated.status_code != 200:
        raise AssertionError(generated.text)
    sessions = generated.json()["plan"]["sessions"]
    race = next(row for row in sessions if row["template_id"] == RACE)
    easy = next(row for row in sessions if str(row["template_id"]).startswith("aer_"))
    opened = client.get(f"/sessions/{race['date']}")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    body = opened.json()
    _goal_row(body["race"])
    if "race_today" not in body or body["race_today"]["reason_codes"] != ["pace_race_split_goal"]:
        raise AssertionError(body.get("race_today"))
    if body["race_today"]["ontology_version"] != "rio/v0.3":
        raise AssertionError(body["race_today"])
    for key in BANNED:
        if key in body["race"] or key in body["race_today"]:
            raise AssertionError(key)
    quiet = client.get(f"/sessions/{easy['date']}")
    if quiet.status_code != 200 or "race" in quiet.json() or "race_today" in quiet.json():
        raise AssertionError(quiet.text)
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    payload = home.json()
    today = payload["today"]
    season = payload["season"]
    if today == GOAL.isoformat():
        raise AssertionError("this clock is the race, so the absence check cannot run")
    if "race" in season or "race_today" in season:
        raise AssertionError("home carried race fields when today is not the race")
    for card in _cards(season):
        is_race = card.get("template_id") == RACE
        has = "race" in card or "race_today" in card
        if is_race != has:
            raise AssertionError((card.get("date"), card.get("template_id"), has))
