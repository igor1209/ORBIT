"""execution engine: workflow_executions, execution_steps, execution_events (ADR-0005)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12 13:36:57.815259
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # FK target for workflow_executions: (version, workflow, tenant) must agree.
    op.create_unique_constraint(
        "uq_workflow_versions_id_workflow_org",
        "workflow_versions",
        ["id", "workflow_id", "organization_id"],
    )
    op.create_table(
        "workflow_executions",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("workflow_id", sa.Uuid(), nullable=False),
        sa.Column("workflow_version_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("trigger_type", sa.String(length=16), nullable=False),
        sa.Column("trigger_node_id", sa.String(length=64), nullable=True),
        sa.Column("idempotency_key", sa.String(length=200), nullable=True),
        sa.Column("retry_of_id", sa.Uuid(), nullable=True),
        sa.Column(
            "input",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "variables",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("output", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(finished_at IS NOT NULL) = (status IN ('CANCELLED', 'COMPLETED', 'FAILED', 'TIMED_OUT'))",
            name=op.f("ck_workflow_executions_finished_at_matches_status"),
        ),
        sa.CheckConstraint(
            "status IN ('CANCELLED', 'COMPLETED', 'CREATED', 'FAILED', 'PAUSED', 'QUEUED', 'RUNNING', 'TIMED_OUT', 'WAITING')",
            name=op.f("ck_workflow_executions_status_valid"),
        ),
        sa.CheckConstraint(
            "trigger_type IN ('manual', 'schedule', 'webhook')",
            name=op.f("ck_workflow_executions_trigger_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["retry_of_id", "organization_id"],
            ["workflow_executions.id", "workflow_executions.organization_id"],
            name="fk_workflow_executions_retry_of_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["workflow_id", "organization_id"],
            ["workflows.id", "workflows.organization_id"],
            name="fk_workflow_executions_workflow_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["workflow_version_id", "workflow_id", "organization_id"],
            [
                "workflow_versions.id",
                "workflow_versions.workflow_id",
                "workflow_versions.organization_id",
            ],
            name="fk_workflow_executions_version_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_executions")),
        sa.UniqueConstraint(
            "id", "organization_id", name="uq_workflow_executions_id_organization_id"
        ),
    )
    op.create_index(
        "ix_workflow_executions_org_created",
        "workflow_executions",
        ["organization_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_workflow_executions_org_workflow_created",
        "workflow_executions",
        ["organization_id", "workflow_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_workflow_executions_running_deadline",
        "workflow_executions",
        ["deadline_at"],
        unique=False,
        postgresql_where=sa.text("status = 'RUNNING'"),
    )
    op.create_index(
        "uq_workflow_executions_idempotency",
        "workflow_executions",
        ["organization_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_table(
        "execution_events",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.String(length=64), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=True),
        sa.Column("type", sa.String(length=40), nullable=False),
        sa.Column(
            "data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["execution_id", "organization_id"],
            ["workflow_executions.id", "workflow_executions.organization_id"],
            name="fk_execution_events_execution_tenant",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_execution_events")),
    )
    op.create_index(
        "ix_execution_events_execution_id", "execution_events", ["execution_id", "id"], unique=False
    )
    op.create_table(
        "execution_steps",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.String(length=64), nullable=False),
        sa.Column("node_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempt", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claimed_by", sa.String(length=100), nullable=True),
        sa.Column("claimed_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expirations", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("input", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("output", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("output_handle", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(finished_at IS NOT NULL) = (status IN ('CANCELLED', 'COMPLETED', 'FAILED', 'SKIPPED'))",
            name=op.f("ck_execution_steps_finished_at_matches_status"),
        ),
        sa.CheckConstraint(
            "(status = 'RUNNING') = (claimed_by IS NOT NULL AND claimed_until IS NOT NULL)",
            name=op.f("ck_execution_steps_claim_matches_status"),
        ),
        sa.CheckConstraint(
            "status <> 'QUEUED' OR available_at IS NOT NULL",
            name=op.f("ck_execution_steps_queued_has_available_at"),
        ),
        sa.CheckConstraint(
            "status IN ('CANCELLED', 'COMPLETED', 'FAILED', 'PENDING', 'QUEUED', 'RUNNING', 'SKIPPED')",
            name=op.f("ck_execution_steps_status_valid"),
        ),
        sa.CheckConstraint("attempt >= 0", name=op.f("ck_execution_steps_attempt_non_negative")),
        sa.CheckConstraint(
            "max_attempts >= 1", name=op.f("ck_execution_steps_max_attempts_positive")
        ),
        sa.ForeignKeyConstraint(
            ["execution_id", "organization_id"],
            ["workflow_executions.id", "workflow_executions.organization_id"],
            name="fk_execution_steps_execution_tenant",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_execution_steps")),
        sa.UniqueConstraint("execution_id", "node_id", name="uq_execution_steps_execution_node"),
    )
    op.create_index(
        "ix_execution_steps_queued_available",
        "execution_steps",
        ["available_at"],
        unique=False,
        postgresql_where=sa.text("status = 'QUEUED'"),
    )
    op.create_index(
        "ix_execution_steps_running_claimed_until",
        "execution_steps",
        ["claimed_until"],
        unique=False,
        postgresql_where=sa.text("status = 'RUNNING'"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_execution_steps_running_claimed_until",
        table_name="execution_steps",
        postgresql_where=sa.text("status = 'RUNNING'"),
    )
    op.drop_index(
        "ix_execution_steps_queued_available",
        table_name="execution_steps",
        postgresql_where=sa.text("status = 'QUEUED'"),
    )
    op.drop_table("execution_steps")
    op.drop_index("ix_execution_events_execution_id", table_name="execution_events")
    op.drop_table("execution_events")
    op.drop_index(
        "uq_workflow_executions_idempotency",
        table_name="workflow_executions",
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.drop_index(
        "ix_workflow_executions_running_deadline",
        table_name="workflow_executions",
        postgresql_where=sa.text("status = 'RUNNING'"),
    )
    op.drop_index("ix_workflow_executions_org_workflow_created", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_org_created", table_name="workflow_executions")
    op.drop_table("workflow_executions")
    op.drop_constraint("uq_workflow_versions_id_workflow_org", "workflow_versions", type_="unique")
