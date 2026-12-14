# test_weekly_digest.py — opted-in weekly facts, same week, same message.

from __future__ import annotations

import json
import sys
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.season import sequence
from ui.progress import week_sunday

import scripts.weekly_digest as digest

START = date(2026, 4, 19)
GOAL = date(2027, 3, 19)
RUNNER = "11111111-1111-4111-8111-111111111111"
ATHLETE = "22222222-2222-4222-8222-222222222222"
ORIGIN = "http://localhost:3000"
MIGRATION = ROOT / "supabase" / "migrations" / "042_weekly_digest_sends.sql"


def _plan() -> dict:
    return sequence("2:02.9", START, "1:55.0", GOAL)


def _sunday() -> date:
    return week_sunday(START, 1)


def _today() -> date:
    """The Sunday after week 1. Week 1 is finished. Week 2 is not open yet."""
    return _sunday() + timedelta(days=7)


def _easy_day(plan: dict) -> dict:
    sunday = _sunday()
    end = sunday + timedelta(days=6)
    for session in plan["sessions"]:
        if session.get("week_number") != 1:
            continue
        day = date.fromisoformat(session["date"])
        if not sunday <= day <= end:
            continue
        template = str(session.get("template_id") or "")
        codes = session.get("reason_codes") or []
        if template.startswith("aer_") and "weekly_aerobic_long_run" not in codes:
            return session
    raise AssertionError("week 1 has no easy day")


def _bundle(
    plan: dict,
    *,
    user_id: str = RUNNER,
    email: str = "runner@example.com",
    weekly: bool = True,
    actuals: dict | None = None,
    activities: list | None = None,
    bikes: list | None = None,
    sent: list | None = None,
) -> dict:
    return {
        "user_id": user_id,
        "email": email,
        "weekly_email": weekly,
        "current_time": "2:02.9",
        "start_date": plan["start_date"],
        "goal_time": "1:55.0",
        "goal_date": plan["goal_date"],
        "plan": plan,
        "actuals": actuals or {},
        "activities": activities or [],
        "bikes": bikes or [],
        "sent_weeks": list(sent or []),
    }


def _ready_plan() -> tuple[dict, dict]:
    plan = _plan()
    sunday = _sunday()
    easy = _easy_day(plan)
    tuesday = next(
        session
        for session in plan["sessions"]
        if session.get("week_number") == 1 and session.get("day_of_week") == "Tuesday"
    )
    saturday = next(
        session
        for session in plan["sessions"]
        if session.get("week_number") == 1 and session.get("day_of_week") == "Saturday"
    )
    plan["rio_picks"] = {
        tuesday["date"]: {
            "template_id": tuesday["template_id"],
            "reason_codes": ["coach_session_locked"],
            "target_outcome": "Hit: the stored workout",
        }
    }
    plan["coach_race_dates"] = [saturday["date"]]
    actuals = {
        easy["date"]: {
            "template_id": easy["template_id"],
            "completed": True,
            "source": "rio",
            "numbers": [],
        }
    }
    return plan, actuals


def _planned(bundle: dict, **extras) -> dict:
    payload = dict(
        today=_today(),
        enabled=True,
        send_day="Sunday",
        origin=ORIGIN,
        mail_ready=True,
    )
    payload.update(extras)
    return digest.plan_weekly([bundle], **payload)


def _one(plan: dict) -> dict:
    mails = plan["mails"]
    if len(mails) != 1:
        raise AssertionError(plan)
    return mails[0]


def _banned(text: str) -> None:
    lowered = text.lower()
    for word in ("score", "probability", "readiness", "grade"):
        if word in lowered:
            raise AssertionError(word)


