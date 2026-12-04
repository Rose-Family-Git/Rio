# test_session_purpose.py — every session gets one purpose: build, recover, or sharpen.

"""Rules only. The stored plan is not rewritten. No score is added."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.season import sequence
from ui.accounts import create_account
from ui.insights import session_purpose

_PURPOSES = {"build", "recover", "sharpen"}
_BANNED = ("score", "probability", "readiness", "readiness_score")
_INPUTS = {
    "current_time": "2:02.9",
    "start_date": "2026-04-19",
    "goal_time": "1:55.0",
    "goal_date": "2027-03-19",
}


def _expect(session: dict, purpose: str, reason: str) -> None:
    snapshot = json.dumps(session, sort_keys=True)
    found, code = session_purpose(session)
    if found != purpose or code != reason:
        raise AssertionError((session, found, code))
    if found not in _PURPOSES:
        raise AssertionError(found)
    if json.dumps(session, sort_keys=True) != snapshot:
        raise AssertionError("the purpose rule edited the stored session")
    if any(key in session for key in _BANNED):
        raise AssertionError(session)


def test_each_kind_of_day_gets_one_purpose() -> None:
    if session_purpose(None) != ("recover", "purpose_recover_off"):
        raise AssertionError("a missing session had no purpose")
    _expect({}, "recover", "purpose_recover_off")
    _expect({"template_id": "", "reason_codes": []}, "recover", "purpose_recover_off")
    _expect({"template_id": "aer_5000_r0_x1", "reason_codes": ["phase_4"]}, "recover", "purpose_recover_easy")
    _expect(
        {"template_id": "se_400_r90_x6", "reason_codes": ["phase_4", "extra_easy_day"]},
        "recover",
        "purpose_recover_easy",
    )
    _expect(
        {"template_id": "mv_60_r120_x10", "reason_codes": ["phase_8", "extra_easy_week"]},
        "recover",
        "purpose_recover_easy",
    )
    _expect(
        {
            "template_id": "aer_12000_r0_x1",
            "reason_codes": ["phase_4", "weekly_aerobic_long_run", "extra_easy_week"],
        },
        "build",
        "purpose_build_long",
    )
    _expect(
        {"template_id": "se_400_r90_x6", "reason_codes": ["phase_4", "phase_primary"]},
        "build",
        "purpose_build_quality",
    )
    _expect({"template_id": "spd_150_r150_x8", "reason_codes": ["phase_1"]}, "build", "purpose_build_quality")
    _expect({"template_id": "ap_600_r75_x6", "reason_codes": ["phase_4"]}, "build", "purpose_build_quality")
    _expect({"template_id": "thr_1000_r60_x5", "reason_codes": ["phase_3"]}, "build", "purpose_build_quality")
    _expect({"template_id": "an_400_r45_x6", "reason_codes": ["phase_6"]}, "build", "purpose_build_quality")
    _expect({"template_id": "custom_thing", "reason_codes": []}, "build", "purpose_build_quality")
    _expect({"template_id": "mv_80_r180_x8", "reason_codes": ["phase_2"]}, "sharpen", "purpose_sharpen_velocity")
    _expect({"template_id": "rr_300_r180_x3", "reason_codes": ["phase_7"]}, "sharpen", "purpose_sharpen_readiness")
    _expect(
        {"template_id": "rr_800_r0_x1", "reason_codes": ["phase_8", "extra_easy_week"]},
        "sharpen",
        "purpose_sharpen_race",
    )


def test_a_generated_season_labels_every_session_once() -> None:
    plan = sequence("2:02.9", date(2026, 4, 19), "1:55.0", date(2027, 3, 19))
    sessions = plan["sessions"]
    if not sessions:
        raise AssertionError("the season had no sessions")
    seen = set()
    for session in sessions:
        purpose, reason = session_purpose(session)
        if purpose not in _PURPOSES or not reason.startswith(f"purpose_{purpose}_"):
            raise AssertionError((session.get("template_id"), purpose, reason))
        if any(key in session for key in _BANNED):
            raise AssertionError("a stored session grew a score")
        seen.add(purpose)
    if seen != _PURPOSES:
        raise AssertionError(seen)


def _one(card: object, purpose: str | None = None) -> None:
    if not isinstance(card, dict):
        raise AssertionError(card)
    found = card.get("purpose")
    reason = card.get("purpose_reason")
    if found not in _PURPOSES or not isinstance(reason, str) or not reason.startswith(f"purpose_{found}_"):
        raise AssertionError(card)
    if purpose is not None and found != purpose:
        raise AssertionError((purpose, card.get("template_id"), found, reason))
    if any(key in card for key in _BANNED):
        raise AssertionError(card)


def test_presented_sessions_keep_one_purpose_off_the_stored_plan(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=None, accounts=path, frontend_origin="http://localhost:3000", load_env=False)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    generated = client.post("/seasons", json=_INPUTS)
    if generated.status_code != 200:
        raise AssertionError(generated.text)
    stored = generated.json()["plan"]["sessions"]
    for session in stored:
        if "purpose" in session or "purpose_reason" in session or "label" in session:
            raise AssertionError("the stored plan grew a display field")
        if any(key in session for key in _BANNED):
            raise AssertionError(session)
    home = client.get("/home")
    if home.status_code != 200:
        raise AssertionError(home.text)
    season = home.json()["season"]
    nxt = season.get("next")
    _one(nxt)
    if isinstance(nxt, dict):
        stored_next = next(row for row in stored if row.get("date") == nxt.get("date"))
        purpose, reason = session_purpose(stored_next)
        if nxt.get("purpose") != purpose or nxt.get("purpose_reason") != reason:
            raise AssertionError((stored_next.get("template_id"), nxt.get("purpose"), purpose, reason))
    days = season.get("next_days")
    if not isinstance(days, list) or len(days) != 3:
        raise AssertionError(days)
    for card in days:
        _one(card)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    shown = plan.json()["sessions"]
    if len(shown) != len(stored):
        raise AssertionError((len(shown), len(stored)))
    by_date = {row["date"]: row for row in stored}
    for card in shown:
        raw = by_date[card["date"]]
        purpose, reason = session_purpose(raw)
        _one(card, purpose)
        if card.get("purpose_reason") != reason:
            raise AssertionError((card.get("template_id"), card.get("purpose_reason"), reason))
    easy = next(row for row in stored if str(row["template_id"]).startswith("aer_") and "weekly_aerobic_long_run" not in row["reason_codes"])
    opened = client.get(f"/sessions/{easy['date']}")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    body = opened.json()
    _one(body, "recover")
    if body.get("purpose_reason") != "purpose_recover_easy":
        raise AssertionError(body.get("purpose_reason"))
    if "purpose" in body.get("session", {}):
        raise AssertionError("the stored session on the page grew a purpose")


def main() -> None:
    test_each_kind_of_day_gets_one_purpose()
    test_a_generated_season_labels_every_session_once()
    print("session purpose ok")


if __name__ == "__main__":
    main()
