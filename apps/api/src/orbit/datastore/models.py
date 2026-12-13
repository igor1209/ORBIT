import uuid
from typing import Any

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, IdMixin, TimestampMixin


class DataRecord(IdMixin, TimestampMixin, Base):
    """A JSON document a workflow saved with the Data Store node, keyed per collection."""

    __tablename__ = "data_records"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "collection", "key", name="uq_data_records_org_collection_key"
        ),
        Index(
            "ix_data_records_org_collection_updated", "organization_id", "collection", "updated_at"
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    collection: Mapped[str] = mapped_column(String(64), nullable=False)
    key: Mapped[str] = mapped_column(String(500), nullable=False)
    data: Mapped[Any] = mapped_column(JSONB, nullable=False)
