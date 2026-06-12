"""add message ids to service records and annotations

Revision ID: d91f6b0c4a2e
Revises: b7d2c61ea934
Create Date: 2026-06-10 12:05:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d91f6b0c4a2e"
down_revision: Union[str, None] = "b7d2c61ea934"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("service_records", sa.Column("user_message_id", sa.String(length=120), nullable=True))
    op.add_column("service_records", sa.Column("assistant_message_id", sa.String(length=120), nullable=True))
    op.execute("UPDATE service_records SET user_message_id = 'legacy_user_' || id WHERE user_message_id IS NULL")
    op.execute("UPDATE service_records SET assistant_message_id = 'legacy_assistant_' || id WHERE assistant_message_id IS NULL")
    op.alter_column("service_records", "user_message_id", nullable=False)
    op.alter_column("service_records", "assistant_message_id", nullable=False)
    op.create_index("ix_service_records_user_message_id", "service_records", ["user_message_id"], unique=False)
    op.create_index("ix_service_records_assistant_message_id", "service_records", ["assistant_message_id"], unique=False)

    op.add_column("annotations", sa.Column("user_message_id", sa.String(length=120), nullable=True))
    op.add_column("annotations", sa.Column("assistant_message_id", sa.String(length=120), nullable=True))
    op.execute("UPDATE annotations SET user_message_id = 'legacy_user_' || service_record_id WHERE user_message_id IS NULL")
    op.execute("UPDATE annotations SET assistant_message_id = 'legacy_assistant_' || service_record_id WHERE assistant_message_id IS NULL")
    op.alter_column("annotations", "user_message_id", nullable=False)
    op.alter_column("annotations", "assistant_message_id", nullable=False)


def downgrade() -> None:
    op.drop_column("annotations", "assistant_message_id")
    op.drop_column("annotations", "user_message_id")
    op.drop_index("ix_service_records_assistant_message_id", table_name="service_records")
    op.drop_index("ix_service_records_user_message_id", table_name="service_records")
    op.drop_column("service_records", "assistant_message_id")
    op.drop_column("service_records", "user_message_id")