def test_flag_off_is_the_default_and_sends_nothing(monkeypatch) -> None:
    monkeypatch.delenv("RIO_WEEKLY_DIGEST", raising=False)
    monkeypatch.delenv("RIO_WEEKLY_DIGEST_DAY", raising=False)
    if digest.digest_enabled() is not False:
        raise AssertionError("unset flag is on")
    if digest.digest_send_day() != "Sunday":
        raise AssertionError(digest.digest_send_day())
    plan, actuals = _ready_plan()
    closed = digest.plan_weekly(
        [_bundle(plan, actuals=actuals)],
        today=_today(),
        enabled=digest.digest_enabled(),
        send_day=digest.digest_send_day(),
        origin=ORIGIN,
        mail_ready=True,
    )
    if closed["reason_code"] != digest.WEEKLY_OFF or closed["mails"]:
        raise AssertionError(closed)


def test_an_unknown_send_day_stays_sunday_and_a_named_day_matches() -> None:
    if digest.digest_send_day({"RIO_WEEKLY_DIGEST_DAY": "Funday"}) != "Sunday":
        raise AssertionError("an unknown day did not stay Sunday")
    if digest.digest_send_day({"RIO_WEEKLY_DIGEST_DAY": "monday"}) != "Monday":
        raise AssertionError("Monday was not accepted")
    monday = date(2026, 4, 20)
    early = digest.plan_weekly(
        [],
        today=monday,
        enabled=True,
        send_day="Sunday",
        origin=ORIGIN,
        mail_ready=True,
    )
    if early["reason_code"] != digest.WEEKLY_WRONG_DAY:
        raise AssertionError(early)
    opened = digest.plan_weekly(
        [],
        today=monday,
        enabled=True,
        send_day="Monday",
        origin=ORIGIN,
        mail_ready=True,
    )
    if opened["reason_code"] != digest.WEEKLY_QUIET or opened["mails"]:
        raise AssertionError(opened)


def test_main_off_does_not_open_the_network(monkeypatch) -> None:
    monkeypatch.delenv("RIO_WEEKLY_DIGEST", raising=False)

    def boom(*_args, **_kwargs):
        raise AssertionError("the job called the network while the flag was off")

    monkeypatch.setattr(digest.urllib.request, "urlopen", boom)
    if digest.main([]) != 0:
        raise AssertionError("off job did not exit 0")


def test_only_the_send_day_and_only_opted_in_accounts() -> None:
    plan, actuals = _ready_plan()
    monday = digest.plan_weekly(
        [_bundle(plan, actuals=actuals)],
        today=_today(),
        enabled=True,
        send_day="Monday",
        origin=ORIGIN,
        mail_ready=True,
    )
    if monday["reason_code"] != digest.WEEKLY_WRONG_DAY or monday["mails"]:
        raise AssertionError(monday)
    opted_out = _planned(_bundle(plan, actuals=actuals, weekly=False))
    if opted_out["reason_code"] != digest.WEEKLY_QUIET or opted_out["mails"]:
        raise AssertionError(opted_out)
    athlete = deepcopy(plan)
    athlete["coach_race_dates"] = ["2099-12-12"]
    mixed = digest.plan_weekly(
        [
            _bundle(plan, actuals=actuals),
            _bundle(
                athlete,
                user_id=ATHLETE,
                email="athlete@example.com",
                weekly=False,
            ),
        ],
        today=_today(),
        enabled=True,
        send_day="Sunday",
        origin=ORIGIN,
        mail_ready=True,
    )
    mail = _one(mixed)
    if mail["user_id"] != RUNNER or "2099-12-12" in mail["html"] or "athlete@example.com" in mail["html"]:
        raise AssertionError("another account was included")


