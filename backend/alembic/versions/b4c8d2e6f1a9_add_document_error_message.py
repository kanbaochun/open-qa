"""add document error message

Revision ID: b4c8d2e6f1a9
Revises: 9a7b3c2d1e45
Create Date: 2026-06-29 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "b4c8d2e6f1a9"
down_revision: Union[str, None] = "9a7b3c2d1e45"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table_name: str, column_name: str) -> bool:
    columns = inspect(op.get_bind()).get_columns(table_name)
    return any(column["name"] == column_name for column in columns)


def upgrade() -> None:
    if not _has_column("documents", "error_message"):
        op.add_column("documents", sa.Column("error_message", sa.Text(), nullable=True))


def downgrade() -> None:
    if _has_column("documents", "error_message"):
        op.drop_column("documents", "error_message")
