import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from orbit import __version__
from orbit.access.auth import require_access
from orbit.access.models import AuditEvent
from orbit.access.router import router as access_router
from orbit.ai.router import router as ai_router
from orbit.billing.router import router as billing_router
from orbit.core.config import Settings, get_settings
from orbit.core.db import create_engine
from orbit.core.errors import install_error_handlers
from orbit.core.logging import configure_logging
from orbit.datastore.router import router as data_router
from orbit.deployments.router import router as deployments_router
from orbit.execution.router import router as executions_router
from orbit.execution.webhooks import router as webhooks_router
from orbit.health.router import router as health_router
from orbit.ops.http import edge
from orbit.ops.router import router as ops_router
from orbit.organizations.router import router as organizations_router
from orbit.workflows.router import router as workflows_router

logger = logging.getLogger("orbit")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.environment in {"staging", "production"} and not settings.auth_required:
        # Guard: without auth every caller is an anonymous owner. Never expose that.
        raise RuntimeError(f"Set ORBIT_AUTH_REQUIRED=true to start in '{settings.environment}'")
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

    app = FastAPI(
        title="ORBIT API",
        version=__version__,
        lifespan=lifespan,
        dependencies=[Depends(require_access)],
    )

    app.middleware("http")(edge)  # request id, rate limit, HTTP metrics

    @app.middleware("http")
    async def audit_mutations(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        await _audit_generic(request, response)
        return response

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        )
    install_error_handlers(app)
    app.include_router(health_router)
    app.include_router(organizations_router)
    app.include_router(workflows_router)
    app.include_router(executions_router)
    app.include_router(webhooks_router)
    app.include_router(data_router)
    app.include_router(ai_router)
    app.include_router(access_router)
    app.include_router(deployments_router)
    app.include_router(ops_router)
    app.include_router(billing_router)
    return app


# Routers that write their own, richer audit rows inside the change's transaction.
_SELF_AUDITED = {"access", "deployments"}


async def _audit_generic(request: Request, response: Response) -> None:
    """Record every other successful write: actor, route action and the resource in the path."""
    principal = getattr(request.state, "principal", None)
    route = request.scope.get("route")
    org = request.path_params.get("org_id")
    if (
        principal is None
        or org is None
        or request.method not in {"POST", "PUT", "DELETE"}
        or response.status_code >= 400  # noqa: PLR2004
        or route is None
        or not getattr(route, "tags", None)
        or route.tags[0] in _SELF_AUDITED
    ):
        return
    params = {k: v for k, v in request.path_params.items() if k != "org_id"}
    resource_key = next(reversed(params), None)
    try:
        async with request.app.state.sessionmaker() as session:
            session.add(
                AuditEvent(
                    organization_id=org,
                    actor=principal.actor,
                    member_id=principal.member_id,
                    api_key_id=principal.api_key_id,
                    action=f"{route.tags[0]}.{route.name}",
                    resource_type=(resource_key or "organization").removesuffix("_id"),
                    resource_id=str(params[resource_key]) if resource_key else str(org),
                    data={
                        "method": request.method,
                        "path": route.path,
                        "status": response.status_code,
                    },
                )
            )
            await session.commit()
    except Exception:  # the change already happened; never turn it into a 500
        logger.exception("audit write failed", extra={"path": request.url.path})
