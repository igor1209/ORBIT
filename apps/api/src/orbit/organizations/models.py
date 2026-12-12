from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, IdMixin, TimestampMixin


class Organization(IdMixin, TimestampMixin, Base):
    """Tenant root. Every tenant-owned row references organizations.id."""

    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(63), nullable=False, unique=True)
