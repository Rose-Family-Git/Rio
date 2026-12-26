# test_intervals_dedupe.py — T7 dedupe and T8 Strava-only warning.

"""No network. Stub rows only.

T7 hides a matching Strava copy and labels a typed row You + Garmin.
T8 adds the plain warning when a hub row is a Strava stub.
A confirmed row is never hidden. A synced run is not the pace anchor.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.activity_dedupe import dedupe_rows, present_activities, same_run, you_plus
from api.errors import ApiError
from api.intervals_backfill import store_hub_activity
from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG
from api.intervals_flow import read_status
from api.intervals_import import import_activities
from api.intervals_notice import STRAVA_ONLY_WARNING, attach_notice
from api.intervals_season import season_pair
from engines.activity_source import counts_toward_number
from engines.pace import reference_800
from ui.activity_board import build_cards
from ui.intervals_permission import INTERVALS_SCOPE
from ui.intervals_store import (
    ENV_TOKEN_KEY,
    PREFS_KEYS,
    TABLE_ACTIVITIES,
    TABLE_CONNECTIONS,
    activity_counts,
    list_activities,
    put_activities,
    put_connection,
)

OWNER = "athlete-1"
TOKEN = "x"
DAY = "2026-06-02T07:00:00"
MODULE_WEB = ROOT / "web" / "lib" / "intervals-status.ts"


class MemoryClient:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {TABLE_ACTIVITIES: [], TABLE_CONNECTIONS: []}

    def table(self, name: str):
        return _Query(self, name)


class _Query:
    def __init__(self, client: MemoryClient, name: str) -> None:
        self.client = client
        self.name = name
        self.op = "select"
        self.payload: dict | None = None
        self.filters: list[tuple[str, object]] = []

    def select(self, _columns: str) -> "_Query":
        self.op = "select"
        return self

    def upsert(self, row: dict, **_kwargs) -> "_Query":
        self.op = "upsert"
        self.payload = row
        return self

    def eq(self, key: str, value: object) -> "_Query":
        self.filters.append((key, value))
        return self

    def execute(self) -> SimpleNamespace:
        rows = self.client.tables.setdefault(self.name, [])
        if self.op == "upsert":
            row = dict(self.payload or {})
            rows[:] = [
                item
                for item in rows
                if not (
                    item.get("user_id") == row.get("user_id")
                    and item.get("activity_id", item.get("user_id")) == row.get("activity_id", row.get("user_id"))
                    and item.get("activity_id") == row.get("activity_id")
                )
            ]
            if "activity_id" in row:
                rows[:] = [
                    item
                    for item in rows
                    if not (item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id"))
                ]
            elif self.name == TABLE_CONNECTIONS:
                rows[:] = [item for item in rows if item.get("user_id") != row.get("user_id")]
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = [item for item in rows if all(item.get(key) == value for key, value in self.filters)]
        return SimpleNamespace(data=[dict(item) for item in matched])


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "on")
    monkeypatch.setenv(ENV_TOKEN_KEY, "x")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")


def _clear(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    monkeypatch.delenv(ENV_TOKEN_KEY, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)


def _connect(store: MemoryClient) -> None:
    put_connection(store, OWNER, access_token="x-access", athlete_id="icu-1", scope=INTERVALS_SCOPE)


def _run(ident: str, **extra) -> dict:
    row = {
        "id": ident,
        "date": "2026-06-02",
        "name": "Easy",
        "distance_m": 5000,
        "work_m": 5000,
        "moving_seconds": 1800,
        "elapsed_seconds": 1900,
        "start": DAY,
    }
    row.update(extra)
    return row


def _hub(**extra) -> dict:
    row = {
        "activity_id": "hub-1",
        "name": "Easy",
        "start_local": "2026-06-02",
        "started_at": DAY,
        "distance_m": 5000,
        "moving_seconds": 1800,
        "elapsed_seconds": 1900,
        "confirmed": False,
        "reason_code": "activity_intervals_hub",
        "source": "intervals",
        "strava_stub": False,
        "hub_source": "GARMIN_CONNECT",
    }
    row.update(extra)
    return row


def _by_id(rows: list) -> dict:
    return {row.get("id"): row for row in rows}


def test_t7_dedupe_hides_strava_copies_and_labels_a_typed_row() -> None:
    """T7. A matching Strava copy is hidden, not deleted. A typed row reads You + Garmin."""
    if not same_run(_run("a", start="2026-06-02T07:00:00"), _run("b", start="2026-06-02T07:01:00")):
        raise AssertionError("60 seconds should match")
    if same_run(_run("a", start="2026-06-02T07:00:00"), _run("b", start="2026-06-02T07:01:01")):
        raise AssertionError("61 seconds matched")
    if same_run(_run("a", distance_m=5000, work_m=5000), _run("b", distance_m=5051, work_m=5051)):
        raise AssertionError("distance outside 1 percent matched")
    if not same_run(_run("a", distance_m=5000, work_m=5000), _run("b", distance_m=5050, work_m=5050)):
        raise AssertionError("distance inside 1 percent did not match")
    if same_run(_run("a", moving_seconds=1800), _run("b", moving_seconds=1837)):
        raise AssertionError("duration outside 2 percent matched")
    if same_run(_run("a", start="2026-06-02"), _run("b", start="2026-06-02")):
        raise AssertionError("a date with no clock matched")

    original = [
        _run("strava-1", source="strava"),
        _run("rio-1", source="rio", reason_codes=["activity_manual_run"]),
        _run("strava-kept", source="strava", confirmed=True, reason_code="activity_runner_confirmed"),
    ]
    hub = _hub(device_name="Garmin Forerunner 265")
    merged = dedupe_rows(original, [hub])
    found = _by_id(merged)
    if "strava-1" not in found or found["strava-1"].get("hidden") is not True:
        raise AssertionError(found.get("strava-1"))
    if original[0].get("hidden") is True:
        raise AssertionError("the stored Strava row was changed")
    if found["rio-1"].get("source_label") != "You + Garmin Forerunner 265":
        raise AssertionError(found["rio-1"].get("source_label"))
    if found["rio-1"].get("hidden") is True:
        raise AssertionError("a typed row was hidden")
    if "intervals-hub-1" in found:
        raise AssertionError("the unconfirmed hub copy of a typed row stayed visible")
    if found["strava-kept"].get("hidden") is True:
        raise AssertionError("a confirmed row was hidden")
    if you_plus(_hub()) != "You + Garmin":
        raise AssertionError(you_plus(_hub()))
    if you_plus(_hub(device_name="", hub_source="COROS")) != "You + Coros":
        raise AssertionError(you_plus(_hub(device_name="", hub_source="COROS")))

    confirmed_hub = _hub(confirmed=True, reason_code="activity_runner_confirmed", device_name="")
    both = dedupe_rows([_run("rio-2", source="rio")], [confirmed_hub])
    ids = [row.get("id") for row in both]
    if "rio-2" not in ids or "intervals-hub-1" not in ids:
        raise AssertionError(ids)
    if any(row.get("hidden") is True for row in both):
        raise AssertionError("a confirmed hub row was hidden")

    stub = _hub(activity_id="stub-1", strava_stub=True, hub_source="STRAVA", device_name="")
    quiet = dedupe_rows([_run("strava-2", source="strava")], [stub])
    if quiet[0].get("hidden") is True or len(quiet) != 1:
        raise AssertionError(quiet)

    cards = build_cards(
        [],
        merged,
        [],
        current="2:10.0",
        goal="2:00.0",
        start=date(2026, 6, 1),
        goal_day=date(2026, 8, 1),
    )
    card_ids = [card["id"] for card in cards]
    if "strava-1" in card_ids:
        raise AssertionError(card_ids)
    labeled = next(card for card in cards if card["id"] == "rio-1")
    if labeled.get("source_label") != "You + Garmin Forerunner 265":
        raise AssertionError(labeled)
    if any(card.get("source_label") == "You + Garmin Forerunner 265" and card["id"] != "rio-1" for card in cards):
        raise AssertionError(cards)


def test_t8_strava_only_warning(monkeypatch) -> None:
    """T8. A Strava stub on a connected account adds the plain warning. A closed flag does not."""
    _env(monkeypatch)
    web = MODULE_WEB.read_text(encoding="utf-8")
    if STRAVA_ONLY_WARNING not in web:
        raise AssertionError("the panel sentence drifted")
    store = MemoryClient()
    _connect(store)
    quiet = read_status(store, OWNER)
    if tuple(quiet) != PREFS_KEYS or "warning" in quiet or STRAVA_ONLY_WARNING in str(quiet):
        raise AssertionError(quiet)
    garmin = {
        "id": "watch-1",
        "type": "Run",
        "source": "GARMIN_CONNECT",
        "strava_id": "99",
        "device_name": "Garmin Forerunner 265",
        "start_date_local": DAY,
        "distance": 5000,
        "moving_time": 1800,
    }
    if not store_hub_activity(store, OWNER, garmin):
        raise AssertionError("the watch file was not stored")
    watch = list_activities(store, OWNER)[0]
    if watch.get("strava_stub") is True or watch["confirmed"] is not False or activity_counts(watch):
        raise AssertionError(watch)
    if watch.get("pace_anchor") is True:
        raise AssertionError(watch)
    still = read_status(store, OWNER)
    if tuple(still) != PREFS_KEYS:
        raise AssertionError(still)
    stub = {
        "id": "stub-1",
        "type": "Run",
        "source": "STRAVA",
        "start_date_local": "2026-06-03T08:00:00",
        "distance": 4000,
        "moving_time": 1500,
        "note": "do-not-keep",
        "access_token": "x-access",
    }
    if not store_hub_activity(store, OWNER, stub):
        raise AssertionError("the stub was not stored")
    rows = {row["activity_id"]: row for row in list_activities(store, OWNER)}
    if rows["stub-1"].get("strava_stub") is not True or rows["stub-1"]["confirmed"] is not False:
        raise AssertionError(rows["stub-1"])
    if activity_counts(rows["stub-1"]) or counts_toward_number(rows["stub-1"]):
        raise AssertionError("a stub counted")
    if "do-not-keep" in str(rows["stub-1"]) or "x-access" in str(rows["stub-1"]):
        raise AssertionError("a stub stored a note or a token")
    noted = read_status(store, OWNER)
    if noted.get("strava_only") is not True or noted.get("warning") != STRAVA_ONLY_WARNING:
        raise AssertionError(noted)
    if noted["connected"] is not True or "x-access" in str(noted):
        raise AssertionError(noted)
    for banned in ("score", "probability", "readiness"):
        if banned in str(noted):
            raise AssertionError(banned)
    disconnected = attach_notice(store, OWNER, {"connected": False, "athlete_id": "", "scope": "", "status": "disconnected"})
    if "warning" in disconnected or disconnected.get("strava_only") is True:
        raise AssertionError(disconnected)
    _clear(monkeypatch)
    try:
        read_status(store, OWNER)
    except ApiError as exc:
        if exc.status != 404 or exc.message != "Not Found" or STRAVA_ONLY_WARNING in str(exc):
            raise AssertionError((exc.status, exc.message))
    else:
        raise AssertionError("a closed flag returned status")


def test_import_uses_the_open_season_and_a_synced_run_is_not_the_anchor(monkeypatch) -> None:
    """Backfill and the webhook call this store. The season's 800 stays the anchor."""
    _env(monkeypatch)
    store = MemoryClient()
    efforts = [{"on": "2026-05-01", "mark": "2:05.0", "distance_m": 800, "kind": "time_trial", "source": "rio"}]
    directory = SimpleNamespace(
        plans={
            OWNER: [
                {
                    "user_id": OWNER,
                    "goal_date": "2026-12-01",
                    "current_time": "2:10.0",
                    "goal_time": "1:40.0",
                    "plan": {"sessions": [{"date": "2026-06-02", "template_id": "aer_8000_r0_x1"}]},
                    "actuals": {},
                }
            ]
        }
    )
    sessions, athlete = season_pair(directory, store, OWNER, date(2026, 6, 2))
    if athlete is None or athlete.get("profile_mark") != "2:10.0" or "goal_time" in athlete:
        raise AssertionError(athlete)
    if athlete.get("goal_mark") != "1:40.0" or athlete.get("goal_date") != "2026-12-01":
        raise AssertionError(athlete)
    if not sessions or sessions[0]["template_id"] != "aer_8000_r0_x1":
        raise AssertionError(sessions)
    before = list(efforts)
    body = {
        "id": "sync800",
        "type": "Run",
        "source": "GARMIN_CONNECT",
        "start_date_local": DAY,
        "distance": 800,
        "moving_time": 115,
    }
    done = import_activities(store, OWNER, [body], sessions=sessions, athlete={"profile_mark": "2:10.0", "efforts": efforts})
    if efforts != before:
        raise AssertionError("a synced run was added to the anchor list")
    if not done or done[0]["pace_anchor"] is not False or done[0]["confirmed"] is not False:
        raise AssertionError(done)
    if done[0].get("matched") is not True or done[0].get("template_id") != "aer_8000_r0_x1":
        raise AssertionError(done[0])
    viewed = {"profile_mark": "2:10.0", "efforts": list(efforts) + [{"on": done[0]["date"], "seconds": 115, "distance_m": 800, "kind": "time_trial", "source": "intervals", "confirmed": False}]}
    found = reference_800(viewed, done[0]["date"])
    if found["seconds"] == 115:
        raise AssertionError(found)
    app = SimpleNamespace(state=SimpleNamespace(intervals_client=store))
    put_activities(
        store,
        OWNER,
        [
            {
                "activity_id": "hub-9",
                "name": "Easy",
                "start_local": "2026-06-02",
                "started_at": DAY,
                "distance_m": 5000,
                "moving_seconds": 1800,
                "confirmed": False,
                "reason_code": "activity_intervals_hub",
                "hub_source": "GARMIN_CONNECT",
                "strava_stub": False,
            }
        ],
    )
    shown = present_activities(app, OWNER, [_run("strava-9", source="strava")])
    hidden = [row for row in shown if row.get("id") == "strava-9"]
    if not hidden or hidden[0].get("hidden") is not True:
        raise AssertionError(shown)
    _clear(monkeypatch)
    unchanged = [_run("strava-9", source="strava")]
    if present_activities(app, OWNER, unchanged) is not unchanged:
        raise AssertionError("a closed flag rewrote the list")


def test_migration_050_is_service_role_only() -> None:
    sql = (ROOT / "supabase" / "migrations" / "050_intervals_dedupe.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "add column if not exists started_at",
        "add column if not exists device_name",
        "add column if not exists hub_source",
        "add column if not exists strava_stub",
        "enable row level security",
        "revoke all on table public.intervals_activities from public",
        "revoke all on table public.intervals_activities from anon",
        "revoke all on table public.intervals_activities from authenticated",
        "grant all on table public.intervals_activities to service_role",
        "046, 047, and 049 stay reserved",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    if "insert into" in lowered or "update public.team_notices" in lowered:
        raise AssertionError("050 writes a row")
    rest = lowered.split("does not update team_notices", 1)[-1]
    if "team_notices" in rest:
        raise AssertionError("team_notices")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "050_intervals_dedupe.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if not names[-1].startswith("059_"):
        raise AssertionError(names[-1])
