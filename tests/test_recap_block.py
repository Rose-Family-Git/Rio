# test_recap_block.py — block and season recap lines from rio records only.

"""Same records return the same lines. A Strava row changes no number.
An unconfirmed fill counts for nothing. A race day stays out of the counts.
A saved 800 race time is a fact. No score key.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from ui.cloud_store import MemoryDirectory
from ui.recap import recap_view
from ui.recap_block import PHASE_REFUSED, recap_report
from ui.settings import local_today
from ui.week_review import is_race_day, week_review

ORIGIN = "http://localhost:3000"
START = date(2026, 4, 19)
TODAY = date(2026, 4, 26)
_BANNED_KEYS = ("score", "percent", "probability", "readiness", "readiness_score", "grade")
_BANNED_WORDS = ("score", "percent", "probability", "readiness", "grade")


def _day(offset: int) -> date:
    return START + timedelta(days=offset)


def _session(offset: int, name: str, template: str, codes: list[str], week: int = 1) -> dict:
    return {
        "date": _day(offset).isoformat(),
        "week_number": week,
        "day_of_week": name,
        "template_id": template,
        "reason_codes": list(codes),
        "target_outcome": "Hit: the work.",
    }


def _rows() -> list[dict]:
    return [
        _session(1, "Monday", "aer_5000_r0_x1", ["phase_1", "extra_easy_day"]),
        _session(2, "Tuesday", "se_400_r90_x6", ["phase_1", "phase_primary"]),
        _session(6, "Saturday", "rr_800_r0_x1", ["phase_1"]),
        _session(8, "Monday", "aer_5000_r0_x1", ["phase_2", "extra_easy_day"], week=2),
    ]


def _typed() -> dict:
    return {"template_id": "se_400_r90_x6", "numbers": [100], "mark": "on_track", "source": "rio"}


def _race_time() -> dict:
    return {
        "template_id": "rr_800_r0_x1",
        "text": "1:40.0",
        "numbers": [100],
        "mark": "smashing",
        "kind": "race",
        "source": "rio",
        "meters": 800,
        "committed": True,
        "reason_codes": ["race_time_logged"],
    }


def _actuals() -> dict:
    return {
        _day(2).isoformat(): _typed(),
        _day(6).isoformat(): _race_time(),
    }


def _targets() -> dict:
    return {_day(2).isoformat(): [100]}


def _report(**overrides) -> dict:
    payload = {
        "sessions": _rows(),
        "actuals": _actuals(),
        "marks": {"1": "on_track"},
        "activities": [
            {
                "id": "rio-1",
                "source": "rio",
                "date": _day(2).isoformat(),
                "work_m": 5000,
                "reason_codes": ["activity_manual_run"],
            }
        ],
        "bikes": [],
        "targets": _targets(),
        "today": TODAY,
        "start": START,
        "phase": 1,
        "race_dates": [],
    }
    payload.update(overrides)
    return recap_report(**payload)


def _walk_keys(value: object, found: list[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            found.append(str(key))
            _walk_keys(item, found)
    elif isinstance(value, list):
        for item in value:
            _walk_keys(item, found)


def _no_score(view: dict) -> None:
    keys: list[str] = []
    _walk_keys(view, keys)
    for key in keys:
        if key in _BANNED_KEYS:
            raise AssertionError(key)
    for line in view["block"]["lines"] + view["season"]["lines"]:
        lowered = line.lower()
        for word in _BANNED_WORDS:
            if word in lowered:
                raise AssertionError(line)


def _non_race(rows: list[dict], dates: object = None) -> list[dict]:
    return [session for session in rows if not is_race_day(session, dates)]


def test_same_records_return_the_same_lines() -> None:
    """Deterministic. Activity order does not change a line."""
    first = _report()
    second = _report()
    _no_score(first)
    if first != second:
        raise AssertionError("the same records changed the recap")
    if first["block"]["lines"] != second["block"]["lines"]:
        raise AssertionError(first["block"]["lines"])
    flipped = _report(
        activities=[
            {
                "id": "rio-9",
                "source": "rio",
                "date": _day(2).isoformat(),
                "work_m": 1000,
                "reason_codes": ["activity_manual_run"],
            },
            {
                "id": "rio-1",
                "source": "rio",
                "date": _day(2).isoformat(),
                "work_m": 5000,
                "reason_codes": ["activity_manual_run"],
            },
        ]
    )
    again = _report(
        activities=[
            {
                "id": "rio-1",
                "source": "rio",
                "date": _day(2).isoformat(),
                "work_m": 5000,
                "reason_codes": ["activity_manual_run"],
            },
            {
                "id": "rio-9",
                "source": "rio",
                "date": _day(2).isoformat(),
                "work_m": 1000,
                "reason_codes": ["activity_manual_run"],
            },
        ]
    )
    if flipped["block"]["lines"] != again["block"]["lines"]:
        raise AssertionError((flipped["block"]["numbers"], again["block"]["numbers"]))
    if flipped["block"]["numbers"]["volume_m"] != 1000:
        raise AssertionError(flipped["block"]["numbers"])
    if "explain(" in Path(ROOT / "ui" / "recap_block.py").read_text(encoding="utf-8"):
        raise AssertionError("the recap calls the model")


def test_strava_rows_and_an_unconfirmed_fill_change_no_number() -> None:
    """Strict Q3. Removing every Strava row leaves the numbers and the lines."""
    strava_actuals = {
        **_actuals(),
        _day(1).isoformat(): {
            "template_id": "aer_5000_r0_x1",
            "numbers": [1],
            "mark": "smashing",
            "unconfirmed": True,
            "source": "strava",
        },
    }
    dirty = _report(
        activities=[
            {
                "id": "strava-1",
                "source": "strava",
                "date": _day(1).isoformat(),
                "matched": True,
                "work_m": 99999,
                "reps": [1],
            },
            {
                "id": "rio-1",
                "source": "rio",
                "date": _day(2).isoformat(),
                "work_m": 5000,
                "reason_codes": ["activity_manual_run"],
            },
        ],
        bikes=[{"date": _day(1).isoformat(), "minutes": 40, "strava_id": "strava-bike"}],
        actuals=strava_actuals,
        distances={_day(1).isoformat(): 100},
    )
    # File distance 100 m is not a Strava row. Both sides need it, or the
    # clean call would differ for a reason other than the Strava rows.
    clean = _report(distances={_day(1).isoformat(): 100})
    if clean["block"]["numbers"] != dirty["block"]["numbers"]:
        raise AssertionError((clean["block"]["numbers"], dirty["block"]["numbers"]))
    if clean["season"]["numbers"] != dirty["season"]["numbers"]:
        raise AssertionError((clean["season"]["numbers"], dirty["season"]["numbers"]))
    if clean["block"]["lines"] != dirty["block"]["lines"]:
        raise AssertionError((clean["block"]["lines"], dirty["block"]["lines"]))
    if clean["season"]["lines"] != dirty["season"]["lines"]:
        raise AssertionError((clean["season"]["lines"], dirty["season"]["lines"]))
    if "99999" in str(clean["block"]["numbers"]) or "99999" in "".join(clean["block"]["lines"]):
        raise AssertionError("a Strava distance was counted")
    if "activity_strava_excluded" not in dirty["reason_codes"]:
        raise AssertionError(dirty["reason_codes"])
    if clean["block"]["numbers"]["volume_m"] != 5100:
        raise AssertionError(clean["block"]["numbers"])
    strava_clock = _report(
        actuals={
            _day(2).isoformat(): _typed(),
            _day(6).isoformat(): {
                "template_id": "rr_800_r0_x1",
                "text": "1:40.0",
                "numbers": [100],
                "source": "strava",
                "committed": True,
            },
        }
    )
    if any(line.startswith("Race time") for line in strava_clock["season"]["lines"]):
        raise AssertionError(strava_clock["season"]["lines"])
    without_clock = _report(actuals={_day(2).isoformat(): _typed()})
    if strava_clock["season"]["numbers"] != without_clock["season"]["numbers"]:
        raise AssertionError((strava_clock["season"]["numbers"], without_clock["season"]["numbers"]))
    _no_score(dirty)


def test_a_confirmed_row_counts_and_a_race_day_does_not() -> None:
    """The race stays out of the session count. The saved 800 is a fact."""
    view = _report()
    numbers = view["block"]["numbers"]
    if numbers["sessions_done"] != 1 or numbers["sessions"] != 2:
        raise AssertionError(numbers)
    if numbers["weeks_marked"] != 1:
        raise AssertionError(numbers)
    if "Race time 1:40.0 on 2026-04-25." not in view["block"]["lines"]:
        raise AssertionError(view["block"]["lines"])
    if "Saturday" in " ".join(view["block"]["lines"]):
        raise AssertionError(view["block"]["lines"])
    if "1 of 2 sessions recorded." not in view["block"]["lines"]:
        raise AssertionError(view["block"]["lines"])
    if "Volume 5,000 m." not in view["block"]["lines"]:
        raise AssertionError(view["block"]["lines"])
    if "1 week marked." not in view["block"]["lines"]:
        raise AssertionError(view["block"]["lines"])
    confirmed = _report(
        actuals={
            **_actuals(),
            _day(1).isoformat(): {
                "template_id": "aer_5000_r0_x1",
                "completed": True,
                "numbers": [],
                "source": "strava",
                "confirmed": True,
            },
        }
    )
    if confirmed["block"]["numbers"]["sessions_done"] != 2:
        raise AssertionError(confirmed["block"]["numbers"])
    coach = _report(race_dates=[_day(1).isoformat()])
    if coach["block"]["numbers"]["sessions"] != 1 or coach["block"]["numbers"]["sessions_done"] != 1:
        raise AssertionError(coach["block"]["numbers"])
    season = view["season"]["numbers"]
    if season["sessions"] <= numbers["sessions"]:
        raise AssertionError(season)
    if view["season"]["lines"][0] != "Season.":
        raise AssertionError(view["season"]["lines"][0])
    phase_two = _report(phase=2)
    if phase_two["block"]["phase"] != 2:
        raise AssertionError(phase_two["block"]["phase"])
    if phase_two["season"]["lines"] != view["season"]["lines"]:
        raise AssertionError("the season recap changed with the block")
    refused = recap_report(sessions=_rows(), phase=9)
    if refused["block"]["reason_codes"] != [PHASE_REFUSED] or refused["block"]["lines"]:
        raise AssertionError(refused["block"])
    if refused["season"]["lines"][0] != "Season.":
        raise AssertionError(refused["season"]["lines"])


def test_entries_match_the_week_recap_and_the_week_review() -> None:
    """The block reuses those two modules and does not rewrite their lines."""
    view = _report()
    rows = _non_race(_rows())
    entry = next(item for item in view["block"]["entries"] if item["week"] == 1)
    recap = recap_view(
        week=1,
        sessions=rows,
        actuals=_actuals(),
        marks={1: "on_track"},
        distances={_day(2).isoformat(): 5000},
    )
    if entry["recap"] != recap:
        raise AssertionError((entry["recap"], recap))
    review = week_review(
        week=1,
        sessions=rows,
        actuals=_actuals(),
        activities=[
            {
                "id": "rio-1",
                "source": "rio",
                "date": _day(2).isoformat(),
                "work_m": 5000,
                "reason_codes": ["activity_manual_run"],
            }
        ],
        bikes=[],
        targets=_targets(),
        today=TODAY,
        start=START,
    )
    if entry["review"]["went_well"] != review["went_well"]:
        raise AssertionError((entry["review"], review))
    if entry["review"]["to_watch"] != review["to_watch"]:
        raise AssertionError((entry["review"], review))
    joined_block = "\n".join(view["block"]["lines"])
    if "Tuesday splits were within 2%." not in joined_block:
        raise AssertionError(view["block"]["lines"])
    if "0 of 1 easy days done." not in joined_block:
        raise AssertionError(view["block"]["lines"])
    if "Week 1 went well: Tuesday splits were within 2%." not in view["block"]["lines"]:
        raise AssertionError(view["block"]["lines"])
    if "Week 1 to watch: 0 of 1 easy days done." not in view["block"]["lines"]:
        raise AssertionError(view["block"]["lines"])
    joined = "\n".join(view["block"]["lines"] + view["season"]["lines"])
    if ".." in joined:
        raise AssertionError(joined)
    if "Unknown" in joined:
        raise AssertionError(joined)


def test_week_lines_keep_one_period_and_unknown_is_one_sentence() -> None:
    """A next-week sentence already ends in a period. A finished empty week is one line."""
    view = _report()
    next_lines = [line for line in view["block"]["lines"] if line.startswith("Week 1: Next week")]
    if next_lines != ["Week 1: Next week stays as written."]:
        raise AssertionError(view["block"]["lines"])
    empty = _report(actuals={}, marks={}, activities=[], distances={})
    lines = empty["block"]["lines"] + empty["season"]["lines"]
    if any(".." in line or "Unknown" in line for line in lines):
        raise AssertionError(lines)
    if "Week 1: no results recorded yet." not in empty["block"]["lines"]:
        raise AssertionError(empty["block"]["lines"])
    if empty["block"]["lines"].count("Week 1: no results recorded yet.") != 1:
        raise AssertionError(empty["block"]["lines"])
    if "Week 1: no results recorded yet." not in empty["season"]["lines"]:
        raise AssertionError(empty["season"]["lines"])


def _client(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def test_the_recap_route_is_a_read() -> None:
    """GET returns the block and the season. It does not change the stored season."""
    missing = _client(MemoryDirectory())
    if missing.get("/seasons/current/recap").status_code != 401:
        raise AssertionError("a signed-out read was accepted")
    directory = MemoryDirectory()
    directory.sign_up("ada@example.com", "correct-horse", "Ada")
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    empty = client.get("/seasons/current/recap")
    if empty.status_code != 404:
        raise AssertionError(empty.text)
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
    before = client.get("/seasons/current")
    if before.status_code != 200:
        raise AssertionError(before.text)
    first = client.get("/seasons/current/recap")
    if first.status_code != 200:
        raise AssertionError(first.text)
    body = first.json()
    _no_score(body)
    if body["block"]["phase"] not in range(1, 9):
        raise AssertionError(body["block"])
    if body["season"]["lines"][0] != "Season.":
        raise AssertionError(body["season"]["lines"])
    if "sessions_done" not in body["block"]["numbers"] or "volume_m" not in body["season"]["numbers"]:
        raise AssertionError(body["block"]["numbers"])
    second = client.get("/seasons/current/recap")
    if second.json() != body:
        raise AssertionError("the same season changed the recap")
    after = client.get("/seasons/current")
    if after.json() != before.json():
        raise AssertionError("the recap read wrote the season")
    refused = client.get("/seasons/current/recap", params={"phase": 9})
    if refused.status_code != 400 or refused.json().get("reason_code") != "recap_phase_refused":
        raise AssertionError(refused.text)
    if refused.json().get("detail") != "That phase is not in this season.":
        raise AssertionError(refused.text)
    posted = client.post("/seasons/current/recap")
    if posted.status_code != 405:
        raise AssertionError(posted.status_code)
    phase_one = client.get("/seasons/current/recap", params={"phase": 1}).json()
    phase_eight = client.get("/seasons/current/recap", params={"phase": 8}).json()
    if phase_one["season"] != phase_eight["season"]:
        raise AssertionError("the season recap followed the phase query")
    if phase_one["block"]["phase"] != 1 or phase_eight["block"]["phase"] != 8:
        raise AssertionError((phase_one["block"]["phase"], phase_eight["block"]["phase"]))
    plan = before.json()["plan"]["sessions"]
    easy = next(
        session
        for session in plan
        if str(session.get("template_id") or "").startswith("aer_") and session.get("date", "") < today.isoformat()
    )
    done = client.post("/seasons/current/watchless", json={"date": easy["date"], "outcome": "", "time": ""})
    if done.status_code != 200:
        raise AssertionError(done.text)
    counted = client.get("/seasons/current/recap").json()
    _no_score(counted)
    if counted["season"]["numbers"]["sessions_done"] < 1:
        raise AssertionError(counted["season"]["numbers"])
    race = next(
        session
        for session in client.get("/seasons/current").json()["plan"]["sessions"]
        if session.get("template_id") == "rr_800_r0_x1"
    )
    saved = client.post("/seasons/current/race-time", json={"date": race["date"], "time": "1:40.0"})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    timed = client.get("/seasons/current/recap").json()
    if f"Race time 1:40.0 on {race['date']}." not in timed["season"]["lines"]:
        raise AssertionError(timed["season"]["lines"])
    if timed["season"]["numbers"]["sessions_done"] != counted["season"]["numbers"]["sessions_done"]:
        raise AssertionError("the race time counted as a session")
    _no_score(timed)


def main() -> None:
    test_same_records_return_the_same_lines()
    test_strava_rows_and_an_unconfirmed_fill_change_no_number()
    test_a_confirmed_row_counts_and_a_race_day_does_not()
    test_entries_match_the_week_recap_and_the_week_review()
    test_week_lines_keep_one_period_and_unknown_is_one_sentence()
    test_the_recap_route_is_a_read()
    print("recap block ok")


if __name__ == "__main__":
    main()