def test_same_week_is_the_same_message_and_strava_changes_nothing(monkeypatch) -> None:
    monkeypatch.setenv("RIO_WEEKLY_EMAIL_SECRET", "test-weekly-secret")
    plan, actuals = _ready_plan()
    first = _planned(_bundle(plan, actuals=actuals))
    second = _planned(_bundle(deepcopy(plan), actuals=deepcopy(actuals)))
    left = _one(first)
    right = _one(second)
    if left["html"] != right["html"] or left["text"] != right["text"] or left["subject"] != right["subject"]:
        raise AssertionError("the same week changed the message")
    if "easy days done" not in left["html"].lower():
        raise AssertionError(left["text"])
    sunday = _sunday()
    tuesday = sunday + timedelta(days=2)
    saturday = sunday + timedelta(days=6)
    if f"Tuesday {tuesday.isoformat()} is a coach pick." not in left["text"]:
        raise AssertionError(left["text"])
    if f"Saturday {saturday.isoformat()} is a race day." not in left["text"]:
        raise AssertionError(left["text"])
    _banned(left["html"])
    _banned(left["text"])
    _banned(left["subject"])
    if "score" in left or "probability" in left or "readiness" in left or "grade" in left:
        raise AssertionError(sorted(left))
    if "/unsubscribe?u=" not in left["html"] or "Turn it off." not in left["html"]:
        raise AssertionError("the opt-out line is missing")
    if "{{" in left["html"]:
        raise AssertionError("a template token was left in the message")
    if ATHLETE in left["html"] or "athlete@example.com" in left["html"]:
        raise AssertionError("another athlete was named")
    dirty_actuals = dict(actuals)
    dirty_actuals[tuesday.isoformat()] = {
        "template_id": "se_400_r90_x6",
        "numbers": [1],
        "mark": "smashing",
        "unconfirmed": True,
        "source": "strava",
    }
    dirty = _one(
        _planned(
            _bundle(
                plan,
                actuals=dirty_actuals,
                activities=[
                    {
                        "id": "strava-9",
                        "source": "strava",
                        "date": tuesday.isoformat(),
                        "matched": True,
                        "reps": [1],
                        "work_m": 50000,
                    }
                ],
                bikes=[{"date": tuesday.isoformat(), "minutes": 40, "strava_id": "strava-9"}],
            )
        )
    )
    if dirty["html"] != left["html"] or dirty["text"] != left["text"]:
        raise AssertionError("a Strava row changed a line")


def test_a_second_run_in_the_same_week_is_quiet() -> None:
    plan, actuals = _ready_plan()
    sent = _planned(_bundle(plan, actuals=actuals))
    week_key = _one(sent)["week_key"]
    again = _planned(_bundle(plan, actuals=actuals, sent=[week_key]))
    if again["reason_code"] != digest.WEEKLY_QUIET or again["mails"]:
        raise AssertionError(again)


def test_missing_key_builds_the_message_and_does_not_post() -> None:
    plan, actuals = _ready_plan()
    waiting = _planned(_bundle(plan, actuals=actuals), mail_ready=False)
    if waiting["reason_code"] != digest.WEEKLY_UNCONFIGURED or not waiting["mails"]:
        raise AssertionError(waiting)

    def boom(*_args, **_kwargs):
        raise AssertionError("Resend was called without a key")

    if digest.deliver(waiting, key="", opener=boom, record=boom) != digest.WEEKLY_UNCONFIGURED:
        raise AssertionError("an empty key still delivered")


def test_send_uses_the_fake_opener_and_records_the_week(monkeypatch) -> None:
    monkeypatch.setenv("RIO_WEEKLY_EMAIL_SECRET", "test-weekly-secret")
    plan, actuals = _ready_plan()
    ready = _planned(_bundle(plan, actuals=actuals))
    captured = []
    recorded = []

    class _Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def opener(request, timeout=20):
        del timeout
        captured.append(request)
        return _Response()

    code = digest.deliver(
        ready,
        key="test-weekly-digest-key",
        opener=opener,
        record=lambda user_id, week_key: recorded.append((user_id, week_key)),
    )
    if code != digest.WEEKLY_SENT or len(captured) != 1 or recorded != [(RUNNER, _one(ready)["week_key"])]:
        raise AssertionError((code, recorded))
    request = captured[0]
    if request.full_url != digest.SEND_URL:
        raise AssertionError(request.full_url)
    if request.get_header("Authorization") != "Bearer test-weekly-digest-key":
        raise AssertionError("the key was not only a header")
    body = json.loads(request.data.decode("utf-8"))
    if body["to"] != ["runner@example.com"] or "html" not in body or "text" not in body:
        raise AssertionError(sorted(body))
    if "user_id" in body or "week_key" in body:
        raise AssertionError("the post carried the ledger")
    if "easy days done" not in body["html"].lower():
        raise AssertionError(body["text"])
    if "runner@example.com" in body["html"] or "runner@example.com" in body["text"]:
        raise AssertionError("the address was copied into the message")
    _banned(body["html"])
    _banned(body["text"])


