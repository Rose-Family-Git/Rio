# test_coach_view.py — coach roster, rules marks, and the Strava gate.

"""No network. Fixture tokens are synthetic. No athlete, no health measurement.
"""

from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.coach_view import ALLOWED_KEYS, STRAVA_NOTE, project_athlete, project_roster, verdict
from api.errors import ApiError
from api.insight_flow import reject_score
from api.main import create_app
from api.team_store import CONSENT_VERSION
from ui.cloud_store import MemoryDirectory
from ui.result import day_targets

ORIGIN = "http://localhost:3000"
PASSWORD = "correct-horse"
REP = "se_400_r90_x6"
GOAL = 115.0
TODAY = date(2026, 12, 5)

SNAPSHOT = (
    "actual",
    "anchor_on",
    "area_id",
    "athlete_id",
    "athletes",
    "block_id",
    "check_in_on",
    "cleared",
    "date",
    "display_name",
    "distance_m",
    "done_on",
    "elapsed_seconds",
    "event_on",
    "events",
    "exercise_id",
    "exercises",
    "flags",
    "health",
    "heart_rate",
    "high_bpm",
    "high_percent",
    "id",
    "injury_areas",
    "injury_completions",
    "is_main",
    "key",
    "kind",
    "level",
    "locked_on",
    "low_bpm",
    "low_percent",
    "mark",
    "max_hr",
    "missed_hard",
    "name",
    "no_monitor",
    "no_runs_7d",
    "numbers",
    "ontology_version",
    "placed_on",
    "plan",
    "reason_code",
    "reason_codes",
    "region",
    "reps",
    "resting_hr",
    "results",
    "runs",
    "sessions",
    "severity",
    "share",
    "sore_spots",
    "started_on",
    "status",
    "strava_note",
    "target",
    "target_outcome",
    "team_id",
    "template_id",
    "week",
    "week_marks",
    "weekday",
    "workouts",
    "zone",
    "zones",
)

BANNED_KEYS = (
    "score",
    "probability",
    "readiness",
    "readiness_score",
    "strava_id",
    "polyline",
    "summary_polyline",
    "laps",
    "average_hr",
    "pace",
    "pace_s_per_km",
    "gps",
    "latlng",
    "streams",
    "map",
    "email",
    "token",
)


def _strava_pair() -> list[dict]:
    rows = []
    for suffix, name in (("91001", "FixtureAlpha"), ("91002", "FixtureBravo")):
        rows.append(
            {
                "id": f"strava-{suffix}",
                "strava_id": int(suffix),
                "name": f"{name}{suffix}",
                "sport_type": "Run",
                "distance": int(suffix + "01"),
                "distance_m": int(suffix + "01"),
                "pace_s_per_km": int(suffix + "02"),
                "average_hr": int(suffix + "03"),
                "heart_rate": int(suffix + "03"),
                "max_hr": int(suffix + "04"),
                "laps": [
                    {
                        "distance": int(suffix + "05"),
                        "moving_time": int(suffix + "06"),
                        "elapsed_time": int(suffix + "06"),
                        "average_heartrate": int(suffix + "03"),
                    }
                ],
                "polyline": f"poly{suffix}encoded",
                "map": {"summary_polyline": f"poly{suffix}encoded"},
                "gps": [[1, 2]],
                "source": "strava",
            }
        )
    return rows


def _needles() -> tuple[str, ...]:
    found = []
    for row in _strava_pair():
        found.append(str(row["id"]))
        found.append(str(row["strava_id"]))
        found.append(str(row["name"]))
        found.append(str(row["distance_m"]))
        found.append(str(row["pace_s_per_km"]))
        found.append(str(row["average_hr"]))
        found.append(str(row["polyline"]))
        found.append(str(row["laps"][0]["moving_time"]))
    return tuple(found)


def _keys(value: object) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            found.add(str(key))
            found |= _keys(item)
    elif isinstance(value, list):
        for item in value:
            found |= _keys(item)
    return found


def _share(**overrides) -> dict:
    share = {"plan": True, "results": True, "health": False}
    share.update(overrides)
    return share


