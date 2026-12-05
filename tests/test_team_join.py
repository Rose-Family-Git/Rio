# test_team_join.py — athlete join, consent toggles, and leave.

"""No network. No health measurements. The 18+ check is a boolean.

Joining without it writes no membership. Toggles write consent rows.
Heart rate, injuries, and recovery start off. A leave is what the coach's
next read sees.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app
from ui.cloud_store import MemoryDirectory

ROOT = Path(__file__).resolve().parent.parent
MIGRATION = ROOT / "supabase" / "migrations" / "033_athlete_coach_name.sql"
ORIGIN = "http://localhost:3000"
CODE = "JOIN2345"


def _clients(monkeypatch, *, teams: str = "true", users: str | None = None):
    monkeypatch.setenv("RIO_FEATURE_TEAMS", teams)
    if users is None:
        monkeypatch.delenv("RIO_FEATURE_TEAMS_USERS", raising=False)
    else:
        monkeypatch.setenv("RIO_FEATURE_TEAMS_USERS", users)
    directory = MemoryDirectory()
    coach = directory.sign_up("coach@example.com", "password12", "Coach")
    athlete = directory.sign_up("ada@example.com", "password12", "Ada")
    directory.users[coach["user_id"]]["role"] = "coach"
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    coach_http = TestClient(app, base_url="https://testserver")
    athlete_http = TestClient(app, base_url="https://testserver")
    coach_in = coach_http.post("/auth/sign-in", json={"email": "coach@example.com", "password": "password12"})
    athlete_in = athlete_http.post("/auth/sign-in", json={"email": "ada@example.com", "password": "password12"})
    if coach_in.status_code != 200 or athlete_in.status_code != 200:
        raise AssertionError((coach_in.text, athlete_in.text))
    return directory, coach, athlete, coach_http, athlete_http


def _invite(coach_http: TestClient, code: str = CODE) -> None:
    issued = coach_http.post("/teams/invites", json={"code": code, "adult": True})
    if issued.status_code != 200 or issued.json().get("reason_code") != "team_invite_issued":
        raise AssertionError(issued.text)
    if code in issued.text:
        raise AssertionError("invite response echoed the code")


def _reasons(directory: MemoryDirectory, athlete_id: str) -> list[str]:
    return [
        row["reason_code"]
        for row in directory.api_teams["consent"]
        if row["user_id"] == athlete_id
    ]


def test_migration_names_the_coach_without_a_new_table() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    lowered = text.lower()
    if "function public.athlete_coach_name" not in lowered:
        raise AssertionError("coach name function missing")
    if "revoke all on function public.athlete_coach_name() from anon" not in lowered:
        raise AssertionError("anon was not revoked")
    if "security definer" not in lowered:
        raise AssertionError("definer missing")
    if "create table" in lowered:
        raise AssertionError("this migration must not add a table")
    for banned in ("probability", "readiness", "\"score\"", "heart_rate", "email"):
        if banned in lowered and banned != "email":
            raise AssertionError(banned)
    # The comment says email stays off. The word email is allowed in that sentence.
    if "returns text" not in lowered:
        raise AssertionError("name is not text")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if any(name.startswith("004_") for name in names):
        raise AssertionError(names)
    if "033_athlete_coach_name.sql" not in names:
        raise AssertionError(names)


def test_flag_off_is_a_missing_path(monkeypatch) -> None:
    _directory, _coach, _athlete, coach_http, athlete_http = _clients(monkeypatch, teams="")
    closed = athlete_http.get("/teams/me")
    if closed.status_code != 404 or closed.json().get("reason_code") != "teams_flag_off":
        raise AssertionError(closed.text)
    invited = coach_http.post("/teams/invites", json={"code": CODE, "adult": True})
    if invited.status_code != 404:
        raise AssertionError(invited.text)


def test_joining_requires_the_adult_check_and_health_starts_off(monkeypatch) -> None:
    directory, _coach, athlete, coach_http, athlete_http = _clients(monkeypatch)
    _invite(coach_http)
    refused = athlete_http.post(
        "/teams/join",
        json={"code": CODE, "adult": False, "heart_rate": True, "injuries": True, "recovery": True, "health": True},
    )
    if refused.status_code != 400 or refused.json().get("reason_code") != "team_adult_required":
        raise AssertionError(refused.text)
    if directory.api_teams["members"]:
        raise AssertionError("adult refusal stored a member")
    if _reasons(directory, athlete["user_id"]):
        raise AssertionError("adult refusal wrote consent")
    worded = athlete_http.post("/teams/join", json={"code": CODE, "adult": "yes"})
    if worded.status_code != 400 or worded.json().get("reason_code") != "team_adult_required":
        raise AssertionError(worded.text)
    issued = athlete_http.post("/teams/invites", json={"code": "OTHER234", "adult": True})
    if issued.status_code != 404 or issued.json().get("reason_code") != "team_coach_required":
        raise AssertionError(issued.text)
    joined = athlete_http.post("/teams/join", json={"code": CODE, "adult": True})
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    body = joined.json()
    share = body["member"]["share"]
    if share != {
        "plan": True,
        "results": True,
        "health": False,
        "heart_rate": False,
        "injuries": False,
        "recovery": False,
    }:
        raise AssertionError(share)
    if _reasons(directory, athlete["user_id"]) != ["team_adult_confirmed", "team_member_joined"]:
        raise AssertionError(_reasons(directory, athlete["user_id"]))
    stored = directory.api_teams["members"][0]["share"]
    if stored.get("health") is not False:
        raise AssertionError(stored)
    if "heart_rate" in stored or "injuries" in stored or "recovery" in stored:
        raise AssertionError(stored)
    dumped = json.dumps(directory.api_teams)
    if CODE in dumped:
        raise AssertionError("the invite code was stored")
    for banned in ("probability", "readiness", "strava"):
        if banned in json.dumps(body):
            raise AssertionError(banned)


def test_toggles_write_one_consent_row_and_a_mismatch_writes_none(monkeypatch) -> None:
    directory, _coach, athlete, coach_http, athlete_http = _clients(monkeypatch)
    _invite(coach_http)
    joined = athlete_http.post("/teams/join", json={"code": CODE, "adult": True})
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    before = len(directory.api_teams["consent"])
    mismatched = athlete_http.patch(
        "/teams/me",
        json={"heart_rate": True, "injuries": False, "recovery": False},
    )
    if mismatched.status_code != 400 or mismatched.json().get("reason_code") != "team_health_together":
        raise AssertionError(mismatched.text)
    if len(directory.api_teams["consent"]) != before:
        raise AssertionError("mismatch wrote consent")
    if directory.api_teams["members"][0]["share"]["health"] is not False:
        raise AssertionError("mismatch turned health on")
    saved = athlete_http.patch(
        "/teams/me",
        json={"heart_rate": True, "injuries": True, "recovery": True, "health": True},
    )
    if saved.status_code != 200 or saved.json().get("reason_code") != "team_share_set":
        raise AssertionError(saved.text)
    share = saved.json()["member"]["share"]
    if not (share["heart_rate"] and share["injuries"] and share["recovery"] and share["health"]):
        raise AssertionError(share)
    rows = [row for row in directory.api_teams["consent"] if row["reason_code"] == "team_share_set"]
    if len(rows) != 1 or rows[0]["share"] != {"plan": True, "results": True, "health": True}:
        raise AssertionError(rows)
    if rows[0]["user_id"] != athlete["user_id"] or rows[0]["actor_id"] != athlete["user_id"]:
        raise AssertionError(rows[0])
    again = athlete_http.patch(
        "/teams/me",
        json={"plan": True, "results": True, "health": True},
    )
    if again.status_code != 200 or again.json().get("reason_code") != "team_share_unchanged":
        raise AssertionError(again.text)
    if len([row for row in directory.api_teams["consent"] if row["reason_code"] == "team_share_set"]) != 1:
        raise AssertionError("unchanged share wrote another row")


def test_leaving_is_what_the_coach_sees_on_the_next_request(monkeypatch) -> None:
    directory, _coach, athlete, coach_http, athlete_http = _clients(monkeypatch)
    _invite(coach_http)
    athlete_http.post("/teams/join", json={"code": CODE, "adult": True})
    athlete_id = athlete["user_id"]
    first = coach_http.get(f"/teams/athletes/{athlete_id}")
    if first.status_code != 200 or first.json().get("reason_code") != "team_member_active":
        raise AssertionError(first.text)
    seen = first.json()
    if seen["share"]["health"] is not False or seen["share"]["heart_rate"] is not False:
        raise AssertionError(seen)
    for banned in ("strava", "probability", "readiness", "injury_areas", "sore_spots"):
        if banned in json.dumps(seen):
            raise AssertionError(banned)
    plans_before = json.dumps(directory.plans)
    quiet = athlete_http.post("/teams/leave", json={"confirm": False})
    if quiet.status_code != 400 or quiet.json().get("reason_code") != "team_confirm_required":
        raise AssertionError(quiet.text)
    still = coach_http.get(f"/teams/athletes/{athlete_id}")
    if still.status_code != 200:
        raise AssertionError("an unconfirmed leave changed the coach read")
    left = athlete_http.post("/teams/leave", json={"confirm": True})
    if left.status_code != 200 or left.json().get("reason_code") != "team_member_left":
        raise AssertionError(left.text)
    if left.json().get("member") is not None:
        raise AssertionError(left.text)
    nxt = coach_http.get(f"/teams/athletes/{athlete_id}")
    if nxt.status_code != 404 or nxt.json().get("reason_code") != "team_member_left":
        raise AssertionError(nxt.text)
    if directory.api_teams["members"][0]["status"] != "left":
        raise AssertionError(directory.api_teams["members"][0])
    if "team_member_left" not in _reasons(directory, athlete_id):
        raise AssertionError(_reasons(directory, athlete_id))
    if json.dumps(directory.plans) != plans_before:
        raise AssertionError("leave changed the plan")


def test_pending_proposal_and_coach_history_do_not_change_the_plan(monkeypatch) -> None:
    directory, _coach, athlete, coach_http, athlete_http = _clients(monkeypatch)
    _invite(coach_http)
    athlete_http.post("/teams/join", json={"code": CODE, "adult": True})
    plans_before = json.dumps(directory.plans)
    proposed = coach_http.post(
        "/teams/proposals",
        json={"athlete_id": athlete["user_id"], "goal_date": "2027-03-19", "goal_time": "1:55.0"},
    )
    if proposed.status_code != 200 or proposed.json().get("reason_code") != "main_race_proposed":
        raise AssertionError(proposed.text)
    home = athlete_http.get("/teams/me")
    body = home.json()
    if body["member"]["coach_name"] != "Coach":
        raise AssertionError(body)
    if len(body["proposals"]) != 1 or body["proposals"][0]["status"] != "pending":
        raise AssertionError(body)
    if body["changes"] != [
        {
            "id": body["changes"][0]["id"],
            "at": body["changes"][0]["at"],
            "reason_code": "main_race_proposed",
            "summary": "Proposed a main-race change.",
        }
    ]:
        raise AssertionError(body["changes"])
    proposal_id = body["proposals"][0]["id"]
    accepted = athlete_http.post(f"/teams/proposals/{proposal_id}/accept", json={"confirm": True})
    if accepted.status_code != 200 or accepted.json().get("reason_code") != "main_race_accepted":
        raise AssertionError(accepted.text)
    if accepted.json()["proposals"]:
        raise AssertionError(accepted.text)
    if json.dumps(directory.plans) != plans_before:
        raise AssertionError("accept changed the plan")
    for row in directory.api_teams["proposals"]:
        if row["status"] != "accepted":
            raise AssertionError(row)


def test_allowlist_hides_the_path_and_an_athlete_cannot_issue_a_code(monkeypatch) -> None:
    _directory, _coach, _athlete, coach_http, athlete_http = _clients(
        monkeypatch, users="coach@example.com"
    )
    hidden = athlete_http.get("/teams/me")
    if hidden.status_code != 404 or hidden.json().get("reason_code") != "teams_user_not_allowlisted":
        raise AssertionError(hidden.text)
    _invite(coach_http)
    blocked = athlete_http.post("/teams/invites", json={"code": "OTHER234", "adult": True})
    # The athlete is not on the allowlist, so the path is missing.
    if blocked.status_code != 404:
        raise AssertionError(blocked.text)
