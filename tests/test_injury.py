# test_injury.py — rebuilding areas stay on the signed-in athlete.

"""No network. No production Supabase. Today follows the Settings time zone.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from api.main import create_app
from engines.injury import AREAS, BLOCKS, level_due, level_index, level_name
from ui.cloud_store import MemoryDirectory
from ui.settings import local_today

ORIGIN = "http://localhost:3000"


def _client(directory=None) -> TestClient:
    app = create_app(directory=directory, frontend_origin=ORIGIN, load_env=False)
    return TestClient(app, base_url="https://testserver")


def _sign_up(directory: MemoryDirectory, email: str = "ada@example.com") -> TestClient:
    directory.sign_up(email, "correct-horse", "Ada")
    client = _client(directory)
    response = client.post("/auth/sign-in", json={"email": email, "password": "correct-horse"})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return client


def test_level_stays_stored_until_a_check_in_is_due() -> None:
    anchor = date(2026, 11, 1)
    if level_index(0, anchor, date(2026, 11, 14)) != 0 or level_name(0, anchor, date(2026, 11, 14)) != "easy":
        raise AssertionError("day 13 is still easy")
    if level_index(0, anchor, date(2026, 11, 15)) != 0 or level_name(0, anchor, date(2026, 11, 15)) != "easy":
        raise AssertionError("day 14 does not rise on read")
    if level_index(0, anchor, date(2026, 11, 29)) != 0 or level_name(0, anchor, date(2026, 11, 29)) != "easy":
        raise AssertionError("day 28 does not jump to hard")
    if level_due(0, anchor, date(2026, 11, 14)) or not level_due(0, anchor, date(2026, 11, 15)):
        raise AssertionError("the check-in opens on day 14")
    if level_due(0, anchor, date(2026, 11, 29)) is not True:
        raise AssertionError("day 28 is due for one step, not two")
    if level_index(2, anchor, date(2026, 12, 31)) != 2 or level_due(2, anchor, date(2026, 12, 31)):
        raise AssertionError("hard stays hard")
    if level_index(1, date(2026, 12, 1), date(2026, 11, 1)) != 1 or level_due(1, date(2026, 12, 1), date(2026, 11, 1)):
        raise AssertionError("a future anchor does not move")
    try:
        level_index(True, anchor, date(2026, 11, 15))
    except ValueError:
        pass
    else:
        raise AssertionError("a boolean is not a level")


def test_migration_017_scopes_injury_rows_to_auth_uid() -> None:
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    numbers = [int(name.split("_", 1)[0]) for name in names]
    if numbers != sorted(numbers) or len(numbers) != len(set(numbers)):
        raise AssertionError(names)
    if 17 not in numbers:
        raise AssertionError(names)
    sql = (ROOT / "supabase" / "migrations" / "017_injury_prevention.sql").read_text(encoding="utf-8").lower()
    if "information_schema.statistics" in sql:
        raise AssertionError("verification must not use information_schema.statistics")
    for table in ("injury_areas", "injury_completions"):
        if f"create table if not exists public.{table}" not in sql:
            raise AssertionError(table)
        if f"alter table public.{table} enable row level security" not in sql:
            raise AssertionError(table)
        if f"revoke all on table public.{table} from anon" not in sql:
            raise AssertionError(table)
    if sql.count("auth.uid() = user_id") < 4:
        raise AssertionError("both tables need using and with check on auth.uid()")
    if "level between 0 and 2" not in sql:
        raise AssertionError("level is not limited")
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "017_injury_prevention.sql" not in readme:
        raise AssertionError("the migration note is missing")
    if "bone-stress" not in AREAS or "general" in AREAS:
        raise AssertionError(AREAS)
    if "plyo" not in BLOCKS or "general" not in BLOCKS:
        raise AssertionError(BLOCKS)


def test_select_step_back_and_done_stay_on_one_athlete() -> None:
    directory = MemoryDirectory()
    ada = _sign_up(directory)
    opened = ada.get("/injury")
    if opened.status_code != 200 or opened.json()["areas"] != [] or opened.json()["completions"] != []:
        raise AssertionError(opened.text)
    saved = ada.post("/injury/areas", json={"area_id": "achilles"})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    area = saved.json()["areas"][0]
    if area["area_id"] != "achilles" or area["level"] != 0 or area["level_name"] != "easy":
        raise AssertionError(area)
    if area["level_now"] != 0 or area["reason_codes"] != []:
        raise AssertionError(area)
    again = ada.post("/injury/areas", json={"area_id": "achilles"})
    if again.status_code != 200 or again.json()["areas"] != saved.json()["areas"]:
        raise AssertionError(again.text)
    early = ada.post("/injury/areas/achilles/step-back")
    if early.status_code != 400:
        raise AssertionError(early.text)
    refused = ada.post("/injury/areas", json={"area_id": "toes"})
    if refused.status_code != 400:
        raise AssertionError(refused.text)
    done = ada.post("/injury/completions", json={"block_id": "general", "done": True})
    if done.status_code != 200 or done.json()["completions"] != [{"date": opened.json()["today"], "block_id": "general"}]:
        raise AssertionError(done.text)
    still = ada.post("/injury/completions", json={"block_id": "general", "done": True})
    if still.json()["completions"] != done.json()["completions"]:
        raise AssertionError(still.text)
    cleared = ada.post("/injury/completions", json={"block_id": "general", "done": False})
    if cleared.json()["completions"] != []:
        raise AssertionError(cleared.text)
    today = opened.json()["today"]
    counted = ada.get(f"/injury/summary?start={today}&end={today}")
    if counted.status_code != 200 or counted.json() != {"tracked": True, "done": 0, "label": "Injury prevention"}:
        raise AssertionError(counted.text)
    plyo = ada.post("/injury/completions", json={"block_id": "plyo", "done": True})
    if plyo.status_code != 200 or plyo.json()["completions"] != [{"date": today, "block_id": "plyo"}]:
        raise AssertionError(plyo.text)
    unknown = ada.post("/injury/completions", json={"block_id": "not-a-block", "done": True})
    if unknown.status_code != 400:
        raise AssertionError(unknown.text)
    bob = _sign_up(directory, "bob@example.com")
    theirs = bob.get("/injury")
    if theirs.status_code != 200 or theirs.json()["areas"] != []:
        raise AssertionError(theirs.text)
    removed = ada.delete("/injury/areas/achilles")
    if removed.status_code != 200 or removed.json()["areas"] != []:
        raise AssertionError(removed.text)


def _rewrite(directory: MemoryDirectory, area_id: str, level: int, anchor: str) -> None:
    bag = getattr(directory, "api_injury", None)
    if not isinstance(bag, dict):
        raise AssertionError("no injury bag")
    found = False
    for state in bag.values():
        for row in state.get("areas") or []:
            if isinstance(row, dict) and row.get("area_id") == area_id:
                row["level"] = level
                row["anchor_on"] = anchor
                found = True
    if not found:
        raise AssertionError(area_id)


def _area(body: dict, area_id: str) -> dict:
    for row in body.get("areas") or []:
        if row.get("area_id") == area_id:
            return row
    raise AssertionError(body)


def _no_score(value: object) -> None:
    banned = {"score", "probability", "readiness", "readiness_score"}
    if isinstance(value, dict):
        hit = banned & set(value)
        if hit:
            raise AssertionError(sorted(hit))
        for item in value.values():
            _no_score(item)
    elif isinstance(value, list):
        for item in value:
            _no_score(item)


def test_a_level_rises_only_after_the_runner_checks_in() -> None:
    directory = MemoryDirectory()
    ada = _sign_up(directory)
    token = next(iter(directory.sessions))
    directory.save_timezone(token, "America/Los_Angeles")
    today = local_today("America/Los_Angeles")
    opened = ada.get("/injury")
    if opened.status_code != 200 or opened.json()["today"] != today.isoformat():
        raise AssertionError(opened.text)
    saved = ada.post("/injury/areas", json={"area_id": "achilles"})
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    early = ada.post("/injury/areas/achilles/check-in")
    if early.status_code != 400:
        raise AssertionError(early.text)
    stayed = _area(ada.get("/injury").json(), "achilles")
    if stayed["level"] != 0 or stayed["anchor_on"] != today.isoformat() or stayed["reason_codes"] != []:
        raise AssertionError(stayed)

    _rewrite(directory, "achilles", 0, (today - timedelta(days=13)).isoformat())
    day13 = _area(ada.get("/injury").json(), "achilles")
    if day13["level"] != 0 or day13["level_name"] != "easy" or day13["reason_codes"] != []:
        raise AssertionError(day13)
    refused = ada.post("/injury/areas/achilles/check-in")
    if refused.status_code != 400:
        raise AssertionError(refused.text)
    if _area(ada.get("/injury").json(), "achilles")["anchor_on"] != day13["anchor_on"]:
        raise AssertionError("an early check-in changed the anchor")

    _rewrite(directory, "achilles", 0, (today - timedelta(days=28)).isoformat())
    due = _area(ada.get("/injury").json(), "achilles")
    if due["level"] != 0 or due["level_now"] != 0 or due["level_name"] != "easy":
        raise AssertionError(due)
    if due["reason_codes"] != ["injury_level_waiting"]:
        raise AssertionError(due)
    _no_score(due)

    raised = ada.post("/injury/areas/achilles/check-in")
    if raised.status_code != 200:
        raise AssertionError(raised.text)
    medium = _area(raised.json(), "achilles")
    if medium["level"] != 1 or medium["level_now"] != 1 or medium["level_name"] != "medium":
        raise AssertionError(medium)
    if medium["anchor_on"] != today.isoformat() or medium["reason_codes"] != ["injury_level_check_in"]:
        raise AssertionError(medium)
    _no_score(raised.json())
    again = ada.post("/injury/areas/achilles/check-in")
    if again.status_code != 400:
        raise AssertionError(again.text)
    held = _area(ada.get("/injury").json(), "achilles")
    if held["level"] != 1 or held["reason_codes"] != []:
        raise AssertionError(held)

    _rewrite(directory, "achilles", 1, (today - timedelta(days=20)).isoformat())
    waiting = _area(ada.get("/injury").json(), "achilles")
    if waiting["level"] != 1 or waiting["level_name"] != "medium" or waiting["reason_codes"] != ["injury_level_waiting"]:
        raise AssertionError(waiting)
    backed = ada.post("/injury/areas/achilles/step-back")
    if backed.status_code != 200:
        raise AssertionError(backed.text)
    easy = _area(backed.json(), "achilles")
    if easy["level"] != 0 or easy["level_name"] != "easy" or easy["anchor_on"] != today.isoformat():
        raise AssertionError(easy)
    if easy["reason_codes"] != ["injury_step_back"]:
        raise AssertionError(easy)

    _rewrite(directory, "achilles", 2, (today - timedelta(days=14)).isoformat())
    hard = _area(ada.get("/injury").json(), "achilles")
    if hard["level_name"] != "hard" or hard["reason_codes"] != []:
        raise AssertionError(hard)
    topped = ada.post("/injury/areas/achilles/check-in")
    if topped.status_code != 400:
        raise AssertionError(topped.text)
    if _area(ada.get("/injury").json(), "achilles")["level"] != 2:
        raise AssertionError("hard moved")

    missing = ada.post("/injury/areas/soleus/check-in")
    if missing.status_code != 404:
        raise AssertionError(missing.text)
    unknown = ada.post("/injury/areas/toes/check-in")
    if unknown.status_code != 400:
        raise AssertionError(unknown.text)

    spot = ada.post("/stretch/spots", json={"region": "calves", "severity": "mild"})
    if spot.status_code != 200 or spot.json()["spots"][0]["cleared"] is not False:
        raise AssertionError(spot.text)
    sore = ada.post("/stretch/spots/calves/check-in", json={"still": True})
    if sore.status_code != 200 or sore.json()["spots"][0]["cleared"] is not False:
        raise AssertionError(sore.text)
    if _area(ada.get("/injury").json(), "achilles")["level"] != 2:
        raise AssertionError("a sore-spot check-in moved an injury level")
    _rewrite(directory, "achilles", 0, (today - timedelta(days=14)).isoformat())
    moved = ada.post("/injury/areas/achilles/check-in")
    if moved.status_code != 200 or _area(moved.json(), "achilles")["level"] != 1:
        raise AssertionError(moved.text)
    spots = ada.get("/stretch")
    calf = spots.json()["spots"][0]
    if spots.status_code != 200 or calf["region"] != "calves" or calf["cleared"] is not False:
        raise AssertionError(spots.text)

    bob = _sign_up(directory, "bob@example.com")
    theirs = bob.post("/injury/areas/achilles/check-in")
    if theirs.status_code != 404:
        raise AssertionError(theirs.text)
    if _area(ada.get("/injury").json(), "achilles")["level"] != 1:
        raise AssertionError("another athlete changed the level")
