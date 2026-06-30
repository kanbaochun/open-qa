from __future__ import annotations

import re
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from app.core.security import get_current_user
from app.models.account import SysMenu, SysRole, SysRoleDataScope, SysUser, SysUserRole
from app.models.base import async_session
from app.schemas.account import (
    DataScope,
    ResetPasswordResponse,
    RoleDataScopePayload,
    RoleMenusPayload,
    RolePayload,
    RoleSummary,
    UserCreate,
    UserCreateResponse,
    UserSummary,
    UserUpdate,
)
from app.services.account_service import (
    SUPER_ADMIN_CODE,
    build_menu_tree,
    count_role_users,
    generate_initial_password,
    get_role_menu_ids,
    hash_password,
    replace_role_menus,
    replace_user_roles,
    set_role_data_scope,
    validate_username,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])

ROLE_CODE_RE = re.compile(r"^[A-Z0-9_]{2,64}$")
SIDEBAR_PERMISSION_MENU_CODES = {
    "robot_manage",
    "knowledge",
    "data_manage",
    "sensitive_words",
    "annotation_manage",
    "annotation_auto",
    "annotation_manual",
    "account_manage",
    "permission_manage",
}


def require_permission(permission_code: str) -> Callable:
    async def _dependency(current: dict = Depends(get_current_user)) -> dict:
        permissions = current.get("permissions") or []
        if current.get("is_super_admin") or "*" in permissions or permission_code in permissions:
            return current
        raise HTTPException(status_code=403, detail="没有操作权限")

    return _dependency


def require_any_permission(permission_codes: list[str]) -> Callable:
    async def _dependency(current: dict = Depends(get_current_user)) -> dict:
        permissions = set(current.get("permissions") or [])
        if current.get("is_super_admin") or "*" in permissions or permissions.intersection(permission_codes):
            return current
        raise HTTPException(status_code=403, detail="没有操作权限")

    return _dependency


async def require_super_admin(current: dict = Depends(get_current_user)) -> dict:
    if current.get("is_super_admin"):
        return current
    raise HTTPException(status_code=403, detail="仅管理员账号可配置权限")


async def _role_map(session) -> dict[int, SysRole]:
    rows = await session.execute(select(SysRole))
    return {role.id: role for role in rows.scalars().all()}


async def _serialize_user(session, user: SysUser) -> UserSummary:
    rows = await session.execute(
        select(SysRole)
        .join(SysUserRole, SysUserRole.role_id == SysRole.id)
        .where(SysUserRole.user_id == user.id)
        .order_by(SysRole.id)
    )
    roles = rows.scalars().all()
    return UserSummary(
        id=user.id,
        username=user.username,
        displayName=user.display_name,
        phone=user.phone,
        email=user.email,
        status=user.status,
        isBuiltinAdmin=user.is_builtin_admin,
        passwordChanged=user.password_changed,
        roleIds=[role.id for role in roles],
        roleNames=[role.role_name for role in roles],
        lastLoginAt=user.last_login_at,
        createdAt=user.created_at,
    )


async def _serialize_role(session, role: SysRole) -> RoleSummary:
    scope_row = await session.execute(select(SysRoleDataScope).where(SysRoleDataScope.role_id == role.id))
    scope = scope_row.scalar_one_or_none()
    return RoleSummary(
        id=role.id,
        roleCode=role.role_code,
        roleName=role.role_name,
        roleType=role.role_type,
        description=role.description,
        status=role.status,
        isBuiltin=role.is_builtin,
        userCount=await count_role_users(session, role.id),
        menuIds=await get_role_menu_ids(session, role.id),
        dataScope=DataScope(
            scopeType=scope.scope_type if scope else "SELF",
            scopeConfig=scope.scope_config if scope else {},
        ),
        createdAt=role.created_at,
        updatedAt=role.updated_at,
    )


@router.get("/users", response_model=list[UserSummary])
async def list_users(_current: dict = Depends(require_permission("account:list"))):
    async with async_session() as session:
        rows = await session.execute(select(SysUser).order_by(SysUser.id))
        return [await _serialize_user(session, user) for user in rows.scalars().all()]


