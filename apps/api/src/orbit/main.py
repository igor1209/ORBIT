import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from orbit import __version__
from orbit.ai.router import router as ai_router
from orbit.core.config import Settings, get_settings
from orbit.core.db import create_engine
from orbit.core.errors import install_error_handlers
from orbit.core.logging import configure_logging
from orbit.datastore.router import router as data_router
from orbit.execution.router import router as executions_router
from orbit.execution.webhooks import router as webhooks_router
from orbit.health.router import router as health_router
from orbit.organizations.router import router as organizations_router
from orbit.workflows.router import router as workflows_router

logger = logging.getLogger("orbit")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.environment in {"staging", "production"}:
        # Guard: the API has no authentication yet (Phase 2). Never expose it.
        raise RuntimeError(
            f"Authentication is not implemented; refusing to start in '{settings.environment}'"
        )
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        app.state.engine = engine
        app.state.settings = settings
        app.state.sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
        logger.info("api started", extra={"version": __version__, "env": settings.environment})
        yield
        await engine.dispose()

    app = FastAPI(title="ORBIT API", version=__version__, lifespan=lifespan)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Content-Type", "Idempotency-Key"],
        )
    install_error_handlers(app)
    app.include_router(health_router)
    app.include_router(organizations_router)
    app.include_router(workflows_router)
    app.include_router(executions_router)
    app.include_router(webhooks_router)
    app.include_router(data_router)
    app.include_router(ai_router)
    return app
