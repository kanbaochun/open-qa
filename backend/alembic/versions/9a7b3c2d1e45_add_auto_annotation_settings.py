"""add auto annotation settings

Revision ID: 9a7b3c2d1e45
Revises: 8d4f2b7c9a10
Create Date: 2026-06-28 17:05:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "9a7b3c2d1e45"
down_revision: Union[str, None] = "8d4f2b7c9a10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DEFAULT_PROMPT = """你是知识问答系统的自动化标注智能体。请基于【检索到的知识库证据】判断【当前回答】是否正确。

只能输出 JSON 对象，不要输出 Markdown，不要输出解释性前后缀。

分类规则：
1. correct：用户问题意图明确，知识库证据能支撑当前回答，且当前回答没有关键事实错误。
2. answer_error：知识库证据中存在正确答案，但当前回答遗漏关键条件、答非所问、事实错误或与证据冲突。
3. no_knowledge：知识库证据不足以回答用户问题，或检索结果明显无关，需要补充知识。
4. unclear_intent：用户问题是寒暄、无明确业务意图、上下文缺失导致无法判断，应忽略。

输出 JSON 字段：
{
  "decision": "correct | answer_error | no_knowledge | unclear_intent",
  "reason": "一句话说明判断依据",
  "evidence_ids": ["使用到的证据编号，如 [1]"],
  "correct_answer": "若 answer_error，给出基于证据的正确答案；否则为空",
  "recommended_answer": "若 no_knowledge 或 answer_error 需要推荐回复，可给出；否则为空"
}

【用户问题】
{question}

【当前回答】
{answer}

【检索到的知识库证据】
{evidence}
"""


def upgrade() -> None:
    op.create_table(
        "auto_annotation_settings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("running", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("schedule_time", sa.String(length=8), nullable=False, server_default="02:00"),
        sa.Column("limit", sa.Integer(), nullable=False, server_default="200"),
        sa.Column("recent_hours", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("robot_id", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("user_type", sa.String(length=30), nullable=False, server_default=""),
        sa.Column("model_mode", sa.String(length=30), nullable=False, server_default="system"),
        sa.Column("model_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("api_base_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("api_key", sa.Text(), nullable=False, server_default=""),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_task_id", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("last_result", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        sa.text(
            "INSERT INTO auto_annotation_settings (enabled, running, prompt) "
            "VALUES (false, false, :prompt)"
        ).bindparams(prompt=DEFAULT_PROMPT)
    )


def downgrade() -> None:
    op.drop_table("auto_annotation_settings")
