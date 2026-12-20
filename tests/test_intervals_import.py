# test_intervals_import.py — hub activities become unconfirmed rio rows.

"""No network. Stub hub bodies only. T15 maps, stores, matches, and classifies.

A synced run is not a pace anchor. A closed flag stores nothing.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.intervals_config import CREDENTIAL_NAMES, ENV_FLAG
from api.intervals_import import (
    LOGGER_NAME,
    OPTIONAL_FIELDS,
    VERIFIED_FIELDS,
    import_activities,
    to_row,
)
from engines.activity_source import counts_toward_number
from engines.pace import parse_mark, reference_800
from ui.intervals_store import (
    REASON_CONFIRMED,
    REASON_HUB,
    TABLE_ACTIVITIES,
    activity_counts,
    list_activities,
    put_activities,
)

OWNER = "athlete-1"
TOKEN = "x-access"
NOTE = "stub-note"
MODULE = ROOT / "api" / "intervals_import.py"


class MemoryClient:
    """In-memory stand-in. It does not open a socket."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {TABLE_ACTIVITIES: []}

    def table(self, name: str) -> "_Query":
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

    def delete(self) -> "_Query":
        self.op = "delete"
        return self

    def eq(self, key: str, value: object) -> "_Query":
        self.filters.append((key, value))
        return self

    def execute(self) -> SimpleNamespace:
        rows = self.client.tables.setdefault(self.name, [])
        if self.op == "upsert":
            row = dict(self.payload or {})
            rows[:] = [item for item in rows if not _same(item, row)]
            rows.append(row)
            return SimpleNamespace(data=[dict(row)])
        matched = [item for item in rows if _match(item, self.filters)]
        if self.op == "delete":
            self.client.tables[self.name] = [item for item in rows if not _match(item, self.filters)]
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[dict(item) for item in matched])


def _same(item: dict, row: dict) -> bool:
    return item.get("user_id") == row.get("user_id") and item.get("activity_id") == row.get("activity_id")


def _match(item: dict, filters: list[tuple[str, object]]) -> bool:
    return all(item.get(key) == value for key, value in filters)


def _env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_FLAG, "on")
    for name in CREDENTIAL_NAMES:
        monkeypatch.setenv(name, "x")


def _clear(monkeypatch) -> None:
    monkeypatch.delenv(ENV_FLAG, raising=False)
    for name in CREDENTIAL_NAMES:
        monkeypatch.delenv(name, raising=False)


def _athlete() -> dict:
    return {
        "profile_mark": "2:10.0",
        "goal_time": "1:40.0",
        "goal_mark": "1:40.0",
        "efforts": [
            {
                "on": "2026-05-01",
                "mark": "2:05.0",
                "distance_m": 800,
                "kind": "time_trial",
                "source": "rio",
            }
        ],
    }


def _sessions() -> list[dict]:
    return [
        {"date": "2026-06-02", "template_id": "se_400_r90_x6"},
        {"date": "2026-06-03", "template_id": "aer_8000_r0_x1"},
        {"date": "2026-06-04", "template_id": "rr_800_r0_x1"},
    ]


def _stubs() -> list[dict]:
    return [
        {
            "id": "reps1",
            "start_date_local": "2026-06-02T07:00:00",
            "distance": 5600,
            "moving_time": 2000,
            "elapsed_time": 2100,
            "name": "Reps",
            "type": "Run",
            "average_heartrate": 140,
            "note": NOTE,
            "access_token": TOKEN,
            "icu_intervals": [
                {"type": "WARMUP", "distance": 1600, "elapsed_time": 600},
                {"type": "WORK", "distance": 400, "elapsed_time": 62},
                {"type": "RECOVERY", "distance": 0, "elapsed_time": 90},
                {"type": "WORK", "distance": 400, "elapsed_time": 62},
            ],
        },
        {
            "id": "sync800",
            "start_date_local": "2026-06-02T07:30:00",
            "distance": 800,
            "moving_time": 115,
        },
        {
            "id": "easy1",
            "start_date_local": "2026-06-03T06:00:00",
            "distance": 8000,
            "moving_time": 3600,
        },
        {
            "id": "race1",
            "start_date_local": "2026-06-04T09:00:00",
            "distance": 800,
            "moving_time": 130,
            "type": "Run",
        },
    ]


def _by_id(rows: list[dict]) -> dict[str, dict]:
    return {row["activity_id"]: row for row in rows}


def _no_score(value: object) -> None:
    if isinstance(value, dict):
        for key in value:
            if key in ("score", "probability", "readiness", "readiness_score"):
                raise AssertionError(key)
            _no_score(value[key])
        return
    if isinstance(value, list):
        for item in value:
            _no_score(item)


