from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.core.security import require_admin
from app.services.skill_service import delete_skill, list_skills, save_skill

router = APIRouter(prefix="/api/skills", tags=["skills"])

MAX_SKILL_FILE_SIZE = 512 * 1024
ALLOWED_SKILL_SUFFIXES = {".txt", ".md", ".markdown", ".json"}


class SkillPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    content: str = Field(min_length=1)
    enabled: bool = True


@router.get("")
async def get_skills(user: dict = Depends(require_admin)):
    return await list_skills()


@router.post("")
async def create_skill(payload: SkillPayload, user: dict = Depends(require_admin)):
    try:
        return await save_skill(
            name=payload.name,
            description=payload.description,
            content=payload.content,
            enabled=payload.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{skill_id}")
async def update_skill(
    skill_id: int,
    payload: SkillPayload,
    user: dict = Depends(require_admin),
):
    try:
        return await save_skill(
            skill_id=skill_id,
            name=payload.name,
            description=payload.description,
            content=payload.content,
            enabled=payload.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{skill_id}")
async def remove_skill(skill_id: int, user: dict = Depends(require_admin)):
    deleted = await delete_skill(skill_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="技能不存在")
    return {"ok": True}


@router.post("/upload")
async def upload_skill(file: UploadFile = File(...), user: dict = Depends(require_admin)):
    filename = file.filename or "未命名技能.txt"
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".txt"
    if suffix not in ALLOWED_SKILL_SUFFIXES:
        raise HTTPException(status_code=400, detail="仅支持 txt、md、markdown、json 文件")

    content_bytes = await file.read()
    if len(content_bytes) > MAX_SKILL_FILE_SIZE:
        raise HTTPException(status_code=400, detail="技能文件不能超过 512KB")

    try:
        content = content_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="技能文件必须是 UTF-8 文本") from exc

    name = filename.rsplit(".", 1)[0].strip() or "未命名技能"
    return await save_skill(
        name=name[:120],
        description=f"由文件 {filename} 上传生成",
        content=content,
        enabled=True,
    )
