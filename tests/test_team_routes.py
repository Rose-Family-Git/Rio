# test_team_routes.py — coach role, membership, and consent.

"""No network. No production Supabase. Chase's hand path in these tests is
directory.set_role with a stand-in server key. The routes never write role.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.identity import _role_from_profiles
from api.main import create_app
from api.team_store import CONSENT_VERSION
from ui.cloud_session import new_hosted_sid
from ui.cloud_store import CloudAuthError, MemoryDirectory

ORIGIN = "http://localhost:3000"
PASSWORD = "correct-horse"


@contextmanager
def _teams_on(users: str | None = None):
    previous = {
        "RIO_FEATURE_TEAMS": os.environ.get("RIO_FEATURE_TEAMS"),
        "RIO_FEATURE_TEAMS_USERS": os.environ.get("RIO_FEATURE_TEAMS_USERS"),
    }
    os.environ["RIO_FEATURE_TEAMS"] = "true"
    if users is None:
        os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)
    else:
        os.environ["RIO_FEATURE_TEAMS_USERS"] = users
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _client(directory=None) -> TestClient:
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
    again = client.get("/auth/me")
    if again.status_code != 200 or again.json().get("role") != "coach":
        raise AssertionError(again.text)
    return client


def _athlete(directory: MemoryDirectory, email: str = "ada@example.com", name: str = "Ada") -> TestClient:
    return _sign_in(directory, email, name)


def _join_body(code: str, **extra) -> dict:
    body = {
        "code": code,
        "adult": True,
        "consent_version": CONSENT_VERSION,
        "share": {"plan": True, "results": True, "health": False},
    }
    body.update(extra)
    return body


def _bag(directory) -> dict | None:
    found = getattr(directory, "api_teams", None)
    if not isinstance(found, dict):
        return None
    return found


def _snap(directory) -> object:
    found = _bag(directory)
    if found is None:
        return None
    return json.loads(json.dumps(found))


def _values(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _values(item)
    elif isinstance(value, list):
        for item in value:
            yield from _values(item)
    else:
        yield value


def _open_team(directory: MemoryDirectory) -> tuple[TestClient, TestClient, str, str]:
    coach = _coach(directory)
    opened = coach.post("/teams", json={"adult": True})
    if opened.status_code != 200 or opened.json().get("reason_code") != "team_created":
        raise AssertionError(opened.text)
    team_id = opened.json()["team_id"]
    invited = coach.post(f"/teams/{team_id}/invites")
    if invited.status_code != 200 or invited.json().get("reason_code") != "team_invite_issued":
        raise AssertionError(invited.text)
    athlete = _athlete(directory)
    return coach, athlete, team_id, invited.json()["code"]


def _reasons(directory, user_id: str) -> list[str]:
    bag = _bag(directory) or {}
    return [
        row.get("reason_code") or ""
        for row in bag.get("consent") or []
        if row.get("user_id") == user_id
    ]


def test_routes_use_the_user_token_and_not_a_model() -> None:
    store = (ROOT / "api" / "team_store.py").read_text(encoding="utf-8")
    routes = (ROOT / "api" / "team_routes.py").read_text(encoding="utf-8")
    identity = (ROOT / "api" / "identity.py").read_text(encoding="utf-8")
    for banned in ("service_role", "service_key", "openai", "anthropic", "engines.explain"):
        if banned in store or banned in routes:
            raise AssertionError(banned)
    reader = identity.split("def _role_from_profiles", 1)[1].split("\ndef ", 1)[0]
    if "service_key" in reader or "service_role" in reader:
        raise AssertionError(reader)
    if "_user_client" not in reader:
        raise AssertionError("profile role must be read with the user token")


def test_signup_stays_athlete_and_the_profile_role_is_what_me_returns() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        anonymous = _client(directory)
        created = anonymous.post(
            "/auth/sign-up",
            json={
                "email": "ada@example.com",
                "password": PASSWORD,
                "name": "Ada",
                "role": "coach",
            },
        )
        if created.status_code != 200:
            raise AssertionError(created.text)
        user_id = directory.by_email["ada@example.com"]
        if directory.users[user_id]["role"] != "athlete":
            raise AssertionError(directory.users[user_id]["role"])
        me = anonymous.get("/auth/me")
        if me.status_code != 200 or me.json().get("role") != "athlete":
            raise AssertionError(me.text)
        if _role_from_profiles(directory, "unused", user_id) != "athlete":
            raise AssertionError("memory profile role")
        refused = anonymous.post("/teams", json={"adult": True, "role": "coach"})
        if refused.status_code != 403 or refused.json().get("reason_code") != "team_role_required":
            raise AssertionError(refused.text)
        if directory.users[user_id]["role"] != "athlete":
            raise AssertionError("a team call wrote the role")
        directory.set_role(user_id, "coach", "server-key")
        if _role_from_profiles(directory, "unused", user_id) != "coach":
            raise AssertionError("set_role did not land on the profile")
        signed = anonymous.get("/auth/me")
        if signed.json().get("role") != "coach":
            raise AssertionError(signed.text)
        opened = anonymous.post("/teams", json={"adult": True})
        if opened.status_code != 200 or opened.json().get("reason_code") != "team_created":
            raise AssertionError(opened.text)


def test_closed_flag_is_a_missing_path_and_responses_are_not_stored() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        athlete = _athlete(directory)
    os.environ.pop("RIO_FEATURE_TEAMS", None)
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)
    closed = athlete.post("/teams/join", json=_join_body("ABCD2345", adult=False))
    if closed.status_code != 404 or closed.json() != {"detail": "Not Found"}:
        raise AssertionError(closed.text)
    if closed.headers.get("cache-control") != "no-store":
        raise AssertionError(closed.headers.get("cache-control"))
    if _bag(directory) is not None:
        raise AssertionError("a closed flag wrote team rows")
    with _teams_on():
        missing = _client(directory).get("/teams/mine")
        if missing.status_code != 401:
            raise AssertionError(missing.text)
        if missing.headers.get("cache-control") != "no-store":
            raise AssertionError(missing.headers.get("cache-control"))


def test_allowlist_hides_the_path_from_everyone_else() -> None:
    directory = MemoryDirectory()
    with _teams_on("coach@example.com"):
        coach = _coach(directory)
        athlete = _athlete(directory)
        hidden = athlete.get("/teams/mine")
        if hidden.status_code != 404 or hidden.json() != {"detail": "Not Found"}:
            raise AssertionError(hidden.text)
        visible = coach.get("/teams/mine")
        if visible.status_code != 200 or visible.json().get("reason_code") != "teams_mine":
            raise AssertionError(visible.text)


def test_adult_false_consent_and_plan_off_write_nothing() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        _coach_client, athlete, _team_id, code = _open_team(directory)
        before = _snap(directory)
        young = athlete.post("/teams/join", json=_join_body(code, adult=False))
        if young.status_code != 422 or young.json().get("reason_code") != "team_adult_required":
            raise AssertionError(young.text)
        if young.headers.get("cache-control") != "no-store":
            raise AssertionError(young.headers.get("cache-control"))
        if _snap(directory) != before:
            raise AssertionError("adult false wrote a row")
        version = athlete.post("/teams/join", json=_join_body(code, consent_version="teams/v0"))
        if version.status_code != 422 or version.json().get("reason_code") != "team_consent_required":
            raise AssertionError(version.text)
        if _snap(directory) != before:
            raise AssertionError("a bad consent version wrote a row")
        planned = athlete.post(
            "/teams/join",
            json=_join_body(code, share={"plan": False, "results": True, "health": True}),
        )
        if planned.status_code != 422 or planned.json().get("reason_code") != "team_plan_required":
            raise AssertionError(planned.text)
        if _snap(directory) != before:
            raise AssertionError("plan false on join wrote a row")
        scored = athlete.post("/teams/join", json=_join_body(code, score=1))
        if scored.status_code != 400:
            raise AssertionError(scored.text)
        if _snap(directory) != before:
            raise AssertionError("a score wrote a row")


def test_expired_wrong_and_sixth_attempt() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        coach, athlete, team_id, code = _open_team(directory)
        bag = _bag(directory)
        if bag is None:
            raise AssertionError("missing bag")
        invite = next(row for row in bag["invites"] if row.get("consumed_at") is None)
        invite["expires_at"] = "2020-01-01T00:00:00Z"
        expired = athlete.post("/teams/join", json=_join_body(code))
        if expired.status_code != 410 or expired.json().get("reason_code") != "team_join_expired":
            raise AssertionError(expired.text)
        if expired.headers.get("cache-control") != "no-store":
            raise AssertionError(expired.headers.get("cache-control"))
        if any(row.get("status") == "active" for row in bag["members"]):
            raise AssertionError(bag["members"])
        if bag["attempts"][-1]["reason_code"] != "team_join_expired":
            raise AssertionError(bag["attempts"])
        bag["attempts"][-1]["created_at"] = "2020-01-01T00:00:00Z"

        fresh = coach.post(f"/teams/{team_id}/invites")
        if fresh.status_code != 200:
            raise AssertionError(fresh.text)
        live = fresh.json()["code"]
        wrong = athlete.post("/teams/join", json=_join_body("ZZZZZZZZ"))
        if wrong.status_code != 400 or wrong.json().get("reason_code") != "team_join_rejected":
            raise AssertionError(wrong.text)
        if any(row.get("athlete_id") == directory.by_email["ada@example.com"] for row in bag["members"]):
            raise AssertionError(bag["members"])
        digest = hashlib.sha256(live.encode()).hexdigest()
        if live in list(_values(bag)):
            raise AssertionError("the invite code was stored")
        if digest not in list(_values(bag)):
            raise AssertionError("the invite hash was not stored")
        created = datetime.fromisoformat(bag["invites"][-1]["created_at"].replace("Z", "+00:00"))
        expires = datetime.fromisoformat(bag["invites"][-1]["expires_at"].replace("Z", "+00:00"))
        if expires - created != timedelta(days=14):
            raise AssertionError((bag["invites"][-1]["created_at"], bag["invites"][-1]["expires_at"]))

        for _ in range(4):
            again = athlete.post("/teams/join", json=_join_body("YYYYYYYY"))
            if again.status_code != 400:
                raise AssertionError(again.text)
        limited = athlete.post("/teams/join", json=_join_body(live))
        if limited.status_code != 429 or limited.json().get("reason_code") != "team_join_limited":
            raise AssertionError(limited.text)
        if limited.headers.get("cache-control") != "no-store":
            raise AssertionError(limited.headers.get("cache-control"))
        if any(row.get("status") == "active" for row in bag["members"]):
            raise AssertionError("the sixth attempt joined")
        rejected = [row for row in bag["attempts"] if row.get("reason_code") == "team_join_rejected"]
        if len(rejected) != 5:
            raise AssertionError(bag["attempts"])


def test_attempts_older_than_an_hour_do_not_count() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        _coach_client, athlete, _team_id, _code = _open_team(directory)
        first = athlete.post("/teams/join", json=_join_body("ZZZZZZZZ"))
        if first.status_code != 400:
            raise AssertionError(first.text)
        bag = _bag(directory)
        if bag is None:
            raise AssertionError("missing bag")
        old = "2020-01-01T00:00:00Z"
        bag["attempts"][0]["created_at"] = old
        for _ in range(4):
            bag["attempts"].append(dict(bag["attempts"][0]))
        nxt = athlete.post("/teams/join", json=_join_body("YYYYYYYY"))
        if nxt.status_code != 400 or nxt.json().get("reason_code") != "team_join_rejected":
            raise AssertionError(nxt.text)


def test_second_join_is_refused_and_toggles_write_consent_rows() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        coach, athlete, team_id, code = _open_team(directory)
        athlete_id = directory.by_email["ada@example.com"]
        directory.plans[athlete_id] = [{"id": "kept-plan"}]
        joined = athlete.post("/teams/join", json=_join_body(code))
        if joined.status_code != 200 or joined.json().get("reason_code") != "team_member_joined":
            raise AssertionError(joined.text)
        if joined.json().get("share") != {"plan": True, "results": True, "health": False}:
            raise AssertionError(joined.text)
        if joined.headers.get("cache-control") != "no-store":
            raise AssertionError(joined.headers.get("cache-control"))
        second = athlete.post("/teams/join", json=_join_body(code))
        if second.status_code != 409 or second.json().get("reason_code") != "team_already_member":
            raise AssertionError(second.text)
        active = [row for row in (_bag(directory) or {})["members"] if row.get("status") == "active"]
        if len(active) != 1:
            raise AssertionError(active)
        if _reasons(directory, athlete_id) != ["team_adult_confirmed", "team_member_joined"]:
            raise AssertionError(_reasons(directory, athlete_id))

        health = athlete.patch("/teams/mine/share", json={"health": True})
        if health.status_code != 200 or health.json().get("reason_code") != "team_share_set":
            raise AssertionError(health.text)
        if health.json().get("share", {}).get("health") is not True:
            raise AssertionError(health.text)
        both = athlete.patch("/teams/mine/share", json={"results": False, "health": False})
        if both.status_code != 200:
            raise AssertionError(both.text)
        share_rows = [
            row
            for row in (_bag(directory) or {})["consent"]
            if row.get("user_id") == athlete_id and row.get("reason_code") == "team_share_set"
        ]
        if len(share_rows) != 3:
            raise AssertionError(share_rows)
        if share_rows[0]["share"] != {"plan": True, "results": True, "health": True}:
            raise AssertionError(share_rows[0])
        if share_rows[1]["share"] != {"plan": True, "results": False, "health": True}:
            raise AssertionError(share_rows[1])
        if share_rows[2]["share"] != {"plan": True, "results": False, "health": False}:
            raise AssertionError(share_rows[2])

        same = athlete.patch("/teams/mine/share", json={"health": False})
        if same.status_code != 200 or same.json().get("reason_code") != "team_share_unchanged":
            raise AssertionError(same.text)
        if len([row for row in (_bag(directory) or {})["consent"] if row.get("reason_code") == "team_share_set"]) != 3:
            raise AssertionError("an unchanged toggle wrote a consent row")

        blocked = athlete.patch("/teams/mine/share", json={"plan": False, "health": True})
        if blocked.status_code != 422 or blocked.json().get("reason_code") != "team_plan_required":
            raise AssertionError(blocked.text)
        if active[0]["share"]["plan"] is not True or active[0]["share"]["health"] is not False:
            raise AssertionError(active[0]["share"])
        if len([row for row in (_bag(directory) or {})["consent"] if row.get("reason_code") == "team_share_set"]) != 3:
            raise AssertionError("plan off wrote a consent row")

        mine = athlete.get("/teams/mine")
        if mine.status_code != 200:
            raise AssertionError(mine.text)
        body = json.dumps(mine.json())
        for banned in ("ada@example.com", "strava", "heart_rate", "score", "probability", "readiness"):
            if banned in body:
                raise AssertionError(body)
        if code in list(_values(mine.json())):
            raise AssertionError(mine.text)
        roster = coach.get("/teams/mine")
        if roster.status_code != 200:
            raise AssertionError(roster.text)
        members = roster.json()["teams"][0]["members"]
        if len(members) != 1 or members[0]["display_name"] != "Ada":
            raise AssertionError(roster.text)
        if "ada@example.com" in json.dumps(roster.json()):
            raise AssertionError(roster.text)

        own = coach.post("/teams/join", json=_join_body(code))
        if own.status_code != 400:
            raise AssertionError(own.text)
        if any(row.get("athlete_id") == directory.by_email["coach@example.com"] for row in (_bag(directory) or {})["members"]):
            raise AssertionError("the coach joined their own team")

        removed = coach.post(f"/teams/{team_id}/athletes/{athlete_id}/remove")
        if removed.status_code != 200 or removed.json().get("reason_code") != "team_member_removed":
            raise AssertionError(removed.text)
        if directory.plans[athlete_id] != [{"id": "kept-plan"}]:
            raise AssertionError(directory.plans[athlete_id])
        if active[0]["status"] != "removed":
            raise AssertionError(active[0])
        if "team_member_removed" not in _reasons(directory, athlete_id):
            raise AssertionError(_reasons(directory, athlete_id))
        if athlete.get("/teams/mine").json().get("membership") is not None:
            raise AssertionError(athlete.get("/teams/mine").text)
        if coach.get("/teams/mine").json()["teams"][0]["members"] != []:
            raise AssertionError(coach.get("/teams/mine").text)

        again = coach.post(f"/teams/{team_id}/invites")
        if again.status_code != 200:
            raise AssertionError(again.text)
        previous = code
        nxt = again.json()["code"]
        if previous == nxt:
            raise AssertionError("a new invite reused the code")
        stale = athlete.post("/teams/join", json=_join_body(previous))
        if stale.status_code != 400:
            raise AssertionError(stale.text)
        rejoined = athlete.post("/teams/join", json=_join_body(nxt))
        if rejoined.status_code != 200:
            raise AssertionError(rejoined.text)
        left = athlete.post("/teams/mine/leave")
        if left.status_code != 200 or left.json().get("reason_code") != "team_member_left":
            raise AssertionError(left.text)
        if "team_member_left" not in _reasons(directory, athlete_id):
            raise AssertionError(_reasons(directory, athlete_id))


class _Result:
    def __init__(self, data) -> None:
        self.data = data


class _Query:
    def __init__(self, table: "_Table", op: str, payload: dict | None = None) -> None:
        self.table = table
        self.op = op
        self.payload = payload
        self.filters: list[tuple[str, object]] = []

    def eq(self, key: str, value: object) -> "_Query":
        self.filters.append((key, value))
        return self

    def limit(self, _count: int) -> "_Query":
        return self

    def execute(self) -> _Result:
        self.table.client.ops.append((self.table.name, self.op, self.payload, list(self.filters)))
        rows = [row for row in self.table.rows if all(row.get(key) == value for key, value in self.filters)]
        if self.op == "select":
            return _Result([dict(row) for row in rows])
        if self.op == "insert":
            row = dict(self.payload or {})
            row.setdefault("id", "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
            self.table.rows.append(row)
            return _Result([dict(row)])
        if self.op == "update":
            updated = []
            for row in rows:
                row.update(self.payload or {})
                updated.append(dict(row))
            return _Result(updated)
        raise AssertionError(self.op)


class _Table:
    def __init__(self, client: "_HostedClient", name: str) -> None:
        self.client = client
        self.name = name
        self.rows = client.tables.setdefault(name, [])

    def select(self, _columns: str) -> _Query:
        return _Query(self, "select")

    def insert(self, payload: dict) -> _Query:
        return _Query(self, "insert", payload)

    def update(self, payload: dict) -> _Query:
        return _Query(self, "update", payload)


class _Rpc:
    def __init__(self, client: "_HostedClient", name: str, args: dict) -> None:
        self.client = client
        self.name = name
        self.args = args

    def execute(self) -> _Result:
        self.client.ops.append(("rpc", self.name, dict(self.args), self.client.token))
        if self.name == "join_team":
            return _Result(self.client.join_result)
        if self.name == "issue_team_invite":
            return _Result("2030-01-15T00:00:00+00:00")
        if self.name == "coach_read_member":
            return _Result({"display_name": "Ada", "athlete_id": self.args.get("p_athlete_id")})
        return _Result(None)


class _HostedClient:
    def __init__(self, tables: dict, token: str) -> None:
        self.tables = tables
        self.token = token
        self.ops: list = []
        self.join_result = None

    def table(self, name: str) -> _Table:
        return _Table(self, name)

    def rpc(self, name: str, args: dict) -> _Rpc:
        return _Rpc(self, name, args)


class _HostedDirectory:
    """A signed-in directory. It never opens a socket and it has no service key."""

    def __init__(self) -> None:
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        self.tables: dict[str, list] = {
            "profiles": [
                {
                    "id": "coach-1",
                    "role": "coach",
                    "display_name": "Coach",
                    "email": "coach@example.com",
                },
                {
                    "id": "athlete-1",
                    "role": "athlete",
                    "display_name": "Ada",
                    "email": "ada@example.com",
                },
            ],
            "teams": [],
            "team_members": [],
            "team_join_attempts": [],
        }
        self.now = now
        self.sessions: dict[str, dict] = {}
        self.tokens: list[str] = []
        self.client: _HostedClient | None = None

    def sign_in(self, email: object, password: object) -> dict:
        if password != PASSWORD:
            raise CloudAuthError("Email or password does not match.")
        if email == "ada@example.com":
            token, user_id, name = "token-ada", "athlete-1", "Ada"
        elif email == "coach@example.com":
            token, user_id, name = "token-coach", "coach-1", "Coach"
        else:
            raise CloudAuthError("Email or password does not match.")
        return {
            "access_token": token,
            "refresh_token": "refresh-" + user_id,
            "user_id": user_id,
            "email": str(email),
            "display_name": name,
        }

    def save_hosted_session(self, record: object) -> str:
        sid = new_hosted_sid()
        self.sessions[sid] = dict(record) if isinstance(record, dict) else {}
        return sid

    def load_hosted_session(self, sid: object) -> dict | None:
        row = self.sessions.get(sid) if isinstance(sid, str) else None
        return dict(row) if isinstance(row, dict) else None

    def user_id(self, access_token: object) -> str:
        if access_token == "token-coach":
            return "coach-1"
        if access_token == "token-ada":
            return "athlete-1"
        raise CloudAuthError("Sign in again.")

    def load_bundle(self, access_token: object) -> dict:
        user_id = self.user_id(access_token)
        profile = next(row for row in self.tables["profiles"] if row["id"] == user_id)
        return {"profile": dict(profile)}

    def _token_user(self, _client, access_token: str) -> str:
        return self.user_id(access_token)

    def _user_client(self, token: object):
        if not isinstance(token, str) or token not in {"token-coach", "token-ada"}:
            raise CloudAuthError("Sign in again.")
        self.tokens.append(token)
        if self.client is None or self.client.token != token:
            client = _HostedClient(self.tables, token)
            if self.client is not None:
                client.join_result = self.client.join_result
                client.ops = self.client.ops
            self.client = client
        self.client.token = token
        return self.client


def _hosted_client(directory: _HostedDirectory, email: str) -> TestClient:
    client = _client(directory)
    signed = client.post("/auth/sign-in", json={"email": email, "password": PASSWORD})
    if signed.status_code != 200 or signed.json().get("kind") != "hosted":
        raise AssertionError(signed.text)
    return client


def test_hosted_calls_use_the_user_token() -> None:
    directory = _HostedDirectory()
    with _teams_on():
        if _role_from_profiles(directory, "token-coach", "coach-1") != "coach":
            raise AssertionError("identity did not read the coach profile")
        if _role_from_profiles(directory, "token-ada", "athlete-1") != "athlete":
            raise AssertionError("identity did not read the athlete profile")
        if directory.tokens != ["token-coach", "token-ada"]:
            raise AssertionError(directory.tokens)
        coach = _hosted_client(directory, "coach@example.com")
        me = coach.get("/auth/me")
        if me.status_code != 200 or me.json().get("role") != "coach":
            raise AssertionError(me.text)
        opened = coach.post("/teams", json={"adult": True})
        if opened.status_code != 200 or opened.json().get("reason_code") != "team_created":
            raise AssertionError(opened.text)
        if not opened.json().get("team_id"):
            raise AssertionError(opened.text)
        if any(token not in {"token-coach", "token-ada"} for token in directory.tokens):
            raise AssertionError(directory.tokens)
        inserts = [op for op in (directory.client.ops if directory.client else []) if op[1] == "insert"]
        if not inserts or inserts[-1][0] != "teams" or inserts[-1][2].get("coach_id") != "coach-1":
            raise AssertionError(inserts)
        young = _hosted_client(directory, "ada@example.com")
        directory.client.ops.clear()
        refused = young.post("/teams/join", json=_join_body("ABCD2345", adult=False))
        if refused.status_code != 422 or refused.json().get("reason_code") != "team_adult_required":
            raise AssertionError(refused.text)
        if any(op[0] == "rpc" or op[1] == "insert" for op in directory.client.ops):
            raise AssertionError(directory.client.ops)
        if directory.tables["team_members"] or directory.tables["team_join_attempts"]:
            raise AssertionError(directory.tables)

        now = directory.now
        directory.tables["team_join_attempts"] = [
            {"user_id": "athlete-1", "reason_code": "team_join_rejected", "created_at": now}
            for _ in range(5)
        ]
        limited = young.post("/teams/join", json=_join_body("ABCD2345"))
        if limited.status_code != 429 or limited.json().get("reason_code") != "team_join_limited":
            raise AssertionError(limited.text)
        if any(op[0] == "rpc" for op in directory.client.ops):
            raise AssertionError(directory.client.ops)

        directory.tables["team_join_attempts"] = [
            {"user_id": "athlete-1", "reason_code": "team_join_expired", "created_at": now}
        ]
        directory.client.join_result = None
        directory.client.ops.clear()
        expired = young.post("/teams/join", json=_join_body("ABCD2345"))
        if expired.status_code != 410 or expired.json().get("reason_code") != "team_join_expired":
            raise AssertionError(expired.text)
        if not any(op[0] == "rpc" and op[1] == "join_team" and op[2].get("p_adult") is True for op in directory.client.ops):
            raise AssertionError(directory.client.ops)
        if not any(op[0] == "rpc" and op[3] == "token-ada" for op in directory.client.ops):
            raise AssertionError(directory.client.ops)

        directory.tables["team_join_attempts"] = [
            {"user_id": "athlete-1", "reason_code": "team_join_rejected", "created_at": now}
        ]
        missed = young.post("/teams/join", json=_join_body("ABCD2345"))
        if missed.status_code != 400 or missed.json().get("reason_code") != "team_join_rejected":
            raise AssertionError(missed.text)

        directory.tables["team_members"] = [
            {
                "team_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
                "athlete_id": "athlete-1",
                "status": "active",
                "share": {"plan": True, "results": True, "health": False},
            }
        ]
        directory.client.ops.clear()
        second = young.post("/teams/join", json=_join_body("ABCD2345"))
        if second.status_code != 409 or second.json().get("reason_code") != "team_already_member":
            raise AssertionError(second.text)
        if any(op[0] == "rpc" for op in directory.client.ops):
            raise AssertionError(directory.client.ops)

        directory.client.ops.clear()
        turned = young.patch("/teams/mine/share", json={"health": True})
        if turned.status_code != 200 or turned.json().get("share", {}).get("health") is not True:
            raise AssertionError(turned.text)
        updates = [op for op in directory.client.ops if op[1] == "update"]
        if len(updates) != 1 or updates[0][2].get("share", {}).get("health") is not True:
            raise AssertionError(updates)
        before = len(updates)
        blocked = young.patch("/teams/mine/share", json={"plan": False})
        if blocked.status_code != 422 or blocked.json().get("reason_code") != "team_plan_required":
            raise AssertionError(blocked.text)
        if len([op for op in directory.client.ops if op[1] == "update"]) != before:
            raise AssertionError("plan off updated the membership")
        if directory.tables["team_members"][0]["share"]["plan"] is not True:
            raise AssertionError(directory.tables["team_members"])
