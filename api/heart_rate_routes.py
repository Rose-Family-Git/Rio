# heart_rate_routes.py — resting heart rate, max heart rate, LTHR, and zones.

"""GET returns the saved zones. PUT saves resting, max, LTHR, the monitor
toggle, or edited boundaries. Suggestion cards wait for the runner to press
a button. Nothing here changes a workout.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from datetime import date

from api.heart_rate_store import load_profile, save_profile
from api.hr_consent import read_resting, save_resting
from api.hr_suggest_store import decide_suggestion
from api.routes import _resolved

router = APIRouter(prefix="/heart-rate", tags=["heart-rate"])


class ZoneBody(BaseModel):
    zone: int
    low_bpm: float
    high_bpm: float


class HeartRateBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    no_monitor: bool | None = None
    resting_hr: float | None = None
    max_hr: float | None = None
    zones: list[ZoneBody] | None = None
    reset: bool | None = None
    zone_method: str | None = None
    lthr: float | None = None
    replace_custom: bool | None = None


class SuggestionBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    kind: str
    action: str


class RestingBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    resting_hr: float | None = None
    day: str | None = None


@router.get("")
def read_heart_rate(request: Request) -> dict:
    who, _resolved_prefs = _resolved(request)
    return load_profile(who, request.app.state.directory)


@router.put("")
def write_heart_rate(body: HeartRateBody, request: Request) -> dict:
    who, _resolved_prefs = _resolved(request)
    patch = body.model_dump(exclude_unset=True)
    if "zones" in patch and patch["zones"] is not None:
        patch["zones"] = [dict(row) for row in patch["zones"]]
    return save_profile(who, request.app.state.directory, patch)


@router.post("/suggestions")
def write_suggestion(body: SuggestionBody, request: Request) -> dict:
    who, _resolved_prefs = _resolved(request)
    directory = request.app.state.directory
    decided = decide_suggestion(who, directory, body.kind, body.action)
    if decided.get("status") == "accepted":
        kind = decided.get("kind")
        bpm = decided.get("suggested_bpm")
        if kind == "lthr":
            save_profile(who, directory, {"lthr": bpm})
        elif kind == "max_hr":
            profile = load_profile(who, directory)
            resting = profile.get("resting_hr")
            if resting is None:
                save_profile(who, directory, {"max_hr": bpm})
            else:
                save_profile(who, directory, {"resting_hr": resting, "max_hr": bpm})
    profile = load_profile(who, directory)
    profile["decision"] = decided
    return profile


def _today(resolved: dict) -> str:
    today = resolved.get("today") if isinstance(resolved, dict) else None
    if isinstance(today, date):
        return today.isoformat()
    if isinstance(today, str) and len(today) >= 10:
        return today[:10]
    return date.today().isoformat()


@router.get("/resting")
def read_resting_hr(request: Request, day: str | None = None) -> dict:
    who, resolved = _resolved(request)
    on = day or _today(resolved)
    rows = read_resting(who, request.app.state.directory)
    match = next((row for row in rows if str(row.get("day")) == on[:10]), None)
    bpm = match.get("resting_hr") if isinstance(match, dict) else None
    from api.hr_consent import opted_in

    return {
        "day": on[:10],
        "resting_hr": bpm,
        "saved": match is not None,
        "opt_in": opted_in(who, request.app.state.directory),
    }


@router.put("/resting")
def write_resting_hr(body: RestingBody, request: Request) -> dict:
    """Optional daily resting heart rate. This does not change the zone anchor."""
    who, resolved = _resolved(request)
    on = body.day or _today(resolved)
    return save_resting(who, request.app.state.directory, day=on, resting_hr=body.resting_hr)
