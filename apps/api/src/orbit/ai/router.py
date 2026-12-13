import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.ai import crypto
from orbit.ai.models import Agent, AICall, Credential
from orbit.ai.providers import MODELS
from orbit.ai.runtime import Budget, RunContext, run_agent
from orbit.ai.schemas import (
    AgentBase,
    AgentCreate,
    AgentRead,
    AgentTest,
    AgentTestResult,
    CredentialCreate,
    CredentialRead,
    ModelRead,
    UsageRow,
)
from orbit.ai.tools import DELEGATE_TOOL, TOOLS, ToolContext
from orbit.billing import plans
from orbit.core.config import Settings
from orbit.core.db import get_session
from orbit.core.errors import ConflictError, NotFoundError, UnprocessableError
from orbit.core.http import system_resolver
from orbit.execution.executors.base import NodeError
from orbit.organizations.service import get_organization

router = APIRouter(prefix="/api/v1", tags=["ai"])
ORG = "/organizations/{org_id}"
Session = Annotated[AsyncSession, Depends(get_session)]
PRICES = {(p, m.id): m for p, models in MODELS.items() for m in models}


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


AppSettings = Annotated[Settings, Depends(_settings)]


@router.get("/ai/models", response_model=list[ModelRead])
async def list_models() -> list[ModelRead]:
    return [
        ModelRead(
            provider=p, **{k: getattr(m, k) for k in ModelRead.model_fields if k != "provider"}
        )
        for p, models in MODELS.items()
        for m in models
    ]


@router.get("/ai/tools")
async def list_tools() -> list[dict[str, object]]:
    return [t.spec() for t in TOOLS.values()]


# ---- credentials ------------------------------------------------------------------------


def _cred(c: Credential) -> CredentialRead:
    return CredentialRead(id=c.id, name=c.name, provider=c.provider, created_at=c.created_at)


@router.post(
    ORG + "/credentials", response_model=CredentialRead, status_code=status.HTTP_201_CREATED
)
async def create_credential(
    org_id: uuid.UUID, body: CredentialCreate, session: Session, settings: AppSettings
) -> CredentialRead:
    await get_organization(session, org_id)
    cred_id = uuid.uuid7()
    cred = Credential(
        id=cred_id,
        organization_id=org_id,
        name=body.name,
        provider=body.provider,
        ciphertext=crypto.encrypt(settings, org_id, cred_id, body.secret.get_secret_value()),
    )
    session.add(cred)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise ConflictError(
            "credential_exists", f"A credential named '{body.name}' exists"
        ) from exc
    return _cred(cred)


@router.get(ORG + "/credentials", response_model=list[CredentialRead])
async def list_credentials(org_id: uuid.UUID, session: Session) -> list[CredentialRead]:
    await get_organization(session, org_id)
    rows = await session.scalars(
        select(Credential).where(Credential.organization_id == org_id).order_by(Credential.name)
    )
    return [_cred(c) for c in rows]


@router.delete(ORG + "/credentials/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_credential(org_id: uuid.UUID, credential_id: uuid.UUID, session: Session) -> None:
    cred = await session.scalar(
        select(Credential).where(
            Credential.id == credential_id, Credential.organization_id == org_id
        )
    )
    if cred is None:
        raise NotFoundError("credential_not_found", "Credential not found")
    await session.delete(cred)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise ConflictError("credential_in_use", "Agents still use this credential") from exc


# ---- agents -----------------------------------------------------------------------------


def _problems(agent: Agent) -> list[str]:
    problems = []
    if agent.credential_id is None:
        problems.append("No credential: add a provider API key and select it")
    if (agent.provider, agent.model) not in PRICES:
        problems.append(f"Unknown model '{agent.model}'")
    return problems


def _agent(a: Agent) -> AgentRead:
    problems = _problems(a)
    return AgentRead(
        id=a.id,
        name=a.name,
        created_at=a.created_at,
        updated_at=a.updated_at,
        ready=not problems,
        problems=problems,
        **{k: getattr(a, k) for k in AgentBase.model_fields},
    )


async def _validate(session: AsyncSession, org_id: uuid.UUID, body: AgentBase, name: str) -> None:
    unknown = [t for t in body.tools if t not in TOOLS]
    if unknown:
        raise UnprocessableError("unknown_tool", f"Unknown tools: {', '.join(unknown)}")
    if name in body.delegates:
        raise UnprocessableError("invalid_delegate", "An agent cannot delegate to itself")
    if body.delegates:
        found = set(
            await session.scalars(
                select(Agent.name).where(
                    Agent.organization_id == org_id, Agent.name.in_(body.delegates)
                )
            )
        )
        missing = [d for d in body.delegates if d not in found]
        if missing:
            raise UnprocessableError("invalid_delegate", f"Unknown agents: {', '.join(missing)}")
    if body.credential_id is not None:
        owner = await session.scalar(
            select(Credential.organization_id).where(Credential.id == body.credential_id)
        )
        if owner != org_id:
            raise UnprocessableError("invalid_credential", "Credential not found")


async def _load(session: AsyncSession, org_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
    agent = await session.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.organization_id == org_id)
    )
    if agent is None:
        raise NotFoundError("agent_not_found", "Agent not found")
    return agent


