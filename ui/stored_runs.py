# stored_runs.py — already-stored activity rows. No tokens and no source client.

"""Read stored activity rows for display until a later drop of those tables.

Tokens and connect nonces are not read or written here. The TEST season
still writes its fake runs into the stored-activity table. A signed-in
athlete sees only their own rows.
"""

from __future__ import annotations

import os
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
    """Offline stand-in. Tokens are not stored."""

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


class HostedStoredRuns:
    """Already-stored activities and heart-rate samples. Tokens are not read."""

    def __init__(self, url: str, anon_key: str, service_key: str, access_token: str) -> None:
        self.url = url
        self.anon_key = anon_key
        self.service_key = service_key
        self.access_token = access_token

    def _service(self):
        from ui.cloud_store import _fresh_options, supabase_client

        return supabase_client(self.url, self.service_key, _fresh_options())

    def _owner_client(self):
        from ui.cloud_store import _fresh_options, supabase_client

        client = supabase_client(self.url, self.anon_key, _fresh_options())
        client.postgrest.auth(self.access_token)
        return client

    def _server_write(self, service_key: str) -> bool:
        return isinstance(service_key, str) and bool(service_key) and service_key == self.service_key

    def owner_id(self) -> str:
        """The auth user for this access token. A caller-supplied id is not trusted."""
        from ui.cloud_store import _fresh_options, supabase_client

        client = supabase_client(self.url, self.anon_key, _fresh_options())
        user = client.auth.get_user(self.access_token)
        found = getattr(user, "user", user)
        user_id = getattr(found, "id", None)
        if not user_id and isinstance(found, dict):
            user_id = found.get("id")
        if not user_id:
            raise PermissionError("activities stay with their owner")
        return str(user_id)

    def put_activities(self, user_id: str, rows: list, service_key: str = "") -> None:
        """TEST season writes. Own rows use the signed-in JWT, in batches."""
        client = self._service() if self._server_write(service_key) else self._owner_client()
        if not self._server_write(service_key) and self.owner_id() != user_id:
            raise PermissionError("activities stay with their owner")
        payload = []
        for row in rows:
            if not isinstance(row, dict) or not row.get("id"):
                continue
            payload.append(
                {
                    "user_id": user_id,
                    "activity_id": row.get("id"),
                    "name": row.get("name") or "",
                    "sport_type": row.get("sport_type") or "",
                    "start_local": row.get("date") or "",
                    "distance_m": row.get("distance_m"),
                    "moving_seconds": row.get("moving_seconds"),
                    "elapsed_seconds": row.get("elapsed_seconds"),
                    "pace_s_per_km": row.get("pace_s_per_km"),
                    "average_hr": row.get("average_hr"),
                    "max_hr": row.get("max_hr"),
                    "laps": row.get("laps") or [],
                    "template_id": row.get("template_id") or "",
                    "matched": row.get("matched") is True,
                }
            )
        for start in range(0, len(payload), 500):
            client.table("strava_activities").upsert(
                payload[start : start + 500],
                on_conflict="user_id,activity_id",
            ).execute()

    def get_streams(self, user_id: str) -> dict:
        client = self._owner_client()
        if self.owner_id() != user_id:
            raise PermissionError("activities stay with their owner")
        response = (
            client.table("run_hr_streams")
            .select("activity_id,sample_time,sample_hr")
            .eq("user_id", user_id)
            .execute()
        )
        found = {}
        for row in getattr(response, "data", None) or []:
            if not isinstance(row, dict) or not row.get("activity_id"):
                continue
            found[str(row["activity_id"])] = {"time": row.get("sample_time") or [], "hr": row.get("sample_hr") or []}
        return found

    def get_activities(self, user_id: str, service_key: str = "") -> list:
        client = self._service() if self._server_write(service_key) else self._owner_client()
        if not self._server_write(service_key) and self.owner_id() != user_id:
            raise PermissionError("activities stay with their owner")
        response = (
            client.table("strava_activities").select("*").eq("user_id", user_id).execute()
        )
        rows = getattr(response, "data", None) or []
        found = []
        for row in rows:
            found.append(
                {
                    "id": row.get("activity_id"),
                    "name": row.get("name") or "Run",
                    "sport_type": row.get("sport_type") or "",
                    "date": row.get("start_local") or "",
                    "distance_m": row.get("distance_m"),
                    "moving_seconds": row.get("moving_seconds"),
                    "elapsed_seconds": row.get("elapsed_seconds"),
                    "pace_s_per_km": row.get("pace_s_per_km"),
                    "average_hr": row.get("average_hr"),
                    "max_hr": row.get("max_hr"),
                    "laps": row.get("laps") or [],
                    "template_id": row.get("template_id") or "",
                    "matched": row.get("matched") is True,
                    "start_local": row.get("start_local") or "",
                }
            )
        return found

    def delete_user(self, user_id: str, service_key: str) -> None:
        if not service_key:
            raise PermissionError("stored runs stay with their owner")
        client = self._service()
        client.table("strava_activities").delete().eq("user_id", user_id).execute()


def restore_rows() -> None:
    """Put already-stored runs back after another pull replaces the same dates."""
    try:
        import streamlit as st
    except Exception:
        return
    runs = st.session_state.get("rio_strava_runs")
    if isinstance(runs, list) and runs:
        _remember(runs)


def _remember(runs: list[dict]) -> None:
    import streamlit as st

    st.session_state["rio_strava_runs"] = runs
    stored = st.session_state.get("season_activities")
    rows = list(stored) if isinstance(stored, list) else []
    by_id = {}
    for row in rows:
        if isinstance(row, dict) and row.get("id") and row.get("source") != "strava":
            by_id[str(row["id"])] = row
    for run in runs:
        activity = to_stored_activity(run)
        by_id[str(activity["id"])] = activity
    st.session_state["season_activities"] = list(by_id.values())


def load_into_session() -> None:
    """Read this user's saved runs and match them to the plan."""
    try:
        import streamlit as st
    except Exception:
        return
    if st.session_state.get("rio_test_preview"):
        return
    from ui.activity_match import match_runs
    from ui.cloud_config import cloud_settings

    user_id = st.session_state.get("rio_cloud_user_id")
    store = current_stored_runs()
    settings = cloud_settings() or {}
    service_key = str(settings.get("service_key") or "")
    runs: list = []
    if isinstance(user_id, str) and store is not None and service_key:
        try:
            loaded = store.get_activities(user_id)
            runs = loaded if isinstance(loaded, list) else []
        except Exception:
            saved = st.session_state.get("rio_strava_runs")
            runs = saved if isinstance(saved, list) else []
    plan = st.session_state.get("season_plan")
    sessions = plan.get("sessions") if isinstance(plan, dict) else None
    runs = match_runs(runs, sessions if isinstance(sessions, list) else [])
    if "rio_strava_count" not in st.session_state:
        st.session_state["rio_strava_count"] = len(runs)
    _remember(runs)


def current_stored_runs():
    """The memory stand-in, or the hosted project when a server key exists."""
    if os.environ.get("RIO_AUTH_BACKEND", "").strip() == "memory":
        return memory_stored_runs()
    from ui.cloud_config import cloud_settings

    settings = cloud_settings()
    if settings is None or not settings.get("service_key"):
        return None
    try:
        import streamlit as st

        access = st.session_state.get("rio_cloud_access") or ""
    except Exception:
        access = ""
    return HostedStoredRuns(settings["url"], settings["anon_key"], settings["service_key"], str(access))
