"""add consultation metrics

Revision ID: 9b2c6d8a4f10
Revises: f7493ada3451
Create Date: 2026-06-10 10:05:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "9b2c6d8a4f10"
down_revision: Union[str, None] = "f7493ada3451"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "consultation_metrics",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("response_ms", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("knowledge_base_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_consultation_metrics_created_at",
        "consultation_metrics",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_consultation_metrics_status",
        "consultation_metrics",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_consultation_metrics_status", table_name="consultation_metrics")
    op.drop_index("ix_consultation_metrics_created_at", table_name="consultation_metrics")
    op.drop_table("consultation_metrics")
