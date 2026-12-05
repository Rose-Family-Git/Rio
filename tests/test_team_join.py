# test_team_join.py — athlete join on the COA-05 membership routes.

"""The 18+ check writes nothing when it is refused. Health starts off.
Leaving is what the coach's next read of the team sees.
"""

from __future__ import annotations

import os
from contextlib import contextmanager

from fastapi.testclient import TestClient

from api.main import create_app
from api.team_store import CONSENT_VERSION
from ui.cloud_store import MemoryDirectory

ORIGIN = "http://localhost:3000"
PASSWORD = "correct-horse"


@contextmanager
def _teams_on():
    previous = {
        "RIO_FEATURE_TEAMS": os.environ.get("RIO_FEATURE_TEAMS"),
        "RIO_FEATURE_TEAMS_USERS": os.environ.get("RIO_FEATURE_TEAMS_USERS"),
    }
    os.environ["RIO_FEATURE_TEAMS"] = "true"
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _client(directory: MemoryDirectory) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign(directory: MemoryDirectory, email: str, name: str) -> TestClient:
    if email not in directory.by_email:
        directory.sign_up(email, PASSWORD, name)
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": email, "password": PASSWORD})
    if signed.status_code != 200:
        raise AssertionError(signed.text)
    return client


def _join(code: str, **extra) -> dict:
    body = {
        "code": code,
        "adult": True,
        "consent_version": CONSENT_VERSION,
        "share": {"plan": True, "results": True, "health": False},
    }
    body.update(extra)
    return body


def test_adult_refusal_writes_nothing_and_health_starts_off() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        coach = _sign(directory, "coach@example.com", "Coach")
        directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
        opened = coach.post("/teams", json={"adult": True})
        if opened.status_code != 200:
            raise AssertionError(opened.text)
        team_id = opened.json()["team_id"]
        invited = coach.post(f"/teams/{team_id}/invites")
        if invited.status_code != 200:
            raise AssertionError(invited.text)
        code = invited.json()["code"]
        athlete = _sign(directory, "ada@example.com", "Ada")
        before = len(directory.api_teams["members"])
        young = athlete.post("/teams/join", json=_join(code, adult=False))
        if young.status_code != 422 or young.json().get("reason_code") != "team_adult_required":
            raise AssertionError(young.text)
        if len(directory.api_teams["members"]) != before:
            raise AssertionError("adult refusal stored a member")
        joined = athlete.post("/teams/join", json=_join(code))
        if joined.status_code != 200 or joined.json().get("share") != {
            "plan": True,
            "results": True,
            "health": False,
        }:
            raise AssertionError(joined.text)
        mine = athlete.get("/teams/mine")
        body = mine.json()
        if body["membership"]["coach_name"] != "Coach":
            raise AssertionError(body)
        if body["membership"]["share"]["health"] is not False:
            raise AssertionError(body)
        if body["proposals"] != [] or body["changes"] != []:
            raise AssertionError(body)
        for banned in ("heart_rate", "strava", "probability", "readiness", "ada@example.com"):
            if banned in str(body):
                raise AssertionError(body)


def test_leave_is_what_the_coach_sees_next() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        coach = _sign(directory, "coach@example.com", "Coach")
        directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
        team_id = coach.post("/teams", json={"adult": True}).json()["team_id"]
        code = coach.post(f"/teams/{team_id}/invites").json()["code"]
        athlete = _sign(directory, "ada@example.com", "Ada")
        athlete.post("/teams/join", json=_join(code))
        seen = coach.get("/teams/mine")
        if seen.json()["teams"][0]["members"][0]["display_name"] != "Ada":
            raise AssertionError(seen.text)
        left = athlete.post("/teams/mine/leave")
        if left.status_code != 200 or left.json().get("reason_code") != "team_member_left":
            raise AssertionError(left.text)
        nxt = coach.get("/teams/mine")
        if nxt.json()["teams"][0]["members"] != []:
            raise AssertionError(nxt.text)
        if athlete.get("/teams/mine").json().get("membership") is not None:
            raise AssertionError(athlete.get("/teams/mine").text)


def test_accepting_a_missing_proposal_writes_nothing() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        coach = _sign(directory, "coach@example.com", "Coach")
        directory.set_role(directory.by_email["coach@example.com"], "coach", "server-key")
        team_id = coach.post("/teams", json={"adult": True}).json()["team_id"]
        code = coach.post(f"/teams/{team_id}/invites").json()["code"]
        athlete = _sign(directory, "ada@example.com", "Ada")
        athlete.post("/teams/join", json=_join(code))
        before = list(directory.api_teams["members"])
        missing = athlete.post("/teams/mine/events/not-a-proposal/accept", json={})
        if missing.status_code != 404 or missing.json().get("reason_code") != "team_not_found":
            raise AssertionError(missing.text)
        if directory.api_teams["members"] != before:
            raise AssertionError("a missing proposal changed the membership")
