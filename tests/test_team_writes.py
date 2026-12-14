# test_team_writes.py — coach exercises, events, and athlete removal.

"""No network. Fixture accounts use example.com. No health rows.

A coach cannot complete an exercise. A pending main race leaves the goal
and the taper dates. Decline leaves that goal. Accept is the write that
moves them. Each write stores an edit-history row.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from api.team_store import CONSENT_VERSION
from ui.cloud_store import MemoryDirectory

ORIGIN = "http://localhost:3000"
PASSWORD = "correct-horse"
GOAL = "2026-06-06"
PROPOSED = "2026-06-20"
EASY = "2026-04-07"
TAPER = "2026-05-30"
EXERCISE = "se_400_r90_x6"


def _teams_on():
    previous = {
        "RIO_FEATURE_TEAMS": os.environ.get("RIO_FEATURE_TEAMS"),
        "RIO_FEATURE_TEAMS_USERS": os.environ.get("RIO_FEATURE_TEAMS_USERS"),
    }
    os.environ["RIO_FEATURE_TEAMS"] = "true"
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)
    return previous


def _teams_off(previous: dict) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _client(directory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign_in(directory: MemoryDirectory, email: str, name: str) -> TestClient:
    if email not in directory.by_email:
        directory.sign_up(email, PASSWORD, name)
    client = _client(directory)
    response = client.post("/auth/sign-in", json={"email": email, "password": PASSWORD})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def _coach(directory: MemoryDirectory) -> TestClient:
    client = _sign_in(directory, "coach@example.com", "Coach")
    directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
    return client


def _athlete(directory: MemoryDirectory, email: str = "ada@example.com", name: str = "Ada") -> TestClient:
    return _sign_in(directory, email, name)


def _join(directory: MemoryDirectory):
    coach = _coach(directory)
    opened = coach.post("/teams", json={"adult": True})
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    team_id = opened.json()["team_id"]
    invited = coach.post(f"/teams/{team_id}/invites")
    if invited.status_code != 200:
        raise AssertionError(invited.text)
    athlete = _athlete(directory)
    joined = athlete.post(
        "/teams/join",
        json={
            "code": invited.json()["code"],
            "adult": True,
            "consent_version": CONSENT_VERSION,
        },
    )
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    return coach, athlete, team_id


def _add_athlete(directory: MemoryDirectory, coach: TestClient, team_id: str, email: str, name: str) -> TestClient:
    invited = coach.post(f"/teams/{team_id}/invites")
    if invited.status_code != 200:
        raise AssertionError(invited.text)
    athlete = _athlete(directory, email, name)
    joined = athlete.post(
        "/teams/join",
        json={
            "code": invited.json()["code"],
            "adult": True,
            "consent_version": CONSENT_VERSION,
        },
    )
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    return athlete


def _seed(directory: MemoryDirectory, athlete_id: str, goal: str = GOAL) -> None:
    directory.plans[athlete_id] = [
        {
            "goal_time": "2:00",
            "goal_date": goal,
            "start_date": "2026-01-05",
            "current_time": "2:10",
            "marks": {"1": "on_track"},
            "actuals": {},
            "plan": {
                "ontology_version": "rio/v0.3",
                "goal_date": goal,
                "sessions": [
                    {"date": EASY, "template_id": "aer_8000_r0_x1", "reason_codes": ["easy"]},
                    {"date": TAPER, "template_id": "aer_5000_r0_x1", "reason_codes": ["taper_volume", "easy"]},
                    {"date": goal, "template_id": "rr_800_r0_x1", "reason_codes": ["race_on_goal_date"]},
                ],
            },
        }
    ]
    directory.goals[athlete_id]["goal_date"] = goal
    directory.goals[athlete_id]["goal_time"] = "2:00"


def _bag(directory) -> dict:
    found = getattr(directory, "api_teams", None)
    if not isinstance(found, dict):
        raise AssertionError("no team bag")
    return found


def _plan(directory, athlete_id: str) -> dict:
    return json.loads(json.dumps(directory.plans[athlete_id][-1]))


def _sessions(plan: dict) -> list:
    return plan["plan"]["sessions"]


def _edits(directory, reason: str) -> list:
    return [row for row in _bag(directory)["edits"] if row.get("reason_code") == reason]


def _notices(directory, athlete_id: str) -> list:
    return [row for row in _bag(directory)["notices"] if row.get("athlete_id") == athlete_id]


def _event_notices(directory, athlete_id: str) -> list:
    return [row for row in _notices(directory, athlete_id) if row.get("reason_code") == "coach_athlete_notified"]


def _no_private(payload) -> None:
    text = json.dumps(payload)
    for key in ("score", "probability", "readiness", "strava", "heart_rate", "injury", "sore_spot", "@example.com"):
        if key in text:
            raise AssertionError(key)


def test_writes_stay_on_rules_and_the_migration_names_the_gates() -> None:
    store = (ROOT / "api" / "team_store.py").read_text(encoding="utf-8")
    routes = (ROOT / "api" / "team_routes.py").read_text(encoding="utf-8")
    migration = (ROOT / "supabase" / "migrations" / "034_coach_write_routes.sql").read_text(encoding="utf-8")
    for banned in ("service_role", "service_key", "openai", "anthropic", "engines.explain", "adapt(", "judge("):
        if banned in store or banned in routes:
            raise AssertionError(banned)
    lowered = migration.lower()
    required = (
        "coach_place_exercises",
        "coach_update_exercise",
        "coach_delete_exercise",
        "coach_update_event",
        "coach_cancel_event",
        "coach_decline_main_race",
        "coach_athlete_notified",
        "coach_main_race_declined",
        "coach_exercise_removed",
        "coach_event_cancelled",
        "enable row level security",
        "revoke all on table public.team_notices from anon",
        "for select to authenticated",
    )
    missing = [item for item in required if item not in migration and item not in lowered]
    if missing:
        raise AssertionError(missing)
    for phrase in ("for insert", "for update", "for delete", "for all", "update public.plans", "strava_"):
        if phrase in lowered:
            raise AssertionError(phrase)
    for banned in ("probability", "readiness", '"score"'):
        if banned in lowered:
            raise AssertionError(banned)
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)) or 4 in numbers:
        raise AssertionError(names)
    if "034_coach_write_routes.sql" not in names:
        raise AssertionError(names)


def test_coach_cannot_complete_and_each_exercise_write_is_logged() -> None:
    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, athlete, team_id = _join(directory)
        athlete_id = directory.by_email["ada@example.com"]
        _seed(directory, athlete_id)
        closed = athlete.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if closed.status_code != 403 or closed.json().get("reason_code") != "team_role_required":
            raise AssertionError(closed.text)
        if _bag(directory)["exercises"]:
            raise AssertionError("an athlete placed an exercise")

        missing = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": "not_on_the_menu"},
        )
        if missing.status_code != 422 or missing.json().get("reason_code") != "coach_template_refused":
            raise AssertionError(missing.text)
        if _bag(directory)["edits"]:
            raise AssertionError("a refused exercise wrote history")

        scored = coach.post(
            f"/teams/{team_id}/exercises",
            json={
                "athlete_id": athlete_id,
                "placed_on": "2026-06-02",
                "exercise_id": EXERCISE,
                "score": 1,
            },
        )
        if scored.status_code != 400:
            raise AssertionError(scored.text)
        if _bag(directory)["exercises"]:
            raise AssertionError("a score wrote an exercise")

        placed = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if placed.status_code != 200 or placed.json().get("reason_code") != "coach_exercise_placed":
            raise AssertionError(placed.text)
        _no_private(placed.json())
        assignment = placed.json()["exercises"][0]["id"]
        if placed.json()["exercises"][0]["ontology_version"] != "rio/v0.3":
            raise AssertionError(placed.text)
        history = _edits(directory, "coach_exercise_placed")
        if len(history) != 1 or history[0]["action"] != "insert" or history[0]["before_row"] is not None:
            raise AssertionError(history)
        if history[0]["after_row"]["exercise_id"] != EXERCISE:
            raise AssertionError(history[0])
        again = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": athlete_id, "placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if again.status_code != 200 or len(_edits(directory, "coach_exercise_placed")) != 1:
            raise AssertionError(again.text)

        sneaky = coach.post(
            f"/teams/{team_id}/exercises/{assignment}/complete",
            json={},
        )
        if sneaky.status_code != 404:
            raise AssertionError(sneaky.text)
        refused = coach.post(f"/teams/mine/exercises/{assignment}/complete", json={})
        if refused.status_code != 403 or refused.json().get("reason_code") != "coach_cannot_complete":
            raise AssertionError(refused.text)
        if _bag(directory)["logs"] or _edits(directory, "coach_exercise_logged"):
            raise AssertionError("a coach completed an exercise")
        if _plan(directory, athlete_id)["marks"] != {"1": "on_track"}:
            raise AssertionError("an exercise write changed a mark")

        done = athlete.post(f"/teams/mine/exercises/{assignment}/complete", json={})
        if done.status_code != 200 or done.json().get("reason_code") != "coach_exercise_logged":
            raise AssertionError(done.text)
        logged = _edits(directory, "coach_exercise_logged")
        if len(logged) != 1 or logged[0]["before_row"] is not None or logged[0]["after_row"]["assignment_id"] != assignment:
            raise AssertionError(logged)
        repeat = athlete.post(f"/teams/mine/exercises/{assignment}/complete", json={})
        if repeat.status_code != 200 or len(_edits(directory, "coach_exercise_logged")) != 1:
            raise AssertionError(repeat.text)

        changed = coach.patch(
            f"/teams/{team_id}/exercises/{assignment}",
            json={"placed_on": "2026-06-03", "exercise_id": "se_500_r120_x4"},
        )
        if changed.status_code != 200 or changed.json()["exercise"]["placed_on"] != "2026-06-03":
            raise AssertionError(changed.text)
        updated = _edits(directory, "coach_exercise_updated")
        if len(updated) != 1 or updated[0]["action"] != "update" or updated[0]["before_row"]["placed_on"] != "2026-06-02":
            raise AssertionError(updated)
        if updated[0]["after_row"]["exercise_id"] != "se_500_r120_x4":
            raise AssertionError(updated[0])

        removed = coach.delete(f"/teams/{team_id}/exercises/{assignment}")
        if removed.status_code != 200 or removed.json().get("reason_code") != "coach_exercise_removed":
            raise AssertionError(removed.text)
        deleted = [row for row in _edits(directory, "coach_exercise_removed") if row["table_name"] == "coach_exercises"]
        if len(deleted) != 1 or deleted[0]["action"] != "delete" or deleted[0]["after_row"] is not None:
            raise AssertionError(deleted)
        if _bag(directory)["exercises"] or _bag(directory)["logs"]:
            raise AssertionError("the exercise stayed")
    finally:
        _teams_off(previous)


def test_pending_main_race_holds_the_taper_until_accept_and_decline_keeps_the_goal() -> None:
    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, athlete, team_id = _join(directory)
        athlete_id = directory.by_email["ada@example.com"]
        _seed(directory, athlete_id)
        before = _plan(directory, athlete_id)

        proposed = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": PROPOSED,
                "kind": "race",
                "name": "Goal race",
                "main": True,
            },
        )
        if proposed.status_code != 200 or proposed.json().get("reason_code") != "coach_main_race_proposed":
            raise AssertionError(proposed.text)
        event = proposed.json()["event"]
        if event["status"] != "pending" or event["notified"] is not False:
            raise AssertionError(proposed.text)
        _no_private(proposed.json())
        if _plan(directory, athlete_id) != before:
            raise AssertionError("a pending goal race changed the taper")
        if directory.goals[athlete_id]["goal_date"] != GOAL:
            raise AssertionError(directory.goals[athlete_id])
        proposal_notes = [row for row in _notices(directory, athlete_id) if row.get("reason_code") == "coach_proposal_opened"]
        if any(row.get("reason_code") == "coach_athlete_notified" for row in _notices(directory, athlete_id)):
            raise AssertionError("a pending main race notified the athlete")
        if len(proposal_notes) != 1 or proposal_notes[0].get("recipient_id") != athlete_id:
            raise AssertionError(proposal_notes)
        if proposal_notes[0].get("body") != "Your coach proposed a main race.":
            raise AssertionError(proposal_notes)
        proposed_edit = _edits(directory, "coach_main_race_proposed")
        if len(proposed_edit) != 1 or proposed_edit[0]["before_row"] is not None:
            raise AssertionError(proposed_edit)

        moved = coach.patch(
            f"/teams/{team_id}/events/{event['id']}",
            json={"event_on": "2026-06-27", "name": "Later goal"},
        )
        if moved.status_code != 200 or moved.json()["event"]["status"] != "pending":
            raise AssertionError(moved.text)
        if moved.json()["event"]["notified"] is not False:
            raise AssertionError(moved.text)
        if _plan(directory, athlete_id) != before:
            raise AssertionError("a patched proposal changed the taper")
        if len(_edits(directory, "coach_event_updated")) != 1:
            raise AssertionError(_bag(directory)["edits"])

        second = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": "2026-07-04",
                "kind": "race",
                "name": "Other goal",
                "main": True,
            },
        )
        if second.status_code != 409 or second.json().get("reason_code") != "coach_main_race_pending":
            raise AssertionError(second.text)
        if _plan(directory, athlete_id) != before:
            raise AssertionError("a refused proposal changed the taper")

        declined = athlete.post(f"/teams/mine/events/{event['id']}/decline", json={})
        if declined.status_code != 200 or declined.json().get("reason_code") != "coach_main_race_declined":
            raise AssertionError(declined.text)
        if declined.json().get("goal_date") != GOAL:
            raise AssertionError(declined.text)
        if _plan(directory, athlete_id) != before:
            raise AssertionError("decline changed the goal")
        if directory.goals[athlete_id]["goal_date"] != GOAL:
            raise AssertionError(directory.goals[athlete_id])
        declined_edit = _edits(directory, "coach_main_race_declined")
        if len(declined_edit) != 1 or declined_edit[0]["action"] != "delete" or declined_edit[0]["after_row"] is not None:
            raise AssertionError(declined_edit)
        coach_declines = coach.post(f"/teams/mine/events/{event['id']}/decline", json={})
        if coach_declines.status_code != 403:
            raise AssertionError(coach_declines.text)

        again = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": PROPOSED,
                "kind": "race",
                "name": "Goal race",
                "main": True,
            },
        )
        if again.status_code != 200:
            raise AssertionError(again.text)
        event_id = again.json()["event"]["id"]
        if _plan(directory, athlete_id) != before:
            raise AssertionError("the new proposal changed the taper")

        accepted = athlete.post(f"/teams/mine/events/{event_id}/accept", json={})
        if accepted.status_code != 200 or accepted.json().get("reason_code") != "coach_main_race_accepted":
            raise AssertionError(accepted.text)
        if accepted.json().get("goal_date") != PROPOSED:
            raise AssertionError(accepted.text)
        stored = _plan(directory, athlete_id)
        sessions = _sessions(stored)
        if stored["goal_date"] != PROPOSED or stored["plan"]["goal_date"] != PROPOSED:
            raise AssertionError(stored["goal_date"])
        if stored["goal_time"] != "2:00" or stored["marks"] != {"1": "on_track"}:
            raise AssertionError(stored)
        if sessions[0]["date"] != EASY or sessions[0]["template_id"] != "aer_8000_r0_x1":
            raise AssertionError(sessions[0])
        if sessions[1]["date"] != "2026-06-13" or "taper_volume" not in sessions[1]["reason_codes"]:
            raise AssertionError(sessions[1])
        if sessions[2]["date"] != PROPOSED or sessions[2]["template_id"] != "rr_800_r0_x1":
            raise AssertionError(sessions[2])
        if directory.goals[athlete_id]["goal_date"] != PROPOSED:
            raise AssertionError(directory.goals[athlete_id])
        accepted_edit = _edits(directory, "coach_main_race_accepted")
        if len(accepted_edit) != 1 or accepted_edit[0]["action"] != "update":
            raise AssertionError(accepted_edit)
        if accepted_edit[0]["before_row"]["status"] != "pending" or accepted_edit[0]["after_row"]["status"] != "accepted":
            raise AssertionError(accepted_edit[0])

        held = _plan(directory, athlete_id)
        later = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": "2026-07-04",
                "kind": "race",
                "name": "Next goal",
                "main": True,
            },
        )
        if later.status_code != 200 or later.json()["event"]["status"] != "pending":
            raise AssertionError(later.text)
        if _plan(directory, athlete_id) != held:
            raise AssertionError("a later proposal moved the taper before it was accepted")
    finally:
        _teams_off(previous)


def test_smaller_races_apply_at_once_and_removal_uses_delete() -> None:
    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, athlete, team_id = _join(directory)
        athlete_id = directory.by_email["ada@example.com"]
        _seed(directory, athlete_id)
        before = _plan(directory, athlete_id)
        bea = _add_athlete(directory, coach, team_id, "bea@example.com", "Bea")
        bea_id = directory.by_email["bea@example.com"]
        wide = coach.post(
            f"/teams/{team_id}/exercises",
            json={"placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if wide.status_code != 422 or wide.json().get("reason_code") != "coach_plan_required":
            raise AssertionError(wide.text)
        if _bag(directory)["exercises"]:
            raise AssertionError("a partial team write was stored")
        _seed(directory, bea_id)
        wide = coach.post(
            f"/teams/{team_id}/exercises",
            json={"athlete_id": None, "placed_on": "2026-06-02", "exercise_id": EXERCISE},
        )
        if wide.status_code != 200 or len(wide.json()["exercises"]) != 2:
            raise AssertionError(wide.text)
        owners = {row["athlete_id"] for row in wide.json()["exercises"]}
        if owners != {athlete_id, bea_id}:
            raise AssertionError(owners)
        if len(_edits(directory, "coach_exercise_placed")) != 2:
            raise AssertionError(_bag(directory)["edits"])

        race = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": "2026-05-16",
                "kind": "race",
                "name": "Mid season",
                "main": False,
            },
        )
        if race.status_code != 200 or race.json()["event"]["status"] != "placed" or race.json()["event"]["notified"] is not True:
            raise AssertionError(race.text)
        if _plan(directory, athlete_id) != before:
            raise AssertionError("a smaller race changed the taper")
        if len(_event_notices(directory, athlete_id)) != 1 or _event_notices(directory, athlete_id)[0]["reason_code"] != "coach_athlete_notified":
            raise AssertionError(_bag(directory)["notices"])
        if len(_edits(directory, "coach_event_placed")) != 1:
            raise AssertionError(_bag(directory)["edits"])

        calendar = coach.post(
            f"/teams/{team_id}/events",
            json={
                "athlete_id": athlete_id,
                "event_on": "2026-05-02",
                "kind": "event",
                "name": "Team time trial",
            },
        )
        if calendar.status_code != 200 or calendar.json().get("reason_code") != "coach_event_placed":
            raise AssertionError(calendar.text)
        if len(_event_notices(directory, athlete_id)) != 2:
            raise AssertionError(_bag(directory)["notices"])
        event_id = calendar.json()["event"]["id"]
        renamed = coach.patch(f"/teams/{team_id}/events/{event_id}", json={"name": "Relay"})
        if renamed.status_code != 200 or renamed.json()["event"]["notified"] is not True:
            raise AssertionError(renamed.text)
        if len(_event_notices(directory, athlete_id)) != 3 or len(_edits(directory, "coach_event_updated")) != 1:
            raise AssertionError(_bag(directory)["notices"])
        cancelled = coach.delete(f"/teams/{team_id}/events/{event_id}")
        if cancelled.status_code != 200 or cancelled.json().get("reason_code") != "coach_event_cancelled":
            raise AssertionError(cancelled.text)
        cancelled_edit = _edits(directory, "coach_event_cancelled")
        if len(cancelled_edit) != 1 or cancelled_edit[0]["after_row"] is not None:
            raise AssertionError(cancelled_edit)
        if len(_event_notices(directory, athlete_id)) != 4:
            raise AssertionError(_bag(directory)["notices"])
        if _plan(directory, athlete_id) != before:
            raise AssertionError("cancelling an event changed the goal")

        today = datetime.now(timezone.utc).date()
        past = (today - timedelta(days=3)).isoformat()
        future = (today + timedelta(days=3)).isoformat()
        for day in (past, future):
            saved = coach.post(
                f"/teams/{team_id}/exercises",
                json={"athlete_id": athlete_id, "placed_on": day, "exercise_id": "aer_5000_r0_x1"},
            )
            if saved.status_code != 200:
                raise AssertionError(saved.text)
        removed = coach.delete(f"/teams/{team_id}/athletes/{athlete_id}")
        if removed.status_code != 200 or removed.json().get("reason_code") != "team_member_removed":
            raise AssertionError(removed.text)
        if removed.headers.get("cache-control") != "no-store":
            raise AssertionError(removed.headers.get("cache-control"))
        left = [row["placed_on"] for row in _bag(directory)["exercises"] if row.get("athlete_id") == athlete_id]
        if future in left or set(left) != {"2026-06-02", past}:
            raise AssertionError(left)
        if not _edits(directory, "coach_future_cleared"):
            raise AssertionError("removal did not log the cleared row")
        if directory.plans[athlete_id][-1]["goal_time"] != "2:00":
            raise AssertionError("removal changed the plan")
        if bea.get("/teams/mine").json().get("membership") is None:
            raise AssertionError("the other athlete was removed")
    finally:
        _teams_off(previous)


def test_closed_flag_hides_the_write_routes() -> None:
    directory = MemoryDirectory()
    previous = _teams_on()
    try:
        coach, _athlete_client, team_id = _join(directory)
    finally:
        _teams_off(previous)
    hidden = coach.post(
        f"/teams/{team_id}/exercises",
        json={"placed_on": "2026-06-02", "exercise_id": EXERCISE},
    )
    if hidden.status_code != 404 or hidden.json() != {"detail": "Not Found"}:
        raise AssertionError(hidden.text)
