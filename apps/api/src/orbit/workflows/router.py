import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.db import get_session
from orbit.workflows import service
from orbit.workflows.definition import NODE_TYPES, WorkflowDefinition, validate_definition
from orbit.workflows.node_configs import EXECUTABLE_TYPES, NODE_CONFIGS
from orbit.workflows.schemas import (
    NodeTypeRead,
    ValidationResult,
    VersionDetail,
    WebhookSecret,
    WorkflowCreate,
    WorkflowDetail,
    WorkflowSummary,
)

router = APIRouter(prefix="/api/v1", tags=["workflows"])
Session = Annotated[AsyncSession, Depends(get_session)]
BASE = "/organizations/{org_id}/workflows"


@router.get("/node-types", response_model=list[NodeTypeRead])
async def node_types() -> list[NodeTypeRead]:
    """Catalog of node types: graph shape, config JSON Schema and whether it can run."""
    return [
        NodeTypeRead(
            type=t.type,
            category=t.category,
            label=t.label,
            outputs=list(t.outputs),
            accepts_input=t.accepts_input,
            multi_input=t.multi_input,
            executable=t.type in EXECUTABLE_TYPES,
            config_schema=(
                NODE_CONFIGS[t.type].model_json_schema(by_alias=True)
                if t.type in NODE_CONFIGS
                else None
            ),
        )
        for t in NODE_TYPES.values()
    ]


@router.post("/workflow-definitions/validate", response_model=ValidationResult)
async def validate(definition: WorkflowDefinition) -> ValidationResult:
    issues = validate_definition(definition)
    return ValidationResult(valid=not issues, issues=issues)


@router.post(BASE, response_model=WorkflowDetail, status_code=status.HTTP_201_CREATED)
async def create(org_id: uuid.UUID, body: WorkflowCreate, session: Session) -> WorkflowDetail:
    return await service.create_workflow(
        session, org_id, body.name, body.description, body.definition
    )


@router.get(BASE, response_model=list[WorkflowSummary])
async def list_(org_id: uuid.UUID, session: Session) -> list[WorkflowSummary]:
    return await service.list_workflows(session, org_id)


@router.get(BASE + "/{workflow_id}", response_model=WorkflowDetail)
async def read(org_id: uuid.UUID, workflow_id: uuid.UUID, session: Session) -> WorkflowDetail:
    return await service.get_workflow(session, org_id, workflow_id)


@router.put(BASE + "/{workflow_id}/draft", response_model=WorkflowDetail)
async def save_draft(
    org_id: uuid.UUID, workflow_id: uuid.UUID, body: WorkflowDefinition, session: Session
) -> WorkflowDetail:
    return await service.save_draft(session, org_id, workflow_id, body)


@router.post(BASE + "/{workflow_id}/publish", response_model=VersionDetail)
async def publish(org_id: uuid.UUID, workflow_id: uuid.UUID, session: Session) -> VersionDetail:
    return await service.publish(session, org_id, workflow_id)


@router.get(BASE + "/{workflow_id}/versions/{version}", response_model=VersionDetail)
async def read_version(
    org_id: uuid.UUID, workflow_id: uuid.UUID, version: int, session: Session
) -> VersionDetail:
    return await service.get_version(session, org_id, workflow_id, version)


@router.post(
    BASE + "/{workflow_id}/webhook",
    response_model=WebhookSecret,
    status_code=status.HTTP_201_CREATED,
)
async def rotate_webhook(
    org_id: uuid.UUID, workflow_id: uuid.UUID, session: Session
) -> WebhookSecret:
    token = await service.rotate_webhook(session, org_id, workflow_id)
    return WebhookSecret(token=token, path=f"/hooks/{token}")


@router.delete(BASE + "/{workflow_id}/webhook", status_code=status.HTTP_204_NO_CONTENT)
async def disable_webhook(org_id: uuid.UUID, workflow_id: uuid.UUID, session: Session) -> None:
    await service.disable_webhook(session, org_id, workflow_id)
