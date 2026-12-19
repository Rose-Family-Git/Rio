# test_heart_targets.py — zone targets for easy and threshold days.

"""Aerobic power stays on pace. Threshold stays in Zone 4.
No faster family has a lower zone. No network.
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
from api.screen_routes import attach_zone_reasons
from engines.heart_rate import zones_for
from engines.heart_targets import (
    BASE_ZONE_BY_FAMILY,
    EFFORT_NOTE,
    HR_AEROBIC_POWER_NO_ZONE,
    HR_ZONE_NOT_BELOW_SLOWER,
    KEPT_ZONE_BY_FAMILY,
    heart_overlay,
    qualifying_for_zone,
    training_logs,
    zone_assignment,
    zone_for_template,
)
from engines.pace import FAMILY_FRACTION, PaceLog, workout_times
from engines.zone_time import zone_report
from ui.accounts import create_account

ORIGIN = "http://localhost:3000"


def _profile() -> dict:
    body = zones_for(60, 180)
    body["no_monitor"] = False
    return body


def _times(template: str, easy: str | None = "7:25") -> dict | None:
    return workout_times(
        template,
        current_mark="2:05.0",
        goal_mark="1:55.0",
        start=date(2026, 4, 1),
        goal_date=date(2026, 7, 1),
        on=date(2026, 4, 8),
        easy_pace=easy,
        easy_unit="mi",
    )


# One recipe per family in the pace table. Aerobic power is faster than threshold.
_FAMILY_TEMPLATES = {
    "mv": "mv_80_r180_x6",
    "spd": "spd_200_r180_x6",
    "rr": "rr_800_r0_x1",
    "se": "se_400_r90_x6",
    "an": "an_500_r150_x4",
    "ap": "ap_1000_r120_x4",
    "thr": "thr_1600_r90_x3",
    "aer": "aer_8000_r0_x1",
}
_WITHHELD = (HR_ZONE_NOT_BELOW_SLOWER, HR_AEROBIC_POWER_NO_ZONE)
_FORBIDDEN = ("score", "probability", "readiness", "readiness_score")


def test_easy_and_threshold_take_zones_and_aerobic_power_does_not() -> None:
    if set(_FAMILY_TEMPLATES) != set(FAMILY_FRACTION):
        raise AssertionError("a pace family has no zone sample")
    if FAMILY_FRACTION["ap"] >= FAMILY_FRACTION["thr"]:
        raise AssertionError("aerobic power is not faster than threshold")
    if BASE_ZONE_BY_FAMILY["ap"] != 3 or BASE_ZONE_BY_FAMILY["thr"] != 4:
        raise AssertionError("the ordering rule is what removes aerobic power")
    if KEPT_ZONE_BY_FAMILY != {"aer": 2, "thr": 4}:
        raise AssertionError(KEPT_ZONE_BY_FAMILY)
    if zone_for_template("aer_8000_r0_x1") != 2:
        raise AssertionError("easy and long runs are zone 2")
    zone, codes = zone_assignment("ap_1000_r120_x4")
    if zone is not None or codes != _WITHHELD:
        raise AssertionError((zone, codes))
    if zone_for_template("ap_1000_r120_x4") is not None:
        raise AssertionError("aerobic power has no heart-rate zone")
    thr, thr_codes = zone_assignment("thr_1600_r90_x3")
    if thr != 4 or thr_codes:
        raise AssertionError((thr, thr_codes))
    easy, easy_codes = zone_assignment("aer_8000_r0_x1")
    if easy != 2 or easy_codes:
        raise AssertionError((easy, easy_codes))
    # An aerobic interval is not a continuous easy day, and it is not the
    # aerobic-power withholding. It was never a heart-rate day.
    plain, plain_codes = zone_assignment("aer_1000_r60_x4")
    if plain is not None or plain_codes:
        raise AssertionError((plain, plain_codes))
    assigned = {family: zone_for_template(template) for family, template in _FAMILY_TEMPLATES.items()}
    for faster, fast_zone in assigned.items():
        if fast_zone is None:
            continue
        for slower, slow_zone in assigned.items():
            if slow_zone is None:
                continue
            if FAMILY_FRACTION[faster] < FAMILY_FRACTION[slower] and fast_zone < slow_zone:
                raise AssertionError((faster, fast_zone, slower, slow_zone))
    for template in ("spd_200_r180_x6", "rr_800_r0_x1", "se_400_r90_x6", "an_500_r150_x4", "mv_80_r180_x6"):
        zone, codes = zone_assignment(template)
        if zone is not None or codes:
            raise AssertionError((template, zone, codes))
    if qualifying_for_zone(2) != 0:
        raise AssertionError("pace learning has not started")


def test_a_heart_day_shows_a_pace_range_and_the_zone() -> None:
    profile = _profile()
    easy = heart_overlay("aer_10000_r0_x1", _times("aer_10000_r0_x1"), profile, "mi")
    if easy is None:
        raise AssertionError("easy run")
    if easy["zone"] != 2 or easy["low_bpm"] != 132 or easy["high_bpm"] != 144:
        raise AssertionError(easy)
    if easy["line"] != "Zone 2 · Easy / long · 132–144 bpm":
        raise AssertionError(easy["line"])
    if "\u2013" not in easy["pace_line"] or easy["pace_line"].count(":") < 2:
        raise AssertionError(easy["pace_line"])
    if easy["pace_low"] == easy["pace_high"]:
        raise AssertionError("a single pace")
    if easy["pace_note"] or easy["estimate"] != "creating":
        raise AssertionError(easy)
    if "still creating" in str(easy) or "of 6 runs" in str(easy):
        raise AssertionError(easy)
    if easy["effort"] != EFFORT_NOTE or "not medical advice" not in easy["safety"]:
        raise AssertionError(easy)
    # 7:25 widened by 20 seconds is 7:05–7:45.
    if easy["pace_line"] != "7:05\u20137:45 per mile":
        raise AssertionError(easy["pace_line"])
    aerobic = heart_overlay("ap_800_r90_x5", _times("ap_800_r90_x5"), profile, "mi")
    threshold = heart_overlay("thr_2000_r90_x3", _times("thr_2000_r90_x3"), profile, "mi")
    if aerobic is not None:
        raise AssertionError(aerobic)
    if threshold is None or threshold["zone"] != 4 or threshold["pace_low"] == threshold["pace_high"]:
        raise AssertionError(threshold)
    for key in _FORBIDDEN:
        if key in threshold:
            raise AssertionError(key)
    speed = heart_overlay("spd_200_r180_x6", _times("spd_200_r180_x6"), profile, "mi")
    race = heart_overlay("rr_800_r0_x1", _times("rr_800_r0_x1"), profile, "mi")
    if speed is not None or race is not None:
        raise AssertionError("fast work stays on pace")
    skipped = dict(profile)
    skipped["no_monitor"] = True
    if heart_overlay("aer_8000_r0_x1", _times("aer_8000_r0_x1"), skipped, "mi") is not None:
        raise AssertionError("no monitor keeps the old pace")
    kept = training_logs(
        [
            PaceLog(date(2026, 4, 2), 2400.0, "aer_8000_r0_x1"),
            PaceLog(date(2026, 4, 3), 48.0, "spd_200_r180_x6"),
            PaceLog(date(2026, 4, 4), 180.0, "ap_800_r90_x5"),
            PaceLog(date(2026, 4, 5), 360.0, "thr_1600_r90_x3"),
        ],
        profile,
    )
    kept_ids = [entry.template_id for entry in kept]
    if kept_ids != ["spd_200_r180_x6", "ap_800_r90_x5"]:
        raise AssertionError(kept_ids)


def test_an_aerobic_power_run_has_no_target_zone() -> None:
    profile = _profile()
    stream = {"time": [0, 60, 120], "hr": [170, 170, 170]}
    zone, codes = zone_assignment("ap_800_r90_x5")
    report = attach_zone_reasons(zone_report(stream, profile["zones"], zone), codes)
    if zone is not None or codes != _WITHHELD:
        raise AssertionError((zone, codes))
    if not isinstance(report, dict) or report.get("target_zone") is not None:
        raise AssertionError(report)
    if report.get("reason_codes") != list(_WITHHELD) or report.get("warning"):
        raise AssertionError(report)
    for key in _FORBIDDEN:
        if key in report:
            raise AssertionError(key)
    thr_zone, thr_codes = zone_assignment("thr_1600_r90_x3")
    threshold = attach_zone_reasons(zone_report(stream, profile["zones"], thr_zone), thr_codes)
    if thr_zone != 4 or thr_codes or not isinstance(threshold, dict) or threshold.get("target_zone") != 4:
        raise AssertionError((thr_zone, thr_codes, threshold))
    if "reason_codes" in threshold:
        raise AssertionError(threshold)
    untouched = zone_report(stream, profile["zones"], 4)
    if attach_zone_reasons(untouched, ()) is not untouched:
        raise AssertionError("empty codes must leave the report as it was")


def test_home_uses_the_zone_after_heart_rate_is_saved_and_pace_when_it_is_not(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=None, accounts=path, frontend_origin=ORIGIN, load_env=False)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    pace = client.patch("/settings", json={"easy_pace": "7:25", "easy_pace_unit": "mi"})
    if pace.status_code != 200:
        raise AssertionError(pace.text)
    start = date.today() - timedelta(days=2)
    goal = start + timedelta(days=140)
    made = client.post(
        "/seasons",
        json={
            "current_time": "2:05.0",
            "start_date": start.isoformat(),
            "goal_time": "1:55.0",
            "goal_date": goal.isoformat(),
        },
    )
    if made.status_code != 200:
        raise AssertionError(made.text)
    before = client.get("/home")
    if before.status_code != 200:
        raise AssertionError(before.text)
    plain = _lines(before.json())
    if not any(line.startswith("Run at ") for line in plain):
        raise AssertionError(plain)
    if any(line.startswith("Zone ") for line in plain):
        raise AssertionError(plain)
    saved = client.put("/heart-rate", json={"resting_hr": 60, "max_hr": 180})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    after = client.get("/home")
    zoned = _lines(after.json())
    if not any("Zone 2" in line and "132\u2013144 bpm" in line for line in zoned):
        raise AssertionError(zoned)
    notes = _notes(after.json())
    if "still creating" in notes or "of 6 runs" in notes:
        raise AssertionError(notes)
    if "7:05\u20137:45 per mile" not in notes:
        raise AssertionError(notes)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    plan_text = plan.text
    if "still creating" in plan_text or "of 6 runs" in plan_text:
        raise AssertionError(plan_text)
    session_day = None
    for card in plan.json().get("sessions") or []:
        if not isinstance(card, dict):
            continue
        heart = ((card.get("prescription") or {}) if isinstance(card.get("prescription"), dict) else {}).get("heart")
        if isinstance(heart, dict) and heart.get("zone") == 2:
            session_day = str(card.get("date") or "")
            break
    if not session_day:
        raise AssertionError("the season has no Zone 2 day")
    opened = client.get(f"/sessions/{session_day}")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    if "still creating" in opened.text or "of 6 runs" in opened.text:
        raise AssertionError(opened.text)
    if any(line.startswith("Run at 7:25") for line in zoned):
        raise AssertionError(zoned)
    off = client.put("/heart-rate", json={"no_monitor": True})
    if off.status_code != 200:
        raise AssertionError(off.text)
    restored = _lines(client.get("/home").json())
    if not any(line.startswith("Run at ") for line in restored):
        raise AssertionError(restored)
    if any(line.startswith("Zone ") for line in restored):
        raise AssertionError(restored)


def test_plan_keeps_threshold_in_zone_4_and_leaves_aerobic_power_on_pace(tmp_path: Path) -> None:
    path = tmp_path / "accounts.json"
    create_account(path, "ada@example.com", "correct-horse", "Ada")
    app = create_app(directory=None, accounts=path, frontend_origin=ORIGIN, load_env=False)
    client = TestClient(app, base_url="https://testserver")
    signed = client.post("/auth/sign-in", json={"email": "ada@example.com", "password": "correct-horse"})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    pace = client.patch("/settings", json={"easy_pace": "7:25", "easy_pace_unit": "mi"})
    if pace.status_code != 200:
        raise AssertionError(pace.text)
    start = date.today() - timedelta(days=2)
    # Threshold reps are long. A short season never reaches them under the
    # hard-distance cap. This span is long enough for that stimulus to fit.
    goal = start + timedelta(days=280)
    made = client.post(
        "/seasons",
        json={
            "current_time": "2:05.0",
            "start_date": start.isoformat(),
            "goal_time": "1:55.0",
            "goal_date": goal.isoformat(),
        },
    )
    if made.status_code != 200:
        raise AssertionError(made.text)
    saved = client.put("/heart-rate", json={"resting_hr": 60, "max_hr": 180})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    sessions = plan.json().get("sessions")
    if not isinstance(sessions, list):
        raise AssertionError(plan.text)
    seen: dict[str, int | None] = {}
    aerobic = None
    for card in sessions:
        if not isinstance(card, dict):
            continue
        template = str(card.get("template_id") or "")
        family = template.split("_", 1)[0]
        if family not in FAMILY_FRACTION:
            continue
        for key in _FORBIDDEN:
            if key in card:
                raise AssertionError(key)
        prescription = card.get("prescription") if isinstance(card.get("prescription"), dict) else {}
        heart = prescription.get("heart") if isinstance(prescription.get("heart"), dict) else None
        zone = heart.get("zone") if isinstance(heart, dict) else None
        if family not in seen:
            seen[family] = zone if isinstance(zone, int) else None
        if family == "ap" and aerobic is None:
            aerobic = card
        line = str(prescription.get("line") or "")
        if family == "ap" and (heart is not None or line.startswith("Zone ")):
            raise AssertionError(prescription)
        reasons = card.get("reason_codes") if isinstance(card.get("reason_codes"), list) else []
        if HR_AEROBIC_POWER_NO_ZONE in reasons or HR_ZONE_NOT_BELOW_SLOWER in reasons:
            raise AssertionError(reasons)
    if seen.get("aer") != 2 or seen.get("thr") != 4 or seen.get("ap") is not None:
        raise AssertionError(seen)
    if not isinstance(aerobic, dict):
        raise AssertionError("the season has no aerobic power day")
    if aerobic.get("heart_zone_reasons") != list(_WITHHELD):
        raise AssertionError(aerobic.get("heart_zone_reasons"))
    for faster, fast_zone in seen.items():
        if fast_zone is None:
            continue
        for slower, slow_zone in seen.items():
            if slow_zone is None:
                continue
            if FAMILY_FRACTION[faster] < FAMILY_FRACTION[slower] and fast_zone < slow_zone:
                raise AssertionError((faster, fast_zone, slower, slow_zone))
    day = str(aerobic.get("date") or "")
    opened = client.get(f"/sessions/{day}")
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    body = opened.json()
    if body.get("heart_zone_reasons") != list(_WITHHELD):
        raise AssertionError(body.get("heart_zone_reasons"))
    prescription = body.get("prescription") if isinstance(body.get("prescription"), dict) else {}
    if prescription.get("heart") is not None or str(prescription.get("line") or "").startswith("Zone "):
        raise AssertionError(prescription)
    for key in _FORBIDDEN:
        if key in body:
            raise AssertionError(key)


def _lines(body: dict) -> list[str]:
    season = body.get("season") if isinstance(body.get("season"), dict) else {}
    found = []
    for key in ("next",):
        row = season.get(key)
        if isinstance(row, dict):
            _collect(row, found)
    for row in season.get("upcoming") or []:
        if isinstance(row, dict):
            _collect(row, found)
    for row in season.get("next_days") or []:
        if isinstance(row, dict):
            _collect(row, found)
    return found


def _collect(row: dict, found: list[str]) -> None:
    prescription = row.get("prescription")
    if isinstance(prescription, dict) and isinstance(prescription.get("line"), str):
        found.append(prescription["line"])


def _notes(body: dict) -> str:
    season = body.get("season") if isinstance(body.get("season"), dict) else {}
    chunks = []
    for key in ("next",):
        row = season.get(key)
        if isinstance(row, dict):
            chunks.append(str(row.get("prescription")))
    for row in list(season.get("upcoming") or []) + list(season.get("next_days") or []):
        if isinstance(row, dict):
            chunks.append(str(row.get("prescription")))
    return "\n".join(chunks)