def _session(day: str, template: str = REP, week: int = 1, weekday: str = "Tuesday") -> dict:
    return {
        "date": day,
        "day_of_week": weekday,
        "week_number": week,
        "template_id": template,
        "reason_codes": ["phase_1"],
        "target_outcome": "Hit the rep.",
    }


@contextmanager
def _teams_on():
    previous = os.environ.get("RIO_FEATURE_TEAMS")
    os.environ["RIO_FEATURE_TEAMS"] = "true"
    os.environ.pop("RIO_FEATURE_TEAMS_USERS", None)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("RIO_FEATURE_TEAMS", None)
        else:
            os.environ["RIO_FEATURE_TEAMS"] = previous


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


def _join(directory: MemoryDirectory, email: str, name: str, code: str) -> TestClient:
    client = _sign_in(directory, email, name)
    joined = client.post(
        "/teams/join",
        json={
            "code": code,
            "adult": True,
            "consent_version": CONSENT_VERSION,
            "share": _share(),
        },
    )
    if joined.status_code != 200:
        raise AssertionError(joined.text)
    return client


def _leak_source(day: str) -> dict:
    poisoned = dict(_strava_pair()[0])
    poisoned["template_id"] = REP
    poisoned["mark"] = "smashing"
    poisoned["numbers"] = [1]
    poisoned["text"] = "1"
    return {
        "athlete_id": "athlete-1",
        "display_name": "Ada",
        "share": _share(),
        "goal_time": "1:55.0",
        "ontology_version": "rio/v0.3",
        "sessions": [_session(day), _session("2026-11-20", week=2)],
        "actuals": {
            day: {"text": "57.5", "numbers": [57.5], "mark": "on_track", "template_id": REP},
            "2026-11-20": poisoned,
        },
        "marks": {"1": "on_track", "2": "smashing"},
        "manual_activities": [
            {
                "id": "rio-run-1",
                "date": day,
                "distance_m": 5000,
                "elapsed_seconds": 1800,
                "source": "rio",
                "reason_code": "activity_manual_run",
                "ontology_version": "rio/v0.3",
                "laps": [{"elapsed_seconds": 300}],
                "pace_s_per_km": 360,
                "average_hr": 40,
            },
            _strava_pair()[1],
        ],
        "bike_sessions": [{"strava_id": 91001, "distance_m": 9100101, "average_hr": 9100103}],
        "probability": 0.5,
        "score": 9,
    }


def _payloads() -> list[dict]:
    target = GOAL / 800 * 400
    slow = str(target * 1.031)
    day = "2026-12-01"
    full = {
        "athlete_id": "athlete-1",
        "display_name": "Ada",
        "share": _share(health=True),
        "goal_time": "1:55.0",
        "ontology_version": "rio/v0.3",
        "sessions": [_session(day)],
        "actuals": {day: {"text": slow, "numbers": [float(slow)], "mark": "on_track", "template_id": REP}},
        "marks": {"1": "not_hitting"},
        "manual_activities": [
            {
                "date": "2026-11-30",
                "distance_m": 5000,
                "elapsed_seconds": 1800,
                "source": "rio",
                "reason_code": "activity_manual_run",
                "ontology_version": "rio/v0.3",
            }
        ],
        "health": {
            "heart_rate": {
                "no_monitor": True,
                "resting_hr": None,
                "max_hr": None,
                "zones": [
                    {
                        "zone": 1,
                        "key": "recovery",
                        "name": "Recovery",
                        "low_percent": 50,
                        "high_percent": 60,
                        "low_bpm": 1,
                        "high_bpm": 2,
                    }
                ],
            },
            "injury_areas": [{"area_id": "area-1", "anchor_on": "2026-11-01", "level": 0}],
            "injury_completions": [{"done_on": "2026-11-02", "block_id": "block-1"}],
            "sore_spots": [
                {
                    "region": "region-1",
                    "severity": "n",
                    "started_on": "2026-11-01",
                    "check_in_on": "2026-11-15",
                    "cleared": False,
                }
            ],
        },
        "exercises": [
            {
                "id": "ex-1",
                "placed_on": day,
                "exercise_id": "squat",
                "reason_code": "coach_exercise_placed",
                "ontology_version": "rio/v0.3",
            }
        ],
        "events": [
            {
                "id": "ev-1",
                "event_on": "2026-12-20",
                "kind": "race",
                "name": "Club race",
                "is_main": True,
                "status": "pending",
                "reason_code": "coach_main_race_proposed",
                "ontology_version": "rio/v0.3",
            }
        ],
        "workouts": [
            {
                "id": "wk-1",
                "locked_on": day,
                "template_id": REP,
                "reason_code": "coach_session_locked",
                "ontology_version": "rio/v0.3",
            }
        ],
    }
    detail = project_athlete(full, team_id="team-1", today=TODAY)
    hidden = project_athlete(
        {"athlete_id": "athlete-2", "display_name": "Bea", "share": _share(results=False, health=False), "health": full["health"]},
        team_id="team-1",
        today=TODAY,
    )
    board = project_roster("team-1", [full, {"athlete_id": "athlete-2", "display_name": "Bea", "share": _share()}], today=TODAY)
    empty = project_roster("team-1", [], today=TODAY)
    return [detail, hidden, board, empty]


