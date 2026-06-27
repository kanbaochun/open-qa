"""add document chunk metadata

Revision ID: 4d7b2c9e1a63
Revises: 2f6a8b9c1d34
Create Date: 2026-06-27 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision: str = "4d7b2c9e1a63"
down_revision: Union[str, None] = "2f6a8b9c1d34"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table_name: str, column_name: str) -> bool:
    columns = inspect(op.get_bind()).get_columns(table_name)
    return any(column["name"] == column_name for column in columns)


def upgrade() -> None:
    if not _has_column("document_chunks", "filename"):
        op.add_column("document_chunks", sa.Column("filename", sa.String(length=500), nullable=True))
    if not _has_column("document_chunks", "total_chunks"):
        op.add_column("document_chunks", sa.Column("total_chunks", sa.Integer(), nullable=True))
    if not _has_column("document_chunks", "summary"):
        op.add_column("document_chunks", sa.Column("summary", sa.Text(), nullable=True))
    if not _has_column("document_chunks", "chunk_content"):
        op.add_column("document_chunks", sa.Column("chunk_content", sa.Text(), nullable=True))
    if not _has_column("document_chunks", "search_chunk"):
        op.add_column("document_chunks", sa.Column("search_chunk", sa.Text(), nullable=True))

    op.execute(
        """
        WITH chunk_counts AS (
            SELECT document_id, COUNT(*)::integer AS total_chunks
            FROM document_chunks
            GROUP BY document_id
        ),
        source_rows AS (
            SELECT
                dc.id,
                d.filename,
                regexp_replace(d.filename, '\\.[^.]*$', '') AS display_filename,
                COALESCE(dc.total_chunks, NULLIF(d.chunk_count, 0), cc.total_chunks, 1) AS total_chunks,
                COALESCE(dc.chunk_content, dc.content, '') AS source_text
            FROM document_chunks AS dc
            JOIN documents AS d ON d.id = dc.document_id
            LEFT JOIN chunk_counts AS cc ON cc.document_id = d.id
        ),
        normalized_rows AS (
            SELECT
                id,
                filename,
                display_filename,
                total_chunks,
                CASE
                    WHEN source_text LIKE '%【切片摘要】%' AND source_text LIKE '%【切片正文】%'
                    THEN NULLIF(
                        btrim(split_part(split_part(source_text, E'【切片摘要】\\n', 2), E'\\n\\n【切片正文】', 1)),
                        ''
                    )
                    ELSE NULL
                END AS extracted_summary,
                CASE
                    WHEN source_text LIKE '%【切片正文】%'
                    THEN btrim(split_part(source_text, E'【切片正文】\\n', 2))
                    ELSE btrim(source_text)
                END AS extracted_content
            FROM source_rows
        )
        UPDATE document_chunks AS dc
        SET
            filename = COALESCE(dc.filename, nr.filename),
            total_chunks = COALESCE(dc.total_chunks, nr.total_chunks),
            summary = COALESCE(NULLIF(dc.summary, ''), nr.extracted_summary, '文档片段'),
            chunk_content = COALESCE(NULLIF(nr.extracted_content, ''), '文档片段'),
            search_chunk = CONCAT(
                '【文件名】', E'\\n', nr.display_filename, E'\\n\\n',
                '【切片摘要】', E'\\n', COALESCE(NULLIF(dc.summary, ''), nr.extracted_summary, '文档片段'), E'\\n\\n',
                '【切片正文】', E'\\n', COALESCE(NULLIF(nr.extracted_content, ''), '文档片段')
            )
        FROM normalized_rows AS nr
        WHERE dc.id = nr.id
        """
    )

    op.alter_column("document_chunks", "filename", nullable=False)
    op.alter_column("document_chunks", "total_chunks", nullable=False)
    op.alter_column("document_chunks", "summary", nullable=False)
    op.alter_column("document_chunks", "chunk_content", nullable=False)
    op.alter_column("document_chunks", "search_chunk", nullable=False)
    if _has_column("document_chunks", "content"):
        op.drop_column("document_chunks", "content")


def downgrade() -> None:
    if not _has_column("document_chunks", "content"):
        op.add_column("document_chunks", sa.Column("content", sa.Text(), nullable=True))
        op.execute("UPDATE document_chunks SET content = search_chunk")
        op.alter_column("document_chunks", "content", nullable=False)
    if _has_column("document_chunks", "search_chunk"):
        op.drop_column("document_chunks", "search_chunk")
    if _has_column("document_chunks", "chunk_content"):
        op.drop_column("document_chunks", "chunk_content")
    if _has_column("document_chunks", "summary"):
        op.drop_column("document_chunks", "summary")
    if _has_column("document_chunks", "total_chunks"):
        op.drop_column("document_chunks", "total_chunks")
    if _has_column("document_chunks", "filename"):
        op.drop_column("document_chunks", "filename")
