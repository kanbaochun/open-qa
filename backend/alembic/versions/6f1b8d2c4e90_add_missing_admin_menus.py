"""add missing admin menus

Revision ID: 6f1b8d2c4e90
Revises: 5e9c7a1d2b44
Create Date: 2026-06-28 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "6f1b8d2c4e90"
down_revision: Union[str, None] = "5e9c7a1d2b44"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO sys_menu (
          parent_id, menu_code, menu_name, menu_type, route_path, component,
          permission_code, icon, sort_order, visible, status, created_at, updated_at
        )
        SELECT p.id, v.menu_code, v.menu_name, v.menu_type, v.route_path, v.component,
               v.permission_code, v.icon, v.sort_order, true, true, now(), now()
        FROM (
          VALUES
            ('workspace', 'robot_manage', '机器人管理', 'MENU', '/robots', 'ConsultPageManageView', 'robot:config', 'Management', 14),
            ('workspace', 'data_manage', '数据管理', 'MENU', '/data', 'DataView', 'data:view', 'TrendCharts', 15),
            ('workspace', 'llm_wiki', 'LLM Wiki 管理', 'MENU', '/llm-wiki', 'LlmWikiView', 'llm-wiki:list', 'FolderOpened', 16),
            ('workspace', 'sensitive_words', '敏感词', 'MENU', '/sensitive-words', 'SensitiveWordView', 'sensitive-word:list', 'Warning', 17),
            ('workspace', 'annotation_manage', '标注管理', 'DIRECTORY', null, null, null, 'CollectionTag', 18)
        ) AS v(parent_code, menu_code, menu_name, menu_type, route_path, component, permission_code, icon, sort_order)
        JOIN sys_menu p ON p.menu_code = v.parent_code
        ON CONFLICT (menu_code) DO UPDATE SET
          menu_name = EXCLUDED.menu_name,
          menu_type = EXCLUDED.menu_type,
          route_path = EXCLUDED.route_path,
          component = EXCLUDED.component,
          permission_code = EXCLUDED.permission_code,
          icon = EXCLUDED.icon,
          sort_order = EXCLUDED.sort_order,
          visible = true,
          status = true,
          updated_at = now()
        """
    )
    op.execute(
        """
        INSERT INTO sys_menu (
          parent_id, menu_code, menu_name, menu_type, route_path, component,
          permission_code, icon, sort_order, visible, status, created_at, updated_at
        )
        SELECT p.id, v.menu_code, v.menu_name, 'MENU', v.route_path, v.component,
               v.permission_code, v.icon, v.sort_order, true, true, now(), now()
        FROM (
          VALUES
            ('annotation_manage', 'annotation_auto', '自动标注', '/annotations/auto', 'AnnotationView', 'annotation:auto', 'CircleCheck', 181),
            ('annotation_manage', 'annotation_manual', '手工标注', '/annotations/manual', 'AnnotationView', 'annotation:manual', 'EditPen', 182)
        ) AS v(parent_code, menu_code, menu_name, route_path, component, permission_code, icon, sort_order)
        JOIN sys_menu p ON p.menu_code = v.parent_code
        ON CONFLICT (menu_code) DO UPDATE SET
          menu_name = EXCLUDED.menu_name,
          menu_type = EXCLUDED.menu_type,
          route_path = EXCLUDED.route_path,
          component = EXCLUDED.component,
          permission_code = EXCLUDED.permission_code,
          icon = EXCLUDED.icon,
          sort_order = EXCLUDED.sort_order,
          visible = true,
          status = true,
          updated_at = now()
        """
    )
    op.execute(
        """
        INSERT INTO sys_menu (
          parent_id, menu_code, menu_name, menu_type, permission_code,
          sort_order, visible, status, created_at, updated_at
        )
        SELECT p.id, v.menu_code, v.menu_name, 'BUTTON', v.permission_code, v.sort_order, true, true, now(), now()
        FROM (
          VALUES
            ('robot_manage', 'robot_config_update', '保存机器人配置', 'robot:config:update', 141),
            ('robot_manage', 'robot_asset_upload', '上传机器人素材', 'robot:asset:upload', 142),
            ('data_manage', 'data_analytics_view', '查看咨询数据', 'data:analytics:view', 151),
            ('data_manage', 'data_service_records_view', '查看服务记录', 'data:service-records:view', 152),
            ('data_manage', 'data_quality_view', '查看质量数据', 'data:quality:view', 153),
            ('data_manage', 'data_service_records_clear', '清空服务记录', 'data:service-records:clear', 154),
            ('sensitive_words', 'sensitive_word_create', '新增敏感词集', 'sensitive-word:create', 171),
            ('sensitive_words', 'sensitive_word_update', '编辑敏感词集', 'sensitive-word:update', 172),
            ('sensitive_words', 'sensitive_word_delete', '删除敏感词集', 'sensitive-word:delete', 173),
            ('llm_wiki', 'llm_wiki_update', '维护 LLM Wiki', 'llm-wiki:update', 161)
        ) AS v(parent_code, menu_code, menu_name, permission_code, sort_order)
        JOIN sys_menu p ON p.menu_code = v.parent_code
        ON CONFLICT (menu_code) DO UPDATE SET
          menu_name = EXCLUDED.menu_name,
          permission_code = EXCLUDED.permission_code,
          sort_order = EXCLUDED.sort_order,
          visible = true,
          status = true,
          updated_at = now()
        """
    )
    op.execute(
        """
        INSERT INTO sys_role_menu (role_id, menu_id, created_at)
        SELECT r.id, m.id, now()
        FROM sys_role r, sys_menu m
        WHERE r.role_code = 'SUPER_ADMIN'
        ON CONFLICT (role_id, menu_id) DO NOTHING
        """
    )


def downgrade() -> None:
    pass