def test_coach_read_runs_sql_leaves_strava_columns_out() -> None:
    text = (ROOT / "supabase" / "migrations" / "033_coach_read_runs.sql").read_text(encoding="utf-8")
    lowered = text.lower()
    for required in (
        "function public.coach_read_runs",
        "coach_can_read",
        "activity_manual_run",
        "security definer",
        "revoke all on function public.coach_read_runs(uuid) from anon",
        "source = 'rio'",
    ):
        if required not in text and required not in lowered:
            raise AssertionError(required)
    for banned in (
        "'polyline'",
        "'average_hr'",
        "'pace_s_per_km'",
        "'laps'",
        "'strava_id'",
        "'activity_id'",
        "probability",
        "readiness",
    ):
        if banned in lowered:
            raise AssertionError(banned)
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if any(name.startswith("004_") for name in names) or "033_coach_read_runs.sql" not in names:
        raise AssertionError(names)


def test_module_does_not_call_a_model_or_the_service_role() -> None:
    view = (ROOT / "api" / "coach_view.py").read_text(encoding="utf-8")
    routes = (ROOT / "api" / "team_routes.py").read_text(encoding="utf-8")
    for banned in ("service_role", "service_key", "openai", "anthropic", "engines.explain"):
        if banned in view or banned in routes:
            raise AssertionError(banned)


def test_verdicts_at_the_three_percent_line_and_just_outside() -> None:
    """The 3.0 percent line stays on track. 3.1 percent leaves the band."""
    shown = day_targets(REP, GOAL, goal_mark="1:55.0")
    if not shown:
        raise AssertionError("family target missing")
    target = shown[0]
    band = 3 / 100
    just = band + 1 / 1000
    cases = (
        (str(target * (1 + band)), "on_track"),
        (str(target * (1 - band)), "on_track"),
        (str(target * (1 + just)), "not_hitting"),
        (str(target * (1 - just)), "smashing"),
        ("412m", "on_track"),
        ("388m", "on_track"),
        ("412.4m", "smashing"),
        ("387.6m", "not_hitting"),
    )
    for text, mark in cases:
        found = verdict(REP, text, GOAL)
        if found != mark:
            raise AssertionError(f"{text} -> {found}, expected {mark}")
        detail = project_athlete(
            {
                "athlete_id": "athlete-1",
                "display_name": "Ada",
                "share": _share(),
                "goal_time": "1:55.0",
                "sessions": [_session("2026-12-01")],
                "actuals": {"2026-12-01": {"text": text, "numbers": [1], "mark": "smashing", "template_id": REP}},
            },
            team_id="team-1",
            today=TODAY,
        )
        reps = detail["reps"]
        if len(reps) != 1 or reps[0]["mark"] != mark:
            raise AssertionError((text, reps))
        if reps[0]["reason_code"] not in (
            "grade_on_shown_target",
            "grade_short_of_shown_target",
            "grade_past_shown_target",
        ):
            raise AssertionError(reps[0])
        reject_score(detail)


