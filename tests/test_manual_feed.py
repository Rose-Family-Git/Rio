# test_manual_feed.py — a rio manual run joins the list, the mark, and the recap.

"""No network. No production Supabase. No athlete personal data in fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.strava_flow import drop_strava, manual_activity_rows, merge_sources, merge_strava
from engines.season import sequence
from services.season_commit import apply_activity_marks
from ui.activities import with_matched_distances
from ui.plan_store import dump_record, load_record
from ui.recap import recap_view
from ui.result import goal_seconds

INPUTS = ("2:02.9", "2026-04-19", "1:55.0", "2027-03-19")
DISTANCE_M = 2400


def _plan() -> dict:
    return sequence(*INPUTS)


def _on(plan: dict, week: int, weekday: str) -> dict:
    for session in plan["sessions"]:
        if session["week_number"] == week and session["day_of_week"] == weekday:
            return session
    raise AssertionError(f"week {week} has no {weekday}")


def _easy(plan: dict, week: int) -> dict:
    for session in plan["sessions"]:
        if session["week_number"] == week and str(session.get("template_id") or "").startswith("aer_"):
            return session
    raise AssertionError(f"week {week} has no easy day")


def _bad_key(value: object) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"score", "probability", "readiness", "readiness_score"}:
                return True
            if _bad_key(item):
                return True
    elif isinstance(value, list):
        return any(_bad_key(item) for item in value)
    return False


def test_a_manual_quality_run_with_reps_marks_the_week() -> None:
    """Typed laps are the reps. The week mark comes from judge(), not from Strava."""
    plan = _plan()
    tuesday = _on(plan, 1, "Tuesday")
    manual = {
        "id": "rio-1",
        "source": "rio",
        "reason_code": "activity_manual_run",
        "date": tuesday["date"],
        "matched": False,
        "name": "Run",
        "distance_m": DISTANCE_M,
        "laps": [{"elapsed_seconds": 20}],
    }
    marked = apply_activity_marks(plan, [manual], {}, goal_seconds("1:55.0"), {}, {})
    if not marked.applied or marked.marks != {1: "smashing"} or marked.actuals is None:
        raise AssertionError(marked)
    saved = marked.actuals[tuesday["date"]]
    if saved.get("mark") != "smashing" or saved.get("numbers") != [20]:
        raise AssertionError(saved)
    if _bad_key(saved):
        raise AssertionError(saved)
    blank = dict(manual)
    blank["id"] = "rio-2"
    blank["laps"] = []
    quiet = apply_activity_marks(plan, [blank], {}, goal_seconds("1:55.0"), {}, {})
    if quiet.applied or quiet.marks:
        raise AssertionError(quiet)
    strava = {
        "id": "strava-1",
        "source": "strava",
        "date": tuesday["date"],
        "matched": True,
        "name": "Run",
        "reps": [20],
        "template_id": tuesday["template_id"],
        "laps": [{"elapsed_seconds": 20}],
    }
    skipped = apply_activity_marks(plan, [strava], {}, goal_seconds("1:55.0"), {}, {})
    if skipped.applied or skipped.reason_codes != ["activity_strava_excluded"]:
        raise AssertionError(skipped)


def test_recap_volume_counts_the_manual_run_and_not_strava() -> None:
    plan = _plan()
    tuesday = _on(plan, 1, "Tuesday")
    easy = _easy(plan, 1)
    rows = manual_activity_rows(
        [
            {
                "id": "rio-1",
                "date": tuesday["date"],
                "name": "Run",
                "distance_m": DISTANCE_M,
                "elapsed_seconds": 900,
                "laps": [{"elapsed_seconds": 20}],
                "source": "rio",
                "reason_code": "activity_manual_run",
                "ontology_version": "rio/v0.3",
            }
        ],
        plan["sessions"],
    )
    if len(rows) != 1:
        raise AssertionError(rows)
    row = rows[0]
    if row["source"] != "rio" or row["matched"] is not True or row["work_m"] != DISTANCE_M:
        raise AssertionError(row)
    if row["reps"] != [20] or row["reason_codes"] != ["activity_manual_run"]:
        raise AssertionError(row)
    if row["template_id"] != tuesday["template_id"] or row.get("ontology_version") != "rio/v0.3":
        raise AssertionError(row)
    strava = {
        "id": "strava-1",
        "source": "strava",
        "date": easy["date"],
        "matched": True,
        "work_m": 5000,
        "distance": 5000,
    }
    distances = with_matched_distances({}, rows + [strava])
    if distances.get(tuesday["date"]) != DISTANCE_M or easy["date"] in distances:
        raise AssertionError(distances)
    view = recap_view(
        week=1,
        sessions=plan["sessions"],
        actuals={},
        marks={},
        distances=distances,
    )
    if view["volume"] != "2,400 m":
        raise AssertionError(view["volume"])


def test_disconnect_merge_keeps_the_manual_run() -> None:
    manual = {
        "id": "rio-1",
        "source": "rio",
        "date": "2026-04-21",
        "matched": True,
        "name": "Run",
        "work_m": DISTANCE_M,
    }
    merged = merge_sources(
        [manual],
        [{"id": "strava-9", "source": "strava", "date": "2026-04-22", "matched": False, "name": "Imported"}],
    )
    ids = {row["id"]: row for row in merged}
    if set(ids) != {"rio-1", "strava-9"} or ids["rio-1"]["source"] != "rio":
        raise AssertionError(merged)
    kept = drop_strava(merged)
    if kept != [manual]:
        raise AssertionError(kept)
    again = merge_strava(
        [dict(manual)],
        [
            {
                "id": "strava-9",
                "date": "2026-04-22",
                "name": "Imported",
                "distance_m": 5000,
                "matched": False,
                "laps": [],
            }
        ],
    )
    found = {row["id"]: row for row in again}
    if found["rio-1"]["source"] != "rio" or found["strava-9"]["source"] != "strava":
        raise AssertionError(again)
    raw = dump_record(
        {},
        {},
        [
            {
                "id": "rio-1",
                "name": "Run",
                "date": "2026-04-21",
                "matched": True,
                "source": "rio",
                "work_m": DISTANCE_M,
                "reps": [20],
                "reason_codes": ["activity_manual_run", "other"],
            }
        ],
    )
    _marks, _actuals, activities = load_record(raw)
    stored = activities[0]
    if stored.get("source") != "rio" or stored.get("reason_codes") != ["activity_manual_run"]:
        raise AssertionError(stored)
    if stored.get("work_m") != DISTANCE_M or drop_strava(activities) != activities:
        raise AssertionError(stored)


def test_logging_a_quality_run_marks_the_week_and_disconnect_keeps_it(monkeypatch) -> None:
    """Acceptance: reps auto-mark the week, recap volume counts the run, disconnect keeps it."""
    from tests.test_api import _generate
    from tests.test_api_step2b import _callback, _connect, _install_transport, _run, _signed, _strava_env

    _strava_env(monkeypatch)
    _directory, client = _signed("manual-feed@example.com")
    _generate(client)
    plan = client.get("/plan")
    if plan.status_code != 200:
        raise AssertionError(plan.text)
    body = plan.json()
    sessions = [row for row in body.get("sessions") or [] if isinstance(row, dict)]
    tuesday = next(
        row for row in sessions if row.get("week_number") == 1 and row.get("day_of_week") == "Tuesday"
    )
    easy = next(
        row
        for row in sessions
        if row.get("week_number") == 1 and str(row.get("template_id") or "").startswith("aer_")
    )
    if body.get("marks"):
        raise AssertionError(body.get("marks"))
    _install_transport(client, [_run(str(easy["date"]), 11)])
    _callback(client, _connect(client)["url"])
    synced = client.post("/strava/sync", json={"scope": "all"})
    if synced.status_code != 200 or synced.json().get("count") != 1:
        raise AssertionError(synced.text)
    if client.get("/plan").json().get("marks"):
        raise AssertionError("an unconfirmed Strava run marked the week")
    saved = client.post(
        "/manual",
        json={
            "date": tuesday["date"],
            "distance_m": DISTANCE_M,
            "elapsed_seconds": 900,
            "rep_times": [20],
        },
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    logged = saved.json()["activities"][0]
    if not str(logged["id"]).startswith("rio-") or logged.get("reason_code") != "activity_manual_run":
        raise AssertionError(logged)
    if _bad_key(logged):
        raise AssertionError(logged)
    marked = client.get("/plan")
    if marked.status_code != 200:
        raise AssertionError(marked.text)
    marked_body = marked.json()
    if marked_body.get("marks", {}).get("1") != "smashing":
        raise AssertionError(marked_body.get("marks"))
    actual = (marked_body.get("actuals") or {}).get(tuesday["date"])
    if not isinstance(actual, dict) or actual.get("mark") != "smashing" or 20 not in (actual.get("numbers") or []):
        raise AssertionError(actual)
    if _bad_key(actual):
        raise AssertionError(actual)
    week = next(row for row in marked_body.get("weeks") or [] if isinstance(row, dict) and row.get("week") == 1)
    if week.get("meters") != DISTANCE_M or week.get("volume") != "2,400 m":
        raise AssertionError(week)
    activities = client.get("/activities")
    if activities.status_code != 200:
        raise AssertionError(activities.text)
    activity_body = activities.json()
    card_ids = [card.get("id") for card in activity_body.get("cards") or [] if isinstance(card, dict)]
    if logged["id"] not in card_ids or "strava-11" not in card_ids:
        raise AssertionError(card_ids)
    counted = {
        row.get("date"): row
        for row in activity_body.get("rows") or []
        if isinstance(row, dict) and row.get("counts") is not False
    }
    if counted.get(tuesday["date"], {}).get("meters") != DISTANCE_M:
        raise AssertionError(activity_body.get("rows"))
    if any(row.get("date") == easy["date"] and row.get("counts") is not False for row in activity_body.get("rows") or []):
        raise AssertionError(activity_body.get("rows"))
    distances = {
        row["date"]: row["meters"]
        for row in activity_body.get("rows") or []
        if isinstance(row, dict) and row.get("counts") is not False and isinstance(row.get("meters"), int)
    }
    view = recap_view(
        week=1,
        sessions=sessions,
        actuals=marked_body.get("actuals") or {},
        marks={1: "smashing"},
        distances=distances,
    )
    if view["volume"] != "2,400 m" or "5,000" in view["volume"] or "7,400" in view["volume"]:
        raise AssertionError(view)
    current = client.get("/seasons/current")
    if current.status_code != 200:
        raise AssertionError(current.text)
    listed = {row.get("id"): row for row in current.json().get("activities") or [] if isinstance(row, dict)}
    manual_row = listed.get(logged["id"])
    if not isinstance(manual_row, dict) or manual_row.get("source") != "rio":
        raise AssertionError(listed)
    if manual_row.get("reason_codes") != ["activity_manual_run"] or manual_row.get("matched") is not True:
        raise AssertionError(manual_row)
    gone = client.post("/strava/disconnect")
    if gone.status_code != 200 or gone.json().get("connected") is not False:
        raise AssertionError(gone.text)
    after = client.get("/activities")
    if after.status_code != 200:
        raise AssertionError(after.text)
    after_ids = [card.get("id") for card in after.json().get("cards") or [] if isinstance(card, dict)]
    if logged["id"] not in after_ids or "strava-11" in after_ids:
        raise AssertionError(after_ids)
    if after.json().get("strava", {}).get("connected") is not False:
        raise AssertionError(after.json().get("strava"))
    still = client.get("/plan")
    if still.status_code != 200:
        raise AssertionError(still.text)
    still_body = still.json()
    if still_body.get("marks", {}).get("1") != "smashing":
        raise AssertionError(still_body.get("marks"))
    still_week = next(row for row in still_body.get("weeks") or [] if isinstance(row, dict) and row.get("week") == 1)
    if still_week.get("volume") != "2,400 m":
        raise AssertionError(still_week)
    kept = client.get("/manual")
    if kept.status_code != 200 or not any(row.get("id") == logged["id"] for row in kept.json().get("activities") or []):
        raise AssertionError(kept.text)
