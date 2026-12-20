# upload_routes.py — one activity file, stored as an unconfirmed run.

"""POST /activities/upload. The file is not stored.

The session cookie and the frontend origin are checked before the body
is read. A Content-Length above 4 MiB is refused before the body is
read. The bytes stay in memory and go through parse_activity_file, then
import_activities with the open season, the same way a hub import does.
allow_closed is set so this works while the Intervals guard is shut.

A second file is not inserted when its activity id is already stored
for this account, or when same_run matches a stored row: start within
60 seconds, distance within 1 percent, duration within 2 percent.
The row stays unconfirmed, does not count, and is not a pace anchor.
The source label is Upload. The log line is that activity id only.
"""

from __future__ import annotations

import logging
import re
import time

from fastapi import APIRouter, Request, Response

from api.activity_dedupe import same_run
from api.errors import ApiError
from api.intervals_flow import store_for
from api.intervals_import import import_activities, summary_bpm
from api.intervals_season import season_pair
from api.routes import _resolved
from ui.activity_files import MAX_UPLOAD_BYTES, ActivityFileError, parse_activity_file, parse_activity_records
from ui.intervals_store import IntervalsStoreError, list_activities

router = APIRouter(prefix="/activities", tags=["upload"])

SOURCE_LABEL = "Upload"
UPLOAD_LIMIT = 8
UPLOAD_WINDOW = 15 * 60
LOGGER_NAME = "rio.upload"
_LOG = logging.getLogger(LOGGER_NAME)
_ACTIVITY_ID = re.compile(r"^f[0-9a-f]{16}(?:_\d+)?$")
_SAVED = "Upload could not be saved."
_ORIGIN = "Upload from this page was refused."
_LIMIT = "Too many uploads. Try again later."


class UploadGate:
    """How many uploads one account may make in the window. In memory only."""

    def __init__(self, limit: int = UPLOAD_LIMIT, window: int = UPLOAD_WINDOW) -> None:
        self.limit = limit
        self.window = window
        self.stamps: dict[str, list[float]] = {}

    def take(self, user_id: str, now: float) -> None:
        recent = [stamp for stamp in self.stamps.get(user_id, []) if now - stamp < self.window]
        if len(recent) >= self.limit:
            self.stamps[user_id] = recent
            raise ApiError(429, _LIMIT)
        recent.append(now)
        self.stamps[user_id] = recent


def gate_for(app) -> UploadGate:
    found = getattr(app.state, "upload_gate", None)
    if not isinstance(found, UploadGate):
        found = UploadGate()
        app.state.upload_gate = found
    return found


def _now(request: Request) -> float:
    clock = getattr(request.app.state, "upload_clock", None)
    if callable(clock):
        return float(clock())
    return time.time()


@router.post("/upload")
async def upload_activity(request: Request, response: Response) -> dict:
    """Store runs from one file. Nothing is written to disk."""
    response.headers["Cache-Control"] = "no-store"
    who, resolved = _resolved(request)
    if not _origin_ok(request):
        raise ApiError(403, _ORIGIN)
    try:
        _reject_declared_oversize(request)
    except ActivityFileError as exc:
        raise _file_error(exc) from None
    gate_for(request.app).take(who.user_id, _now(request))
    name = _filename(request)
    try:
        payload = await read_upload(request)
        parsed = parse_activity_file(payload, name)
        records = {}
        try:
            from api.hr_consent import opted_in

            if opted_in(who, request.app.state.directory):
                records = parse_activity_records(payload, name)
        except Exception:
            records = {}
    except ActivityFileError as exc:
        raise _file_error(exc) from None
    try:
        store = store_for(request.app)
    except ApiError:
        raise ApiError(503, _SAVED) from None
    try:
        stored = list_activities(store, who.user_id)
        fresh, duplicate = _fresh(parsed, stored)
        sessions, athlete = season_pair(
            request.app.state.directory,
            store,
            who.user_id,
            resolved.get("today"),
        )
        saved = []
        if fresh:
            saved = import_activities(
                store,
                who.user_id,
                [_hub_from_row(row) for row in fresh],
                sessions=sessions,
                athlete=athlete,
                allow_closed=True,
            )
            try:
                from api.hr_ingest import ingest_upload_records

                ingest_upload_records(
                    store=store,
                    user_id=who.user_id,
                    rows=saved or fresh,
                    records=records,
                    directory=request.app.state.directory,
                    principal=who,
                )
            except Exception:
                pass
    except IntervalsStoreError:
        raise ApiError(503, _SAVED) from None
    for row in saved:
        if isinstance(row, dict):
            _log(row.get("activity_id"))
    return _reply(saved, duplicate)


async def read_upload(request: Request) -> bytes:
    """The body, or a refusal before a declared oversize body is read."""
    _reject_declared_oversize(request)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not isinstance(chunk, (bytes, bytearray)):
            raise ActivityFileError("malformed")
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise ActivityFileError("oversize")
        chunks.append(bytes(chunk))
    return b"".join(chunks)


