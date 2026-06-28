from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class MenuNode(BaseModel):
    id: int
    parentId: int
    menuCode: str
    menuName: str
    menuType: str
    routePath: str | None = None
    permissionCode: str | None = None
    icon: str | None = None
    sortOrder: int
    children: list["MenuNode"] = Field(default_factory=list)


class DataScope(BaseModel):
    scopeType: Literal["ALL", "SELF", "CUSTOM"] = "SELF"
    scopeConfig: dict = Field(default_factory=dict)


class AuthUser(BaseModel):
    id: int
    username: str
    displayName: str | None = None
    role: Literal["admin", "public"]
    isSuperAdmin: bool
    passwordChanged: bool


class AuthProfileResponse(BaseModel):
    user: AuthUser
    menus: list[MenuNode]
    permissions: list[str]
    dataScope: DataScope


class LoginResponse(AuthProfileResponse):
    access_token: str
    token_type: str = "bearer"


class RoleSummary(BaseModel):
    id: int
    roleCode: str
    roleName: str
    roleType: str
    description: str | None = None
    status: bool
    isBuiltin: bool
    userCount: int = 0
    menuIds: list[int] = []
    dataScope: DataScope = Field(default_factory=DataScope)
    createdAt: datetime | None = None
    updatedAt: datetime | None = None


class UserSummary(BaseModel):
    id: int
    username: str
    displayName: str | None = None
    phone: str | None = None
    email: str | None = None
    status: bool
    isBuiltinAdmin: bool
    passwordChanged: bool
    roleIds: list[int] = []
    roleNames: list[str] = []
    lastLoginAt: datetime | None = None
    createdAt: datetime | None = None


class UserCreate(BaseModel):
    username: str
    displayName: str | None = None
    phone: str | None = None
    email: str | None = None
    roleIds: list[int] = Field(default_factory=list)
    status: bool = True


class UserUpdate(BaseModel):
    displayName: str | None = None
    phone: str | None = None
    email: str | None = None
    roleIds: list[int] = Field(default_factory=list)
    status: bool = True


class UserCreateResponse(BaseModel):
    user: UserSummary
    initialPassword: str


class ResetPasswordResponse(BaseModel):
    username: str
    initialPassword: str


class RolePayload(BaseModel):
    roleCode: str = Field(min_length=2, max_length=64)
    roleName: str = Field(min_length=1, max_length=64)
    description: str | None = None
    status: bool = True


class RoleMenusPayload(BaseModel):
    menuIds: list[int] = Field(default_factory=list)


class RoleDataScopePayload(BaseModel):
    scopeType: Literal["ALL", "SELF", "CUSTOM"] = "SELF"
    scopeConfig: dict = Field(default_factory=dict)


class ChangePasswordPayload(BaseModel):
    oldPassword: str
    newPassword: str
