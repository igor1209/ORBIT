"""Execution state transitions (ADR-0005).

Transactions:
- API-facing functions (`trigger`, `cancel`, `retry`, reads) own their transaction and commit.
- Engine functions used by the worker (`claim`, `heartbeat`, `complete_step`, `schedule_retry`,
  `fail_step`, sweeper helpers) never commit: the worker wraps each in `sessionmaker.begin()`.
- `_`-prefixed helpers always run inside the caller's transaction.

Every status change is compare-and-set (`WHERE status = :expected`), and any transaction that
advances the graph first takes `SELECT … FOR UPDATE` on the execution row, which serialises
concurrent completions (e.g. two branches reaching a merge).
"""

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.billing import plans
from orbit.core.errors import ConflictError, NotFoundError, UnprocessableError
from orbit.deployments import service as deployments
from orbit.execution import graph
from orbit.execution.graph import StepView
from orbit.execution.models import Approval, ExecutionEvent, ExecutionStep, WorkflowExecution
from orbit.execution.schemas import (
    ExecutionDetail,
    ExecutionEventRead,
    ExecutionPage,
    ExecutionSummary,
    StepRead,
)
from orbit.execution.states import (
    EXECUTION_TERMINAL,
    STEP_ACTIVE,
    ExecutionStatus,
    StepStatus,
    TriggerType,
    check_execution,
    check_step,
)
from orbit.organizations.service import get_organization
from orbit.workflows import service as workflows
from orbit.workflows.definition import NODE_TYPES, NodeCategory, WorkflowDefinition
from orbit.workflows.node_configs import EXECUTABLE_TYPES, DelayConfig, HttpRequestConfig

logger = logging.getLogger(__name__)

MAX_LEASE_RECLAIMS = 3  # the 4th expired lease fails the step with `worker_lost`
RETRYABLE_STATUSES = frozenset(
    {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT, ExecutionStatus.CANCELLED}
)

Steps = ExecutionStep.__table__.c
Executions = WorkflowExecution.__table__.c


@dataclass(frozen=True, slots=True)
class ClaimedStep:
    id: uuid.UUID
    organization_id: uuid.UUID
    execution_id: uuid.UUID
    node_id: str
    node_type: str
    attempt: int
    max_attempts: int
    input: Any


@dataclass(frozen=True, slots=True)
class StepContext:
    """What an executor may read: the definition and a snapshot of the execution."""

    definition: WorkflowDefinition
    execution_input: dict[str, Any]
    variables: dict[str, Any]
    workflow_id: uuid.UUID
    node_outputs: dict[str, Any]


# ---- API: trigger, read, cancel, retry ---------------------------------------------------


async def trigger(
    session: AsyncSession,
    org_id: uuid.UUID,
    workflow_id: uuid.UUID,
    *,
    input: dict[str, Any],
    version: int | None,
    trigger_node_id: str | None,
    idempotency_key: str | None,
    deadline_s: int,
    trigger_type: TriggerType = TriggerType.MANUAL,
    environment: str | None = None,
) -> tuple[ExecutionDetail, bool]:
    """Start an execution. Returns (detail, created); replays return created=False."""
    if idempotency_key is not None:
        existing = await _find_by_key(session, org_id, idempotency_key)
        if existing is not None:
            return await get_execution(session, org_id, existing), False
    variables: dict[str, Any] = {}
    if environment is not None:
        if version is not None:
            raise UnprocessableError("version_and_environment", "Pass version or environment")
        version = await deployments.deployed_version(session, org_id, workflow_id, environment)
        variables = await deployments.run_variables(session, org_id, environment)
    published = await workflows.get_published_definition(session, org_id, workflow_id, version)
    execution_id, created = await _create_execution(
        session,
        published,
        input=input,
        trigger_node_id=trigger_node_id,
        idempotency_key=idempotency_key,
        retry_of_id=None,
        deadline_s=deadline_s,
        trigger_type=trigger_type,
        environment=environment,
        variables=variables,
    )
    await session.commit()
    return await get_execution(session, org_id, execution_id), created


