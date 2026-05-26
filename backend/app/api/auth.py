from fastapi import APIRouter, Depends

from app.core.security import get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return {"user_id": user["user_id"], "message": "JWT auth not yet implemented"}


@router.post("/login")
async def login():
    return {"token": "mock-token-placeholder", "message": "JWT auth not yet implemented"}