def test_opt_out_without_a_secret_points_at_settings(monkeypatch) -> None:
    monkeypatch.delenv("RIO_WEEKLY_EMAIL_SECRET", raising=False)
    plan, actuals = _ready_plan()
    mail = _one(_planned(_bundle(plan, actuals=actuals)))
    if "Turn it off in Settings." not in mail["text"] or "/unsubscribe?" in mail["html"]:
        raise AssertionError(mail["text"])


def test_assemble_keeps_each_account_on_its_own_rows() -> None:
    bundles = digest.assemble(
        [
            {"id": RUNNER, "email": "runner@example.com", "weekly_email": True},
            {"id": ATHLETE, "email": "athlete@example.com", "weekly_email": False},
            {"id": "33333333-3333-4333-8333-333333333333", "email": "coach@example.com", "weekly_email": True},
        ],
        [
            {
                "user_id": RUNNER,
                "updated_at": "2026-04-01T00:00:00+00:00",
                "start_date": "2026-04-19",
                "goal_date": "2027-03-19",
                "current_time": "2:02.9",
                "goal_time": "1:55.0",
                "plan": {"start_date": "2026-04-19", "sessions": []},
                "actuals": {},
            },
            {
                "user_id": ATHLETE,
                "updated_at": "2026-05-01T00:00:00+00:00",
                "start_date": "2099-01-04",
                "goal_date": "2099-06-01",
                "current_time": "2:10.0",
                "goal_time": "2:00.0",
                "plan": {"start_date": "2099-01-04", "marker": "athlete-only"},
                "actuals": {"2099-01-05": {"template_id": "aer_5000_r0_x1"}},
            },
            {
                "user_id": "33333333-3333-4333-8333-333333333333",
                "updated_at": "2026-04-02T00:00:00+00:00",
                "start_date": "2026-06-07",
                "goal_date": "2026-12-01",
                "current_time": "2:05.0",
                "goal_time": "1:59.0",
                "plan": {"start_date": "2026-06-07"},
                "actuals": {},
            },
        ],
        [
            {"user_id": RUNNER, "activity_id": "run-1", "start_local": "2026-04-20T09:00:00", "laps": []},
            {"user_id": ATHLETE, "activity_id": "run-9", "start_local": "2099-01-05T09:00:00", "laps": [40]},
        ],
        [
            {"user_id": RUNNER, "done_on": "2026-04-20", "strava_id": None},
            {"user_id": ATHLETE, "done_on": "2099-01-05", "strava_id": "strava-9"},
        ],
        [
            {"user_id": RUNNER, "week_key": "2026-04-19:1"},
            {"user_id": ATHLETE, "week_key": "2099-01-04:1"},
        ],
    )
    ids = [item["user_id"] for item in bundles]
    if ids != [RUNNER, "33333333-3333-4333-8333-333333333333"]:
        raise AssertionError(ids)
    runner = bundles[0]
    if runner["sent_weeks"] != ["2026-04-19:1"]:
        raise AssertionError(runner["sent_weeks"])
    if any(row.get("id") == "run-9" for row in runner["activities"]):
        raise AssertionError(runner["activities"])
    if runner["plan"].get("marker") == "athlete-only" or "2099-01-04" in str(runner["plan"]):
        raise AssertionError("an athlete plan was attached to someone else")
    blob = str(bundles)
    if "athlete-only" in blob or "2099-01-05" in blob:
        raise AssertionError("an opted-out athlete was included")


