import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.config import Settings
from orbit.core.db import get_session
from orbit.execution import service
from orbit.execution.schemas import (
    ExecutionCreate,
    ExecutionDetail,
    ExecutionEventRead,
    ExecutionPage,
)
from orbit.execution.states import ExecutionStatus

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["executions"])
Session = Annotated[AsyncSession, Depends(get_session)]


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


AppSettings = Annotated[Settings, Depends(_settings)]


@router.post(
    "/workflows/{workflow_id}/executions",
    response_model=ExecutionDetail,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": ExecutionDetail, "description": "Idempotent replay"}},
)
async def trigger(
    org_id: uuid.UUID,
    workflow_id: uuid.UUID,
    body: ExecutionCreate,
    session: Session,
    settings: AppSettings,
    response: Response,
    idempotency_key: Annotated[
        str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)
    ] = None,
) -> ExecutionDetail:
    detail, created = await service.trigger(
        session,
        org_id,
        workflow_id,
        input=body.input,
        version=body.version,
        trigger_node_id=body.trigger_node_id,
        idempotency_key=idempotency_key,
        deadline_s=settings.execution_default_deadline_s,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return detail


@router.get("/executions", response_model=ExecutionPage)
async def list_(
    org_id: uuid.UUID,
    session: Session,
    workflow_id: uuid.UUID | None = None,
    status_: Annotated[ExecutionStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: uuid.UUID | None = None,
) -> ExecutionPage:
    return await service.list_executions(
        session, org_id, workflow_id=workflow_id, status=status_, limit=limit, cursor=cursor
    )


@router.get("/executions/{execution_id}", response_model=ExecutionDetail)
async def read(org_id: uuid.UUID, execution_id: uuid.UUID, session: Session) -> ExecutionDetail:
    return await service.get_execution(session, org_id, execution_id)


@router.get("/executions/{execution_id}/events", response_model=list[ExecutionEventRead])
async def events(
    org_id: uuid.UUID, execution_id: uuid.UUID, session: Session, after: uuid.UUID | None = None
) -> list[ExecutionEventRead]:
    return await service.list_events(session, org_id, execution_id, after)


@router.post("/executions/{execution_id}/cancel", response_model=ExecutionDetail)
async def cancel(org_id: uuid.UUID, execution_id: uuid.UUID, session: Session) -> ExecutionDetail:
    return await service.cancel(session, org_id, execution_id)


@router.post(
    "/executions/{execution_id}/retry",
    response_model=ExecutionDetail,
    status_code=status.HTTP_201_CREATED,
)
async def retry(
    org_id: uuid.UUID, execution_id: uuid.UUID, session: Session, settings: AppSettings
) -> ExecutionDetail:
    return await service.retry(
        session, org_id, execution_id, deadline_s=settings.execution_default_deadline_s
    )
