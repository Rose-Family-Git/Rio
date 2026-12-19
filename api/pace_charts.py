# pace_charts.py — GET /pace-charts. Nothing is written.

"""The flag RIO_PACE_CHARTS defaults off. Off is an empty 200 chart.

rio_only and all read the open season and return the chart from
ui.pace_charts. all is accepted here and is not the default.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from api.errors import ApiError
from api.insight_flow import reject_score
from api.routes import _resolved
from api.season_service import open_season
from ui.pace_charts import MODE_ALL, MODE_OFF, pace_charts, pace_charts_mode

router = APIRouter(tags=["pace-charts"])


def _empty(mode: str) -> dict:
    body: dict = {
        "mode": mode,
        "ontology_version": "rio/v0.3",
        "points": [],
        "weeks": [],
    }
    if mode == MODE_ALL:
        body["targets"] = []
    return body


@router.get("/pace-charts")
def read_pace_charts(request: Request) -> dict:
    mode = pace_charts_mode()
    if mode == MODE_OFF:
        body = {"mode": MODE_OFF, "points": [], "weeks": []}
        reject_score(body)
        return body
    who, resolved = _resolved(request)
    try:
        season = open_season(who, request.app.state.directory, resolved["today"])
    except ApiError as exc:
        if exc.status != 404:
            raise
        body = _empty(mode)
        reject_score(body)
        return body
    body = pace_charts(
        plan=season.plan,
        actuals=season.actuals,
        activities=season.activities,
        mode=mode,
        inputs=season.inputs,
    )
    if body is None:
        raise ApiError(404, "Not Found")
    reject_score(body)
    return body
