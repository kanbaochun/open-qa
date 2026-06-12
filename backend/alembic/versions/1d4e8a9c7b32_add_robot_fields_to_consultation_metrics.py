"""add robot fields to consultation metrics

Revision ID: 1d4e8a9c7b32
Revises: 8b5e2d4c9f13
Create Date: 2026-06-11 16:20:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


# revision identifiers, used by Alembic.
revision: str = "1d4e8a9c7b32"
down_revision: Union[str, None] = "8b5e2d4c9f13"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table_name: str) -> set[str]:
    bind = op.get_bind()
    inspector = inspect(bind)
    if table_name not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table_name)}


def _indexes(table_name: str) -> set[str]:
    bind = op.get_bind()
    inspector = inspect(bind)
    if table_name not in inspector.get_table_names():
        return set()
    return {index["name"] for index in inspector.get_indexes(table_name)}


def upgrade() -> None:
    columns = _columns("consultation_metrics")
    if not columns:
        return
    if "robot_id" not in columns:
        op.add_column(
            "consultation_metrics",
            sa.Column("robot_id", sa.String(length=100), nullable=False, server_default=""),
        )
    if "robot_name" not in columns:
        op.add_column(
            "consultation_metrics",
            sa.Column("robot_name", sa.String(length=120), nullable=False, server_default=""),
        )
    if "ix_consultation_metrics_robot_id" not in _indexes("consultation_metrics"):
        op.create_index(
            "ix_consultation_metrics_robot_id",
            "consultation_metrics",
            ["robot_id"],
            unique=False,
        )


def downgrade() -> None:
    columns = _columns("consultation_metrics")
    if not columns:
        return
    if "ix_consultation_metrics_robot_id" in _indexes("consultation_metrics"):
        op.drop_index("ix_consultation_metrics_robot_id", table_name="consultation_metrics")
    if "robot_name" in columns:
        op.drop_column("consultation_metrics", "robot_name")
    if "robot_id" in columns:
        op.drop_column("consultation_metrics", "robot_id")
