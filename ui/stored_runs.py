# stored_runs.py — in-memory TEST-season runs. No stored Strava table.

"""The TEST season keeps its fake runs in process memory.

Manual runs, file uploads, and Intervals.icu rows are stored elsewhere.
This module does not read or write a dropped Strava table.
"""

from __future__ import annotations

from copy import deepcopy

from ui.garmin_attribution import label_fields

_MEMORY: "MemoryStoredRuns | None" = None


def stored_strava(row: object) -> bool:
    """An imported run. The id keeps the mark after a season record drops source."""
    from engines.activity_source import strava_activity

    return strava_activity(row)


def to_stored_activity(run: dict) -> dict:
    """The shape Activity and Home already match by date."""
    reps = []
    for lap in run.get("laps") or []:
        if isinstance(lap, dict) and isinstance(lap.get("moving_seconds"), int):
            reps.append(lap["moving_seconds"])
    row = {
        "id": run.get("id"),
        "date": run.get("date"),
        "name": run.get("name") or "Run",
        "matched": run.get("matched") is True,
        "work_m": run.get("distance_m"),
        "distance": run.get("distance_m"),
        "heart_rate": run.get("average_hr"),
        "start": run.get("start_local") or "",
        "reps": reps,
        "source": "strava",
        "template_id": run.get("template_id") or "",
        "pace_s_per_km": run.get("pace_s_per_km"),
        "moving_seconds": run.get("moving_seconds"),
        "elapsed_seconds": run.get("elapsed_seconds"),
        "max_hr": run.get("max_hr"),
    }
    row.update(label_fields(run))
    return row


class MemoryStoredRuns:
    """Process memory for the TEST season. Tokens are not stored."""

    def __init__(self) -> None:
        self.activities: dict[str, list] = {}
        self.streams: dict[str, dict] = {}

    def put_activities(self, user_id: str, rows: list, service_key: str = "") -> None:
        del service_key
        current = list(self.activities.get(user_id) or [])
        by_id = {}
        for row in current:
            if isinstance(row, dict) and row.get("id"):
                by_id[row["id"]] = row
        for row in rows:
            if isinstance(row, dict) and row.get("id"):
                by_id[row["id"]] = deepcopy(row)
        self.activities[user_id] = list(by_id.values())

    def get_activities(self, user_id: str, service_key: str = "") -> list:
        del service_key
        return deepcopy(self.activities.get(user_id) or [])

    def put_streams(self, user_id: str, rows: list) -> None:
        bag = self.streams.setdefault(user_id, {})
        for row in rows:
            if not isinstance(row, dict) or not row.get("id"):
                continue
            stream = row.get("hr_stream")
            if isinstance(stream, dict) and stream.get("time") and stream.get("hr"):
                bag[str(row["id"])] = {"time": list(stream["time"]), "hr": list(stream["hr"])}

    def get_streams(self, user_id: str) -> dict:
        return deepcopy(self.streams.get(user_id) or {})

    def delete_user(self, user_id: str, service_key: str) -> None:
        if not service_key:
            raise PermissionError("stored runs stay with their owner")
        self.activities.pop(user_id, None)
        self.streams.pop(user_id, None)


def memory_stored_runs() -> MemoryStoredRuns:
    global _MEMORY
    if _MEMORY is None:
        _MEMORY = MemoryStoredRuns()
    return _MEMORY


def reset_memory_stored_runs() -> MemoryStoredRuns:
    global _MEMORY
    _MEMORY = MemoryStoredRuns()
    return _MEMORY


def restore_rows() -> None:
    """Keep already-matched season rows. Stored Strava rows are not reloaded."""
    return


def load_into_session() -> None:
    """The TEST preview does not reload a dropped stored-activity table."""
    return


def current_stored_runs():
    """The in-memory TEST store. Hosted accounts no longer read a Strava table."""
    return memory_stored_runs()
