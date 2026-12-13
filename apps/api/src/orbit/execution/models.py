import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, IdMixin, TimestampMixin
from orbit.execution.states import (
    EXECUTION_TERMINAL,
    STEP_TERMINAL,
    ExecutionStatus,
    StepStatus,
    TriggerType,
)


def _in(column: str, values: frozenset[str] | list[str]) -> str:
    return f"{column} IN ({', '.join(repr(str(v)) for v in sorted(values))})"


class WorkflowExecution(IdMixin, TimestampMixin, Base):
    """One run of one published workflow version. Work state lives in execution_steps."""

    __tablename__ = "workflow_executions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workflow_version_id", "workflow_id", "organization_id"],
            [
                "workflow_versions.id",
                "workflow_versions.workflow_id",
                "workflow_versions.organization_id",
            ],
            ondelete="RESTRICT",
            name="fk_workflow_executions_version_tenant",
        ),
        ForeignKeyConstraint(
            ["workflow_id", "organization_id"],
            ["workflows.id", "workflows.organization_id"],
            ondelete="RESTRICT",
            name="fk_workflow_executions_workflow_tenant",
        ),
        ForeignKeyConstraint(
            ["retry_of_id", "organization_id"],
            ["workflow_executions.id", "workflow_executions.organization_id"],
            name="fk_workflow_executions_retry_of_tenant",
        ),
        UniqueConstraint("id", "organization_id", name="uq_workflow_executions_id_organization_id"),
        CheckConstraint(_in("status", [s.value for s in ExecutionStatus]), name="status_valid"),
        CheckConstraint(_in("trigger_type", [t.value for t in TriggerType]), name="trigger_valid"),
        CheckConstraint(
            f"(finished_at IS NOT NULL) = ({_in('status', EXECUTION_TERMINAL)})",
            name="finished_at_matches_status",
        ),
        Index(
            "uq_workflow_executions_idempotency",
            "organization_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_workflow_executions_org_created", "organization_id", text("created_at DESC")),
        Index(
            "ix_workflow_executions_org_workflow_created",
            "organization_id",
            "workflow_id",
            text("created_at DESC"),
        ),
        Index(
            "ix_workflow_executions_running_deadline",
            "deadline_at",
            postgresql_where=text("status = 'RUNNING'"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    workflow_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    workflow_version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(16), nullable=False)
    trigger_node_id: Mapped[str | None] = mapped_column(String(64))
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    retry_of_id: Mapped[uuid.UUID | None] = mapped_column()
    environment: Mapped[str | None] = mapped_column(String(16))
    input: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    variables: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    output: Mapped[Any | None] = mapped_column(JSONB)
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # {code, message, node_id}
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExecutionStep(IdMixin, TimestampMixin, Base):
    """One node of one execution. Created for every node at trigger time; it is the work item."""

    __tablename__ = "execution_steps"
    __table_args__ = (
        ForeignKeyConstraint(
            ["execution_id", "organization_id"],
            ["workflow_executions.id", "workflow_executions.organization_id"],
            ondelete="CASCADE",
            name="fk_execution_steps_execution_tenant",
        ),
        UniqueConstraint("execution_id", "node_id", name="uq_execution_steps_execution_node"),
        CheckConstraint(_in("status", [s.value for s in StepStatus]), name="status_valid"),
        CheckConstraint("attempt >= 0", name="attempt_non_negative"),
        CheckConstraint("max_attempts >= 1", name="max_attempts_positive"),
        CheckConstraint(
            "(status = 'RUNNING') = (claimed_by IS NOT NULL AND claimed_until IS NOT NULL)",
            name="claim_matches_status",
        ),
        CheckConstraint(
            "status <> 'QUEUED' OR available_at IS NOT NULL", name="queued_has_available_at"
        ),
        CheckConstraint(
            f"(finished_at IS NOT NULL) = ({_in('status', STEP_TERMINAL)})",
            name="finished_at_matches_status",
        ),
        Index(
            "ix_execution_steps_queued_available",
            "available_at",
            postgresql_where=text("status = 'QUEUED'"),
        ),
        Index(  # per-organization running count in the claim (fairness cap)
            "ix_execution_steps_running_org",
            "organization_id",
            postgresql_where=text("status = 'RUNNING'"),
        ),
        Index(
            "ix_execution_steps_running_claimed_until",
            "claimed_until",
            postgresql_where=text("status = 'RUNNING'"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    node_id: Mapped[str] = mapped_column(String(64), nullable=False)
    node_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claimed_by: Mapped[str | None] = mapped_column(String(100))
    claimed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_expirations: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    input: Mapped[Any | None] = mapped_column(JSONB)
    output: Mapped[Any | None] = mapped_column(JSONB)
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    output_handle: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExecutionEvent(IdMixin, Base):
    """Append-only history: transitions, attempts, reclaims. Polled by the UI (id is uuid7)."""

    __tablename__ = "execution_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["execution_id", "organization_id"],
            ["workflow_executions.id", "workflow_executions.organization_id"],
            ondelete="CASCADE",
            name="fk_execution_events_execution_tenant",
        ),
        Index("ix_execution_events_execution_id", "execution_id", "id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    node_id: Mapped[str | None] = mapped_column(String(64))
    attempt: Mapped[int | None] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Approval(IdMixin, TimestampMixin, Base):
    """A human decision a Request Approval step waits for. One per step."""

    __tablename__ = "approvals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["execution_id", "organization_id"],
            ["workflow_executions.id", "workflow_executions.organization_id"],
            ondelete="CASCADE",
            name="fk_approvals_execution_tenant",
        ),
        UniqueConstraint("execution_id", "node_id", name="uq_approvals_execution_node"),
        CheckConstraint(
            _in("status", ["pending", "approved", "rejected", "cancelled"]), name="status_valid"
        ),
        Index("ix_approvals_org_status_created", "organization_id", "status", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    execution_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    node_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    details: Mapped[Any] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    comment: Mapped[str | None] = mapped_column(String(2000))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
