"""Signed-token authentication backed by the RBAC account tables."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Callable

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.models.account import SysUser
from app.models.base import async_session
from app.services.account_service import authenticate_db_user, build_auth_profile

TOKEN_TTL_SECONDS = 60 * 60 * 24
TOKEN_SECRET = "open-qa-local-auth-secret"

bearer_scheme = HTTPBearer(auto_error=False)


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _sign(payload: str) -> str:
    digest = hmac.new(TOKEN_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256)
    return _b64encode(digest.digest())


async def authenticate_user(username: str, password: str):
    async with async_session() as session:
        return await authenticate_db_user(session, username, password)


def create_access_token(user: dict[str, Any]) -> str:
    payload = {
        "sub": str(user["id"]),
        "username": user["username"],
        "role": user["role"],
        "token_version": user["token_version"],
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    payload_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    encoded_payload = _b64encode(payload_text.encode("utf-8"))
    return f"{encoded_payload}.{_sign(encoded_payload)}"


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    token = request.query_params.get("token")
    if credentials and credentials.scheme.lower() == "bearer":
        token = credentials.credentials

    if not token:
        raise HTTPException(status_code=401, detail="请先登录")

    try:
        encoded_payload, signature = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录") from exc

    if not hmac.compare_digest(_sign(encoded_payload), signature):
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")

    try:
        payload = json.loads(_b64decode(encoded_payload))
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录") from exc

    exp = payload.get("exp")
    user_id = payload.get("sub")
    token_version = payload.get("token_version")
    if not isinstance(exp, int) or exp < int(time.time()):
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")

    try:
        parsed_user_id = int(user_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录") from exc

    async with async_session() as session:
        result = await session.execute(select(SysUser).where(SysUser.id == parsed_user_id))
        user = result.scalar_one_or_none()
        if not user or not user.status or user.token_version != token_version:
            raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
        profile = await build_auth_profile(session, user)
        return {
            "id": profile.id,
            "username": profile.username,
            "display_name": profile.display_name,
            "role": profile.role,
            "is_super_admin": profile.is_super_admin,
            "password_changed": profile.password_changed,
            "permissions": profile.permissions,
            "menus": profile.menus,
            "data_scope": profile.data_scope,
        }


async def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any] | None:
    """Return the authenticated user when a token is supplied, otherwise remain public."""
    if credentials is None and not request.query_params.get("token"):
        return None
    return await get_current_user(request, credentials)


async def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not user.get("is_super_admin"):
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def require_permission(permission_code: str) -> Callable:
    async def _dependency(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        permissions = user.get("permissions") or []
        if user.get("is_super_admin") or "*" in permissions or permission_code in permissions:
            return user
        raise HTTPException(status_code=403, detail="没有操作权限")

    return _dependency


def require_any_permission(permission_codes: list[str]) -> Callable:
    async def _dependency(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        permissions = set(user.get("permissions") or [])
        if user.get("is_super_admin") or "*" in permissions or permissions.intersection(permission_codes):
            return user
        raise HTTPException(status_code=403, detail="没有操作权限")

    return _dependency
