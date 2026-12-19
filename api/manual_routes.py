# manual_routes.py — log a rio-owned manual run, or delete it and re-log.

"""Create and delete only. Runs only. Validation errors are plain sentences."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError
from api.insight_flow import reject_score
from api.manual_store import create_run, delete_run, load_rows
from api.routes import _resolved
from api.season_service import open_season

router = APIRouter(prefix="/manual", tags=["manual"])


class ManualBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    date: str
    distance_m: float | int
    elapsed_seconds: int
    average_hr: int | None = None
    rep_times: list | None = None
    sport_type: str | None = None


def _payload(rows: list[dict]) -> dict:
    return {"activities": rows, "source": "rio", "reason_code": "activity_manual_run"}


@router.get("")
def read_manual(request: Request) -> dict:
    who, _ = _resolved(request)
    try:
        return _payload(load_rows(who, request.app.state.directory))
    except ApiError as exc:
        if exc.status == 503:
            return _payload([])
        raise


@router.post("")
def write_manual(body: ManualBody, request: Request) -> dict:
    who, resolved = _resolved(request)
    reject_score(body.model_dump())
    version = None
    try:
        plan = open_season(who, request.app.state.directory, resolved["today"]).plan
        if isinstance(plan, dict) and isinstance(plan.get("ontology_version"), str):
            version = plan["ontology_version"]
    except ApiError:
        version = None
    saved = create_run(
        who,
        request.app.state.directory,
        {
            "day": body.date,
            "distance_m": body.distance_m,
            "elapsed_seconds": body.elapsed_seconds,
            "average_hr": body.average_hr,
            "rep_times": body.rep_times,
            "sport_type": body.sport_type,
            "ontology_version": version,
        },
    )
    from api.activity_merge import commit_manual_marks

    commit_manual_marks(request.app, who, request.app.state.directory, resolved["today"])
    return _payload(saved)


@router.delete("/{activity_id}")
def remove_manual(activity_id: str, request: Request) -> dict:
    who, _ = _resolved(request)
    return _payload(delete_run(who, request.app.state.directory, activity_id))
