"""add robot fields to service records

Revision ID: 7f3c2a9d5e81
Revises: 3a91c0e2d4b8
Create Date: 2026-06-15 10:30:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "7f3c2a9d5e81"
down_revision: Union[str, None] = "3a91c0e2d4b8"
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
    columns = _columns("service_records")
    if not columns:
        return
    if "robot_id" not in columns:
        op.add_column(
            "service_records",
            sa.Column("robot_id", sa.String(length=120), nullable=False, server_default=""),
        )
    if "robot_name" not in columns:
        op.add_column(
            "service_records",
            sa.Column("robot_name", sa.String(length=120), nullable=False, server_default=""),
        )
    if "ix_service_records_robot_id" not in _indexes("service_records"):
        op.create_index("ix_service_records_robot_id", "service_records", ["robot_id"], unique=False)


def downgrade() -> None:
    columns = _columns("service_records")
    if not columns:
        return
    if "ix_service_records_robot_id" in _indexes("service_records"):
        op.drop_index("ix_service_records_robot_id", table_name="service_records")
    if "robot_name" in columns:
        op.drop_column("service_records", "robot_name")
    if "robot_id" in columns:
        op.drop_column("service_records", "robot_id")