@router.get("/users/options", response_model=list[UserSummary])
async def list_user_options(
    _current: dict = Depends(
        require_any_permission(["robot:config:update", "knowledge:list", "account:list"])
    ),
):
    async with async_session() as session:
        rows = await session.execute(
            select(SysUser)
            .where(SysUser.status.is_(True))
            .order_by(SysUser.id)
        )
        return [await _serialize_user(session, user) for user in rows.scalars().all()]


@router.post("/users", response_model=UserCreateResponse)
async def create_user(body: UserCreate, current: dict = Depends(require_permission("account:create"))):
    username = validate_username(body.username)
    password = generate_initial_password()
    async with async_session() as session:
        existing = await session.execute(select(SysUser).where(func.lower(SysUser.username) == username.lower()))
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="账号已存在")
        roles = await _role_map(session)
        missing = [role_id for role_id in body.roleIds if role_id not in roles]
        if missing:
            raise HTTPException(status_code=422, detail="角色不存在")
        user = SysUser(
            username=username,
            password_hash=hash_password(password),
            display_name=body.displayName,
            phone=body.phone,
            email=body.email,
            status=body.status,
            password_changed=False,
            created_by=current["id"],
        )
        session.add(user)
        await session.flush()
        await replace_user_roles(session, user, body.roleIds)
        await session.commit()
        return UserCreateResponse(user=await _serialize_user(session, user), initialPassword=password)


@router.put("/users/{user_id}", response_model=UserSummary)
async def update_user(user_id: int, body: UserUpdate, _current: dict = Depends(require_permission("account:update"))):
    async with async_session() as session:
        user = await session.get(SysUser, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="账号不存在")
        if user.username.lower() == "admin" and not body.status:
            raise HTTPException(status_code=400, detail="admin 账号不可禁用")
        role_rows = await session.execute(select(SysRole.id).where(SysRole.id.in_(body.roleIds)))
        if len(set(role_rows.scalars().all())) != len(set(body.roleIds)):
            raise HTTPException(status_code=422, detail="角色不存在")
        user.display_name = body.displayName
        user.phone = body.phone
        user.email = body.email
        user.status = body.status
        await replace_user_roles(session, user, body.roleIds)
        await session.commit()
        return await _serialize_user(session, user)


@router.delete("/users/{user_id}")
async def delete_user(user_id: int, _current: dict = Depends(require_permission("account:delete"))):
    async with async_session() as session:
        user = await session.get(SysUser, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="账号不存在")
        if user.username.lower() == "admin" or user.is_builtin_admin:
            raise HTTPException(status_code=400, detail="admin 账号不可删除")
        await session.delete(user)
        await session.commit()
    return {"ok": True}


@router.post("/users/{user_id}/reset-password", response_model=ResetPasswordResponse)
async def reset_password(user_id: int, _current: dict = Depends(require_permission("account:reset-password"))):
    password = generate_initial_password()
    async with async_session() as session:
        user = await session.get(SysUser, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="账号不存在")
        user.password_hash = hash_password(password)
        user.password_changed = False
        user.token_version += 1
        await session.commit()
        return ResetPasswordResponse(username=user.username, initialPassword=password)


@router.post("/users/{user_id}/enable", response_model=UserSummary)
async def enable_user(user_id: int, _current: dict = Depends(require_permission("account:update"))):
    async with async_session() as session:
        user = await session.get(SysUser, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="账号不存在")
        user.status = True
        await session.commit()
        return await _serialize_user(session, user)


@router.post("/users/{user_id}/disable", response_model=UserSummary)
async def disable_user(user_id: int, _current: dict = Depends(require_permission("account:update"))):
    async with async_session() as session:
        user = await session.get(SysUser, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="账号不存在")
        if user.username.lower() == "admin" or user.is_builtin_admin:
            raise HTTPException(status_code=400, detail="admin 账号不可禁用")
        user.status = False
        await session.commit()
        return await _serialize_user(session, user)


