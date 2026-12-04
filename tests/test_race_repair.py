# test_race_repair.py — stored seasons whose 800 is not on the goal date.

"""An unmarked season is repaired on open. A marked season waits for the button.

The repair keeps weeks before today, aside from the race itself. Home shows
the notice for 14 days. No model, and no score, probability, or readiness key.
"""

from __future__ import annotations

import json
import sys
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from api.state import state_key
from engines.season import adapt, repair_stored_race, sequence
from ui.accounts import create_account, read_record, write_record
from ui.cloud_store import MemoryDirectory
from ui.insights import (
    REPAIR_NOTICE_DAYS,
    repaired_date_notice,
    season_thesis,
    taper_copy,
)

INPUTS = {
    "current_time": "2:02.9",
    "start_date": "2026-04-19",
    "goal_time": "1:55.0",
    "goal_date": "2027-03-19",
}
TUPLE = ("2:02.9", "2026-04-19", "1:55.0", "2027-03-19")
ORIGIN = "http://localhost:3000"


def _client(directory=None, accounts: Path | None = None) -> TestClient:
    app = create_app(
        directory=directory,
        accounts=accounts,
        frontend_origin=ORIGIN,
        load_env=False,
    )
    return TestClient(app, base_url="https://testserver")


def _sign_up(directory: MemoryDirectory) -> TestClient:
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = _client(directory)
    response = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def _generate(client: TestClient) -> dict:
    response = client.post("/seasons", json=INPUTS)
    if response.status_code != 200:
        raise AssertionError(response.text)
    return response.json()


def _row(directory: MemoryDirectory) -> dict:
    user_id = next(iter(directory.sessions.values()))
    return directory.plans[user_id][-1]


def _shift_race(plan: dict) -> None:
    """Put the stored 800 on the Saturday after the goal date."""
    plan.pop("goal_date", None)
    plan.pop("race_repaired_on", None)
    for session in plan["sessions"]:
        if session.get("template_id") != "rr_800_r0_x1":
            continue
        session["date"] = "2027-03-20"
        session["day_of_week"] = "Saturday"
        session["reason_codes"] = [
            code for code in session["reason_codes"] if code != "race_on_goal_date"
        ]


def _races(plan: dict) -> list[dict]:
    return [session for session in plan["sessions"] if session.get("template_id") == "rr_800_r0_x1"]


def _past(plan: dict, today: str) -> list[dict]:
    return [session for session in plan["sessions"] if str(session.get("date") or "") < today]


def _forbidden(payload: object) -> None:
    raw = json.dumps(payload)
    for key in ('"probability"', '"readiness"', '"readiness_score"', '"score"'):
        if key in raw:
            raise AssertionError(key)


def test_the_notice_lasts_fourteen_days_and_the_taper_names_the_date() -> None:
    repaired = date(2026, 12, 4)
    first = repaired_date_notice(race_date="2027-03-19", repaired_on="2026-12-04", today=repaired)
    last = repaired_date_notice(
        race_date="2027-03-19",
        repaired_on="2026-12-04",
        today=repaired + timedelta(days=REPAIR_NOTICE_DAYS - 1),
    )
    gone = repaired_date_notice(
        race_date="2027-03-19",
        repaired_on="2026-12-04",
        today=repaired + timedelta(days=REPAIR_NOTICE_DAYS),
    )
    if first != "Your race date is 19 March 2027. The 800 sits on that day.":
        raise AssertionError(first)
    if last != first or gone is not None:
        raise AssertionError((last, gone))
    if repaired_date_notice(race_date="2027-03-19", repaired_on="2026-12-04", today=repaired - timedelta(days=1)):
        raise AssertionError("a notice showed before the repair")
    taper = taper_copy("2027-03-19")
    if taper != "The last phase is a short taper so you show up fresh on 19 March 2027.":
        raise AssertionError(taper)
    thesis = season_thesis(current_mark="2:02", goal="1:55", race_date="2027-03-19")
    if thesis is None or taper not in thesis["expanded"]:
        raise AssertionError(thesis)