def _reject_declared_oversize(request: Request) -> None:
    raw = request.headers.get("content-length")
    if raw is None:
        return
    try:
        size = int(raw)
    except (TypeError, ValueError):
        raise ActivityFileError("malformed") from None
    if size < 0 or size > MAX_UPLOAD_BYTES:
        raise ActivityFileError("oversize")


def _origin_ok(request: Request) -> bool:
    expected = str(request.app.state.settings.frontend_origin).rstrip("/")
    origin = request.headers.get("origin")
    if isinstance(origin, str) and origin.strip().rstrip("/") == expected:
        return True
    referer = request.headers.get("referer")
    if not isinstance(referer, str):
        return False
    text = referer.strip()
    return text.rstrip("/") == expected or text.startswith(expected + "/")


def _filename(request: Request) -> str:
    """The extension check only. A bad header becomes a name the parser refuses."""
    raw = request.headers.get("x-rio-filename")
    if not isinstance(raw, str):
        return "file.bin"
    text = raw.strip()
    if not text or len(text) > 240:
        return "file.bin"
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        return "file.bin"
    return text


def _fresh(parsed: list, stored: list) -> tuple[list[dict], int]:
    kept = [row for row in stored if isinstance(row, dict)]
    fresh: list[dict] = []
    duplicate = 0
    for row in parsed:
        if not isinstance(row, dict):
            continue
        if _duplicate(row, kept) or _duplicate(row, fresh):
            duplicate += 1
            continue
        fresh.append(row)
        kept.append(row)
    return fresh, duplicate


def _duplicate(row: dict, stored: list) -> bool:
    ident = row.get("activity_id")
    for item in stored:
        if not isinstance(item, dict):
            continue
        if isinstance(ident, str) and ident and item.get("activity_id") == ident:
            return True
        if same_run(row, item):
            return True
    return False


def _hub_from_row(row: dict) -> dict:
    """The hub shape import_activities already maps. The file name is not copied."""
    start = row.get("started_at") or row.get("start") or row.get("start_local")
    body: dict = {
        "id": row.get("activity_id"),
        "type": "Run",
        "name": "Run",
        "start_date_local": start if isinstance(start, str) else "",
        "source": "upload",
    }
    if row.get("distance_m") is not None:
        body["distance"] = row["distance_m"]
    moving = row.get("moving_seconds")
    if isinstance(moving, int) and not isinstance(moving, bool):
        body["moving_time"] = moving
    elapsed = row.get("elapsed_seconds")
    if isinstance(elapsed, int) and not isinstance(elapsed, bool):
        body["elapsed_time"] = elapsed
    steps = row.get("splits")
    if isinstance(steps, list) and steps:
        intervals = []
        for step in steps:
            if not isinstance(step, dict):
                continue
            item: dict = {}
            role = step.get("role")
            if role == "rest":
                item["type"] = "recovery"
            elif role == "work":
                item["type"] = "work"
            elif isinstance(role, str) and role:
                item["type"] = role
            if step.get("distance_m") is not None:
                item["distance"] = step["distance_m"]
            if step.get("seconds") is not None:
                item["elapsed_time"] = step["seconds"]
            if isinstance(step.get("trigger"), int) and not isinstance(step.get("trigger"), bool):
                item["trigger"] = step["trigger"]
            if isinstance(step.get("wkt_step"), int) and not isinstance(step.get("wkt_step"), bool):
                item["wkt_step"] = step["wkt_step"]
            if item:
                intervals.append(item)
        if intervals:
            body["icu_intervals"] = intervals
    average_hr = summary_bpm(row.get("average_hr"))
    max_hr = summary_bpm(row.get("max_hr"))
    if average_hr is not None:
        body["average_hr"] = average_hr
    if max_hr is not None:
        body["max_hr"] = max_hr
    return body


def _reply(saved: list, duplicate: int) -> dict:
    shown = []
    for row in saved:
        if not isinstance(row, dict):
            continue
        shown.append(
            {
                "activity_id": row.get("activity_id") or "",
                "date": row.get("date") or "",
                "confirmed": row.get("confirmed") is True,
                "unconfirmed": row.get("unconfirmed") is True,
                "counts": row.get("counts") is True,
                "pace_anchor": False,
                "source_label": SOURCE_LABEL,
                "reason_code": row.get("reason_code") or "",
                "matched": row.get("matched") is True,
                "classification": row.get("classification") if isinstance(row.get("classification"), dict) else None,
            }
        )
    return {
        "ok": True,
        "source_label": SOURCE_LABEL,
        "stored": len(shown),
        "duplicate": duplicate,
        "activities": shown,
    }


def _file_error(exc: ActivityFileError) -> ApiError:
    status = 413 if exc.code == "oversize" else 400
    return ApiError(status, str(exc))


def _log(activity_id: object) -> None:
    """The activity id only. A file name is not a line."""
    if not isinstance(activity_id, str) or _ACTIVITY_ID.fullmatch(activity_id) is None:
        return
    _LOG.info("upload %s", activity_id)
