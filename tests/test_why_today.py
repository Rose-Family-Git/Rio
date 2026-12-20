# test_why_today.py — one why line per session, and a pace line that names the rule.

"""Rules only. The stored plan is not rewritten. No score is added.

The why line stays off the purpose tag. Every number is this athlete's
season: the mark, the goal, the race date, the phase, or today's race time
from those inputs. An easy pace is the pace the athlete saved.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.pace import easy_pace_phrase, rep_time_text, workout_times
from engines.season import sequence
from ui.accounts import create_account
from ui.insights import (
    PACE_WHY_REASONS,
    WHY_FAMILY,
    WHY_REASONS,
    notes_for_session,
    pace_why,
    why_today,
    _shown_date,
)

_CURRENT = "2:02.9"
_GOAL = "1:55.0"
_START = "2026-04-19"
_RACE = "2027-03-19"
_BANNED = ("score", "probability", "readiness", "readiness_score")
_EASY = "8:15"


def _phase(session: dict) -> int | None:
    found = []
    for code in session.get("reason_codes") or []:
        text = str(code)
        if len(text) == 7 and text.startswith("phase_") and text[6] in "12345678":
            number = int(text[6])
            if number not in found:
                found.append(number)
    if len(found) == 1:
        return found[0]
    return None


def _clock(session: dict) -> str:
    found = workout_times(
        session.get("template_id"),
        current_mark=_CURRENT,
        goal_mark=_GOAL,
        start=date.fromisoformat(_START),
        goal_date=date.fromisoformat(_RACE),
        on=date.fromisoformat(session["date"]),
        easy_pace="",
        easy_unit="mi",
    )
    if not isinstance(found, dict):
        return ""
    return rep_time_text(found.get("scheduled_seconds"))


def _leftover(text: str, tokens: list[str]) -> str:
    stripped = text
    for token in sorted({item for item in tokens if item}, key=len, reverse=True):
        stripped = stripped.replace(token, " ")
    return "".join(char for char in stripped if char.isdigit())


def _tokens(session: dict, clock: str, easy: str = "") -> list[str]:
    phase = _phase(session)
    tokens = [
        _CURRENT,
        _GOAL,
        _START,
        _RACE,
        _shown_date(_START),
        _shown_date(_RACE),
        clock,
        easy,
    ]
    if phase is not None:
        tokens.append(f"phase {phase}")
    return tokens


def _one_line(note: object, reasons: tuple[str, ...]) -> dict:
    if not isinstance(note, dict):
        raise AssertionError(note)
    line = note.get("line")
    code = note.get("reason_code")
    if not isinstance(line, str) or "\n" in line or not line.endswith("."):
        raise AssertionError(note)
    if line != line.strip() or line.count("\n") != 0:
        raise AssertionError(line)
    if not isinstance(code, str) or code not in reasons:
        raise AssertionError(note)
    lowered = line.lower()
    # Race readiness is a family name. The ban is the score key, not that word.
    for banned in ("strava", "score", "probability"):
        if re.search(rf"(?<![a-z]){banned}(?![a-z])", lowered):
            raise AssertionError(line)
    for key in _BANNED:
        if key in note:
            raise AssertionError(note)
    return note


def test_why_family_covers_every_session_in_all_eight_phases() -> None:
    plan = sequence(_CURRENT, date.fromisoformat(_START), _GOAL, date.fromisoformat(_RACE))
    sessions = plan["sessions"]
    if not sessions:
        raise AssertionError("the season had no sessions")
    phases = set()
    for session in sessions:
        snapshot = json.dumps(session, sort_keys=True, default=str)
        phase = _phase(session)
        if phase is None:
            raise AssertionError(session.get("template_id"))
        phases.add(phase)
        notes = notes_for_session(
            session,
            current_mark=_CURRENT,
            goal=_GOAL,
            start=_START,
            race_date=_RACE,
            on=date.fromisoformat(session["date"]),
            easy_pace="",
            easy_unit="mi",
        )
        if json.dumps(session, sort_keys=True, default=str) != snapshot:
            raise AssertionError("the why rule edited the stored session")
        why = _one_line(notes["why_today"], WHY_REASONS)
        pace = _one_line(notes["pace_why"], PACE_WHY_REASONS)
        if why["family"] not in WHY_FAMILY or why["reason_code"] != f"why_family_{why['family']}":
            raise AssertionError(why)
        if why["family"] == "session":
            raise AssertionError(session.get("template_id"))
        if pace["reason_code"] in ("pace_why_off", "pace_why_none"):
            if pace["line"] != "No pace target for this session.":
                raise AssertionError(pace["line"])
        elif "pace rule" not in pace["line"].lower() or "input" not in pace["line"].lower():
            raise AssertionError(pace["line"])
        clock = _clock(session)
        if pace["input"] not in {_GOAL, clock, "not set", "none"}:
            raise AssertionError((session.get("template_id"), pace["input"], clock))
        for note in (why, pace):
            left = _leftover(note["line"], _tokens(session, clock))
            if left:
                raise AssertionError((session.get("template_id"), note["line"], left))
        purpose_line = why["line"]
        if purpose_line in ("Build.", "Recover.", "Sharpen."):
            raise AssertionError("the why line is the purpose tag")
    if phases != set(range(1, 9)):
        raise AssertionError(phases)


def test_easy_pace_is_the_saved_pace_and_short_reps_use_the_goal() -> None:
    plan = sequence(_CURRENT, date.fromisoformat(_START), _GOAL, date.fromisoformat(_RACE))
    easy = next(
        row
        for row in plan["sessions"]
        if str(row["template_id"]).startswith("aer_") and "weekly_aerobic_long_run" not in row["reason_codes"]
    )
    phrase = easy_pace_phrase(_EASY, "mi")
    saved = notes_for_session(
        easy,
        current_mark=_CURRENT,
        goal=_GOAL,
        start=_START,
        race_date=_RACE,
        on=date.fromisoformat(easy["date"]),
        easy_pace=_EASY,
        easy_unit="mi",
    )
    pace = saved["pace_why"]
    if pace["reason_code"] != "pace_why_easy" or pace["input"] != phrase:
        raise AssertionError(pace)
    if _GOAL in pace["line"] or _clock(easy) in pace["line"]:
        raise AssertionError(pace["line"])
    if _leftover(pace["line"], _tokens(easy, "", phrase)):
        raise AssertionError(pace["line"])
    unset = notes_for_session(
        easy,
        current_mark=_CURRENT,
        goal=_GOAL,
        start=_START,
        race_date=_RACE,
        on=date.fromisoformat(easy["date"]),
        easy_pace="",
        easy_unit="mi",
    )
    if unset["pace_why"]["reason_code"] != "pace_why_easy_unset" or unset["pace_why"]["input"] != "not set":
        raise AssertionError(unset["pace_why"])
    speed = next(row for row in plan["sessions"] if str(row["template_id"]).startswith("spd_"))
    speed_notes = notes_for_session(
        speed,
        current_mark=_CURRENT,
        goal=_GOAL,
        start=_START,
        race_date=_RACE,
        on=date.fromisoformat(speed["date"]),
    )
    if speed_notes["pace_why"]["reason_code"] != "pace_short_rep_goal" or speed_notes["pace_why"]["input"] != _GOAL:
        raise AssertionError(speed_notes["pace_why"])
    threshold = next(row for row in plan["sessions"] if str(row["template_id"]).startswith("thr_"))
    threshold_notes = notes_for_session(
        threshold,
        current_mark=_CURRENT,
        goal=_GOAL,
        start=_START,
        race_date=_RACE,
        on=date.fromisoformat(threshold["date"]),
    )
    if threshold_notes["pace_why"]["reason_code"] != "pace_line_threshold":
        raise AssertionError(threshold_notes["pace_why"])
    if threshold_notes["pace_why"]["input"] != _clock(threshold):
        raise AssertionError(threshold_notes["pace_why"])
    race = next(row for row in plan["sessions"] if row["template_id"] == "rr_800_r0_x1")
    race_why = why_today(race, goal=_GOAL, race_date=_RACE, current_mark=_CURRENT)
    if race_why["reason_code"] != "why_family_race" or _GOAL not in race_why["line"] or _CURRENT not in race_why["line"]:
        raise AssertionError(race_why)
    off = pace_why(off=True)
    if off["reason_code"] != "pace_why_off" or off["input"] != "none":
        raise AssertionError(off)
    if off["line"] != "No pace target for this session.":
        raise AssertionError(off["line"])
    if re.search(r"\d", off["line"]):
        raise AssertionError(off["line"])
    floor = pace_why(
        template_id="rr_400_r240_x2",
        reason_codes=["pace_progress_today_800", "pace_race_rep_floor_0_90"],
        goal=_GOAL,
        today_clock="2:00.0",
    )
    if floor["reason_code"] != "pace_race_rep_floor_0_90" or floor["input"] != "2:00.0":
        raise AssertionError(floor)
    if "race-rep floor" not in floor["line"] or "2:00.0" not in floor["line"] or _GOAL in floor["line"]:
        raise AssertionError(floor["line"])


def test_home_plan_and_session_show_one_line_off_the_stored_plan(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=None, accounts=path, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    generated = client.post(
        "/seasons",
        json={
            "current_time": _CURRENT,
            "start_date": _START,
            "goal_time": _GOAL,
            "goal_date": _RACE,
        },
    )
    if generated.status_code != 200:
        raise AssertionError(generated.text)
    stored = generated.json()["plan"]["sessions"]
    for session in stored:
        if "why_today" in session or "pace_why" in session or "purpose" in session:
            raise AssertionError("the stored plan grew a display field")
        for key in _BANNED:
            if key in session:
                raise AssertionError(session)
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    season = home.json()["season"]
    for card in [season.get("next"), *(season.get("next_days") or [])]:
        _shown(card)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    shown = plan.json()["sessions"]
    if len(shown) != len(stored):
        raise AssertionError((len(shown), len(stored)))
    phases = set()
    for card in shown:
        _shown(card)
        phase = _phase(card)
        if phase is None:
            raise AssertionError(card.get("template_id"))
        phases.add(phase)
        if card.get("purpose_reason") == card["why_today"]["reason_code"]:
            raise AssertionError("the why reason replaced the purpose tag")
    if phases != set(range(1, 9)):
        raise AssertionError(phases)
    easy = next(
        row
        for row in stored
        if str(row["template_id"]).startswith("aer_") and "weekly_aerobic_long_run" not in row["reason_codes"]
    )
    opened = client.get(f"/sessions/{easy['date']}")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    body = opened.json()
    _shown(body)
    if body["why_today"]["reason_code"] != "why_family_aerobic":
        raise AssertionError(body["why_today"])
    if "why_today" in body.get("session", {}) or "pace_why" in body.get("session", {}):
        raise AssertionError("the stored session on the page grew a why line")
    web = ROOT / "web" / "components"
    for name in ("HomeView.tsx", "PlanView.tsx", "SessionView.tsx"):
        text = (web / name).read_text(encoding="utf-8")
        if "WhyLines" not in text or "PurposeTag" not in text:
            raise AssertionError(name)
    purpose = (web / "PurposeTag.tsx").read_text(encoding="utf-8")
    if "why_today" in purpose or "pace_why" in purpose:
        raise AssertionError("the purpose tag absorbed the why line")


def _shown(card: object) -> None:
    if not isinstance(card, dict):
        raise AssertionError(card)
    why = _one_line(card.get("why_today"), WHY_REASONS)
    pace = _one_line(card.get("pace_why"), PACE_WHY_REASONS)
    if why["line"] == pace["line"]:
        raise AssertionError("the why line and the pace line are the same")
    purpose = card.get("purpose")
    if purpose in ("build", "recover", "sharpen") and why["line"].lower() == purpose:
        raise AssertionError(why["line"])
    for key in _BANNED:
        if key in card:
            raise AssertionError(key)


def main() -> None:
    test_why_family_covers_every_session_in_all_eight_phases()
    test_easy_pace_is_the_saved_pace_and_short_reps_use_the_goal()
    print("why today ok")


if __name__ == "__main__":
    main()
