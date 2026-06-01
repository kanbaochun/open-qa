"""Simple signed-token authentication for the built-in demo accounts."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Literal

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

UserRole = Literal["admin", "public"]

TOKEN_TTL_SECONDS = 60 * 60 * 24
TOKEN_SECRET = "open-qa-local-auth-secret"

USERS: dict[str, dict[str, str]] = {
    "admin": {"password": "zcy123456", "role": "admin"},
    "public": {"password": "public123456", "role": "public"},
}

bearer_scheme = HTTPBearer(auto_error=False)


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _sign(payload: str) -> str:
    digest = hmac.new(TOKEN_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256)
    return _b64encode(digest.digest())


def authenticate_user(username: str, password: str) -> dict[str, str] | None:
    user = USERS.get(username)
    if not user or not hmac.compare_digest(user["password"], password):
        return None
    return {"username": username, "role": user["role"]}


def create_access_token(user: dict[str, str]) -> str:
    payload = {
        "username": user["username"],
        "role": user["role"],
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    payload_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    encoded_payload = _b64encode(payload_text.encode("utf-8"))
    return f"{encoded_payload}.{_sign(encoded_payload)}"


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, str]:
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

    username = payload.get("username")
    role = payload.get("role")
    exp = payload.get("exp")
    if username not in USERS or role != USERS[username]["role"] or not isinstance(exp, int):
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    if exp < int(time.time()):
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")

    return {"username": username, "role": role}


async def require_admin(user: dict[str, str] = Depends(get_current_user)) -> dict[str, str]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user