def test_allowed_key_snapshot_covers_every_coach_payload() -> None:
    if tuple(sorted(ALLOWED_KEYS)) != SNAPSHOT:
        raise AssertionError(tuple(sorted(ALLOWED_KEYS)))
    found: set[str] = set()
    for payload in _payloads():
        reject_score(payload)
        found |= _keys(payload)
    if found != set(SNAPSHOT):
        raise AssertionError((sorted(found - set(SNAPSHOT)), sorted(set(SNAPSHOT) - found)))
    overlap = found & set(BANNED_KEYS)
    if overlap:
        raise AssertionError(overlap)


def test_two_strava_activities_do_not_leak() -> None:
    day = "2026-12-01"
    detail = project_athlete(_leak_source(day), team_id="team-1", today=TODAY)
    board = project_roster("team-1", [_leak_source(day)], today=TODAY)
    for payload in (detail, board):
        reject_score(payload)
        blob = json.dumps(payload)
        for needle in _needles():
            if needle in blob:
                raise AssertionError(needle)
        extra = _keys(payload) & set(BANNED_KEYS)
        if extra:
            raise AssertionError(extra)
        if payload["strava_note"] != STRAVA_NOTE:
            raise AssertionError(payload["strava_note"])
        if "activity_strava_excluded" not in payload["reason_codes"]:
            raise AssertionError(payload["reason_codes"])
    if detail["reps"][0]["mark"] != "on_track":
        raise AssertionError(detail["reps"])
    if detail["runs"] != [
        {
            "date": day,
            "distance_m": 5000,
            "elapsed_seconds": 1800,
            "reason_code": "activity_manual_run",
            "ontology_version": "rio/v0.3",
        }
    ]:
        raise AssertionError(detail["runs"])
    if detail["week_marks"] != [{"week": "1", "mark": "on_track"}]:
        raise AssertionError(detail["week_marks"])
    if "health" in detail or "heart_rate" in detail:
        raise AssertionError("health was not opted in")


def test_reject_score_passes_on_coach_payloads() -> None:
    for payload in _payloads():
        reject_score(payload)
    try:
        reject_score({"mark": "on_track", "probability": 0.2})
    except ApiError as exc:
        if exc.status != 400:
            raise AssertionError(exc.status)
    else:
        raise AssertionError("reject_score accepted probability")
    try:
        reject_score({"readiness": 1})
    except ApiError as exc:
        if exc.status != 400:
            raise AssertionError(exc.status)
    else:
        raise AssertionError("reject_score accepted readiness")


