"""fix min role business menus

Revision ID: 8d4f2b7c9a10
Revises: 7c2d9e4f6a81
Create Date: 2026-06-28 16:25:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "8d4f2b7c9a10"
down_revision: Union[str, None] = "7c2d9e4f6a81"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


BUSINESS_MENU_CODES = (
    "workspace",
    "robot_manage",
    "robot_config_update",
    "robot_asset_upload",
    "data_manage",
    "data_analytics_view",
    "data_service_records_view",
    "data_quality_view",
    "knowledge",
    "skills",
    "sensitive_words",
    "sensitive_word_create",
    "sensitive_word_update",
    "sensitive_word_delete",
    "annotation_manage",
    "annotation_auto",
    "annotation_manual",
)


def upgrade() -> None:
    op.execute(
        """
        UPDATE sys_menu
        SET visible = false,
            status = false,
            updated_at = now()
        WHERE menu_code = 'chat'
        """
    )
    op.execute(
        """
        DELETE FROM sys_role_menu
        WHERE menu_id IN (
          SELECT id
          FROM sys_menu
          WHERE menu_code = 'chat'
        )
        """
    )
    op.execute(
        """
        INSERT INTO sys_role_menu (role_id, menu_id, created_at)
        SELECT r.id, m.id, now()
        FROM sys_role r
        JOIN sys_menu m ON m.menu_code IN (
          'workspace',
          'robot_manage',
          'robot_config_update',
          'robot_asset_upload',
          'data_manage',
          'data_analytics_view',
          'data_service_records_view',
          'data_quality_view',
          'knowledge',
          'skills',
          'sensitive_words',
          'sensitive_word_create',
          'sensitive_word_update',
          'sensitive_word_delete',
          'annotation_manage',
          'annotation_auto',
          'annotation_manual'
        )
        WHERE r.role_code = 'MIN'
          AND m.status IS true
        ON CONFLICT (role_id, menu_id) DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM sys_role_menu
        WHERE role_id IN (
          SELECT id
          FROM sys_role
          WHERE role_code = 'MIN'
        )
          AND menu_id IN (
            SELECT id
            FROM sys_menu
            WHERE menu_code IN (
              'robot_manage',
              'robot_config_update',
              'robot_asset_upload',
              'data_manage',
              'data_analytics_view',
              'data_service_records_view',
              'data_quality_view',
              'sensitive_words',
              'sensitive_word_create',
              'sensitive_word_update',
              'sensitive_word_delete',
              'annotation_manage',
              'annotation_auto',
              'annotation_manual'
            )
          )
        """
    )
    op.execute(
        """
        UPDATE sys_menu
        SET visible = true,
            status = true,
            updated_at = now()
        WHERE menu_code = 'chat'
        """
    )
    op.execute(
        """
        INSERT INTO sys_role_menu (role_id, menu_id, created_at)
        SELECT r.id, m.id, now()
        FROM sys_role r
        JOIN sys_menu m ON m.menu_code = 'chat'
        WHERE r.role_code = 'MIN'
        ON CONFLICT (role_id, menu_id) DO NOTHING
        """
    )
