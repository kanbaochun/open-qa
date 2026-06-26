"""add knowledge graph retrieval tables

Revision ID: 2f6a8b9c1d34
Revises: 7f3c2a9d5e81
Create Date: 2026-06-25 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql


revision: str = "2f6a8b9c1d34"
down_revision: Union[str, None] = "7f3c2a9d5e81"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table_name: str) -> bool:
    return inspect(op.get_bind()).has_table(table_name)


def _has_index(table_name: str, index_name: str) -> bool:
    indexes = inspect(op.get_bind()).get_indexes(table_name)
    return any(index["name"] == index_name for index in indexes)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    if not _has_table("knowledge_graph_entities"):
        op.create_table(
            "knowledge_graph_entities",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("knowledge_base_id", sa.Integer(), nullable=False),
            sa.Column("entity_type", sa.String(length=80), server_default="subject", nullable=False),
            sa.Column("name", sa.String(length=300), nullable=False),
            sa.Column("normalized_name", sa.String(length=300), nullable=False),
            sa.Column("description", sa.Text(), server_default="", nullable=False),
            sa.Column("embedding", Vector(1024), nullable=True),
            sa.Column(
                "metadata",
                postgresql.JSONB(astext_type=sa.Text()),
                server_default="{}",
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )

    if not _has_table("knowledge_graph_events"):
        op.create_table(
            "knowledge_graph_events",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("knowledge_base_id", sa.Integer(), nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=False),
            sa.Column("document_chunk_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=500), nullable=False),
            sa.Column("summary", sa.Text(), server_default="", nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("rank", sa.Integer(), server_default="0", nullable=False),
            sa.Column("title_embedding", Vector(1024), nullable=True),
            sa.Column("content_embedding", Vector(1024), nullable=True),
            sa.Column(
                "metadata",
                postgresql.JSONB(astext_type=sa.Text()),
                server_default="{}",
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["document_chunk_id"], ["document_chunks.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )

    if not _has_table("knowledge_graph_event_entities"):
        op.create_table(
            "knowledge_graph_event_entities",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("event_id", sa.Integer(), nullable=False),
            sa.Column("entity_id", sa.Integer(), nullable=False),
            sa.Column("weight", sa.Integer(), server_default="1", nullable=False),
            sa.Column("description", sa.Text(), server_default="", nullable=False),
            sa.Column(
                "metadata",
                postgresql.JSONB(astext_type=sa.Text()),
                server_default="{}",
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["event_id"], ["knowledge_graph_events.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["entity_id"], ["knowledge_graph_entities.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )

    index_specs = [
        ("knowledge_graph_entities", "ix_kg_entities_kb", ["knowledge_base_id"], False),
        (
            "knowledge_graph_entities",
            "uq_kg_entities_kb_type_name",
            ["knowledge_base_id", "entity_type", "normalized_name"],
            True,
        ),
        ("knowledge_graph_events", "ix_kg_events_kb", ["knowledge_base_id"], False),
        ("knowledge_graph_events", "ix_kg_events_document", ["document_id"], False),
        ("knowledge_graph_events", "uq_kg_events_chunk", ["document_chunk_id"], True),
        ("knowledge_graph_event_entities", "ix_kg_event_entities_event", ["event_id"], False),
        ("knowledge_graph_event_entities", "ix_kg_event_entities_entity", ["entity_id"], False),
        (
            "knowledge_graph_event_entities",
            "uq_kg_event_entities_pair",
            ["event_id", "entity_id"],
            True,
        ),
    ]
    for table_name, index_name, columns, unique in index_specs:
        if not _has_index(table_name, index_name):
            op.create_index(index_name, table_name, columns, unique=unique)


def downgrade() -> None:
    if _has_table("knowledge_graph_event_entities"):
        op.drop_table("knowledge_graph_event_entities")
    if _has_table("knowledge_graph_events"):
        op.drop_table("knowledge_graph_events")
    if _has_table("knowledge_graph_entities"):
        op.drop_table("knowledge_graph_entities")
