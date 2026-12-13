"""organization plans

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-12 22:25:01.669891
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("plan", sa.String(length=16), server_default="free", nullable=False),
    )
    # Organizations that existed before plans keep working as they did: they start on Pro
    # (above every count they could have reached in testing). New ones start on Free.
    op.execute("UPDATE organizations SET plan = 'pro'")
    op.create_check_constraint(
        "plan_valid",
        "organizations",
        "plan IN ('free', 'starter', 'pro', 'business', 'enterprise')",
    )


def downgrade() -> None:
    op.drop_constraint("plan_valid", "organizations", type_="check")
    op.drop_column("organizations", "plan")
