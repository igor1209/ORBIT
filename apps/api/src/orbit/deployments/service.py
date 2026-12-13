"""Environments, variables and deployments (ADR-0007).

A deployment points an environment at a published version. Rows are never updated or
deleted; rollback is a new deployment of an older version. Running executions keep the
version they started with.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.access.auth import Principal
from orbit.core.errors import UnprocessableError
from orbit.deployments.models import Deployment, EnvironmentVariables
from orbit.workflows import service as workflows
from orbit.workflows.models import WorkflowVersion

# Production only receives versions already proven in staging (or production, for rollback).
PROMOTION_SOURCES = {"production": ("staging", "production")}


async def get_variables(session: AsyncSession, org_id: uuid.UUID) -> dict[str, dict[str, Any]]:
    rows = await session.execute(
        select(EnvironmentVariables.scope, EnvironmentVariables.variables).where(
            EnvironmentVariables.organization_id == org_id
        )
    )
    found: dict[str, dict[str, Any]] = {scope: values for scope, values in rows.all()}
    return {s: found.get(s, {}) for s in ("global", "development", "staging", "production")}


async def put_variables(
    session: AsyncSession, org_id: uuid.UUID, scope: str, variables: dict[str, Any]
) -> None:
    stmt = pg_insert(EnvironmentVariables).values(
        id=uuid.uuid7(), organization_id=org_id, scope=scope, variables=variables
    )
    await session.execute(
        stmt.on_conflict_do_update(
            constraint="uq_environment_variables_org_scope",
            set_={"variables": stmt.excluded.variables},
        )
    )


async def run_variables(session: AsyncSession, org_id: uuid.UUID, env: str) -> dict[str, Any]:
    scopes = await get_variables(session, org_id)
    return {**scopes["global"], **scopes[env]}


async def current(session: AsyncSession, workflow_id: uuid.UUID, env: str) -> Deployment | None:
    deployment: Deployment | None = await session.scalar(
        select(Deployment)
        .where(Deployment.workflow_id == workflow_id, Deployment.environment == env)
        .order_by(Deployment.created_at.desc(), Deployment.id.desc())
        .limit(1)
    )
    return deployment


async def history(
    session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID
) -> list[Deployment]:
    await workflows.get_workflow(session, org_id, workflow_id)  # 404 across tenants
    rows = await session.scalars(
        select(Deployment)
        .where(Deployment.organization_id == org_id, Deployment.workflow_id == workflow_id)
        .order_by(Deployment.created_at.desc(), Deployment.id.desc())
    )
    return list(rows)


async def deploy(
    session: AsyncSession,
    org_id: uuid.UUID,
    workflow_id: uuid.UUID,
    *,
    environment: str,
    version: int,
    note: str,
    principal: Principal,
) -> Deployment:
    if environment == "production":
        principal.require("admin")
    detail = await workflows.get_version(session, org_id, workflow_id, version)
    if detail.state != "published":
        raise UnprocessableError("version_not_published", "Publish the version before deploying")
    sources = PROMOTION_SOURCES.get(environment)
    if sources is not None:
        proven = await session.scalar(
            select(Deployment.id)
            .where(
                Deployment.workflow_id == workflow_id,
                Deployment.version == version,
                Deployment.environment.in_(sources),
            )
            .limit(1)
        )
        if proven is None:
            raise UnprocessableError(
                "promotion_required",
                f"Deploy version {version} to staging before production",
            )
    previous = await current(session, workflow_id, environment)
    version_id = await session.scalar(
        select(WorkflowVersion.id).where(
            WorkflowVersion.workflow_id == workflow_id, WorkflowVersion.version == version
        )
    )
    row = Deployment(
        organization_id=org_id,
        workflow_id=workflow_id,
        workflow_version_id=version_id,
        version=version,
        previous_version=previous.version if previous else None,
        environment=environment,
        note=note,
        deployed_by=principal.actor,
    )
    session.add(row)
    await session.flush()
    return row


async def deployed_version(
    session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID, env: str
) -> int:
    await workflows.get_workflow(session, org_id, workflow_id)
    deployment = await current(session, workflow_id, env)
    if deployment is None:
        raise UnprocessableError("not_deployed", f"Nothing is deployed to {env}")
    return deployment.version


async def compare(
    session: AsyncSession, org_id: uuid.UUID, workflow_id: uuid.UUID, base: int, target: int
) -> dict[str, list[str]]:
    a = (await workflows.get_version(session, org_id, workflow_id, base)).definition
    b = (await workflows.get_version(session, org_id, workflow_id, target)).definition
    na = {n.id: n.model_dump() for n in a.nodes}
    nb = {n.id: n.model_dump() for n in b.nodes}
    ea = {(e.source, e.source_handle, e.target) for e in a.edges}
    eb = {(e.source, e.source_handle, e.target) for e in b.edges}
    return {
        "nodes_added": sorted(nb.keys() - na.keys()),
        "nodes_removed": sorted(na.keys() - nb.keys()),
        "nodes_changed": sorted(k for k in na.keys() & nb.keys() if na[k] != nb[k]),
        "edges_added": _fmt(eb - ea),
        "edges_removed": _fmt(ea - eb),
    }


def _fmt(edges: set[tuple[str, str, str]]) -> list[str]:
    return sorted(f"{s}.{h} -> {t}" for s, h, t in edges)