def test_a_repair_keeps_past_weeks_and_one_race() -> None:
    stored = sequence(*TUPLE)
    _shift_race(stored)
    before = deepcopy(stored)
    today = date(2026, 12, 4)
    repaired, action = repair_stored_race(stored, TUPLE[3], today=today, explicit=True)
    if action != "moved" or stored["sessions"] == repaired["sessions"]:
        raise AssertionError("the caller's plan was edited")
    races = _races(repaired)
    if len(races) != 1 or races[0]["date"] != "2027-03-19" or races[0]["day_of_week"] != "Friday":
        raise AssertionError(races)
    codes = races[0]["reason_codes"]
    if "race_on_goal_date" not in codes or "race_adjusted_to_goal_date" not in codes:
        raise AssertionError(codes)
    if "1:55.0" not in races[0]["target_outcome"]:
        raise AssertionError(races[0]["target_outcome"])
    if repaired.get("race_repaired_on") != "2026-12-04":
        raise AssertionError(repaired.get("race_repaired_on"))
    if _past(repaired, "2026-12-04") != _past(before, "2026-12-04"):
        raise AssertionError("a past week changed")
    families = {
        session["date"]: session["template_id"]
        for session in before["sessions"]
        if session["template_id"] != "rr_800_r0_x1"
    }
    for session in repaired["sessions"]:
        if session["template_id"] == "rr_800_r0_x1":
            continue
        if families.get(session["date"]) != session["template_id"]:
            raise AssertionError(session)
    again, second = repair_stored_race(repaired, TUPLE[3], today=today, explicit=False)
    if second != "same" or again is not repaired:
        raise AssertionError(second)
    adapted = adapt(repaired, 1, "on_track")
    adapted_race = _races(adapted)
    if adapted.get("race_repaired_on") != "2026-12-04" or adapted_race[0]["date"] != "2027-03-19":
        raise AssertionError("adapt dropped the repaired race date")
    if "race_adjusted_to_goal_date" not in adapted_race[0]["reason_codes"]:
        raise AssertionError(adapted_race[0]["reason_codes"])
    doubled = deepcopy(stored)
    extra = deepcopy(_races(doubled)[0])
    extra["date"] = "2027-03-18"
    extra["day_of_week"] = "Thursday"
    doubled["sessions"].append(extra)
    left, left_kind = repair_stored_race(doubled, TUPLE[3], today=today, explicit=False)
    if left_kind != "same" or len(_races(left)) != 2:
        raise AssertionError("a read added or removed a race")
    bound, kind = repair_stored_race(sequence(*TUPLE), TUPLE[3], today=today, explicit=True)
    race = _races(bound)[0]
    if kind != "bound" or race["date"] != "2027-03-19" or "race_adjustment_bound" not in race["reason_codes"]:
        raise AssertionError((kind, race["date"], race["reason_codes"]))
    refused, refused_kind = repair_stored_race(
        stored,
        TUPLE[3],
        today=today,
        explicit=True,
        refuse_goal_time=True,
    )
    if refused_kind != "bound" or _races(refused)[0]["date"] != "2027-03-20":
        raise AssertionError((refused_kind, _races(refused)))
    _forbidden(repaired)


def test_an_unmarked_season_is_repaired_on_open_without_a_prompt() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    _generate(client)
    _shift_race(_row(directory)["plan"])
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    body = home.json()
    plan = _row(directory)["plan"]
    races = _races(plan)
    if len(races) != 1 or races[0]["date"] != "2027-03-19":
        raise AssertionError(races)
    notice = body["race_date"]
    if notice["fix"] is not False or notice["fix_label"] or notice["notice"] is None:
        raise AssertionError(notice)
    if "19 March 2027" not in notice["notice"] or "fresh on 19 March 2027" not in notice["taper"]:
        raise AssertionError(notice)
    if "Fix my race date" in json.dumps(notice):
        raise AssertionError("an unmarked season asked for a tap")
    again = client.get("/home")
    if again.status_code != 200 or again.json()["season"]["digest"] != body["season"]["digest"]:
        raise AssertionError("a second open wrote the season again")
    if _races(_row(directory)["plan"])[0]["date"] != "2027-03-19":
        raise AssertionError("the repair did not stay stored")
    _forbidden(body)