async def retry(
    session: AsyncSession, org_id: uuid.UUID, execution_id: uuid.UUID, *, deadline_s: int
) -> ExecutionDetail:
    """New execution with the same version and input, linked through retry_of_id."""
    original = await _load(session, org_id, execution_id)
    if original.status not in RETRYABLE_STATUSES:
        raise ConflictError(
            "execution_not_retryable",
            f"Only failed, timed-out or cancelled runs can be retried (status {original.status})",
        )
    published = await workflows.get_definition_by_version_id(
        session, org_id, original.workflow_version_id
    )
    new_id, _ = await _create_execution(
        session,
        published,
        input=original.input,
        trigger_node_id=original.trigger_node_id,
        idempotency_key=None,
        retry_of_id=original.id,
        deadline_s=deadline_s,
        trigger_type=TriggerType(original.trigger_type),
        environment=original.environment,
        variables=(
            await deployments.run_variables(session, org_id, original.environment)
            if original.environment
            else {}
        ),
    )
    await session.commit()
    return await get_execution(session, org_id, new_id)


async def cancel(
    session: AsyncSession, org_id: uuid.UUID, execution_id: uuid.UUID
) -> ExecutionDetail:
    await _load(session, org_id, execution_id)
    execution = await _lock_execution(session, execution_id)
    if execution is None or execution.status in EXECUTION_TERMINAL:
        raise ConflictError("execution_not_cancellable", "The execution has already finished")
    await _finish_execution(
        session,
        execution,
        ExecutionStatus.CANCELLED,
        error={"code": "cancelled", "message": "Cancelled by request", "node_id": None},
    )
    await session.commit()
    return await get_execution(session, org_id, execution_id)


async def list_executions(
    session: AsyncSession,
    org_id: uuid.UUID,
    *,
    workflow_id: uuid.UUID | None,
    status: str | None,
    limit: int,
    cursor: uuid.UUID | None,
) -> ExecutionPage:
    await get_organization(session, org_id)
    stmt = select(WorkflowExecution).where(WorkflowExecution.organization_id == org_id)
    if workflow_id is not None:
        stmt = stmt.where(WorkflowExecution.workflow_id == workflow_id)
    if status is not None:
        stmt = stmt.where(WorkflowExecution.status == status)
    if cursor is not None:
        stmt = stmt.where(WorkflowExecution.id < cursor)
    # uuid7 ids are time-ordered, so keyset pagination on id is newest-first.
    rows = list(
        (await session.scalars(stmt.order_by(WorkflowExecution.id.desc()).limit(limit + 1))).all()
    )
    page, more = rows[:limit], len(rows) > limit
    labels = await workflows.version_labels(session, org_id, {r.workflow_version_id for r in page})
    return ExecutionPage(
        items=[_summary(r, labels) for r in page],
        next_cursor=page[-1].id if more else None,
    )


