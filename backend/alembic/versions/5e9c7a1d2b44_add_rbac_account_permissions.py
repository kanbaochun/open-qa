"""add rbac account permissions

Revision ID: 5e9c7a1d2b44
Revises: 4d7b2c9e1a63
Create Date: 2026-06-28 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql


revision: str = "5e9c7a1d2b44"
down_revision: Union[str, None] = "4d7b2c9e1a63"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table_name: str) -> bool:
    return inspect(op.get_bind()).has_table(table_name)


def _seed() -> None:
    op.execute(
        """
        INSERT INTO sys_role (role_code, role_name, role_type, description, status, is_builtin, created_at, updated_at)
        VALUES
          ('SUPER_ADMIN', '超级管理员', 'SUPER_ADMIN', '系统内置超级管理员，拥有全部权限', true, true, now(), now()),
          ('PUBLIC_USER', '普通用户', 'CUSTOM', '默认问答用户', true, false, now(), now())
        ON CONFLICT (role_code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO sys_user (
          username, password_hash, display_name, status, is_builtin_admin,
          password_changed, token_version, created_at, updated_at
        )
        VALUES
          ('admin', 'legacy:zcy123456', '超级管理员', true, true, true, 0, now(), now()),
          ('public', 'legacy:public123456', '普通用户', true, false, true, 0, now(), now())
        ON CONFLICT (username) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO sys_menu (
          parent_id, menu_code, menu_name, menu_type, route_path, component,
          permission_code, icon, sort_order, visible, status, created_at, updated_at
        )
        VALUES
          (0, 'workspace', '工作台', 'DIRECTORY', null, null, null, 'House', 10, true, true, now(), now()),
          (0, 'system', '系统管理', 'DIRECTORY', null, null, null, 'Setting', 90, true, true, now(), now())
        ON CONFLICT (menu_code) DO NOTHING
        """
    )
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
            ('workspace', 'chat', '智能问答', 'MENU', '/chat', 'ChatView', 'chat:view', 'ChatDotRound', 11),
            ('workspace', 'skills', '技能管理', 'MENU', '/skills', 'SkillView', 'skill:list', 'DataAnalysis', 12),
            ('workspace', 'knowledge', '知识库管理', 'MENU', '/knowledge', 'KnowledgeView', 'knowledge:list', 'FolderOpened', 13),
            ('system', 'account_manage', '账号管理', 'MENU', '/accounts', 'AccountManagementView', 'account:list', 'User', 91),
            ('system', 'permission_manage', '菜单权限', 'MENU', '/permissions', 'PermissionManagementView', 'role:list', 'Lock', 92)
        ) AS v(parent_code, menu_code, menu_name, menu_type, route_path, component, permission_code, icon, sort_order)
        JOIN sys_menu p ON p.menu_code = v.parent_code
        ON CONFLICT (menu_code) DO NOTHING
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
            ('account_manage', 'account_create', '新增账号', 'account:create', 101),
            ('account_manage', 'account_update', '编辑账号', 'account:update', 102),
            ('account_manage', 'account_delete', '删除账号', 'account:delete', 103),
            ('account_manage', 'account_reset_password', '重置密码', 'account:reset-password', 104),
            ('permission_manage', 'role_create', '新增角色', 'role:create', 111),
            ('permission_manage', 'role_update', '编辑角色', 'role:update', 112),
            ('permission_manage', 'role_delete', '删除角色', 'role:delete', 113),
            ('permission_manage', 'role_menu_update', '配置菜单权限', 'role:menus:update', 114),
            ('permission_manage', 'role_data_scope_update', '配置数据权限', 'role:data-scope:update', 115)
        ) AS v(parent_code, menu_code, menu_name, permission_code, sort_order)
        JOIN sys_menu p ON p.menu_code = v.parent_code
        ON CONFLICT (menu_code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO sys_user_role (user_id, role_id, created_at)
        SELECT u.id, r.id, now()
        FROM sys_user u, sys_role r
        WHERE (u.username = 'admin' AND r.role_code = 'SUPER_ADMIN')
           OR (u.username = 'public' AND r.role_code = 'PUBLIC_USER')
        ON CONFLICT (user_id, role_id) DO NOTHING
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
    op.execute(
        """
        INSERT INTO sys_role_menu (role_id, menu_id, created_at)
        SELECT r.id, m.id, now()
        FROM sys_role r
        JOIN sys_menu m ON m.menu_code IN ('workspace', 'chat')
        WHERE r.role_code = 'PUBLIC_USER'
        ON CONFLICT (role_id, menu_id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO sys_role_data_scope (role_id, scope_type, scope_config, created_at, updated_at)
        SELECT id, CASE WHEN role_code = 'SUPER_ADMIN' THEN 'ALL' ELSE 'SELF' END, '{}'::jsonb, now(), now()
        FROM sys_role
        WHERE role_code IN ('SUPER_ADMIN', 'PUBLIC_USER')
        ON CONFLICT (role_id) DO NOTHING
        """
    )


def upgrade() -> None:
    if not _has_table("sys_user"):
        op.create_table(
            "sys_user",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("username", sa.String(length=64), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("display_name", sa.String(length=64), nullable=True),
            sa.Column("phone", sa.String(length=32), nullable=True),
            sa.Column("email", sa.String(length=128), nullable=True),
            sa.Column("status", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("is_builtin_admin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("password_changed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("username"),
        )
        op.create_index("ix_sys_user_username", "sys_user", ["username"], unique=False)

    if not _has_table("sys_role"):
        op.create_table(
            "sys_role",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("role_code", sa.String(length=64), nullable=False),
            sa.Column("role_name", sa.String(length=64), nullable=False),
            sa.Column("role_type", sa.String(length=32), nullable=False, server_default="CUSTOM"),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("status", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("role_code"),
        )
        op.create_index("ix_sys_role_role_code", "sys_role", ["role_code"], unique=False)

    if not _has_table("sys_menu"):
        op.create_table(
            "sys_menu",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("parent_id", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("menu_code", sa.String(length=64), nullable=False),
            sa.Column("menu_name", sa.String(length=64), nullable=False),
            sa.Column("menu_type", sa.String(length=32), nullable=False),
            sa.Column("route_path", sa.String(length=255), nullable=True),
            sa.Column("component", sa.String(length=255), nullable=True),
            sa.Column("permission_code", sa.String(length=128), nullable=True),
            sa.Column("icon", sa.String(length=64), nullable=True),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("visible", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("status", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("menu_code"),
        )
        op.create_index("ix_sys_menu_parent_id", "sys_menu", ["parent_id"], unique=False)
        op.create_index("ix_sys_menu_permission_code", "sys_menu", ["permission_code"], unique=False)

    if not _has_table("sys_user_role"):
        op.create_table(
            "sys_user_role",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("role_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["role_id"], ["sys_role.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["sys_user.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "role_id", name="uk_user_role"),
        )

    if not _has_table("sys_role_menu"):
        op.create_table(
            "sys_role_menu",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("role_id", sa.Integer(), nullable=False),
            sa.Column("menu_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["menu_id"], ["sys_menu.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["role_id"], ["sys_role.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("role_id", "menu_id", name="uk_role_menu"),
        )

    if not _has_table("sys_role_data_scope"):
        op.create_table(
            "sys_role_data_scope",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("role_id", sa.Integer(), nullable=False),
            sa.Column("scope_type", sa.String(length=32), nullable=False, server_default="SELF"),
            sa.Column("scope_config", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["role_id"], ["sys_role.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("role_id"),
        )

    if not _has_table("sys_operation_log"):
        op.create_table(
            "sys_operation_log",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("operator_id", sa.Integer(), nullable=True),
            sa.Column("operator_name", sa.String(length=64), nullable=False),
            sa.Column("action", sa.String(length=128), nullable=False),
            sa.Column("target_type", sa.String(length=64), nullable=True),
            sa.Column("target_id", sa.Integer(), nullable=True),
            sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("ip", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )

    _seed()


def downgrade() -> None:
    pass