def test_flags_and_roster_order() -> None:
    """Flagged first, then Not hitting, then name. Windows are 7 days."""
    hard = "2026-12-01"
    older = "2026-11-24"
    inside = "2026-11-29"
    outside = "2026-11-28"
    ann = {
        "athlete_id": "ann",
        "display_name": "Ann",
        "share": _share(),
        "goal_time": "1:55.0",
        "sessions": [_session(hard), _session(older, week=2)],
        "actuals": {
            hard: {"template_id": REP, "missed": True, "numbers": [], "text": ""},
            older: {"text": "64", "numbers": [64], "mark": "not_hitting", "template_id": REP},
        },
    }
    cara = {"athlete_id": "cara", "display_name": "Cara", "share": _share(), "goal_time": "1:55.0"}
    bea = {
        "athlete_id": "bea",
        "display_name": "Bea",
        "share": _share(),
        "goal_time": "1:55.0",
        "sessions": [_session(TODAY.isoformat(), weekday="Saturday")],
        "actuals": {TODAY.isoformat(): {"text": "64", "numbers": [64], "mark": "not_hitting", "template_id": REP}},
        "manual_activities": [
            {
                "date": inside,
                "distance_m": 3000,
                "elapsed_seconds": 1200,
                "source": "rio",
                "reason_code": "activity_manual_run",
                "ontology_version": "rio/v0.3",
            }
        ],
    }
    ada = {
        "athlete_id": "ada",
        "display_name": "Ada",
        "share": _share(),
        "goal_time": "1:55.0",
        "sessions": [_session(TODAY.isoformat(), weekday="Saturday")],
        "actuals": {TODAY.isoformat(): {"text": "57.5", "numbers": [57.5], "mark": "on_track", "template_id": REP}},
        "manual_activities": [
            {
                "date": outside,
                "distance_m": 3000,
                "elapsed_seconds": 1200,
                "source": "rio",
                "reason_code": "activity_manual_run",
                "ontology_version": "rio/v0.3",
            },
            {
                "date": TODAY.isoformat(),
                "distance_m": 4000,
                "elapsed_seconds": 1500,
                "source": "rio",
                "reason_code": "activity_manual_run",
                "ontology_version": "rio/v0.3",
            },
        ],
    }
    ann_detail = project_athlete(ann, team_id="team-1", today=TODAY)
    cara_detail = project_athlete(cara, team_id="team-1", today=TODAY)
    bea_detail = project_athlete(bea, team_id="team-1", today=TODAY)
    ada_detail = project_athlete(ada, team_id="team-1", today=TODAY)
    if ann_detail["flags"] != {"missed_hard": True, "no_runs_7d": True}:
        raise AssertionError(ann_detail["flags"])
    if ann_detail["mark"] != "not_hitting":
        raise AssertionError(ann_detail["mark"])
    if cara_detail["flags"] != {"missed_hard": False, "no_runs_7d": True}:
        raise AssertionError(cara_detail["flags"])
    if bea_detail["flags"] != {"missed_hard": False, "no_runs_7d": False} or bea_detail["mark"] != "not_hitting":
        raise AssertionError((bea_detail["flags"], bea_detail["mark"]))
    if ada_detail["flags"]["no_runs_7d"] is not False or ada_detail["mark"] != "on_track":
        raise AssertionError((ada_detail["flags"], ada_detail["mark"]))
    only_old = project_athlete(
        {
            "athlete_id": "old",
            "display_name": "Old",
            "share": _share(),
            "manual_activities": [
                {
                    "date": outside,
                    "distance_m": 1000,
                    "elapsed_seconds": 400,
                    "source": "rio",
                    "reason_code": "activity_manual_run",
                    "ontology_version": "rio/v0.3",
                }
            ],
        },
        team_id="team-1",
        today=TODAY,
    )
    if only_old["flags"]["no_runs_7d"] is not True:
        raise AssertionError("a run seven days ago cleared no_runs_7d")
    strava_only = project_athlete(
        {
            "athlete_id": "strava-runner",
            "display_name": "Run",
            "share": _share(),
            "sessions": [_session(hard)],
            "manual_activities": [_strava_pair()[0]],
        },
        team_id="team-1",
        today=TODAY,
    )
    if strava_only["flags"] != {"missed_hard": True, "no_runs_7d": True}:
        raise AssertionError(strava_only["flags"])
    if strava_only["runs"] != []:
        raise AssertionError(strava_only["runs"])
    board = project_roster("team-1", [ada, bea, cara, ann], today=TODAY)
    names = [row["display_name"] for row in board["athletes"]]
    if names != ["Ann", "Cara", "Bea", "Ada"]:
        raise AssertionError(names)
    if board["strava_note"] != STRAVA_NOTE:
        raise AssertionError(board["strava_note"])
    hidden = project_athlete({**ann, "share": _share(results=False)}, team_id="team-1", today=TODAY)
    if hidden["flags"] != {"missed_hard": False, "no_runs_7d": False} or "reps" in hidden:
        raise AssertionError(hidden)
    opted = project_athlete(
        {
            "athlete_id": "health",
            "display_name": "Hal",
            "share": _share(health=True),
            "health": {"heart_rate": {"no_monitor": True}, "injury_areas": [], "sore_spots": [{"note": "secret"}]},
        },
        team_id="team-1",
        today=TODAY,
    )
    if opted["health"]["heart_rate"]["no_monitor"] is not True:
        raise AssertionError(opted["health"])
    if opted["health"]["sore_spots"] != []:
        raise AssertionError(opted["health"])
    closed = project_athlete(
        {"athlete_id": "health", "display_name": "Hal", "share": _share(), "health": {"heart_rate": {"resting_hr": 99}}},
        team_id="team-1",
        today=TODAY,
    )
    if "health" in closed or "resting_hr" in json.dumps(closed):
        raise AssertionError(closed)


