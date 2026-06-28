from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import (
    SysMenu,
    SysRole,
    SysRoleDataScope,
    SysRoleMenu,
    SysUser,
    SysUserRole,
)

USERNAME_RE = re.compile(r"^[A-Za-z0-9]{4,32}$")
PASSWORD_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,32}$")
INITIAL_PASSWORD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
SUPER_ADMIN_CODE = "SUPER_ADMIN"


@dataclass
class AuthProfile:
    id: int
    username: str
    display_name: str | None
    role: str
    is_super_admin: bool
    password_changed: bool
    token_version: int
    menus: list[dict]
    permissions: list[str]
    data_scope: dict


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240_000)
    return "pbkdf2_sha256$240000$%s$%s" % (
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, password_hash: str) -> bool:
    if password_hash.startswith("legacy:"):
        return hmac.compare_digest(password_hash.removeprefix("legacy:"), password)
    try:
        algorithm, iterations, salt_text, digest_text = password_hash.split("$", 3)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    salt = base64.b64decode(salt_text.encode("ascii"))
    expected = base64.b64decode(digest_text.encode("ascii"))
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
    return hmac.compare_digest(actual, expected)


def generate_initial_password(length: int = 12) -> str:
    while True:
        password = "".join(secrets.choice(INITIAL_PASSWORD_ALPHABET) for _ in range(length))
        if any(c.isupper() for c in password) and any(c.islower() for c in password) and any(c.isdigit() for c in password):
            return password


def validate_username(username: str) -> str:
    value = username.strip()
    if not USERNAME_RE.fullmatch(value):
        raise HTTPException(status_code=422, detail="账号需为 4-32 位数字和字母")
    return value


def validate_password(password: str) -> None:
    if not PASSWORD_RE.fullmatch(password):
        raise HTTPException(status_code=422, detail="密码需为 8-32 位且包含字母和数字")


def is_super_admin_user(user: SysUser, role_codes: set[str] | None = None) -> bool:
    return user.is_builtin_admin or user.username.lower() == "admin" or SUPER_ADMIN_CODE in (role_codes or set())


async def get_user_role_codes(session: AsyncSession, user_id: int) -> set[str]:
    rows = await session.execute(
        select(SysRole.role_code)
        .join(SysUserRole, SysUserRole.role_id == SysRole.id)
        .where(SysUserRole.user_id == user_id, SysRole.status.is_(True))
    )
    return set(rows.scalars().all())


async def get_user_by_username(session: AsyncSession, username: str) -> SysUser | None:
    result = await session.execute(select(SysUser).where(func.lower(SysUser.username) == username.lower()))
    return result.scalar_one_or_none()


async def authenticate_db_user(session: AsyncSession, username: str, password: str) -> AuthProfile | None:
    user = await get_user_by_username(session, username)
    if not user or not user.status or not verify_password(password, user.password_hash):
        return None
    user.last_login_at = datetime.now()
    await session.commit()
    return await build_auth_profile(session, user)


async def build_auth_profile(session: AsyncSession, user: SysUser) -> AuthProfile:
    role_codes = await get_user_role_codes(session, user.id)
    is_super = is_super_admin_user(user, role_codes)
    menus = await get_authorized_menu_tree(session, user.id, is_super)
    permissions = ["*"] if is_super else await get_user_permissions(session, user.id)
    data_scope = {"scopeType": "ALL"} if is_super else await get_user_data_scope(session, user.id)
    return AuthProfile(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role="admin" if is_super or permissions else "public",
        is_super_admin=is_super,
        password_changed=user.password_changed,
        token_version=user.token_version,
        menus=menus,
        permissions=permissions,
        data_scope=data_scope,
    )


async def get_authorized_menu_tree(session: AsyncSession, user_id: int, is_super: bool) -> list[dict]:
    stmt = select(SysMenu).where(SysMenu.status.is_(True), SysMenu.visible.is_(True))
    if not is_super:
        stmt = (
            stmt.join(SysRoleMenu, SysRoleMenu.menu_id == SysMenu.id)
            .join(SysUserRole, SysUserRole.role_id == SysRoleMenu.role_id)
            .join(SysRole, SysRole.id == SysUserRole.role_id)
            .where(SysUserRole.user_id == user_id, SysRole.status.is_(True))
            .distinct()
        )
    rows = await session.execute(stmt.order_by(SysMenu.sort_order, SysMenu.id))
    return build_menu_tree(rows.scalars().all())


async def get_user_permissions(session: AsyncSession, user_id: int) -> list[str]:
    rows = await session.execute(
        select(SysMenu.permission_code)
        .join(SysRoleMenu, SysRoleMenu.menu_id == SysMenu.id)
        .join(SysUserRole, SysUserRole.role_id == SysRoleMenu.role_id)
        .join(SysRole, SysRole.id == SysUserRole.role_id)
        .where(
            SysUserRole.user_id == user_id,
            SysRole.status.is_(True),
            SysMenu.status.is_(True),
            SysMenu.permission_code.is_not(None),
        )
        .distinct()
    )
    return sorted(code for code in rows.scalars().all() if code)


