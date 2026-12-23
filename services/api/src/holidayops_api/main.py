"""FastAPI application factory."""

import logging

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from holidayops_api.config import Settings, get_settings
from holidayops_api.db import make_engine, make_session_factory
from holidayops_api.routers import dossiers, purchasing, requests, stats, system, tasks
from holidayops_api.schemas import ERROR_RESPONSES
from holidayops_api.security.http import RequestSizeLimit, SecurityHeaders
from holidayops_api.security.input import reject_nul_bytes
from holidayops_core.domain.config import current

# Every business route is versioned (ADR 024); only the health probes and the OpenAPI pages
# (/docs, /redoc, /openapi.json) stay at the root.
API_V1 = "/v1"
RETRY_AFTER_SECONDS = 5
log = logging.getLogger("holidayops_api")


async def database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    """503 when PostgreSQL cannot be reached (down, restarting, connection lost).

    The pool pre-pings connections, so the first request after the database is back
    succeeds. Only the exception type is logged: its text can hold SQL parameters, which
    may be health data.
    """
    log.warning(
        "database unavailable on %s %s (%s)", request.method, request.url.path, type(exc).__name__
    )
    return JSONResponse(
        {"detail": "database unavailable, retry shortly"},
        status_code=503,
        headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
    )


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    op = current().operator
    app = FastAPI(
        title="HolidayOps API",
        version="0.1.0",
        description=(
            f"Business API of the fictional {op.name}, a {op.business} in {op.country} "
            "(portfolio project)."
        ),
    )
    app.state.settings = settings
    app.state.engine = engine or make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.jwt_public_key = settings.jwt_public_key()

    app.add_exception_handler(OperationalError, database_unavailable)
    app.include_router(system.health_router)
    # NUL bytes get a 422 before any route touches the database (PostgreSQL text refuses them).
    v1 = APIRouter(prefix=API_V1, dependencies=[Depends(reject_nul_bytes)])
    for module in (system, requests, dossiers, tasks, stats, purchasing):
        v1.include_router(module.router, responses=ERROR_RESPONSES)
    app.include_router(v1)
    # The last one added runs first: headers wrap every answer, the 413 included; the size
    # limit runs before any route reads the body.
    app.add_middleware(RequestSizeLimit)
    app.add_middleware(SecurityHeaders)
    return app


def app_factory() -> FastAPI:
    """Entry point for `uvicorn --factory holidayops_api.main:app_factory`."""
    return create_app()
