# legal_routes.py — Terms acceptance and the heart-rate data opt-in.

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from api.hr_consent import consent_payload, delete_hr_data, set_opt_in
from api.errors import ApiError
from api.legal import AGE_REQUIRED, LEGAL_VERSION, TERMS_REQUIRED, accept, status_payload
from api.routes import _principal

router = APIRouter(tags=["legal"])


class AcceptBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    legal_version: str = ""
    source: str = ""
    age_confirmed_13_plus: bool = False


class ConsentBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    streams_opt_in: bool = False


@router.get("/legal/status")
def legal_status(request: Request) -> dict:
    who = _principal(request)
    return status_payload(who, request.app.state.directory)


@router.post("/legal/accept")
def legal_accept(body: AcceptBody, request: Request) -> dict:
    who = _principal(request)
    version = body.legal_version.strip() or LEGAL_VERSION
    if version != LEGAL_VERSION:
        raise ApiError(400, TERMS_REQUIRED)
    if body.age_confirmed_13_plus is not True:
        raise ApiError(400, AGE_REQUIRED)
    return accept(who, request.app.state.directory, source=body.source)


@router.get("/hr-consent")
def read_consent(request: Request) -> dict:
    who = _principal(request)
    return consent_payload(who, request.app.state.directory)


@router.put("/hr-consent")
def write_consent(body: ConsentBody, request: Request) -> dict:
    who = _principal(request)
    return set_opt_in(who, request.app.state.directory, body.streams_opt_in is True)


@router.post("/hr-consent/delete")
def delete_consent(request: Request) -> dict:
    who = _principal(request)
    payload = delete_hr_data(who, request.app.state.directory)
    payload["deleted"] = True
    payload["message"] = "Heart-rate details deleted."
    return payload
