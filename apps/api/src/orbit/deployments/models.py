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

ENVIRONMENTS = ("development", "staging", "production")


class EnvironmentVariables(IdMixin, TimestampMixin, Base):
    """Non-secret variables of one scope: `global` or an environment.

    Secrets stay in credentials: variables are copied into each execution and shown there.
    """

    __tablename__ = "environment_variables"
    __table_args__ = (
        UniqueConstraint("organization_id", "scope", name="uq_environment_variables_org_scope"),
        CheckConstraint(
            "scope IN ('global', 'development', 'staging', 'production')", name="scope_valid"
        ),
        ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    variables: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class Deployment(IdMixin, Base):
    """Append-only: the latest row per (workflow, environment) is what runs there."""

    __tablename__ = "deployments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workflow_version_id", "workflow_id", "organization_id"],
            [
                "workflow_versions.id",
                "workflow_versions.workflow_id",
                "workflow_versions.organization_id",
            ],
            ondelete="RESTRICT",
            name="fk_deployments_version_tenant",
        ),
        CheckConstraint(
            "environment IN ('development', 'staging', 'production')", name="environment_valid"
        ),
        Index("ix_deployments_workflow_env", "workflow_id", "environment", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    workflow_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    workflow_version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_version: Mapped[int | None] = mapped_column(Integer)
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
    deployed_by: Mapped[str] = mapped_column(String(400), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
