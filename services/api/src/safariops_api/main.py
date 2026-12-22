"""FastAPI application factory."""

from fastapi import FastAPI
from sqlalchemy import Engine

from safariops_api.config import Settings, get_settings
from safariops_api.db import make_engine, make_session_factory
from safariops_api.routers import dossiers, purchasing, requests, stats, system, tasks


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="SafariOps API",
        version="0.1.0",
        description="Business API of the fictional Savanna Collection (portfolio project).",
    )
    app.state.settings = settings
    app.state.engine = engine or make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.jwt_public_key = settings.jwt_public_key()

    for module in (system, requests, dossiers, tasks, stats, purchasing):
        app.include_router(module.router)
    return app


def app_factory() -> FastAPI:
    """Entry point for `uvicorn --factory safariops_api.main:app_factory`."""
    return create_app()
