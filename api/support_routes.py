# support_routes.py — log a support session. Sets, reps or seconds, and load per exercise.

"""The pace anchor stays put. These routes only store the log.

Today comes from the Settings time zone on the signed-in account.
A missing table reads as no sessions.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.insight_flow import reject_score
from api.routes import _resolved
from api.support_store import load_state, save_session

router = APIRouter(prefix="/support", tags=["support"])


class SupportBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    part: str
    items: list
    result: list
    day: str | None = None


@router.get("")
def read_support(request: Request, day: str | None = None) -> dict:
    who, resolved = _resolved(request)
    return load_state(who, request.app.state.directory, resolved["today"], day)


@router.post("")
def write_support(body: SupportBody, request: Request) -> dict:
    who, resolved = _resolved(request)
    payload = body.model_dump()
    reject_score(payload)
    return save_session(who, request.app.state.directory, resolved["today"], payload)