def test_route_roster_detail_strava_gate_and_sort() -> None:
    directory = MemoryDirectory()
    with _teams_on():
        coach = _coach(directory)
        opened = coach.post("/teams", json={"adult": True})
        if opened.status_code != 200:
            raise AssertionError(opened.text)
        team_id = opened.json()["team_id"]
        invited = coach.post(f"/teams/{team_id}/invites")
        code = invited.json()["code"]
        today = date.today()
        delta = (today.weekday() - 1) % 7
        if delta == 0:
            delta = 7
        hard = (today - timedelta(days=delta)).isoformat()
        older = (today - timedelta(days=10)).isoformat()
        people = {
            "ann@example.com": ("Ann", _ann_plan(hard, older)),
            "cara@example.com": ("Cara", {}),
            "bea@example.com": ("Bea", _marked_plan(today.isoformat(), "64", "not_hitting")),
            "ada@example.com": ("Ada", _marked_plan(today.isoformat(), "57.5", "on_track")),
        }
        clients = {}
        for email, (name, plan) in people.items():
            clients[email] = _join(directory, email, name, code)
            athlete_id = directory.by_email[email]
            if plan:
                directory.plans[athlete_id] = [plan]
        ada_id = directory.by_email["ada@example.com"]
        coach.app.state.memory_strava.put_activities(ada_id, _strava_pair())
        stored = directory.plans[ada_id][0]
        stored["actuals"]["2020-01-02"] = dict(_strava_pair()[0])
        directory.api_manual = {
            directory.by_email["bea@example.com"]: {
                "activities": [
                    {
                        "date": today.isoformat(),
                        "distance_m": 3000,
                        "elapsed_seconds": 1200,
                        "source": "rio",
                        "reason_code": "activity_manual_run",
                        "ontology_version": "rio/v0.3",
                    }
                ]
            },
            ada_id: {
                "activities": [
                    {
                        "date": today.isoformat(),
                        "distance_m": 4000,
                        "elapsed_seconds": 1500,
                        "source": "rio",
                        "reason_code": "activity_manual_run",
                        "ontology_version": "rio/v0.3",
                        "pace_s_per_km": 375,
                        "average_hr": 40,
                        "laps": [{"elapsed_seconds": 400}],
                    },
                    _strava_pair()[1],
                ]
            },
        }
        closed = clients["ada@example.com"]
        os.environ["RIO_FEATURE_TEAMS"] = "false"
        missing = closed.get(f"/teams/{team_id}/roster")
        if missing.status_code != 404 or missing.json() != {"detail": "Not Found"}:
            raise AssertionError(missing.text)
        os.environ["RIO_FEATURE_TEAMS"] = "true"
        refused = closed.get(f"/teams/{team_id}/roster")
        if refused.status_code != 403 or refused.json().get("reason_code") != "team_role_required":
            raise AssertionError(refused.text)
        board = coach.get(f"/teams/{team_id}/roster")
        if board.status_code != 200 or board.headers.get("cache-control") != "no-store":
            raise AssertionError(board.text)
        body = board.json()
        reject_score(body)
        if body["strava_note"] != STRAVA_NOTE:
            raise AssertionError(body["strava_note"])
        names = [row["display_name"] for row in body["athletes"]]
        if names != ["Ann", "Cara", "Bea", "Ada"]:
            raise AssertionError(names)
        blob = json.dumps(body)
        for needle in _needles():
            if needle in blob:
                raise AssertionError(needle)
        if "ada@example.com" in blob or "heart_rate" in blob:
            raise AssertionError(blob)
        detail = coach.get(f"/teams/{team_id}/athletes/{ada_id}")
        if detail.status_code != 200:
            raise AssertionError(detail.text)
        athlete = detail.json()
        reject_score(athlete)
        shown = json.dumps(athlete)
        for needle in _needles():
            if needle in shown:
                raise AssertionError(needle)
        if athlete["reps"][0]["mark"] != "on_track":
            raise AssertionError(athlete["reps"])
        if athlete["runs"][0]["distance_m"] != 4000 or "pace_s_per_km" in athlete["runs"][0]:
            raise AssertionError(athlete["runs"])
        if "health" in athlete:
            raise AssertionError("health toggle is off")
        turned = clients["cara@example.com"].patch("/teams/mine/share", json={"health": True})
        if turned.status_code != 200:
            raise AssertionError(turned.text)
        cara_id = directory.by_email["cara@example.com"]
        directory.api_heart_rate = {cara_id: {"no_monitor": True, "resting_hr": None, "max_hr": None, "zones": None}}
        opted = coach.get(f"/teams/{team_id}/athletes/{cara_id}")
        if opted.status_code != 200:
            raise AssertionError(opted.text)
        health = opted.json().get("health")
        if not isinstance(health, dict) or health["heart_rate"]["no_monitor"] is not True:
            raise AssertionError(opted.text)
        if health["heart_rate"]["resting_hr"] is not None:
            raise AssertionError(health)
        still = coach.get(f"/teams/{team_id}/athletes/{ada_id}")
        if "health" in still.json() or "injury_areas" in json.dumps(still.json()):
            raise AssertionError(still.text)
        gone = coach.post(f"/teams/{team_id}/athletes/{cara_id}/remove")
        if gone.status_code != 200:
            raise AssertionError(gone.text)
        after = coach.get(f"/teams/{team_id}/roster")
        if "Cara" in [row["display_name"] for row in after.json()["athletes"]]:
            raise AssertionError(after.text)
        if coach.get(f"/teams/{team_id}/athletes/{cara_id}").status_code != 404:
            raise AssertionError("a removed athlete was still readable")


