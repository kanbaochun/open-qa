from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core.security import authenticate_user, create_access_token, get_current_user
from app.models.account import SysUser
from app.models.base import async_session
from app.schemas.account import AuthProfileResponse, AuthUser, ChangePasswordPayload, DataScope, LoginResponse
from app.services.account_service import hash_password, validate_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
account_router = APIRouter(prefix="/api/account", tags=["account"])


class LoginRequest(BaseModel):
    username: str
    password: str


def _profile_response(user: dict) -> AuthProfileResponse:
    return AuthProfileResponse(
        user=AuthUser(
            id=user["id"],
            username=user["username"],
            displayName=user.get("display_name"),
            role=user["role"],
            isSuperAdmin=user["is_super_admin"],
            passwordChanged=user["password_changed"],
        ),
        menus=user.get("menus", []),
        permissions=user.get("permissions", []),
        dataScope=DataScope(**user.get("data_scope", {"scopeType": "SELF", "scopeConfig": {}})),
    )


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return {
        "id": user["id"],
        "username": user["username"],
        "displayName": user.get("display_name"),
        "role": user["role"],
        "isSuperAdmin": user["is_super_admin"],
        "passwordChanged": user["password_changed"],
    }


@router.get("/profile", response_model=AuthProfileResponse)
async def profile(user: dict = Depends(get_current_user)):
    return _profile_response(user)


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest):
    profile = await authenticate_user(body.username.strip(), body.password)
    if not profile:
        raise HTTPException(status_code=401, detail="用户名或密码错误或账号已禁用")
    token_user = {
        "id": profile.id,
        "username": profile.username,
        "role": profile.role,
        "token_version": profile.token_version,
    }
    return LoginResponse(
        access_token=create_access_token(token_user),
        user=AuthUser(
            id=profile.id,
            username=profile.username,
            displayName=profile.display_name,
            role=profile.role,
            isSuperAdmin=profile.is_super_admin,
            passwordChanged=profile.password_changed,
        ),
        menus=profile.menus,
        permissions=profile.permissions,
        dataScope=DataScope(**profile.data_scope),
    )


@account_router.post("/change-password")
async def change_password(body: ChangePasswordPayload, current: dict = Depends(get_current_user)):
    validate_password(body.newPassword)
    if body.oldPassword == body.newPassword:
        raise HTTPException(status_code=422, detail="新密码不能与旧密码相同")
    async with async_session() as session:
        result = await session.execute(select(SysUser).where(SysUser.id == current["id"]))
        user = result.scalar_one_or_none()
        if not user or not verify_password(body.oldPassword, user.password_hash):
            raise HTTPException(status_code=400, detail="旧密码不正确")
        user.password_hash = hash_password(body.newPassword)
        user.password_changed = True
        user.token_version += 1
        await session.commit()
    return {"ok": True}
