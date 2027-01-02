# main.py — the FastAPI app behind https://www.riorunning.com.

"""Run with uvicorn from the repository root.

The engines and the season services are imported. They are not copied.
"""

from __future__ import annotations

import os
from pathlib import Path

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.account_routes import router as account_router
from api.account_routes import username_router
from api.bike_routes import router as bike_router
from api.admin_routes import router as admin_router
from api.coach_request_routes import admin_router as coach_request_admin_router
from api.coach_request_routes import router as coach_request_router
from api.email_routes import router as email_router
from api.errors import ApiError
from api.fixture_routes import router as fixture_router
from api.core_routes import router as core_router
from api.foam_routes import router as foam_router
from api.heart_rate_routes import router as heart_rate_router
from api.injury_routes import router as injury_router
from api.insight_routes import router as insight_router
from api.intervals_routes import router as intervals_router
from api.legal_routes import router as legal_router
from api.reminders import router as reminder_router
from api.manual_routes import router as manual_router
from api.pace_charts import router as pace_charts_router
from api.quick_check_routes import router as quick_check_router
from api.review_admin_routes import router as review_admin_router
from api.review_routes import router as review_router
from api.routes import auth_router, health_router, season_router
from api.screen_routes import router as screen_router
from api.settings import load_settings
from api.stretch_routes import router as stretch_router
from api.support_routes import router as support_router
from api.team_routes import router as team_router
from api.upload_routes import router as upload_router
from ui.accounts import accounts_path
from ui.activities import load_local_env
from ui.cloud_config import cloud_settings
from ui.cloud_store import SupabaseDirectory


def create_app(
    *,
    directory=None,
    accounts: Path | None = None,
    frontend_origin: str | None = None,
    load_env: bool = True,
) -> FastAPI:
    """One app. Pass a directory in tests. None uses the local account file.

    Production calls this with the Supabase directory when the environment
    has a URL and an anon key, and with None when it does not.
    """
    if load_env:
        load_local_env()
    settings = load_settings(frontend_origin)
    docs = os.environ.get("RIO_ENABLE_DOCS", "").strip() == "1"
    app = FastAPI(
        title="RIO",
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.state.settings = settings
    app.state.directory = directory
    app.state.accounts_path = accounts if accounts is not None else accounts_path()
    app.state.local_sessions = {}
    app.state.oauth_nonces = {}
    app.state.insight_jobs = {}
    app.state.insight_dates = {}
    from ui.stored_runs import MemoryStoredRuns

    app.state.memory_strava = MemoryStoredRuns()
    app.state.strava_service_key = "memory-service"
    hero = os.environ.get("RIO_HERO_PATH", "").strip()
    if hero:
        app.state.hero_path = Path(hero)

    timed_paths = {"/home", "/plan", "/core", "/seasons/current", "/activities"}
    screen_log = logging.getLogger("rio.screens")

    @app.middleware("http")
    async def _screen_timing(request: Request, call_next):
        """Server time for the phone load paths. The body is unchanged."""
        path = request.url.path
        if path not in timed_paths:
            return await call_next(request)
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["Server-Timing"] = f"app;dur={elapsed_ms:.1f}"
        screen_log.info("screen %s %.1fms status=%s", path, elapsed_ms, response.status_code)
        return response

    @app.middleware("http")
    async def _block_preview_writes(request: Request, call_next):
        """A test-season preview can be looked at. It cannot write this login."""
        if (
            request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and request.headers.get("x-rio-preview") == "test"
            and request.url.path != "/auth/sign-out"
        ):
            return JSONResponse(
                status_code=400,
                content={"detail": "This login is not changed."},
            )
        return await call_next(request)

    @app.middleware("http")
    async def _terms_gate(request: Request, call_next):
        """Signed-in app data stays closed until the current Terms version is accepted."""
        if request.method == "OPTIONS":
            return await call_next(request)
        from api.identity import principal_from_cookie
        from api.legal import path_open_before_terms, terms_required_body

        path = request.url.path
        if path_open_before_terms(path):
            return await call_next(request)
        settings = request.app.state.settings
        try:
            who = principal_from_cookie(
                request.app,
                request.app.state.directory,
                request.app.state.accounts_path,
                request.cookies.get(settings.cookie_name),
            )
        except Exception:
            # The route still requires a principal. A lookup failure is not acceptance.
            return await call_next(request)
        if who is None:
            return await call_next(request)
        from api.errors import ApiError
        from api.legal import accepted, apply_pending
        from ui.accounts import AccountError

        try:
            apply_pending(who, request.app.state.directory)
            allowed = accepted(who, request.app.state.directory)
        except ApiError as exc:
            content: dict = {"detail": exc.detail if exc.detail is not None else exc.message}
            return JSONResponse(status_code=exc.status, content=content)
        except AccountError:
            return await call_next(request)
        except Exception:
            return JSONResponse(
                status_code=503,
                content={"detail": "Terms acceptance could not be checked. Run migration 055."},
            )
        if allowed:
            return await call_next(request)
        return JSONResponse(status_code=403, content={"detail": terms_required_body()})

    @app.middleware("http")
    async def _teams_no_store(request: Request, call_next):
        """Coach routes are not cached. A closed flag is still a teams path."""
        response = await call_next(request)
        path = request.url.path
        if (
            path == "/teams"
            or path.startswith("/teams/")
            or path in ("/admin/membership", "/admin/role")
            or path == "/coach-requests"
            or path.startswith("/coach-requests/")
            or path == "/admin/coach-requests"
            or path.startswith("/admin/coach-requests/")
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "If-Match", "X-RIO-Response", "X-RIO-Preview"],
    )
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(account_router)
    app.include_router(username_router)
    app.include_router(legal_router)
    app.include_router(review_router)
    app.include_router(review_admin_router)
    app.include_router(season_router)
    app.include_router(admin_router)
    app.include_router(coach_request_router)
    app.include_router(coach_request_admin_router)
    app.include_router(fixture_router)
    app.include_router(insight_router)
    app.include_router(screen_router)
    app.include_router(stretch_router)
    app.include_router(support_router)
    app.include_router(team_router)
    app.include_router(heart_rate_router)
    app.include_router(injury_router)
    app.include_router(core_router)
    app.include_router(foam_router)
    app.include_router(bike_router)
    app.include_router(manual_router)
    app.include_router(pace_charts_router)
    app.include_router(email_router)
    app.include_router(intervals_router)
    app.include_router(quick_check_router)
    app.include_router(reminder_router)
    app.include_router(upload_router)

    @app.exception_handler(ApiError)
    def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
        content: dict = {"detail": exc.detail if exc.detail is not None else exc.message}
        if exc.reason_code:
            content["reason_code"] = exc.reason_code
        return JSONResponse(status_code=exc.status, content=content)

    return app


def directory_from_env():
    """The hosted directory, or None so sign-in uses the local account file."""
    found = cloud_settings()
    if found is None:
        return None
    return SupabaseDirectory(found["url"], found["anon_key"], found["service_key"])


app = create_app(directory=directory_from_env())