def _capture():
    found: list[str] = []
    log = logging.getLogger(LOGGER_NAME)
    previous = log.level
    propagate = log.propagate

    class _Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            found.append(record.getMessage())

    handler = _Handler()
    log.setLevel(logging.INFO)
    log.propagate = False
    log.addHandler(handler)
    return log, handler, previous, propagate, found


def _release(log, handler, previous, propagate) -> None:
    log.removeHandler(handler)
    log.setLevel(previous)
    log.propagate = propagate


def _guard_goal():
    real = Path.read_text

    def guarded(self: Path, *args, **kwargs):
        if self.name in {"goal" + ".md", "goal" + ".yml"}:
            raise AssertionError(self.name)
        return real(self, *args, **kwargs)

    Path.read_text = guarded  # type: ignore[method-assign]
    return real


def test_t15_stub_hub_payloads_map_match_and_classify(monkeypatch) -> None:
    """T15. Stub hub bodies map, store, match, and classify. A synced 800 is not the anchor."""
    _env(monkeypatch)
    if VERIFIED_FIELDS != ("id", "start_date_local", "distance", "moving_time"):
        raise AssertionError(VERIFIED_FIELDS)
    for name in ("name", "type", "elapsed_time", "icu_intervals"):
        if name not in OPTIONAL_FIELDS:
            raise AssertionError(name)
    athlete = _athlete()
    efforts = athlete["efforts"]
    before = len(efforts)
    store = MemoryClient()
    payloads = _stubs()
    bare = to_row(payloads[2])
    if bare is None or bare["name"] != "Run" or bare["confirmed"] is not False or bare["splits"] is not None:
        raise AssertionError(bare)
    if set(payloads[1]) != set(VERIFIED_FIELDS):
        raise AssertionError(sorted(payloads[1]))
    log, handler, previous, propagate, lines = _capture()
    real = _guard_goal()
    try:
        done = import_activities(store, OWNER, payloads, sessions=_sessions(), athlete=athlete)
        again = import_activities(store, OWNER, payloads, sessions=_sessions(), athlete=athlete)
    finally:
        Path.read_text = real  # type: ignore[method-assign]
        _release(log, handler, previous, propagate)
    if len(efforts) != before:
        raise AssertionError("a synced run was added to the anchor list")
    if len(done) != 4 or len(again) != 4:
        raise AssertionError((len(done), len(again)))
    rows = _by_id(done)
    stored = _by_id(list_activities(store, OWNER))
    if set(stored) != {"reps1", "sync800", "easy1", "race1"}:
        raise AssertionError(sorted(stored))
    anchor = parse_mark("2:05.0")
    for ident in stored:
        row = rows[ident]
        saved = stored[ident]
        _no_score(row)
        if row["confirmed"] is not False or row["unconfirmed"] is not True:
            raise AssertionError(row)
        if row["reason_code"] != REASON_HUB or row["source"] != "intervals":
            raise AssertionError(row)
        if row["counts"] is not False or row["pace_anchor"] is not False or activity_counts(saved):
            raise AssertionError((row, saved))
        if counts_toward_number(row) or counts_toward_number(saved):
            raise AssertionError((row, saved))
        if saved["confirmed"] is not False or saved["reason_code"] != REASON_HUB:
            raise AssertionError(saved)
        if saved["start_local"] != row["date"]:
            raise AssertionError(saved)
        if row["reference"]["seconds"] != anchor:
            raise AssertionError(row["reference"])
        if "pace_anchor_rio_800" not in row["reference"]["reason_codes"]:
            raise AssertionError(row["reference"])
        if row["classification"]["ontology_version"] != "rio/v0.3":
            raise AssertionError(row["classification"])
            if TOKEN in str(row) or NOTE in str(row) or "1:40" in str(row):
                raise AssertionError(ident)
            if ident == "reps1":
                if row.get("average_hr") != 140 or saved.get("average_hr") != 140:
                    raise AssertionError((row, saved))
            elif "140" in str(row):
                raise AssertionError(ident)
    reps = rows["reps1"]
    if reps["matched"] is not True or reps["template_id"] != "se_400_r90_x6":
        raise AssertionError(reps)
    if reps["classification"]["family"] != "speed_endurance":
        raise AssertionError(reps["classification"])
    if "pace_near_reference_800" not in reps["classification"]["reason_codes"]:
        raise AssertionError(reps["classification"])
    if rows["sync800"]["matched"] is not False or "template_id" in rows["sync800"]:
        raise AssertionError(rows["sync800"])
    if rows["easy1"]["matched"] is not True or rows["easy1"]["template_id"] != "aer_8000_r0_x1":
        raise AssertionError(rows["easy1"])
    if rows["easy1"]["classification"]["family"] != "aerobic":
        raise AssertionError(rows["easy1"]["classification"])
    if rows["easy1"]["name"] != "Run" or stored["easy1"]["splits"] is not None:
        raise AssertionError(stored["easy1"])
    if rows["race1"]["matched"] is not True or rows["race1"]["template_id"] != "rr_800_r0_x1":
        raise AssertionError(rows["race1"])
    if rows["race1"]["counts"] is not False:
        raise AssertionError(rows["race1"])
    roles = [step.get("role") for step in stored["reps1"]["splits"]]
    if roles != ["warmup", "work", "rest", "work"]:
        raise AssertionError(roles)
    offered = {
        "on": rows["sync800"]["date"],
        "seconds": rows["sync800"]["moving_seconds"],
        "distance_m": rows["sync800"]["distance_m"],
        "kind": "time_trial",
        "source": rows["sync800"]["source"],
        "confirmed": rows["sync800"]["confirmed"],
        "reason_code": rows["sync800"]["reason_code"],
    }
    viewed = {
        "profile_mark": athlete["profile_mark"],
        "efforts": list(efforts) + [offered],
    }
    found = reference_800(viewed, rows["sync800"]["date"])
    if found["seconds"] != anchor or "pace_anchor_rio_800" not in found["reason_codes"]:
        raise AssertionError(found)
    if found["seconds"] == 115 or found["seconds"] == parse_mark("1:40.0"):
        raise AssertionError(found)
    for line in lines:
        if not line.startswith("import "):
            raise AssertionError(line)
        ident = line.removeprefix("import ")
        if ident not in stored:
            raise AssertionError(line)
        for banned in (TOKEN, NOTE, "Reps", "8000", "1:40", "average_heartrate"):
            if banned in line:
                raise AssertionError(line)
    if again[0]["confirmed"] is not False:
        raise AssertionError(again[0])


