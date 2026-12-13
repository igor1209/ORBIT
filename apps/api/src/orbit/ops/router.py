import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.context import process_usage
from orbit.core.db import get_session
from orbit.ops import service
from orbit.ops.http import LATENCY, REQUESTS

router = APIRouter(tags=["operations"])
Session = Annotated[AsyncSession, Depends(get_session)]


def _stale_after(request: Request) -> float:
    return float(request.app.state.settings.worker_sweep_interval_s) * 3 + 5


@router.get("/api/v1/organizations/{org_id}/operations")
async def overview(
    org_id: uuid.UUID,
    session: Session,
    request: Request,
    hours: Annotated[int, Query(ge=1, le=24 * 30)] = 24,
) -> dict[str, Any]:
    """This organization's runs, queue, node latency, errors, AI use and security events, plus
    tenant-neutral platform state (workers, global queue, database connections)."""
    rss, cpu = process_usage()
    return {
        "organization": await service.organization_overview(session, org_id, hours),
        "platform": await service.platform(session, _stale_after(request)),
        "api_process": {"rss_bytes": rss, "cpu_seconds": cpu},
    }


@router.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
async def metrics(session: Session, request: Request) -> str:
    """Prometheus text format. Org-free aggregates; keep it off the public proxy (nginx does)."""
    lines: list[str] = []
    for name, labels, value in await service.prometheus(session, _stale_after(request)):
        rendered = ",".join(f'{k}="{v}"' for k, v in labels.items())
        lines.append(f"{name}{{{rendered}}} {value}" if rendered else f"{name} {value}")
    for (method, status), count in sorted(REQUESTS.items()):
        lines.append(f'orbit_http_requests_total{{method="{method}",status="{status}"}} {count}')
    lines.append(f"orbit_http_request_seconds_sum {LATENCY['sum']:.6f}")
    lines.append(f"orbit_http_request_seconds_count {int(LATENCY['count'])}")
    rss, cpu = process_usage()
    lines.append(f"orbit_api_max_rss_bytes {rss}")
    lines.append(f"orbit_api_cpu_seconds_total {cpu}")
    return "\n".join(lines) + "\n"
