"""disable llm wiki management

Revision ID: 7c2d9e4f6a81
Revises: 6f1b8d2c4e90
Create Date: 2026-06-28 01:10:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "7c2d9e4f6a81"
down_revision: Union[str, None] = "6f1b8d2c4e90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        DELETE FROM sys_role_menu
        WHERE menu_id IN (
          SELECT id
          FROM sys_menu
          WHERE menu_code IN ('llm_wiki', 'llm_wiki_update')
        )
        """
    )
    op.execute(
        """
        UPDATE sys_menu
        SET visible = false,
            status = false,
            updated_at = now()
        WHERE menu_code IN ('llm_wiki', 'llm_wiki_update')
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE sys_menu
        SET visible = true,
            status = true,
            updated_at = now()
        WHERE menu_code IN ('llm_wiki', 'llm_wiki_update')
        """
    )
    op.execute(
        """
        INSERT INTO sys_role_menu (role_id, menu_id, created_at)
        SELECT r.id, m.id, now()
        FROM sys_role r, sys_menu m
        WHERE r.role_code = 'SUPER_ADMIN'
          AND m.menu_code IN ('llm_wiki', 'llm_wiki_update')
        ON CONFLICT (role_id, menu_id) DO NOTHING
        """
    )
