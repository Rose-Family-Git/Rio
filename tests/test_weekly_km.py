# test_weekly_km.py — week 1 follows current weekly km, and the 10% cap is total distance.

"""MB7. Start's current weekly distance is the week-1 baseline.

Total weekly distance is every planned work meter. It rises by at most 10%.
The copy names that cap. No score, no model.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.season import SEASON_ONTOLOGY, coerce_weekly_km, sequence, work_meters
from services.season_store import hosted_save_bundle
from ui.about import rule_sections
from ui.accounts import create_account

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
INPUTS = ("2:02.9", START, "1:55.0", GOAL)


def _weeks(plan: dict) -> dict[int, list[dict]]:
    grouped: dict[int, list[dict]] = {}
    for session in plan["sessions"]:
        grouped.setdefault(session["week_number"], []).append(session)
    return grouped


def _total(week: list[dict]) -> int:
    return sum(work_meters(session["template_id"]) for session in week)


def _saturday(week: list[dict]) -> int | None:
    for session in week:
        if session["day_of_week"] != "Saturday":
            continue
        if session["template_id"].startswith("aer_"):
            return work_meters(session["template_id"])
    return None


def _full(week: list[dict]) -> bool:
    days = [session["day_of_week"] for session in week]
    return days == ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Saturday"]


def _assert_total_cap(plan: dict) -> None:
    previous = None
    for number in range(1, plan["season_length_weeks"] + 1):
        week = _weeks(plan).get(number, [])
        if not week or not _full(week):
            previous = None
            continue
        total = _total(week)
        if previous is not None and total * 10 > previous * 11:
            raise AssertionError(f"week {number} total {total} rose more than 10% from {previous}")
        previous = total


def test_week_1_respects_current_volume() -> None:
    """A low current week shortens week 1. A high one does not raise Saturday."""
    low = sequence(*INPUTS, weekly_km=20)
    if low["ontology_version"] != SEASON_ONTOLOGY or low.get("weekly_km") != 20:
        raise AssertionError((low.get("ontology_version"), low.get("weekly_km")))
    if "probability" in low or "readiness" in low or "readiness_score" in low:
        raise AssertionError("the season stored a score")
    opener = _weeks(low)[1]
    if _total(opener) * 10 > 20_000 * 11:
        raise AssertionError(_total(opener))
    if not any("week_1_current_volume" in session["reason_codes"] for session in opener):
        raise AssertionError("week 1 did not name the current volume")
    if not any("weekly_distance_cap" in session["reason_codes"] for session in opener):
        raise AssertionError("a short week 1 was not cut")
    natural = sequence(*INPUTS)
    if "weekly_km" in natural or any(
        "week_1_current_volume" in session["reason_codes"] for session in natural["sessions"]
    ):
        raise AssertionError("a blank weekly distance changed week 1")
    if _saturday(_weeks(natural)[1]) != 9500:
        raise AssertionError(_saturday(_weeks(natural)[1]))
    high = sequence(*INPUTS, weekly_km=80)
    if _saturday(_weeks(high)[1]) != 9500:
        raise AssertionError("a high current week raised Saturday")
    if _total(_weeks(high)[1]) * 10 > 80_000 * 11:
        raise AssertionError(_total(_weeks(high)[1]))
    again = sequence(*INPUTS, weekly_km=20)
    if again["sessions"] != low["sessions"] or again.get("weekly_km") != 20:
        raise AssertionError("the same current week built two plans")


def test_total_distance_never_rises_more_than_10_percent() -> None:
    """Quality meters are inside the cap. A rise that would break it is cut."""
    plan = sequence(*INPUTS, weekly_km=30)
    _assert_total_cap(plan)
    bare = sequence(*INPUTS)
    _assert_total_cap(bare)
    previous = None
    saw_cut = False
    for number in range(1, bare["season_length_weeks"] + 1):
        week = _weeks(bare).get(number, [])
        if not week or not _full(week):
            previous = None
            continue
        total = _total(week)
        saturday = _saturday(week)
        cut = any("weekly_distance_cap" in session["reason_codes"] for session in week)
        if cut:
            saw_cut = True
            if not any("ten_percent_easier_template" in session["reason_codes"] for session in week):
                raise AssertionError(f"week {number} cut without the easier label")
        if previous is not None and saturday is not None and cut:
            if total * 10 > previous * 11:
                raise AssertionError(f"week {number} was cut and still rose")
        previous = total
    if not saw_cut:
        raise AssertionError("no week was cut by the total-distance cap")
    try:
        sequence(*INPUTS, weekly_km=5)
    except ValueError as exc:
        if "Week 1 is more than 10%" not in str(exc):
            raise AssertionError(str(exc)) from exc
    else:
        raise AssertionError("5 km was accepted as week 1")


def test_weekly_km_values() -> None:
    if coerce_weekly_km(None) is not None or coerce_weekly_km(30) != 30:
        raise AssertionError("a whole number did not stay whole")
    if coerce_weekly_km(30.5) != 30.5:
        raise AssertionError(coerce_weekly_km(30.5))
    for bad in (True, "30", 0, 0.5, 200.1, 30.55, float("nan")):
        try:
            coerce_weekly_km(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_the_copy_names_total_distance() -> None:
    shown = ""
    detail = ""
    for section in rule_sections():
        if section["title"] != "10% rule":
            continue
        shown = " ".join(section["shown"])
        detail = " ".join(section["paragraphs"])
    if "total weekly distance" not in shown or "10%" not in shown:
        raise AssertionError(shown)
    if "easy and long" in shown or "easy and long" in detail:
        raise AssertionError("the 10% copy still says easy and long")
    if "times 10" not in detail or "times 11" not in detail:
        raise AssertionError(detail)
    if "not easy runs" not in detail:
        raise AssertionError(detail)
    if not guide_has_total_distance():
        raise AssertionError("the guide does not name total weekly distance")


def test_generate_stores_weekly_km_and_clear_keeps_week_1(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(
        accounts=path,
        frontend_origin="http://localhost:3000",
        load_env=False,
    )
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    body = {
        "current_time": "2:02.9",
        "start_date": "2026-04-19",
        "goal_time": "1:55.0",
        "goal_date": "2027-03-19",
        "weekly_km": 22.5,
    }
    made = client.post("/seasons", json=body)
    if made.status_code != 200:
        raise AssertionError(made.text)
    plan = made.json()["plan"]
    if plan.get("weekly_km") != 22.5 or plan["ontology_version"] != "rio/v0.3":
        raise AssertionError((plan.get("weekly_km"), plan.get("ontology_version")))
    opener = [session for session in plan["sessions"] if session["week_number"] == 1]
    if _total(opener) * 10 > 22500 * 11:
        raise AssertionError(_total(opener))
    refused = client.post("/seasons", json={**body, "weekly_km": 0})
    if refused.status_code != 400 or "1 and 200" not in refused.json()["detail"]:
        raise AssertionError(refused.text)
    cleared = client.post("/seasons/current/clear", json={"confirm": True})
    if cleared.status_code != 200 or cleared.json()["plan"].get("weekly_km") != 22.5:
        raise AssertionError(cleared.text)
    if [session["template_id"] for session in cleared.json()["plan"]["sessions"] if session["week_number"] == 1] != [
        session["template_id"] for session in opener
    ]:
        raise AssertionError("clear rebuilt week 1 without the current volume")
    bundle = hosted_save_bundle(
        inputs=("2:02.9", "2026-04-19", "1:55.0", "2027-03-19"),
        plan=plan,
        marks={},
        actuals={},
        display_name="Ada",
    )
    row = bundle["plans"][0]
    if row.get("weekly_km") != 22.5 or row["plan"].get("weekly_km") != 22.5:
        raise AssertionError(row.get("weekly_km"))
    blank = sequence(*INPUTS)
    bare = hosted_save_bundle(
        inputs=("2:02.9", "2026-04-19", "1:55.0", "2027-03-19"),
        plan=blank,
        marks={},
        actuals={},
        display_name="Ada",
    )
    if "weekly_km" in bare["plans"][0]:
        raise AssertionError("a blank distance was stored")


def guide_has_total_distance() -> bool:
    text = (ROOT / "web" / "lib" / "guide-copy.ts").read_text(encoding="utf-8")
    return "total weekly distance" in text and "easy and long-run distance" not in text
