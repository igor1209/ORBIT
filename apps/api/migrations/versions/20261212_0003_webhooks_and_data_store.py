"""webhooks and data store

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12 20:59:21.848425
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_records",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("collection", sa.String(length=64), nullable=False),
        sa.Column("key", sa.String(length=500), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_data_records_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_records")),
        sa.UniqueConstraint(
            "organization_id", "collection", "key", name="uq_data_records_org_collection_key"
        ),
    )
    op.create_index(
        "ix_data_records_org_collection_updated",
        "data_records",
        ["organization_id", "collection", "updated_at"],
        unique=False,
    )
    op.add_column(
        "workflows", sa.Column("webhook_token_hash", sa.LargeBinary(length=32), nullable=True)
    )
    op.create_unique_constraint(
        op.f("uq_workflows_webhook_token_hash"), "workflows", ["webhook_token_hash"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("uq_workflows_webhook_token_hash"), "workflows", type_="unique")
    op.drop_column("workflows", "webhook_token_hash")
    op.drop_index("ix_data_records_org_collection_updated", table_name="data_records")
    op.drop_table("data_records")
