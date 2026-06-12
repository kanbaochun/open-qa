"""add annotation tasks

Revision ID: e46f1d2c9a70
Revises: d91f6b0c4a2e
Create Date: 2026-06-10 13:30:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e46f1d2c9a70"
down_revision: Union[str, None] = "d91f6b0c4a2e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "annotation_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=120), nullable=False),
        sa.Column("task_key", sa.String(length=120), nullable=False),
        sa.Column("mode", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("total_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mode", "task_key", name="uq_annotation_tasks_mode_key"),
    )
    op.create_index("ix_annotation_tasks_task_id", "annotation_tasks", ["task_id"], unique=True)

    op.add_column("annotations", sa.Column("task_id", sa.String(length=120), nullable=True))
    op.execute("""
        INSERT INTO annotation_tasks (task_id, task_key, mode, name, status, total_count)
        SELECT 'legacy_' || mode, 'legacy', mode,
               CASE WHEN mode = 'auto' THEN '历史自动标注任务' ELSE '历史手工标注任务' END,
               'done', count(*)
        FROM annotations
        GROUP BY mode
    """)
    op.execute("UPDATE annotations SET task_id = 'legacy_' || mode WHERE task_id IS NULL")
    op.alter_column("annotations", "task_id", nullable=False)
    op.create_index("ix_annotations_task_id", "annotations", ["task_id"], unique=False)
    op.drop_constraint("uq_annotations_record_mode", "annotations", type_="unique")
    op.create_unique_constraint(
        "uq_annotations_record_mode_task",
        "annotations",
        ["service_record_id", "mode", "task_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_annotations_record_mode_task", "annotations", type_="unique")
    op.create_unique_constraint("uq_annotations_record_mode", "annotations", ["service_record_id", "mode"])
    op.drop_index("ix_annotations_task_id", table_name="annotations")
    op.drop_column("annotations", "task_id")
    op.drop_index("ix_annotation_tasks_task_id", table_name="annotation_tasks")
    op.drop_table("annotation_tasks")