@router.get("/roles", response_model=list[RoleSummary])
async def list_roles(_current: dict = Depends(require_permission("role:list"))):
    async with async_session() as session:
        rows = await session.execute(select(SysRole).order_by(SysRole.id))
        return [await _serialize_role(session, role) for role in rows.scalars().all()]


@router.post("/roles", response_model=RoleSummary)
async def create_role(body: RolePayload, current: dict = Depends(require_super_admin)):
    role_code = body.roleCode.strip().upper()
    if not ROLE_CODE_RE.fullmatch(role_code):
        raise HTTPException(status_code=422, detail="角色编码需为大写字母、数字或下划线")
    async with async_session() as session:
        existing = await session.execute(select(SysRole).where(SysRole.role_code == role_code))
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="角色编码已存在")
        role = SysRole(
            role_code=role_code,
            role_name=body.roleName.strip(),
            description=body.description,
            status=body.status,
            created_by=current["id"],
        )
        session.add(role)
        await session.flush()
        await set_role_data_scope(session, role.id, "SELF", {})
        await session.commit()
        return await _serialize_role(session, role)


@router.put("/roles/{role_id}", response_model=RoleSummary)
async def update_role(role_id: int, body: RolePayload, _current: dict = Depends(require_super_admin)):
    async with async_session() as session:
        role = await session.get(SysRole, role_id)
        if not role:
            raise HTTPException(status_code=404, detail="角色不存在")
        if role.is_builtin or role.role_code == SUPER_ADMIN_CODE:
            if not body.status:
                raise HTTPException(status_code=400, detail="内置超级管理员角色不可禁用")
            role.role_name = body.roleName.strip()
            role.description = body.description
        else:
            role.role_name = body.roleName.strip()
            role.description = body.description
            role.status = body.status
        await session.commit()
        return await _serialize_role(session, role)


@router.delete("/roles/{role_id}")
async def delete_role(role_id: int, _current: dict = Depends(require_super_admin)):
    async with async_session() as session:
        role = await session.get(SysRole, role_id)
        if not role:
            raise HTTPException(status_code=404, detail="角色不存在")
        if role.is_builtin or role.role_code == SUPER_ADMIN_CODE:
            raise HTTPException(status_code=400, detail="内置角色不可删除")
        if await count_role_users(session, role.id):
            raise HTTPException(status_code=400, detail="该角色已被账号使用，请先解绑")
        await session.delete(role)
        await session.commit()
    return {"ok": True}


@router.post("/roles/{role_id}/menus", response_model=RoleSummary)
async def update_role_menus(
    role_id: int,
    body: RoleMenusPayload,
    _current: dict = Depends(require_super_admin),
):
    async with async_session() as session:
        role = await session.get(SysRole, role_id)
        if not role:
            raise HTTPException(status_code=404, detail="角色不存在")
        await replace_role_menus(session, role, body.menuIds)
        await session.commit()
        return await _serialize_role(session, role)


@router.post("/roles/{role_id}/data-scope", response_model=RoleSummary)
async def update_role_data_scope(
    role_id: int,
    body: RoleDataScopePayload,
    _current: dict = Depends(require_super_admin),
):
    async with async_session() as session:
        role = await session.get(SysRole, role_id)
        if not role:
            raise HTTPException(status_code=404, detail="角色不存在")
        if role.role_code == SUPER_ADMIN_CODE:
            body = RoleDataScopePayload(scopeType="ALL", scopeConfig={})
        await set_role_data_scope(session, role.id, body.scopeType, body.scopeConfig)
        await session.commit()
        return await _serialize_role(session, role)


@router.get("/menus/tree")
async def menu_tree(_current: dict = Depends(require_super_admin)):
    async with async_session() as session:
        rows = await session.execute(
            select(SysMenu)
            .where(
                SysMenu.status.is_(True),
                SysMenu.visible.is_(True),
                SysMenu.menu_type.in_(("DIRECTORY", "MENU")),
                SysMenu.menu_code.in_(SIDEBAR_PERMISSION_MENU_CODES),
            )
            .order_by(SysMenu.sort_order, SysMenu.id)
        )
        return build_menu_tree(rows.scalars().all())