@router.post(ORG + "/agents", response_model=AgentRead, status_code=status.HTTP_201_CREATED)
async def create_agent(org_id: uuid.UUID, body: AgentCreate, session: Session) -> AgentRead:
    await get_organization(session, org_id)
    await _validate(session, org_id, body, body.name)
    await plans.require(session, org_id, "agents")
    agent = Agent(organization_id=org_id, **body.model_dump())
    session.add(agent)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise ConflictError("agent_exists", f"An agent named '{body.name}' exists") from exc
    await session.refresh(agent)
    return _agent(agent)


@router.get(ORG + "/agents", response_model=list[AgentRead])
async def list_agents(org_id: uuid.UUID, session: Session) -> list[AgentRead]:
    await get_organization(session, org_id)
    rows = await session.scalars(
        select(Agent).where(Agent.organization_id == org_id).order_by(Agent.name)
    )
    return [_agent(a) for a in rows]


@router.get(ORG + "/agents/{agent_id}", response_model=AgentRead)
async def get_agent(org_id: uuid.UUID, agent_id: uuid.UUID, session: Session) -> AgentRead:
    return _agent(await _load(session, org_id, agent_id))


@router.put(ORG + "/agents/{agent_id}", response_model=AgentRead)
async def update_agent(
    org_id: uuid.UUID, agent_id: uuid.UUID, body: AgentBase, session: Session
) -> AgentRead:
    agent = await _load(session, org_id, agent_id)
    await _validate(session, org_id, body, agent.name)
    for key, value in body.model_dump().items():
        setattr(agent, key, value)
    await session.commit()
    await session.refresh(agent)
    return _agent(agent)


@router.post(ORG + "/agents/{agent_id}/test", response_model=AgentTestResult)
async def test_agent(
    org_id: uuid.UUID,
    agent_id: uuid.UUID,
    body: AgentTest,
    session: Session,
    request: Request,
    settings: AppSettings,
) -> AgentTestResult:
    """Playground run: real model calls and tools, no workflow execution, recorded as usage."""
    agent = await _load(session, org_id, agent_id)
    run = RunContext(
        settings=settings,
        tool_ctx=ToolContext(
            org_id, request.app.state.sessionmaker, settings.http_allow_private, system_resolver
        ),
        execution_id=None,
        node_id="playground",
        budget=Budget(model_calls=10, tool_calls=10),
    )
    try:
        answer = await run_agent(run, agent, body.task)
    except NodeError as exc:
        raise UnprocessableError(exc.code, exc.message) from exc
    return AgentTestResult(answer=answer, trace=run.trace)


@router.get(ORG + "/ai/usage", response_model=list[UsageRow])
async def usage(
    org_id: uuid.UUID,
    session: Session,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> list[UsageRow]:
    await get_organization(session, org_id)
    rows = await session.execute(
        select(
            Agent.name,
            AICall.provider,
            AICall.model,
            func.count(),
            func.count().filter(AICall.status == "error"),
            func.coalesce(func.sum(AICall.input_tokens), 0),
            func.coalesce(func.sum(AICall.output_tokens), 0),
            func.coalesce(func.avg(AICall.latency_ms), 0),
        )
        .outerjoin(Agent, Agent.id == AICall.agent_id)
        .where(
            AICall.organization_id == org_id,
            AICall.created_at > func.now() - func.make_interval(0, 0, 0, days),
        )
        .group_by(Agent.name, AICall.provider, AICall.model)
        .order_by(case((Agent.name.is_(None), 1), else_=0), Agent.name, AICall.model)
    )
    out = []
    for name, provider, model, calls, errors, tin, tout, lat in rows.all():
        price = PRICES.get((provider, model))
        cost = (
            round((tin * price.input_price + tout * price.output_price) / 1_000_000, 6)
            if price
            else None
        )
        out.append(
            UsageRow(
                agent=name,
                model=model,
                calls=calls,
                errors=errors,
                input_tokens=tin,
                output_tokens=tout,
                avg_latency_ms=int(lat),
                estimated_cost_usd=cost,
            )
        )
    return out


assert DELEGATE_TOOL not in TOOLS  # noqa: S101 - the delegation name is reserved
