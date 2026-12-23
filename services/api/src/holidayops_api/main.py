"""FastAPI application factory."""

from fastapi import APIRouter, FastAPI
from sqlalchemy import Engine

from holidayops_api.config import Settings, get_settings
from holidayops_api.db import make_engine, make_session_factory
from holidayops_api.routers import dossiers, purchasing, requests, stats, system, tasks
from holidayops_api.schemas import ERROR_RESPONSES
from holidayops_api.security.http import RequestSizeLimit, SecurityHeaders
from holidayops_core.domain.config import current

# Every business route is versioned (ADR 024); only the health probes and the OpenAPI pages
# (/docs, /redoc, /openapi.json) stay at the root.
API_V1 = "/v1"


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

    app.include_router(system.health_router)
    v1 = APIRouter(prefix=API_V1)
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