async def get_execution(
    session: AsyncSession, org_id: uuid.UUID, execution_id: uuid.UUID
) -> ExecutionDetail:
    execution = await _load(session, org_id, execution_id)
    published = await workflows.get_definition_by_version_id(
        session, org_id, execution.workflow_version_id
    )
    definition = published.definition
    steps = {
        s.node_id: s
        for s in (
            await session.scalars(
                select(ExecutionStep)
                .where(
                    ExecutionStep.execution_id == execution.id,
                    ExecutionStep.organization_id == org_id,
                )
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    names = {n.id: n.name for n in definition.nodes}
    labels = await workflows.version_labels(session, org_id, [execution.workflow_version_id])
    return ExecutionDetail(
        **_summary(execution, labels).model_dump(),
        trigger_node_id=execution.trigger_node_id,
        input=execution.input,
        variables=execution.variables,
        output=execution.output,
        deadline_at=execution.deadline_at,
        steps=[
            _step_read(steps[nid], names.get(nid, nid))
            for nid in graph.topological_order(definition)
            if nid in steps
        ],
        nodes=definition.nodes,
        edges=definition.edges,
    )


async def list_events(
    session: AsyncSession, org_id: uuid.UUID, execution_id: uuid.UUID, after: uuid.UUID | None
) -> list[ExecutionEventRead]:
    await _load(session, org_id, execution_id)
    stmt = select(ExecutionEvent).where(
        ExecutionEvent.execution_id == execution_id, ExecutionEvent.organization_id == org_id
    )
    if after is not None:
        stmt = stmt.where(ExecutionEvent.id > after)
    rows = (await session.scalars(stmt.order_by(ExecutionEvent.id).limit(1000))).all()
    return [
        ExecutionEventRead(
            id=e.id,
            node_id=e.node_id,
            attempt=e.attempt,
            type=e.type,
            data=e.data,
            created_at=e.created_at,
        )
        for e in rows
    ]


# ---- Engine: used by the worker inside its own transactions ------------------------------

_CLAIM = text(
    f"""
    UPDATE execution_steps
       SET status = 'RUNNING',
           claimed_by = :worker,
           claimed_until = now() + make_interval(secs => :lease),
           attempt = greatest(attempt, 1),
           started_at = coalesce(started_at, now()),
           updated_at = now()
     WHERE status = 'QUEUED'
       AND id IN (
           SELECT s.id
             FROM execution_steps s
             JOIN workflow_executions e ON e.id = s.execution_id
            JOIN organizations o ON o.id = s.organization_id
            WHERE s.status = 'QUEUED' AND s.available_at <= now() AND e.status = 'RUNNING'
              AND (SELECT count(*) FROM execution_steps r
                    WHERE r.organization_id = s.organization_id AND r.status = 'RUNNING')
                  < least({plans.claim_cap_sql()}, :org_cap)
            ORDER BY s.available_at
            LIMIT :n
              FOR UPDATE OF s SKIP LOCKED)
    RETURNING id, organization_id, execution_id, node_id, node_type, attempt, max_attempts, input
    """  # noqa: S608 - the CASE is built from the static PLANS table, not from input
)


async def claim(
    session: AsyncSession, worker_id: str, limit: int, lease_s: float, org_cap: int = 50
) -> list[ClaimedStep]:
    """The single claim path. `org_cap` is soft: one batch may overshoot it by `limit`."""
    rows = (
        await session.execute(
            _CLAIM, {"worker": worker_id, "lease": lease_s, "n": limit, "org_cap": org_cap}
        )
    ).all()
    claimed = [ClaimedStep(**row._mapping) for row in rows]
    for c in claimed:
        _event(
            session,
            c.organization_id,
            c.execution_id,
            "step.started",
            c.node_id,
            c.attempt,
            {"worker": worker_id},
        )
    return claimed


async def heartbeat(
    session: AsyncSession, step: ClaimedStep, worker_id: str, lease_s: float
) -> bool:
    """Extend the lease. False means the claim is gone (cancelled, reclaimed or finished)."""
    result = await session.execute(
        text(
            """
            UPDATE execution_steps s
               SET claimed_until = now() + make_interval(secs => :lease)
              FROM workflow_executions e
             WHERE s.id = :id AND s.claimed_by = :worker AND s.attempt = :attempt
               AND s.status = 'RUNNING' AND e.id = s.execution_id AND e.status = 'RUNNING'
            """
        ),
        {"lease": lease_s, "id": step.id, "worker": worker_id, "attempt": step.attempt},
    )
    return bool(result.rowcount)  # type: ignore[attr-defined]


async def load_step_context(session: AsyncSession, step: ClaimedStep) -> StepContext | None:
    execution = await session.get(WorkflowExecution, step.execution_id)
    if execution is None or execution.organization_id != step.organization_id:
        return None
    published = await workflows.get_definition_by_version_id(
        session, step.organization_id, execution.workflow_version_id
    )
    rows = await session.execute(
        select(ExecutionStep.node_id, ExecutionStep.output).where(
            ExecutionStep.execution_id == step.execution_id,
            ExecutionStep.status == StepStatus.COMPLETED,
        )
    )
    return StepContext(
        definition=published.definition,
        execution_input=execution.input,
        variables=execution.variables,
        workflow_id=execution.workflow_id,
        node_outputs={nid: out for nid, out in rows.all()},
    )


async def complete_step(
    session: AsyncSession,
    step: ClaimedStep,
    worker_id: str,
    *,
    output: Any,
    handle: str,
    variables: dict[str, Any],
    event_data: dict[str, Any],
) -> bool:
    """Record a result and advance the graph. False: the claim was lost, result discarded."""
    execution = await _lock_execution(session, step.execution_id)
    if execution is None or execution.status != ExecutionStatus.RUNNING:
        return False
    check_step(StepStatus.RUNNING, StepStatus.COMPLETED)
    done = await _cas_step(
        session,
        step.id,
        _claim_guard(worker_id, step.attempt),
        status=StepStatus.COMPLETED,
        output=output,
        output_handle=handle,
        error=None,
    )
    if not done:
        return False
    if variables:
        # Under the execution row lock, so concurrent set_variable steps cannot lose updates.
        execution.variables = {**execution.variables, **variables}
        await session.flush()
    _event(
        session,
        step.organization_id,
        step.execution_id,
        "step.completed",
        step.node_id,
        step.attempt,
        {"handle": handle, **event_data},
    )
    await _advance(session, execution)
    return True


async def wait_step(
    session: AsyncSession, step: ClaimedStep, worker_id: str, *, request: dict[str, Any]
) -> bool:
    """Park a step in WAITING and open its approval. The worker lets go of it entirely."""
    execution = await _lock_execution(session, step.execution_id)
    if execution is None or execution.status != ExecutionStatus.RUNNING:
        return False
    check_step(StepStatus.RUNNING, StepStatus.WAITING)
    parked = await _cas_step(
        session,
        step.id,
        _claim_guard(worker_id, step.attempt),
        status=StepStatus.WAITING,
        output=request,
    )
    if not parked:
        return False
    session.add(
        Approval(
            organization_id=step.organization_id,
            execution_id=step.execution_id,
            node_id=step.node_id,
            title=request["title"],
            details=request.get("details"),
        )
    )
    _event(
        session,
        step.organization_id,
        step.execution_id,
        "step.waiting",
        step.node_id,
        step.attempt,
        {"title": request["title"]},
    )
    return True


async def decide_approval(
    session: AsyncSession,
    org_id: uuid.UUID,
    approval_id: uuid.UUID,
    *,
    approve: bool,
    comment: str | None,
) -> Approval:
    """Record a human decision and resume the graph down `approved` or `rejected`."""
    approval = await session.scalar(
        select(Approval).where(Approval.id == approval_id, Approval.organization_id == org_id)
    )
    if approval is None:
        raise NotFoundError("approval_not_found", "Approval not found")
    execution = await _lock_execution(session, approval.execution_id)
    await session.refresh(approval, with_for_update=True)
    if approval.status != "pending" or execution is None:
        raise ConflictError("approval_closed", f"This approval is already {approval.status}")
    if execution.status != ExecutionStatus.RUNNING:
        raise ConflictError("approval_closed", "The execution is no longer running")
    decision = "approved" if approve else "rejected"
    check_step(StepStatus.WAITING, StepStatus.COMPLETED)
    step_id = await session.scalar(
        select(ExecutionStep.id).where(
            ExecutionStep.execution_id == execution.id, ExecutionStep.node_id == approval.node_id
        )
    )
    assert step_id is not None  # noqa: S101 - the approval was created from this step
    resumed = await _cas_step(
        session,
        step_id,
        [ExecutionStep.status == StepStatus.WAITING],
        status=StepStatus.COMPLETED,
        output={"decision": decision, "comment": comment, "title": approval.title},
        output_handle=decision,
    )
    if not resumed:  # pragma: no cover - the execution lock serializes decisions
        raise ConflictError("approval_closed", "The step is no longer waiting")
    approval.status = decision
    approval.comment = comment
    approval.decided_at = datetime.now(UTC)
    _event(
        session,
        org_id,
        execution.id,
        "step.completed",
        approval.node_id,
        None,
        {"handle": decision, "approval_id": str(approval.id), "comment": comment},
    )
    await _advance(session, execution)
    await session.commit()
    return approval


async def list_approvals(
    session: AsyncSession, org_id: uuid.UUID, status: str | None, limit: int
) -> list[Approval]:
    await get_organization(session, org_id)
    stmt = select(Approval).where(Approval.organization_id == org_id)
    if status is not None:
        stmt = stmt.where(Approval.status == status)
    rows = await session.scalars(stmt.order_by(Approval.created_at.desc()).limit(limit))
    return list(rows.all())


async def schedule_retry(
    session: AsyncSession, step: ClaimedStep, worker_id: str, error: dict[str, Any], delay_s: float
) -> bool:
    execution = await _lock_execution(session, step.execution_id)
    if execution is None or execution.status != ExecutionStatus.RUNNING:
        return False
    check_step(StepStatus.RUNNING, StepStatus.QUEUED)
    result = await session.execute(
        update(ExecutionStep)
        .where(ExecutionStep.id == step.id, *_claim_guard(worker_id, step.attempt))
        .values(
            status=StepStatus.QUEUED,
            attempt=ExecutionStep.attempt + 1,
            available_at=func.now() + timedelta(seconds=delay_s),
            claimed_by=None,
            claimed_until=None,
            error=error,
        )
    )
    if not result.rowcount:  # type: ignore[attr-defined]
        return False
    _event(
        session,
        step.organization_id,
        step.execution_id,
        "step.retry_scheduled",
        step.node_id,
        step.attempt,
        {"error": error, "delay_s": round(delay_s, 3)},
    )
    return True


async def fail_step(
    session: AsyncSession, step: ClaimedStep, worker_id: str, error: dict[str, Any]
) -> bool:
    execution = await _lock_execution(session, step.execution_id)
    if execution is None or execution.status != ExecutionStatus.RUNNING:
        return False
    return await _fail_step(
        session,
        execution,
        step.id,
        step.node_id,
        step.attempt,
        error,
        _claim_guard(worker_id, step.attempt),
    )


async def reclaim_expired_leases(session: AsyncSession) -> int:
    """RUNNING steps whose lease lapsed go back to QUEUED with the same attempt (same key)."""
    rows = (
        await session.execute(
            text(
                """
                WITH expired AS (
                    SELECT id FROM execution_steps
                     WHERE status = 'RUNNING' AND claimed_until < now()
                       AND lease_expirations < :max
                     LIMIT 500
                       FOR UPDATE SKIP LOCKED)
                UPDATE execution_steps s
                   SET status = 'QUEUED', claimed_by = NULL, claimed_until = NULL,
                       available_at = now(), lease_expirations = s.lease_expirations + 1,
                       updated_at = now()
                  FROM expired
                 WHERE s.id = expired.id
                RETURNING s.organization_id, s.execution_id, s.node_id, s.attempt,
                          s.lease_expirations
                """
            ),
            {"max": MAX_LEASE_RECLAIMS},
        )
    ).all()
    for org_id, execution_id, node_id, attempt, expirations in rows:
        _event(
            session,
            org_id,
            execution_id,
            "step.reclaimed",
            node_id,
            attempt,
            {"lease_expirations": expirations},
        )
    return len(rows)


async def lost_steps(session: AsyncSession) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """(execution_id, step_id) of expired leases that used up their reclaims."""
    rows = await session.execute(
        select(ExecutionStep.execution_id, ExecutionStep.id)
        .where(
            ExecutionStep.status == StepStatus.RUNNING,
            ExecutionStep.claimed_until < func.now(),
            ExecutionStep.lease_expirations >= MAX_LEASE_RECLAIMS,
        )
        .limit(100)
    )
    return [(e, s) for e, s in rows.all()]


async def fail_lost_step(
    session: AsyncSession, execution_id: uuid.UUID, step_id: uuid.UUID
) -> bool:
    execution = await _lock_execution(session, execution_id)
    if execution is None or execution.status != ExecutionStatus.RUNNING:
        return False
    step = await session.get(ExecutionStep, step_id, populate_existing=True)
    if step is None:
        return False
    error = {
        "code": "worker_lost",
        "message": f"The worker running this step stopped responding {MAX_LEASE_RECLAIMS + 1}"
        " times",
    }
    guard = [
        ExecutionStep.status == StepStatus.RUNNING,
        ExecutionStep.claimed_until < func.now(),
        ExecutionStep.lease_expirations >= MAX_LEASE_RECLAIMS,
    ]
    return await _fail_step(session, execution, step.id, step.node_id, step.attempt, error, guard)


async def overdue_executions(session: AsyncSession) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(WorkflowExecution.id)
        .where(
            WorkflowExecution.status == ExecutionStatus.RUNNING,
            WorkflowExecution.deadline_at < func.now(),
        )
        .limit(100)
    )
    return list(rows.all())


async def time_out(session: AsyncSession, execution_id: uuid.UUID) -> bool:
    execution = await _lock_execution(session, execution_id)
    if execution is None or execution.status != ExecutionStatus.RUNNING:
        return False
    if execution.deadline_at >= datetime.now(UTC):
        return False
    return await _finish_execution(
        session,
        execution,
        ExecutionStatus.TIMED_OUT,
        error={
            "code": "execution_timeout",
            "message": "The execution passed its deadline",
            "node_id": None,
        },
    )


async def has_pending_work(session: AsyncSession) -> bool:
    """Any QUEUED or RUNNING step of a running execution (used by run_until_idle)."""
    found = await session.scalar(
        select(ExecutionStep.id)
        .join(WorkflowExecution, WorkflowExecution.id == ExecutionStep.execution_id)
        .where(
            ExecutionStep.status.in_([StepStatus.QUEUED, StepStatus.RUNNING]),
            WorkflowExecution.status == ExecutionStatus.RUNNING,
        )
        .limit(1)
    )
    return found is not None


# ---- Helpers (run inside the caller's transaction) ---------------------------------------


async def _create_execution(
    session: AsyncSession,
    published: workflows.PublishedDefinition,
    *,
    input: dict[str, Any],
    trigger_node_id: str | None,
    idempotency_key: str | None,
    retry_of_id: uuid.UUID | None,
    deadline_s: int,
    trigger_type: TriggerType = TriggerType.MANUAL,
    environment: str | None = None,
    variables: dict[str, Any] | None = None,
) -> tuple[uuid.UUID, bool]:
    definition = published.definition
    blocked = [
        n.id
        for n in definition.nodes
        if (t := NODE_TYPES.get(n.type)) is None
        or (t.category is not NodeCategory.TRIGGER and n.type not in EXECUTABLE_TYPES)
    ]
    if blocked:
        raise UnprocessableError(
            "workflow_not_executable",
            "The workflow contains nodes that cannot run yet",
            {"node_ids": blocked},
        )
    candidates = [n.id for n in definition.nodes if n.type == f"trigger.{trigger_type}"]
    code = f"no_{trigger_type}_trigger"
    if trigger_node_id is not None and trigger_node_id not in candidates:
        raise UnprocessableError(
            code, f"'{trigger_node_id}' is not a {trigger_type} trigger of this version"
        )
    if not candidates:
        raise UnprocessableError(
            code, f"Add a {trigger_type.title()} Trigger to start this workflow that way"
        )
    chosen = trigger_node_id or candidates[0]
    await plans.require(session, published.organization_id, "executions_per_month")

    execution_id = uuid.uuid7()
    org_id = published.organization_id
    inserted = await session.scalar(
        pg_insert(WorkflowExecution)
        .values(
            id=execution_id,
            organization_id=org_id,
            workflow_id=published.workflow_id,
            workflow_version_id=published.version_id,
            # Triggers complete inline, so executions start RUNNING (CREATED/QUEUED reserved).
            status=ExecutionStatus.RUNNING,
            trigger_type=trigger_type,
            trigger_node_id=chosen,
            idempotency_key=idempotency_key,
            retry_of_id=retry_of_id,
            input=input,
            environment=environment,
            variables=variables or {},
            deadline_at=func.now() + timedelta(seconds=deadline_s),
            started_at=func.now(),
        )
        .on_conflict_do_nothing(
            index_elements=["organization_id", "idempotency_key"],
            index_where=text("idempotency_key IS NOT NULL"),
        )
        .returning(WorkflowExecution.id)
    )
    if inserted is None:
        # Lost a race with a concurrent request carrying the same Idempotency-Key.
        assert idempotency_key is not None  # noqa: S101 - only a keyed insert can conflict
        existing = await _find_by_key(session, org_id, idempotency_key)
        if existing is None:  # pragma: no cover - the conflicting row was committed
            raise ConflictError("idempotency_conflict", "Retry the request")
        return existing, False

    now = datetime.now(UTC)
    for node in definition.nodes:
        step = ExecutionStep(
            organization_id=org_id,
            execution_id=execution_id,
            node_id=node.id,
            node_type=node.type,
            max_attempts=_max_attempts(node.type, node.config),
        )
        if node.id == chosen:
            step.status, step.attempt = StepStatus.COMPLETED, 1
            step.input, step.output, step.output_handle = input, input, "out"
            step.started_at = step.finished_at = now
        elif NODE_TYPES[node.type].category is NodeCategory.TRIGGER:
            step.status, step.finished_at = StepStatus.SKIPPED, now
        else:
            step.status = StepStatus.PENDING
        session.add(step)
    _event(session, org_id, execution_id, "execution.started", data={"trigger_node_id": chosen})
    await session.flush()
    execution = await _lock_execution(session, execution_id)
    assert execution is not None  # noqa: S101 - inserted above in this transaction
    await _advance(session, execution)
    return execution_id, True


def _max_attempts(node_type: str, config: dict[str, Any]) -> int:
    if node_type == "data.http_request":
        return HttpRequestConfig.model_validate(config).retry.max_attempts
    return 1


async def _advance(session: AsyncSession, execution: WorkflowExecution) -> None:
    published = await workflows.get_definition_by_version_id(
        session, execution.organization_id, execution.workflow_version_id
    )
    definition = published.definition
    rows = (
        await session.execute(
            select(
                ExecutionStep.id,
                ExecutionStep.node_id,
                ExecutionStep.status,
                ExecutionStep.output_handle,
                ExecutionStep.output,
            ).where(ExecutionStep.execution_id == execution.id)
        )
    ).all()
    ids = {r.node_id: r.id for r in rows}
    views = {r.node_id: StepView(StepStatus(r.status), r.output_handle, r.output) for r in rows}
    changes = graph.advance(definition, views)
    configs = {n.id: n.config for n in definition.nodes}
    types = {n.id: n.type for n in definition.nodes}

    for nid in changes.skipped:
        check_step(StepStatus.PENDING, StepStatus.SKIPPED)
        await _cas_step(
            session,
            ids[nid],
            [ExecutionStep.status == StepStatus.PENDING],
            status=StepStatus.SKIPPED,
        )
        _event(session, execution.organization_id, execution.id, "step.skipped", nid)
        views[nid] = StepView(StepStatus.SKIPPED)
    for nid, node_input in changes.queued.items():
        delay = (
            DelayConfig.model_validate(configs[nid]).seconds if types[nid] == "logic.delay" else 0
        )
        await _enqueue(session, execution, ids[nid], nid, node_input, delay)
        views[nid] = StepView(StepStatus.QUEUED)

    if graph.is_finished(views):
        await _finish_execution(
            session,
            execution,
            ExecutionStatus.COMPLETED,
            output=graph.leaf_outputs(definition, views),
        )


async def _enqueue(
    session: AsyncSession,
    execution: WorkflowExecution,
    step_id: uuid.UUID,
    node_id: str,
    node_input: Any,
    delay_s: float = 0,
) -> None:
    """The only way a step becomes runnable. Future: also writes an outbox `step.ready` row
    in this same transaction so a queue consumer can be woken (ADR-0005)."""
    check_step(StepStatus.PENDING, StepStatus.QUEUED)
    await _cas_step(
        session,
        step_id,
        [ExecutionStep.status == StepStatus.PENDING],
        status=StepStatus.QUEUED,
        input=node_input,
        available_at=func.now() + timedelta(seconds=delay_s),
    )
    data = {"delay_s": delay_s} if delay_s else {}
    _event(session, execution.organization_id, execution.id, "step.queued", node_id, data=data)


async def _fail_step(
    session: AsyncSession,
    execution: WorkflowExecution,
    step_id: uuid.UUID,
    node_id: str,
    attempt: int,
    error: dict[str, Any],
    guard: Sequence[ColumnElement[bool]],
) -> bool:
    """Final failure: route through the node's `error` handle if wired, else fail the run."""
    published = await workflows.get_definition_by_version_id(
        session, execution.organization_id, execution.workflow_version_id
    )
    org_id = execution.organization_id
    if graph.error_route_exists(published.definition, node_id):
        check_step(StepStatus.RUNNING, StepStatus.COMPLETED)
        if not await _cas_step(
            session,
            step_id,
            guard,
            status=StepStatus.COMPLETED,
            output={"error": error},
            output_handle="error",
            error=error,
        ):
            return False
        _event(
            session,
            org_id,
            execution.id,
            "step.completed",
            node_id,
            attempt,
            {"handle": "error", "error": error},
        )
        await _advance(session, execution)
        return True
    check_step(StepStatus.RUNNING, StepStatus.FAILED)
    if not await _cas_step(session, step_id, guard, status=StepStatus.FAILED, error=error):
        return False
    _event(session, org_id, execution.id, "step.failed", node_id, attempt, {"error": error})
    await _finish_execution(
        session,
        execution,
        ExecutionStatus.FAILED,
        error={"code": error.get("code"), "message": error.get("message"), "node_id": node_id},
    )
    return True


async def _finish_execution(
    session: AsyncSession,
    execution: WorkflowExecution,
    status: ExecutionStatus,
    *,
    output: Any = None,
    error: dict[str, Any] | None = None,
) -> bool:
    check_execution(ExecutionStatus(execution.status), status)
    result = await session.execute(
        update(WorkflowExecution)
        .where(
            WorkflowExecution.id == execution.id,
            WorkflowExecution.status == ExecutionStatus.RUNNING,
        )
        .values(status=status, output=output, error=error, finished_at=func.now())
        .execution_options(synchronize_session=False)
    )
    if not result.rowcount:  # type: ignore[attr-defined]
        return False
    # Anything still active is cancelled; clearing the claim makes running workers' heartbeats
    # fail, which cancels their task, and their completion CAS will match nothing.
    await session.execute(
        update(ExecutionStep)
        .where(
            ExecutionStep.execution_id == execution.id,
            ExecutionStep.status.in_(list(STEP_ACTIVE)),
        )
        .values(
            status=StepStatus.CANCELLED, claimed_by=None, claimed_until=None, finished_at=func.now()
        )
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        update(Approval)
        .where(Approval.execution_id == execution.id, Approval.status == "pending")
        .values(status="cancelled", decided_at=func.now())
        .execution_options(synchronize_session=False)
    )
    _event(
        session,
        execution.organization_id,
        execution.id,
        f"execution.{status.lower()}",
        data={"error": error} if error else {},
    )
    await session.refresh(execution)
    return True


async def _cas_step(
    session: AsyncSession,
    step_id: uuid.UUID,
    guard: Sequence[ColumnElement[bool]],
    *,
    status: StepStatus,
    **values: Any,
) -> bool:
    if status in {
        StepStatus.COMPLETED,
        StepStatus.FAILED,
        StepStatus.SKIPPED,
        StepStatus.CANCELLED,
    }:
        values["finished_at"] = func.now()
    if status is not StepStatus.RUNNING:
        values.update(claimed_by=None, claimed_until=None)
    result = await session.execute(
        update(ExecutionStep)
        .where(ExecutionStep.id == step_id, *guard)
        .values(status=status, **values)
        .execution_options(synchronize_session=False)
    )
    return bool(result.rowcount)  # type: ignore[attr-defined]


def _claim_guard(worker_id: str, attempt: int) -> list[ColumnElement[bool]]:
    return [
        ExecutionStep.status == StepStatus.RUNNING,
        ExecutionStep.claimed_by == worker_id,
        ExecutionStep.attempt == attempt,
    ]


def _event(
    session: AsyncSession,
    org_id: uuid.UUID,
    execution_id: uuid.UUID,
    type_: str,
    node_id: str | None = None,
    attempt: int | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    session.add(
        ExecutionEvent(
            organization_id=org_id,
            execution_id=execution_id,
            node_id=node_id,
            attempt=attempt,
            type=type_,
            data=data or {},
        )
    )


async def _lock_execution(
    session: AsyncSession, execution_id: uuid.UUID
) -> WorkflowExecution | None:
    return await session.scalar(
        select(WorkflowExecution)
        .where(WorkflowExecution.id == execution_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def _load(
    session: AsyncSession, org_id: uuid.UUID, execution_id: uuid.UUID
) -> WorkflowExecution:
    execution = await session.scalar(
        select(WorkflowExecution)
        .where(WorkflowExecution.id == execution_id, WorkflowExecution.organization_id == org_id)
        .execution_options(populate_existing=True)
    )
    if execution is None:
        raise NotFoundError("execution_not_found", "Execution not found")
    return execution


async def _find_by_key(session: AsyncSession, org_id: uuid.UUID, key: str) -> uuid.UUID | None:
    return await session.scalar(
        select(WorkflowExecution.id).where(
            WorkflowExecution.organization_id == org_id,
            WorkflowExecution.idempotency_key == key,
        )
    )


def _duration_ms(start: datetime | None, end: datetime | None) -> int | None:
    if start is None or end is None:
        return None
    return int((end - start).total_seconds() * 1000)


def _summary(e: WorkflowExecution, labels: dict[uuid.UUID, tuple[str, int]]) -> ExecutionSummary:
    name, number = labels.get(e.workflow_version_id, ("", 0))
    return ExecutionSummary(
        id=e.id,
        workflow_id=e.workflow_id,
        workflow_name=name,
        workflow_version=number,
        status=e.status,
        trigger_type=e.trigger_type,
        environment=e.environment,
        retry_of_id=e.retry_of_id,
        created_at=e.created_at,
        started_at=e.started_at,
        finished_at=e.finished_at,
        duration_ms=_duration_ms(e.started_at, e.finished_at),
        error=e.error,
    )


def _step_read(s: ExecutionStep, name: str) -> StepRead:
    return StepRead(
        node_id=s.node_id,
        node_name=name,
        node_type=s.node_type,
        status=s.status,
        attempt=s.attempt,
        max_attempts=s.max_attempts,
        input=s.input,
        output=s.output,
        error=s.error,
        output_handle=s.output_handle,
        started_at=s.started_at,
        finished_at=s.finished_at,
        duration_ms=_duration_ms(s.started_at, s.finished_at),
    )
