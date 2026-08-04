"""add hindsight memory outbox

Revision ID: 5f8a1c3d7b20
Revises: 2c7e9a4b1d60
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5f8a1c3d7b20"
down_revision: Union[str, None] = "2c7e9a4b1d60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hindsight_memory_outbox",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("operation_key", sa.String(length=180), nullable=False),
        sa.Column("bank_id", sa.String(length=160), nullable=False),
        sa.Column("document_id", sa.String(length=240), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("context", sa.String(length=240), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("operation_key", name="uq_hindsight_memory_outbox_operation_key"),
    )
    op.create_index(
        "ix_hindsight_memory_outbox_bank_id",
        "hindsight_memory_outbox",
        ["bank_id"],
        unique=False,
    )
    op.create_index(
        "ix_hindsight_memory_outbox_status",
        "hindsight_memory_outbox",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_hindsight_memory_outbox_next_attempt_at",
        "hindsight_memory_outbox",
        ["next_attempt_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_hindsight_memory_outbox_next_attempt_at", table_name="hindsight_memory_outbox")
    op.drop_index("ix_hindsight_memory_outbox_status", table_name="hindsight_memory_outbox")
    op.drop_index("ix_hindsight_memory_outbox_bank_id", table_name="hindsight_memory_outbox")
    op.drop_table("hindsight_memory_outbox")

