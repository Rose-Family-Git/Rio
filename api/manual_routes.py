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


def _ontology(request: Request, who) -> str | None:
    try:
        resolved = _resolved(request)[1]
        season = open_season(who, request.app.state.directory, resolved["today"])
    except ApiError:
        return None
    plan = season.plan if isinstance(getattr(season, "plan", None), dict) else {}
    version = plan.get("ontology_version")
    return version if isinstance(version, str) and version.strip() else None


@router.get("")
def read_manual(request: Request) -> dict:
    who, _ = _resolved(request)
    try:
        rows = load_rows(who, request.app.state.directory)
    except ApiError as exc:
        if exc.status == 503:
            return _payload([])
        raise
    return _payload(rows)


@router.post("")
def write_manual(body: ManualBody, request: Request) -> dict:
    who, _ = _resolved(request)
    reject_score(body.model_dump())
    return _payload(
        create_run(
            who,
            request.app.state.directory,
            {
                "day": body.date,
                "distance_m": body.distance_m,
                "elapsed_seconds": body.elapsed_seconds,
                "average_hr": body.average_hr,
                "rep_times": body.rep_times,
                "sport_type": body.sport_type,
                "ontology_version": _ontology(request, who),
            },
        )
    )


@router.delete("/{activity_id}")
def remove_manual(activity_id: str, request: Request) -> dict:
    who, _ = _resolved(request)
    return _payload(delete_run(who, request.app.state.directory, activity_id))