def _ann_plan(hard: str, older: str) -> dict:
    return {
        "goal_time": "1:55.0",
        "current_time": "2:02.9",
        "plan": {
            "ontology_version": "rio/v0.3",
            "sessions": [_session(hard), _session(older, week=2)],
        },
        "actuals": {
            hard: {"template_id": REP, "missed": True, "numbers": [], "text": ""},
            older: {"text": "64", "numbers": [64], "mark": "not_hitting", "template_id": REP},
        },
        "marks": {"2": "not_hitting"},
    }


def _marked_plan(day: str, text: str, mark: str) -> dict:
    weekday = date.fromisoformat(day).strftime("%A")
    return {
        "goal_time": "1:55.0",
        "current_time": "2:02.9",
        "plan": {
            "ontology_version": "rio/v0.3",
            "sessions": [_session(day, weekday=weekday)],
        },
        "actuals": {day: {"text": text, "numbers": [float(text)], "mark": mark, "template_id": REP}},
        "marks": {},
    }


def _family_source(template: str, text: str, day: str = "2026-12-01") -> dict:
    return {
        "athlete_id": "athlete-1",
        "display_name": "Ada",
        "share": _share(),
        "goal_time": "1:55.0",
        "sessions": [_session(day, template=template)],
        "actuals": {day: {"text": text, "numbers": [float(text)], "template_id": template}},
    }


def test_threshold_on_family_target_is_on_track() -> None:
    """Goal 1:55.0, threshold 1000 m at the family line is on track."""
    shown = day_targets("thr_1000_r60_x5", GOAL, goal_mark="1:55.0")
    if not shown:
        raise AssertionError("threshold target missing")
    target = shown[0]
    pace_per_km = target
    if not (185 <= pace_per_km <= 195):
        raise AssertionError(pace_per_km)
    detail = project_athlete(_family_source("thr_1000_r60_x5", str(target)), team_id="team-1", today=TODAY)
    reps = detail["reps"]
    if len(reps) != 1 or reps[0]["mark"] != "on_track":
        raise AssertionError(reps)
    if reps[0]["reason_code"] != "grade_on_shown_target":
        raise AssertionError(reps[0])
    if abs(float(reps[0]["target"]) - target) > 0.05:
        raise AssertionError(reps[0])
    if verdict("thr_1000_r60_x5", str(target), GOAL) != "on_track":
        raise AssertionError("threshold verdict")
    reject_score(detail)