def test_a_ride_a_score_and_a_closed_flag_store_nothing(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    ride = {
        "id": "ride1",
        "type": "Ride",
        "start_date_local": "2026-06-02T08:00:00",
        "distance": 10000,
        "moving_time": 1200,
    }
    scored = {
        "id": "bad1",
        "start_date_local": "2026-06-05T08:00:00",
        "distance": 5000,
        "moving_time": 1800,
        "score": 1,
    }
    if to_row(ride) is not None or to_row(scored) is not None:
        raise AssertionError("a ride or a score mapped")
    if import_activities(store, OWNER, [ride, scored], athlete=_athlete()):
        raise AssertionError("a refused body was stored")
    if list_activities(store, OWNER):
        raise AssertionError("the store changed")
    numbered = to_row(
        {"id": 44, "start_date_local": "2026-06-06T08:00:00", "distance": 1000, "moving_time": 400}
    )
    if numbered is None or numbered["activity_id"] != "44":
        raise AssertionError(numbered)
    floated = to_row(
        {
            "id": "float1",
            "start_date_local": "2026-06-06T08:00:00",
            "distance": 1000,
            "moving_time": 400.5,
        }
    )
    if floated is None or "moving_seconds" in floated:
        raise AssertionError(floated)
    _clear(monkeypatch)
    closed = import_activities(store, OWNER, _stubs(), sessions=_sessions(), athlete=_athlete())
    if closed or list_activities(store, OWNER):
        raise AssertionError(closed)


def test_a_confirmed_row_is_left_as_written(monkeypatch) -> None:
    _env(monkeypatch)
    store = MemoryClient()
    put_activities(
        store,
        OWNER,
        [
            {
                "activity_id": "kept1",
                "name": "Kept",
                "sport_type": "Run",
                "start_local": "2026-06-07",
                "distance_m": 5000,
                "moving_seconds": 1800,
                "confirmed": True,
                "reason_code": REASON_CONFIRMED,
                "ontology_version": "rio/v0.3",
                "splits": None,
            }
        ],
    )
    done = import_activities(
        store,
        OWNER,
        [
            {
                "id": "kept1",
                "start_date_local": "2026-06-07T07:00:00",
                "distance": 9000,
                "moving_time": 3000,
                "name": "Other",
            }
        ],
        athlete=_athlete(),
    )
    saved = list_activities(store, OWNER)
    if len(saved) != 1 or saved[0]["distance_m"] != 5000 or saved[0]["name"] != "Kept":
        raise AssertionError(saved)
    if saved[0]["confirmed"] is not True or activity_counts(saved[0]) is not True:
        raise AssertionError(saved)
    if len(done) != 1 or done[0]["distance_m"] != 5000 or done[0]["pace_anchor"] is not False:
        raise AssertionError(done)


def test_the_module_does_not_fetch_or_read_strava() -> None:
    source = MODULE.read_text(encoding="utf-8")
    for banned in (
        "server_tokens",
        "apply_activity_marks",
        "auto_adapt",
        "urllib",
        "requests",
        "httpx",
        "goal" + ".md",
        "ui.strava",
        "api.strava",
        "services.activity_pull",
    ):
        if banned in source:
            raise AssertionError(banned)
    if "def to_row(" not in source or "reference_800(" not in source:
        raise AssertionError("the mapper or the reference 800 is missing")
