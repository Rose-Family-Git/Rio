# test_drop_strava.py — STR-REMOVE-2. Migration 053 drops stored Strava data.

"""The SQL file is read as text. No hosted project is opened."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATION = ROOT / "supabase" / "migrations" / "053_drop_strava.sql"


def test_053_drops_strava_tables_and_keeps_the_json_coach_gate() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    lowered = sql.lower()
    for needle in (
        "drop table if exists public.strava_tokens",
        "drop table if exists public.strava_activities",
        "drop table if exists public.strava_oauth",
        "drop table if exists public.run_hr_streams",
        "drop column if exists strava_id",
        "create or replace function public.coach_row_is_strava",
        "security definer",
        "set search_path = public",
        "source', '') = 'strava'",
        "strava_id",
        "drop function if exists public.touch_strava_oauth_updated_at",
        "drop function if exists public.touch_run_hr_streams_updated_at",
        "drop index if exists public.strava_oauth_expires_at",
        "safe to run more than once",
    ):
        if needle not in lowered and needle not in sql:
            raise AssertionError(needle)
    function = lowered.split("create or replace function public.coach_row_is_strava", 1)[1]
    function = function.split("revoke all on function public.coach_row_is_strava", 1)[0]
    if "strava_activities" in function or "run_hr_streams" in function:
        raise AssertionError("coach_row_is_strava still reads a dropped table")
    if "exists" in function:
        raise AssertionError("coach_row_is_strava still looks up a stored table")
    drops = "\n".join(
        line
        for line in lowered.splitlines()
        if re.search(r"\bdrop\b", line) and not line.strip().startswith("--")
    )
    for banned in ("intervals_", "strava_stub", "manual_activities"):
        if banned in drops:
            raise AssertionError(banned)
    if "team_notices" in lowered.split("does not update team_notices", 1)[-1]:
        raise AssertionError("team_notices")
    if "cascade" in lowered:
        raise AssertionError("cascade")
    names = sorted(path.name for path in (ROOT / "supabase" / "migrations").glob("*.sql"))
    if "053_drop_strava.sql" not in names:
        raise AssertionError(names)
    if names[-1] != "054_intervals_classification.sql":
        raise AssertionError(names[-1])
    if "052_intervals_budget.sql" not in names:
        raise AssertionError(names)
    readme = (ROOT / "supabase" / "migrations" / "README.md").read_text(encoding="utf-8")
    if "053_drop_strava.sql" not in readme or "safe to run again" not in readme.lower():
        raise AssertionError("readme")
    if "053_drop_strava.sql" not in readme:
        raise AssertionError("readme 053")
    for marker in ("003_strava.sql", "010_strava_oauth.sql", "016_run_hr_streams.sql"):
        if marker not in readme:
            raise AssertionError(marker)
    if readme.count("053_drop_strava.sql") < 2:
        raise AssertionError("003/010/016 not marked dropped by 053")
