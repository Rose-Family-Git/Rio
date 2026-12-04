# test_manual.py — rio-owned manual runs. Delete and re-log; plain validation copy.

"""No network. No production Supabase. No athlete personal data in fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from api.manual_store import WRITE_LIMIT
from ui.cloud_store import MemoryDirectory

ORIGIN = "http://localhost:3000"


def _sign_up(directory: MemoryDirectory, email: str = "ada@example.com") -> TestClient:
    directory.sign_up(email, "correct-horse", "Ada")
    client = TestClient(
        create_app(directory=directory, frontend_origin=ORIGIN, load_env=False),
        base_url="https://testserver",
    )
    response = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def test_migration_021_scopes_manual_rows_to_auth_uid() -> None:
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(set(numbers)) != len(numbers) or 21 not in numbers or 4 in numbers:
        raise AssertionError(names)
    sql = (ROOT / "supabase" / "migrations" / "021_manual_activities.sql").read_text(encoding="utf-8")
    lower = sql.lower()
    checks = [
        "create table if not exists public.manual_activities" in lower,
        "enable row level security" in lower,
        "revoke all on table public.manual_activities from anon" in lower,
        lower.count("auth.uid() = user_id") >= 2,
        "grant select, insert, delete on table public.manual_activities to authenticated" in lower,
        "grant select, insert, update, delete on table public.manual_activities to authenticated" not in lower,
        "source text not null default 'rio'" in sql,
        "reason_code text not null default 'activity_manual_run'" in sql,
        "information_schema.statistics" not in lower,
        "021_manual_activities.sql" in (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8"),
        "Run it after 020" in (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8"),
    ]
    if not all(checks):
        raise AssertionError(checks)


def test_log_delete_validation_and_write_limit() -> None:
    directory = MemoryDirectory()
    ada = _sign_up(directory)
    if ada.get("/manual").json()["activities"] != []:
        raise AssertionError(ada.get("/manual").text)
    bad = ada.post("/manual", json={"date": "not-a-day", "distance_m": 5000, "elapsed_seconds": 1500})
    if bad.status_code != 400 or bad.json()["detail"] != "Enter the run date as YYYY-MM-DD.":
        raise AssertionError(bad.text)
    ride = ada.post(
        "/manual", json={"date": "2026-11-11", "distance_m": 5000, "elapsed_seconds": 1500, "sport_type": "Ride"}
    )
    if ride.status_code != 400 or ride.json()["detail"] != "Only a run can be logged by hand.":
        raise AssertionError(ride.text)
    saved = ada.post(
        "/manual",
        json={"date": "2026-11-11", "distance_m": 5000, "elapsed_seconds": 1500, "average_hr": 140, "rep_times": [90]},
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    body, row = saved.json(), saved.json()["activities"][0]
    if body["source"] != "rio" or row["reason_code"] != "activity_manual_run" or row["laps"] != [{"elapsed_seconds": 90}]:
        raise AssertionError(body)
    scored = ada.post(
        "/manual", json={"date": "2026-11-12", "distance_m": 5000, "elapsed_seconds": 1500, "probability": 0.9}
    )
    if scored.status_code != 400 or "score" not in scored.json()["detail"].lower():
        raise AssertionError(scored.text)
    if _sign_up(directory, "bob@example.com").get("/manual").json()["activities"] != []:
        raise AssertionError("rows leaked across athletes")
    if ada.delete(f"/manual/{row['id']}").json()["activities"] != []:
        raise AssertionError("delete failed")
    again = ada.post("/manual", json={"date": "2026-11-11", "distance_m": 8000, "elapsed_seconds": 2400})
    if again.status_code != 200 or again.json()["activities"][0]["distance_m"] != 8000:
        raise AssertionError(again.text)
    for index in range(WRITE_LIMIT - 1):
        response = ada.post(
            "/manual", json={"date": "2026-11-11", "distance_m": 1000 + index, "elapsed_seconds": 300 + index}
        )
        if response.status_code != 200:
            raise AssertionError((index, response.text))
    blocked = ada.post("/manual", json={"date": "2026-11-11", "distance_m": 5000, "elapsed_seconds": 1500})
    if blocked.status_code != 429 or "enough runs" not in blocked.json()["detail"].lower():
        raise AssertionError(blocked.text)
