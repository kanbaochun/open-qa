from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.security import require_any_permission, require_permission
from app.services.sensitive_word_service import (
    delete_sensitive_word_set,
    list_sensitive_word_sets,
    save_sensitive_word_set,
)

router = APIRouter(prefix="/api/sensitive-words", tags=["sensitive-words"])


class SensitiveWordSetPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    words: str = Field(min_length=1)
    enabled: bool = True


@router.get("")
async def get_sensitive_word_sets(
    user: dict = Depends(require_any_permission(["sensitive-word:list", "robot:config"]))
):
    return await list_sensitive_word_sets()


@router.post("")
async def create_sensitive_word_set(
    payload: SensitiveWordSetPayload,
    user: dict = Depends(require_permission("sensitive-word:create")),
):
    try:
        return await save_sensitive_word_set(
            name=payload.name,
            description=payload.description,
            words=payload.words,
            enabled=payload.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{set_id}")
async def update_sensitive_word_set(
    set_id: int,
    payload: SensitiveWordSetPayload,
    user: dict = Depends(require_permission("sensitive-word:update")),
):
    try:
        return await save_sensitive_word_set(
            set_id=set_id,
            name=payload.name,
            description=payload.description,
            words=payload.words,
            enabled=payload.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{set_id}")
async def remove_sensitive_word_set(
    set_id: int,
    user: dict = Depends(require_permission("sensitive-word:delete")),
):
    deleted = await delete_sensitive_word_set(set_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="敏感词库不存在")
    return {"ok": True}