def test_quality_families_use_their_own_targets() -> None:
    """ap, an, and se use family targets. rr_800 stays on 800 pace."""
    cases = (
        ("ap_800_r90_x5", 140.6),
        ("an_400_r45_x6", 61.0),
        ("se_400_r90_x6", 59.2),
        ("rr_800_r0_x1", 115.0),
    )
    for template, expected in cases:
        shown = day_targets(template, GOAL, goal_mark="1:55.0")
        if not shown or abs(shown[0] - expected) > 0.05:
            raise AssertionError((template, shown, expected))
        detail = project_athlete(_family_source(template, str(shown[0])), team_id="team-1", today=TODAY)
        reps = detail["reps"]
        if len(reps) != 1 or reps[0]["mark"] != "on_track":
            raise AssertionError((template, reps))
        if abs(float(reps[0]["target"]) - shown[0]) > 0.05:
            raise AssertionError((template, reps[0], shown[0]))
        reject_score(detail)


def test_reps_stay_inside_the_active_season() -> None:
    detail = project_athlete(
        {
            "athlete_id": "athlete-1",
            "display_name": "Ada",
            "share": _share(),
            "goal_time": "1:55.0",
            "start_date": "2026-11-01",
            "goal_date": "2026-12-20",
            "sessions": [
                _session("2026-05-12", week=1),
                _session("2026-06-09", week=2),
                _session("2026-11-18", week=1),
                _session("2026-12-01", week=2),
            ],
            "actuals": {
                "2026-05-12": {"text": "59.2", "numbers": [59.2], "mark": "on_track", "template_id": REP},
                "2026-06-09": {"text": "59.2", "numbers": [59.2], "mark": "on_track", "template_id": REP},
                "2026-11-18": {"text": "59.2", "numbers": [59.2], "mark": "on_track", "template_id": REP},
                "2026-12-01": {"text": "59.2", "numbers": [59.2], "mark": "on_track", "template_id": REP},
            },
        },
        team_id="team-1",
        today=TODAY,
    )
    dates = [row["date"] for row in detail["reps"]]
    if dates != ["2026-11-18", "2026-12-01"]:
        raise AssertionError(dates)
    reject_score(detail)


def test_stored_reps_show_the_family_target() -> None:
    shown = day_targets(REP, GOAL, goal_mark="1:55.0")
    detail = project_athlete(
        {
            "athlete_id": "athlete-1",
            "display_name": "Ada",
            "share": _share(),
            "goal_time": "1:55.0",
            "sessions": [_session("2026-12-01")],
            "actuals": {
                "2026-12-01": {
                    "text": "done",
                    "numbers": [shown[0]],
                    "mark": "on_track",
                    "template_id": REP,
                }
            },
        },
        team_id="team-1",
        today=TODAY,
    )
    reps = detail["reps"]
    if len(reps) != 1 or reps[0].get("kind") != "stored":
        raise AssertionError(reps)
    if not isinstance(reps[0].get("target"), (int, float)) or reps[0]["target"] <= 0:
        raise AssertionError(reps[0])
    if abs(float(reps[0]["target"]) - shown[0]) > 0.05:
        raise AssertionError((reps[0], shown[0]))
    reject_score(detail)


def test_implausible_rep_time_is_checked_and_does_not_set_the_mark() -> None:
    detail = project_athlete(
        {
            "athlete_id": "athlete-1",
            "display_name": "Ada",
            "share": _share(),
            "goal_time": "1:55.0",
            "sessions": [_session("2026-12-01", template="spd_150_r150_x8")],
            "actuals": {
                "2026-12-01": {
                    "text": "1328",
                    "numbers": [1328],
                    "mark": "not_hitting",
                    "template_id": "spd_150_r150_x8",
                }
            },
        },
        team_id="team-1",
        today=TODAY,
    )
    reps = detail["reps"]
    if len(reps) != 1 or reps[0].get("kind") != "check":
        raise AssertionError(reps)
    if reps[0].get("mark") == "not_hitting":
        raise AssertionError(reps[0])
    if detail.get("mark") == "not_hitting":
        raise AssertionError(detail.get("mark"))
    if reps[0]["numbers"] != [1328]:
        raise AssertionError(reps[0])
    reject_score(detail)
