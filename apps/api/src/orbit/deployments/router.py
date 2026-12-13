import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.access.auth import audit, current
from orbit.core.db import get_session
from orbit.deployments import service

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["deployments"])
Session = Annotated[AsyncSession, Depends(get_session)]
Env = Literal["development", "staging", "production"]


class DeploymentCreate(BaseModel):
    environment: Env
    version: int = Field(ge=1)
    note: str = Field(default="", max_length=500)


class DeploymentRead(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    workflow_id: uuid.UUID
    environment: str
    version: int
    previous_version: int | None
    note: str
    deployed_by: str
    created_at: datetime


@router.get("/environments/variables")
async def get_variables(org_id: uuid.UUID, session: Session) -> dict[str, dict[str, Any]]:
    """Variables by scope. Runs in an environment see `global` overlaid with that environment."""
    return await service.get_variables(session, org_id)


@router.put("/environments/{environment}/variables", status_code=status.HTTP_204_NO_CONTENT)
async def put_variables(
    org_id: uuid.UUID,
    environment: Literal["global", "development", "staging", "production"],
    variables: Annotated[dict[str, Any], Body(max_length=200)],
    session: Session,
    request: Request,
) -> None:
    await service.put_variables(session, org_id, environment, variables)
    audit(
        session,
        request,
        org_id,
        "variables.update",
        "environment",
        environment,
        names=sorted(variables),
    )
    await session.commit()


@router.get("/workflows/{workflow_id}/deployments", response_model=list[DeploymentRead])
async def list_deployments(org_id: uuid.UUID, workflow_id: uuid.UUID, session: Session) -> Any:
    return await service.history(session, org_id, workflow_id)


@router.post(
    "/workflows/{workflow_id}/deployments",
    response_model=DeploymentRead,
    status_code=status.HTTP_201_CREATED,
)
async def deploy(
    org_id: uuid.UUID,
    workflow_id: uuid.UUID,
    body: DeploymentCreate,
    session: Session,
    request: Request,
) -> Any:
    row = await service.deploy(
        session,
        org_id,
        workflow_id,
        environment=body.environment,
        version=body.version,
        note=body.note,
        principal=current(request),
    )
    rollback = row.previous_version is not None and body.version < row.previous_version
    audit(
        session,
        request,
        org_id,
        "workflow.rollback" if rollback else "workflow.deploy",
        "workflow",
        workflow_id,
        environment=body.environment,
        version=body.version,
        previous_version=row.previous_version,
    )
    await session.commit()
    return row


@router.get("/workflows/{workflow_id}/compare")
async def compare(
    org_id: uuid.UUID,
    workflow_id: uuid.UUID,
    session: Session,
    base: Annotated[int, Query(ge=1)],
    target: Annotated[int, Query(ge=1)],
) -> dict[str, list[str]]:
    return await service.compare(session, org_id, workflow_id, base, target)
