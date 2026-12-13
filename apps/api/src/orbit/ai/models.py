import uuid
from datetime import datetime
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
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, IdMixin, TimestampMixin


class Credential(IdMixin, TimestampMixin, Base):
    """An encrypted secret (e.g. a model provider API key). The plaintext is never returned."""

    __tablename__ = "credentials"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_credentials_org_name"),
        UniqueConstraint("id", "organization_id", name="uq_credentials_id_organization_id"),
        CheckConstraint("provider IN ('anthropic')", name="provider_valid"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class Agent(IdMixin, TimestampMixin, Base):
    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_agents_org_name"),
        UniqueConstraint("id", "organization_id", name="uq_agents_id_organization_id"),
        ForeignKeyConstraint(
            ["credential_id", "organization_id"],
            ["credentials.id", "credentials.organization_id"],
            ondelete="RESTRICT",
            name="fk_agents_credential_tenant",
        ),
        CheckConstraint("status IN ('active', 'paused')", name="status_valid"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    credential_id: Mapped[uuid.UUID | None] = mapped_column()
    tools: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    delegates: Mapped[list[str]] = mapped_column(JSONB, nullable=False)  # agent names
    max_iterations: Mapped[int] = mapped_column(Integer, nullable=False)
    max_tool_calls: Mapped[int] = mapped_column(Integer, nullable=False)
    max_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")


class AICall(IdMixin, Base):
    """One model request, as reported by the provider. Append-only usage ledger."""

    __tablename__ = "ai_calls"
    __table_args__ = (
        Index("ix_ai_calls_org_created", "organization_id", "created_at"),
        Index("ix_ai_calls_execution", "execution_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    agent_id: Mapped[uuid.UUID | None] = mapped_column()
    execution_id: Mapped[uuid.UUID | None] = mapped_column()
    node_id: Mapped[str | None] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # ok | error
    error_code: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_calls: Mapped[list[Any]] = mapped_column(JSONB, nullable=False)  # tool names
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