def test_load_reads_opted_in_rows_and_not_strava_or_teams() -> None:
    class _Query:
        def __init__(self, client: "_Client", name: str) -> None:
            self.client = client
            self.name = name

        def select(self, _columns: str) -> "_Query":
            return self

        def eq(self, _key: str, _value: object) -> "_Query":
            return self

        def order(self, *_args, **_kwargs) -> "_Query":
            return self

        def limit(self, _count: int) -> "_Query":
            return self

        def range(self, _start: int, _end: int) -> "_Query":
            return self

        def execute(self) -> SimpleNamespace:
            self.client.calls.append(self.name)
            if self.name == "profiles":
                return SimpleNamespace(
                    data=[{"id": RUNNER, "email": "runner@example.com", "weekly_email": True}]
                )
            return SimpleNamespace(data=[])

    class _Client:
        def __init__(self) -> None:
            self.calls = []

        def table(self, name: str) -> _Query:
            return _Query(self, name)

    client = _Client()
    bundles = digest.load_bundles(client)
    if [item["user_id"] for item in bundles] != [RUNNER]:
        raise AssertionError(bundles)
    if "strava_activities" in client.calls or "team_members" in client.calls:
        raise AssertionError(client.calls)
    for name in ("profiles", "plans", "manual_activities", "bike_sessions", "weekly_digest_sends"):
        if name not in client.calls:
            raise AssertionError(client.calls)
    source = (ROOT / "scripts" / "weekly_digest.py").read_text(encoding="utf-8")
    if "strava_activities" in source or "team_members" in source:
        raise AssertionError("the job names another athlete's table")
    for banned in ("openai", "anthropic"):
        if banned in source:
            raise AssertionError(banned)


def test_migration_and_docs_keep_the_job_off() -> None:
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    for needle in (
        "create table if not exists public.weekly_digest_sends",
        "enable row level security",
        "revoke all on table public.weekly_digest_sends from anon",
        "revoke all on table public.weekly_digest_sends from authenticated",
        "grant all on table public.weekly_digest_sends to service_role",
        "primary key (user_id, week_key)",
    ):
        if needle not in sql:
            raise AssertionError(needle)
    if "insert into" in sql or "team_notices" in sql.split("does not update team_notices")[-1]:
        raise AssertionError("042 writes a row or updates team_notices")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "042_weekly_digest_sends.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("the migration note is missing")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in ("RIO_WEEKLY_DIGEST=", "RIO_WEEKLY_DIGEST_DAY=", "RIO_WEEKLY_DIGEST_KEY="):
        if name not in example:
            raise AssertionError(name)
    template = (ROOT / "docs" / "email" / "weekly.html").read_text(encoding="utf-8")
    for token in (
        "{{WEEK_TITLE}}",
        "{{WEEK_DATES}}",
        "{{WENT_WELL_BLOCK}}",
        "{{TO_WATCH_BLOCK}}",
        "{{COACH_PICKS_BLOCK}}",
        "{{RACE_DAYS_BLOCK}}",
        "{{UNSUBSCRIBE_BLOCK}}",
    ):
        if token not in template:
            raise AssertionError(token)
    cron = (ROOT / "docs" / "email" / "weekly-cron.md").read_text(encoding="utf-8")
    if "not in `render.yaml`" not in cron or "disabled" not in cron.lower():
        raise AssertionError("the cron snippet is not marked disabled")
    blueprint = (ROOT / "render.yaml").read_text(encoding="utf-8")
    if "weekly_digest" in blueprint or "rio-weekly-digest" in blueprint:
        raise AssertionError("render.yaml gained a weekly cron")
    source = (ROOT / "api" / "insight_flow.py").read_text(encoding="utf-8")
    if "def reject_score(" not in source:
        raise AssertionError("reject_score was removed")
