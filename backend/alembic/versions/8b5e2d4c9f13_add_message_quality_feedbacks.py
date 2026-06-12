"""add message quality feedbacks

Revision ID: 8b5e2d4c9f13
Revises: 6c4a93f1b2d8
Create Date: 2026-06-11 16:20:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "8b5e2d4c9f13"
down_revision: Union[str, None] = "6c4a93f1b2d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "message_quality_feedbacks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("robot_id", sa.String(length=100), nullable=False),
        sa.Column("robot_name", sa.String(length=120), nullable=False),
        sa.Column("service_id", sa.String(length=80), nullable=False),
        sa.Column("assistant_message_id", sa.String(length=120), nullable=False),
        sa.Column("feedback_type", sa.String(length=20), nullable=False),
        sa.Column("user_id", sa.String(length=120), nullable=False),
        sa.Column("user_type", sa.String(length=30), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("robot_id", "service_id", "assistant_message_id", name="uq_quality_feedback_message"),
    )
    op.create_index("ix_message_quality_feedbacks_robot_id", "message_quality_feedbacks", ["robot_id"], unique=False)
    op.create_index("ix_message_quality_feedbacks_service_id", "message_quality_feedbacks", ["service_id"], unique=False)
    op.create_index(
        "ix_message_quality_feedbacks_assistant_message_id",
        "message_quality_feedbacks",
        ["assistant_message_id"],
        unique=False,
    )
    op.create_index(
        "ix_message_quality_feedbacks_feedback_type",
        "message_quality_feedbacks",
        ["feedback_type"],
        unique=False,
    )
    op.create_index("ix_message_quality_feedbacks_user_id", "message_quality_feedbacks", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_message_quality_feedbacks_user_id", table_name="message_quality_feedbacks")
    op.drop_index("ix_message_quality_feedbacks_feedback_type", table_name="message_quality_feedbacks")
    op.drop_index("ix_message_quality_feedbacks_assistant_message_id", table_name="message_quality_feedbacks")
    op.drop_index("ix_message_quality_feedbacks_service_id", table_name="message_quality_feedbacks")
    op.drop_index("ix_message_quality_feedbacks_robot_id", table_name="message_quality_feedbacks")
    op.drop_table("message_quality_feedbacks")
