"""store parsed markdown intermediate result

Revision ID: 2c7e9a4b1d60
Revises: 1a2b3c4d5e6f
Create Date: 2026-08-04 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql


revision: str = "2c7e9a4b1d60"
down_revision: Union[str, None] = "1a2b3c4d5e6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table_name: str, column_name: str) -> bool:
    columns = inspect(op.get_bind()).get_columns(table_name)
    return any(column["name"] == column_name for column in columns)


def upgrade() -> None:
    if not _has_column("documents", "parsed_markdown"):
        op.add_column("documents", sa.Column("parsed_markdown", sa.Text(), nullable=True))
    if not _has_column("documents", "parse_engine"):
        op.add_column("documents", sa.Column("parse_engine", sa.String(length=50), nullable=True))
    if not _has_column("documents", "parse_model"):
        op.add_column("documents", sa.Column("parse_model", sa.String(length=200), nullable=True))
    if not _has_column("documents", "parse_version"):
        op.add_column("documents", sa.Column("parse_version", sa.String(length=100), nullable=True))
    if not _has_column("documents", "parse_metadata"):
        op.add_column(
            "documents",
            sa.Column(
                "parse_metadata",
                postgresql.JSONB(astext_type=sa.Text()),
                server_default=sa.text("'{}'::jsonb"),
                nullable=False,
            ),
        )
    if not _has_column("documents", "parsed_at"):
        op.add_column(
            "documents",
            sa.Column("parsed_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    for column_name in (
        "parsed_at",
        "parse_metadata",
        "parse_version",
        "parse_model",
        "parse_engine",
        "parsed_markdown",
    ):
        if _has_column("documents", column_name):
            op.drop_column("documents", column_name)