def test_a_marked_season_waits_for_the_button_and_keeps_past_weeks() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    _generate(client)
    row = _row(directory)
    _shift_race(row["plan"])
    row["marks"] = {1: "on_track"}
    before = deepcopy(row["plan"])
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    body = home.json()
    if _races(_row(directory)["plan"])[0]["date"] != "2027-03-20":
        raise AssertionError("a marked season changed on open")
    notice = body["race_date"]
    if notice["fix"] is not True or notice["fix_label"] != "Fix my race date" or notice["notice"] is not None:
        raise AssertionError(notice)
    if "Past weeks stay" not in notice["fix_detail"]:
        raise AssertionError(notice["fix_detail"])
    saved = client.post(
        "/seasons/current/race-date",
        json={},
        headers={"If-Match": body["season"]["digest"]},
    )
    if saved.status_code != 200 or saved.json().get("committed") is not True:
        raise AssertionError(saved.text)
    plan = saved.json()["plan"]
    races = _races(plan)
    if len(races) != 1 or races[0]["date"] != "2027-03-19":
        raise AssertionError(races)
    if saved.json()["inputs"]["goal_time"] != "1:55.0":
        raise AssertionError(saved.json()["inputs"])
    if "1:55.0" not in races[0]["target_outcome"]:
        raise AssertionError(races[0]["target_outcome"])
    today = body["today"]
    if _past(plan, today) != _past(before, today):
        raise AssertionError("a past week changed")
    opened = client.get("/home")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    after = opened.json()["race_date"]
    if after["fix"] is not False or "19 March 2027" not in (after["notice"] or ""):
        raise AssertionError(after)
    if "fresh on 19 March 2027" not in (after["taper"] or ""):
        raise AssertionError(after)
    _forbidden(saved.json())


def test_a_different_goal_time_does_not_move_the_race() -> None:
    directory = MemoryDirectory()
    client = _sign_up(directory)
    _generate(client)
    row = _row(directory)
    _shift_race(row["plan"])
    row["marks"] = {1: "on_track"}
    home = client.get("/home")
    refused = client.post(
        "/seasons/current/race-date",
        json={"goal_time": "1:50.0"},
        headers={"If-Match": home.json()["season"]["digest"]},
    )
    if refused.status_code != 200 or refused.json().get("committed") is not True:
        raise AssertionError(refused.text)
    races = _races(refused.json()["plan"])
    if len(races) != 1 or races[0]["date"] != "2027-03-20":
        raise AssertionError(races)
    if "race_adjustment_bound" not in races[0]["reason_codes"]:
        raise AssertionError(races[0]["reason_codes"])
    if refused.json()["inputs"]["goal_time"] != "1:55.0":
        raise AssertionError(refused.json()["inputs"])
    if client.get("/home").json()["race_date"]["notice"] is not None:
        raise AssertionError("a refused repair showed the notice")


def test_a_local_unmarked_season_is_repaired_on_open(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    email, seal = create_account(path, "local@example.com", "correct-horse", "Local")
    client = _client(None, accounts=path)
    signed = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    _generate(client)
    raw = read_record(path, email, seal, state_key(TUPLE))
    stored = json.loads(raw or "")
    _shift_race(stored["plan"])
    write_record(path, email, seal, state_key(TUPLE), json.dumps(stored))
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    notice = home.json()["race_date"]
    if notice["fix"] is not False or "19 March 2027" not in (notice["notice"] or ""):
        raise AssertionError(notice)
    saved = json.loads(read_record(path, email, seal, state_key(TUPLE)) or "")
    races = _races(saved["plan"])
    if len(races) != 1 or races[0]["date"] != "2027-03-19":
        raise AssertionError(races)
