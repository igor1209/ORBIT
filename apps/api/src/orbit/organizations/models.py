from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, IdMixin, TimestampMixin


class Organization(IdMixin, TimestampMixin, Base):
    """Tenant root. Every tenant-owned row references organizations.id."""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint(
            "plan IN ('free', 'starter', 'pro', 'business', 'enterprise')", name="plan_valid"
        ),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(63), nullable=False, unique=True)
    # Changed only by an operator (python -m orbit.billing.set_plan) until billing exists.
    plan: Mapped[str] = mapped_column(String(16), nullable=False, server_default="free")
