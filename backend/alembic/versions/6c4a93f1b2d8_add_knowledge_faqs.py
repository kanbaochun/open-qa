"""add knowledge faqs

Revision ID: 6c4a93f1b2d8
Revises: e46f1d2c9a70
Create Date: 2026-06-11 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "6c4a93f1b2d8"
down_revision: Union[str, None] = "e46f1d2c9a70"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table_name: str) -> bool:
    return inspect(op.get_bind()).has_table(table_name)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    if not _has_table("knowledge_faqs"):
        op.create_table(
            "knowledge_faqs",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("knowledge_base_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("answer", sa.Text(), nullable=False),
            sa.Column(
                "similar_questions",
                postgresql.JSONB(astext_type=sa.Text()),
                server_default="[]",
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_knowledge_faqs_knowledge_base_id",
            "knowledge_faqs",
            ["knowledge_base_id"],
            unique=False,
        )

    if not _has_table("knowledge_faq_chunks"):
        op.create_table(
            "knowledge_faq_chunks",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("faq_id", sa.Integer(), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("embedding", Vector(1024), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["faq_id"], ["knowledge_faqs.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_knowledge_faq_chunks_faq_id",
            "knowledge_faq_chunks",
            ["faq_id"],
            unique=False,
        )


def downgrade() -> None:
    if _has_table("knowledge_faq_chunks"):
        op.drop_table("knowledge_faq_chunks")
    if _has_table("knowledge_faqs"):
        op.drop_table("knowledge_faqs")
