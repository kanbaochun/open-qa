"""add service records

Revision ID: a53e8b4f2c91
Revises: f2a1c4b7d908
Create Date: 2026-06-10 11:20:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a53e8b4f2c91"
down_revision: Union[str, None] = "f2a1c4b7d908"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "service_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("service_id", sa.String(length=80), nullable=False),
        sa.Column("user_id", sa.String(length=120), nullable=False),
        sa.Column("user_type", sa.String(length=30), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_service_records_service_id", "service_records", ["service_id"], unique=False)
    op.create_index("ix_service_records_user_id", "service_records", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_service_records_user_id", table_name="service_records")
    op.drop_index("ix_service_records_service_id", table_name="service_records")
    op.drop_table("service_records")
