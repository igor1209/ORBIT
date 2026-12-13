import hashlib
import secrets
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.errors import NotFoundError, UnprocessableError
from orbit.organizations.service import get_organization
from orbit.workflows.definition import WorkflowDefinition, validate_definition
from orbit.workflows.models import VersionState, Workflow, WorkflowVersion
from orbit.workflows.schemas import (
    VersionDetail,
    VersionSummary,
    WorkflowDetail,
    WorkflowSummary,
)

# Transactions: the public functions here are called by routers and own their transaction
# (they commit). The read helpers used by other modules (get_published_definition,
# get_definition_by_version_id, version_labels) never commit, so they compose inside a
# caller's transaction.


@dataclass(frozen=True, slots=True)
class PublishedDefinition:
    version_id: uuid.UUID
    organization_id: uuid.UUID
    workflow_id: uuid.UUID
    version: int
    definition: WorkflowDefinition


_DEFINITION_CACHE: dict[uuid.UUID, PublishedDefinition] = {}
_DEFINITION_CACHE_MAX = 1024


async def create_workflow(
    session: AsyncSession,
    org_id: uuid.UUID,
    name: str,
    description: str,
    definition: WorkflowDefinition,
) -> WorkflowDetail:
    await get_organization(session, org_id)
    workflow = Workflow(organization_id=org_id, name=name, description=description)
    session.add(workflow)
    await session.flush()
    session.add(_new_draft(workflow, 1, definition))
    await session.commit()
    return await get_workflow(session, org_id, workflow.id)


async def list_workflows(session: AsyncSession, org_id: uuid.UUID) -> list[WorkflowSummary]:
    await get_organization(session, org_id)
    latest_published = (
        select(func.max(WorkflowVersion.version))
        .where(
            WorkflowVersion.workflow_id == Workflow.id,
            WorkflowVersion.state == VersionState.PUBLISHED,
        )
        .scalar_subquery()
    )
    has_draft = (
        select(WorkflowVersion.id)
        .where(
            WorkflowVersion.workflow_id == Workflow.id,
            WorkflowVersion.state == VersionState.DRAFT,
        )
        .exists()
    )
    rows = await session.execute(
        select(Workflow, latest_published, has_draft)
        .where(Workflow.organization_id == org_id, Workflow.archived_at.is_(None))
        .order_by(Workflow.created_at.desc())
    )
    return [_summary(wf, published, draft) for wf, published, draft in rows.all()]


async def get_workflow(
    session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID
) -> WorkflowDetail:
    workflow = await _load_workflow(session, org_id, workflow_id)
    versions = (
        await session.scalars(
            select(WorkflowVersion)
            .where(WorkflowVersion.workflow_id == workflow.id)
            .order_by(WorkflowVersion.version)
        )
    ).all()
    draft_row = next((v for v in versions if v.state == VersionState.DRAFT), None)
    draft = WorkflowDefinition.model_validate(draft_row.definition) if draft_row else None
    published = [v.version for v in versions if v.state == VersionState.PUBLISHED]
    return WorkflowDetail(
        **_summary(workflow, max(published, default=None), draft is not None).model_dump(),
        versions=[_version_summary(v) for v in versions],
        draft=draft,
        draft_issues=validate_definition(draft) if draft else [],
    )


async def save_draft(
    session: AsyncSession,
    org_id: uuid.UUID,
    workflow_id: uuid.UUID,
    definition: WorkflowDefinition,
) -> WorkflowDetail:
    """Update the open draft, or open a new one after the last published version."""
    workflow = await _load_workflow(session, org_id, workflow_id, for_update=True)
    draft = await _current_draft(session, workflow.id)
    if draft is None:
        next_version = (
            await session.scalar(
                select(func.max(WorkflowVersion.version)).where(
                    WorkflowVersion.workflow_id == workflow.id
                )
            )
            or 0
        ) + 1
        session.add(_new_draft(workflow, next_version, definition))
    else:
        draft.definition = definition.model_dump(mode="json")
    workflow.updated_at = datetime.now(UTC)
    await session.commit()
    return await get_workflow(session, org_id, workflow_id)


async def publish(
    session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID
) -> VersionDetail:
    # Row lock serialises concurrent save/publish on the same workflow.
    workflow = await _load_workflow(session, org_id, workflow_id, for_update=True)
    draft = await _current_draft(session, workflow.id)
    if draft is None:
        raise UnprocessableError("no_draft", "There is no draft to publish")
    definition = WorkflowDefinition.model_validate(draft.definition)
    issues = validate_definition(definition)
    if issues:
        raise UnprocessableError(
            "definition_invalid",
            "The draft has structural errors and cannot be published",
            [i.model_dump() for i in issues],
        )
    draft.state = VersionState.PUBLISHED
    draft.published_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(draft)
    return _version_detail(draft)


async def get_version(
    session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID, version: int
) -> VersionDetail:
    row = await session.scalar(
        select(WorkflowVersion)
        .join(
            Workflow,
            (Workflow.id == WorkflowVersion.workflow_id)
            & (Workflow.organization_id == WorkflowVersion.organization_id),
        )
        .where(
            WorkflowVersion.organization_id == org_id,
            WorkflowVersion.workflow_id == workflow_id,
            WorkflowVersion.version == version,
            Workflow.archived_at.is_(None),
        )
    )
    if row is None:
        raise NotFoundError("workflow_version_not_found", "Workflow version not found")
    return _version_detail(row)