async def get_user_data_scope(session: AsyncSession, user_id: int) -> dict:
    row = await session.execute(
        select(SysRoleDataScope)
        .join(SysUserRole, SysUserRole.role_id == SysRoleDataScope.role_id)
        .join(SysRole, SysRole.id == SysUserRole.role_id)
        .where(SysUserRole.user_id == user_id, SysRole.status.is_(True))
        .order_by(SysRoleDataScope.id)
        .limit(1)
    )
    scope = row.scalar_one_or_none()
    if not scope:
        return {"scopeType": "SELF", "scopeConfig": {}}
    return {"scopeType": scope.scope_type, "scopeConfig": scope.scope_config or {}}


def build_menu_tree(menus: list[SysMenu]) -> list[dict]:
    nodes = {
        item.id: {
            "id": item.id,
            "parentId": item.parent_id,
            "menuCode": item.menu_code,
            "menuName": item.menu_name,
            "menuType": item.menu_type,
            "routePath": item.route_path,
            "permissionCode": item.permission_code,
            "icon": item.icon,
            "sortOrder": item.sort_order,
            "children": [],
        }
        for item in menus
    }
    roots: list[dict] = []
    for item in menus:
        node = nodes[item.id]
        parent = nodes.get(item.parent_id)
        if parent:
            parent["children"].append(node)
        else:
            roots.append(node)
    return roots


async def replace_user_roles(session: AsyncSession, user: SysUser, role_ids: list[int]) -> None:
    if user.username.lower() == "admin":
        super_role = await get_super_admin_role(session)
        role_ids = sorted(set(role_ids + [super_role.id]))
    await session.execute(delete(SysUserRole).where(SysUserRole.user_id == user.id))
    for role_id in sorted(set(role_ids)):
        session.add(SysUserRole(user_id=user.id, role_id=role_id))


async def replace_role_menus(session: AsyncSession, role: SysRole, menu_ids: list[int]) -> None:
    if role.role_type == "SUPER_ADMIN" or role.role_code == SUPER_ADMIN_CODE:
        rows = await session.execute(select(SysMenu.id))
        menu_ids = rows.scalars().all()
    else:
        menu_ids = await expand_role_menu_ids(session, menu_ids)
    await session.execute(delete(SysRoleMenu).where(SysRoleMenu.role_id == role.id))
    for menu_id in sorted(set(menu_ids)):
        session.add(SysRoleMenu(role_id=role.id, menu_id=menu_id))


async def expand_role_menu_ids(session: AsyncSession, menu_ids: list[int]) -> list[int]:
    """Expand selected sidebar menus to their hidden/button descendants for API checks."""
    selected_ids = set(menu_ids)
    if not selected_ids:
        return []

    rows = await session.execute(select(SysMenu).where(SysMenu.status.is_(True)))
    menus = rows.scalars().all()
    valid_ids = {menu.id for menu in menus}
    children_by_parent: dict[int, list[SysMenu]] = {}
    for menu in menus:
        children_by_parent.setdefault(menu.parent_id, []).append(menu)

    expanded = selected_ids & valid_ids
    stack = list(expanded)
    while stack:
        parent_id = stack.pop()
        for child in children_by_parent.get(parent_id, []):
            if child.id in expanded:
                continue
            if child.menu_type == "BUTTON" or not child.visible:
                expanded.add(child.id)
                stack.append(child.id)
    return sorted(expanded)


async def get_super_admin_role(session: AsyncSession) -> SysRole:
    row = await session.execute(select(SysRole).where(SysRole.role_code == SUPER_ADMIN_CODE))
    role = row.scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=500, detail="SUPER_ADMIN 角色未初始化")
    return role


async def require_permission(session: AsyncSession, user: SysUser, permission_code: str) -> None:
    role_codes = await get_user_role_codes(session, user.id)
    if is_super_admin_user(user, role_codes):
        return
    permissions = await get_user_permissions(session, user.id)
    if permission_code not in permissions:
        raise HTTPException(status_code=403, detail="没有操作权限")


async def set_role_data_scope(session: AsyncSession, role_id: int, scope_type: str, scope_config: dict | None = None) -> None:
    existing = await session.execute(select(SysRoleDataScope).where(SysRoleDataScope.role_id == role_id))
    item = existing.scalar_one_or_none()
    if item:
        item.scope_type = scope_type
        item.scope_config = scope_config or {}
    else:
        session.add(SysRoleDataScope(role_id=role_id, scope_type=scope_type, scope_config=scope_config or {}))


async def count_role_users(session: AsyncSession, role_id: int) -> int:
    row = await session.execute(select(func.count()).select_from(SysUserRole).where(SysUserRole.role_id == role_id))
    return int(row.scalar_one())


async def get_role_menu_ids(session: AsyncSession, role_id: int) -> list[int]:
    rows = await session.execute(select(SysRoleMenu.menu_id).where(SysRoleMenu.role_id == role_id))
    return rows.scalars().all()
