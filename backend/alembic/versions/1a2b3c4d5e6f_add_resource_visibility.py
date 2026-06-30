"""add resource visibility

Revision ID: 1a2b3c4d5e6f
Revises: c91a4d7e8b20
Create Date: 2026-07-01 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql


revision: str = "1a2b3c4d5e6f"
down_revision: Union[str, None] = "c91a4d7e8b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table_name: str, column_name: str) -> bool:
    columns = inspect(op.get_bind()).get_columns(table_name)
    return any(column["name"] == column_name for column in columns)


def upgrade() -> None:
    if not _has_column("knowledge_bases", "visibility_mode"):
        op.add_column(
            "knowledge_bases",
            sa.Column(
                "visibility_mode",
                sa.String(length=20),
                nullable=False,
                server_default="all",
            ),
        )
    if not _has_column("knowledge_bases", "visible_user_ids"):
        op.add_column(
            "knowledge_bases",
            sa.Column(
                "visible_user_ids",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default="[]",
            ),
        )


def downgrade() -> None:
    if _has_column("knowledge_bases", "visible_user_ids"):
        op.drop_column("knowledge_bases", "visible_user_ids")
    if _has_column("knowledge_bases", "visibility_mode"):
        op.drop_column("knowledge_bases", "visibility_mode")