async def get_published_definition(
    session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID, version: int | None
) -> PublishedDefinition:
    """The given published version (default: latest) of a live workflow of this tenant."""
    await _load_workflow(session, org_id, workflow_id)
    stmt = select(WorkflowVersion.id).where(
        WorkflowVersion.organization_id == org_id,
        WorkflowVersion.workflow_id == workflow_id,
        WorkflowVersion.state == VersionState.PUBLISHED,
    )
    if version is None:
        stmt = stmt.order_by(WorkflowVersion.version.desc()).limit(1)
    else:
        stmt = stmt.where(WorkflowVersion.version == version)
    version_id = await session.scalar(stmt)
    if version_id is None:
        message = (
            "The workflow has no published version"
            if version is None
            else f"Version {version} does not exist or is not published"
        )
        raise UnprocessableError("no_published_version", message)
    return await get_definition_by_version_id(session, org_id, version_id)


async def get_definition_by_version_id(
    session: AsyncSession, org_id: uuid.UUID, version_id: uuid.UUID
) -> PublishedDefinition:
    """Published versions are immutable, so they are cached per process by id."""
    cached = _DEFINITION_CACHE.get(version_id)
    if cached is not None and cached.organization_id == org_id:
        return cached
    row = await session.scalar(
        select(WorkflowVersion).where(
            WorkflowVersion.id == version_id,
            WorkflowVersion.organization_id == org_id,
            WorkflowVersion.state == VersionState.PUBLISHED,
        )
    )
    if row is None:
        raise NotFoundError("workflow_version_not_found", "Workflow version not found")
    published = PublishedDefinition(
        version_id=row.id,
        organization_id=row.organization_id,
        workflow_id=row.workflow_id,
        version=row.version,
        definition=WorkflowDefinition.model_validate(row.definition),
    )
    if len(_DEFINITION_CACHE) >= _DEFINITION_CACHE_MAX:
        # shortcut: drop-all eviction; switch to an LRU if hit rates ever matter.
        _DEFINITION_CACHE.clear()
    _DEFINITION_CACHE[version_id] = published
    return published


async def version_labels(
    session: AsyncSession, org_id: uuid.UUID, version_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, tuple[str, int]]:
    """Map version id -> (workflow name, version number) for display."""
    ids = set(version_ids)
    if not ids:
        return {}
    rows = await session.execute(
        select(WorkflowVersion.id, Workflow.name, WorkflowVersion.version)
        .join(
            Workflow,
            (Workflow.id == WorkflowVersion.workflow_id)
            & (Workflow.organization_id == WorkflowVersion.organization_id),
        )
        .where(WorkflowVersion.organization_id == org_id, WorkflowVersion.id.in_(ids))
    )
    return {vid: (name, number) for vid, name, number in rows.all()}


async def _load_workflow(
    session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID, *, for_update: bool = False
) -> Workflow:
    stmt = select(Workflow).where(
        Workflow.id == workflow_id,
        Workflow.organization_id == org_id,
        Workflow.archived_at.is_(None),
    )
    if for_update:
        stmt = stmt.with_for_update()
    workflow = await session.scalar(stmt)
    if workflow is None:
        raise NotFoundError("workflow_not_found", "Workflow not found")
    return workflow


async def _current_draft(session: AsyncSession, workflow_id: uuid.UUID) -> WorkflowVersion | None:
    return await session.scalar(
        select(WorkflowVersion).where(
            WorkflowVersion.workflow_id == workflow_id,
            WorkflowVersion.state == VersionState.DRAFT,
        )
    )


def _new_draft(workflow: Workflow, version: int, definition: WorkflowDefinition) -> WorkflowVersion:
    return WorkflowVersion(
        organization_id=workflow.organization_id,
        workflow_id=workflow.id,
        version=version,
        state=VersionState.DRAFT,
        definition=definition.model_dump(mode="json"),
    )


def _summary(workflow: Workflow, published: int | None, has_draft: bool) -> WorkflowSummary:
    return WorkflowSummary(
        id=workflow.id,
        name=workflow.name,
        description=workflow.description,
        created_at=workflow.created_at,
        updated_at=workflow.updated_at,
        latest_published_version=published,
        has_draft=has_draft,
        webhook_enabled=workflow.webhook_token_hash is not None,
    )


def _version_summary(v: WorkflowVersion) -> VersionSummary:
    return VersionSummary(
        version=v.version,
        state=v.state,
        created_at=v.created_at,
        published_at=v.published_at,
    )


def _version_detail(v: WorkflowVersion) -> VersionDetail:
    return VersionDetail(
        **_version_summary(v).model_dump(),
        definition=WorkflowDefinition.model_validate(v.definition),
    )


def _token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


async def rotate_webhook(session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID) -> str:
    """Issue a new webhook token (invalidating the previous one) and return it once."""
    workflow = await _load_workflow(session, org_id, workflow_id)
    token = secrets.token_urlsafe(32)
    workflow.webhook_token_hash = _token_hash(token)
    await session.commit()
    return token


async def disable_webhook(session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID) -> None:
    workflow = await _load_workflow(session, org_id, workflow_id)
    workflow.webhook_token_hash = None
    await session.commit()


async def find_by_webhook_token(session: AsyncSession, token: str) -> Workflow | None:
    return await session.scalar(
        select(Workflow).where(
            Workflow.webhook_token_hash == _token_hash(token), Workflow.archived_at.is_(None)
        )
    )
