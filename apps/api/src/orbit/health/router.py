import asyncio
import logging
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from orbit import __version__

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])

READINESS_TIMEOUT_S = 3.0


class ComponentStatus(BaseModel):
    status: Literal["ok", "error"]
    detail: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    components: dict[str, ComponentStatus] = {}


@router.get("/live", response_model=HealthResponse)
async def live() -> HealthResponse:
    """Process is up. Does not touch dependencies (used by orchestrator restarts)."""
    return HealthResponse(status="ok", version=__version__)


@router.get(
    "/ready",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
)
async def ready(request: Request, response: Response) -> HealthResponse:
    """Dependencies reachable. Only PostgreSQL is required in this phase."""
    components: dict[str, ComponentStatus] = {}
    try:
        async with asyncio.timeout(READINESS_TIMEOUT_S):
            async with request.app.state.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        components["database"] = ComponentStatus(status="ok")
    except Exception as exc:  # any failure means "not ready"; logged, never swallowed silently
        logger.warning("readiness: database check failed", extra={"error": repr(exc)})
        components["database"] = ComponentStatus(status="error", detail=type(exc).__name__)

    healthy = all(c.status == "ok" for c in components.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded", version=__version__, components=components
    )
