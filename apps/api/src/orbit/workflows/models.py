import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from orbit.core.db import Base, IdMixin, TimestampMixin


class VersionState(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"


class Workflow(IdMixin, TimestampMixin, Base):
    __tablename__ = "workflows"
    __table_args__ = (
        # Target for the tenant-consistent composite FK from workflow_versions.
        UniqueConstraint("id", "organization_id", name="uq_workflows_id_organization_id"),
        Index("ix_workflows_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # SHA-256 of the public webhook token; the token itself is shown once and never stored.
    webhook_token_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32), unique=True)

    versions: Mapped[list[WorkflowVersion]] = relationship(
        back_populates="workflow", order_by="WorkflowVersion.version", lazy="raise"
    )


class WorkflowVersion(IdMixin, TimestampMixin, Base):
    """Immutable once published. Nodes and edges live inside `definition` (ADR-0003)."""

    __tablename__ = "workflow_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workflow_id", "organization_id"],
            ["workflows.id", "workflows.organization_id"],
            ondelete="CASCADE",
            name="fk_workflow_versions_workflow_tenant",
        ),
        UniqueConstraint("workflow_id", "version", name="uq_workflow_versions_workflow_version"),
        # Target for the tenant-consistent composite FK from workflow_executions.
        UniqueConstraint(
            "id", "workflow_id", "organization_id", name="uq_workflow_versions_id_workflow_org"
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("state IN ('draft', 'published')", name="state_valid"),
        CheckConstraint(
            "(state = 'published') = (published_at IS NOT NULL)", name="published_at_matches_state"
        ),
        # At most one editable draft per workflow.
        Index(
            "uq_workflow_versions_one_draft",
            "workflow_id",
            unique=True,
            postgresql_where=text("state = 'draft'"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    workflow_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    workflow: Mapped[Workflow] = relationship(back_populates="versions", lazy="raise")
