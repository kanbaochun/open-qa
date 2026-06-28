from __future__ import annotations

from io import BytesIO
from pathlib import Path, PurePosixPath
import tempfile
import zipfile

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.core.security import require_permission
from app.services.skill_service import delete_skill, list_skills, replace_agent_skill_dir, save_skill

router = APIRouter(prefix="/api/skills", tags=["skills"])

MAX_SKILL_FILE_SIZE = 512 * 1024
MAX_SKILL_ZIP_SIZE = 10 * 1024 * 1024
MAX_SKILL_ZIP_EXTRACTED_SIZE = 20 * 1024 * 1024
MAX_SKILL_ZIP_FILES = 200
ALLOWED_SKILL_SUFFIXES = {".txt", ".md", ".markdown", ".json", ".zip"}


class SkillPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    content: str = Field(min_length=1)
    enabled: bool = True


def _parse_skill_metadata(content: str, fallback_name: str) -> tuple[str, str]:
    name = fallback_name.strip() or "未命名技能"
    description = ""
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return name, description

    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        key, separator, value = stripped.partition(":")
        if not separator:
            continue
        value = value.strip().strip("\"'")
        if key == "name" and value:
            name = value
        elif key == "description" and value:
            description = value
    return name, description


def _safe_zip_parts(filename: str) -> list[str]:
    parts = [part for part in PurePosixPath(filename).parts if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise HTTPException(status_code=400, detail="技能压缩包包含非法路径")
    if PurePosixPath(filename).is_absolute():
        raise HTTPException(status_code=400, detail="技能压缩包包含非法路径")
    return list(parts)


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    return ((info.external_attr >> 16) & 0o170000) == 0o120000


def _extract_skill_zip(content_bytes: bytes, filename: str) -> tuple[tempfile.TemporaryDirectory[str], Path, str, str, str]:
    if len(content_bytes) > MAX_SKILL_ZIP_SIZE:
        raise HTTPException(status_code=400, detail="技能压缩包不能超过 10MB")

    try:
        archive = zipfile.ZipFile(BytesIO(content_bytes))
    except zipfile.BadZipFile as exc:
        raise HTTPException(status_code=400, detail="技能压缩包格式无效") from exc

    with archive:
        infos = [
            info
            for info in archive.infolist()
            if not info.is_dir() and not info.filename.startswith("__MACOSX/")
        ]
        if not infos:
            raise HTTPException(status_code=400, detail="技能压缩包不能为空")
        if len(infos) > MAX_SKILL_ZIP_FILES:
            raise HTTPException(status_code=400, detail=f"技能压缩包文件数量不能超过 {MAX_SKILL_ZIP_FILES} 个")
        if any(_is_zip_symlink(info) for info in infos):
            raise HTTPException(status_code=400, detail="技能压缩包不能包含符号链接")
        extracted_size = sum(info.file_size for info in infos)
        if extracted_size > MAX_SKILL_ZIP_EXTRACTED_SIZE:
            raise HTTPException(status_code=400, detail="技能压缩包解压后不能超过 20MB")

        entries = [(_safe_zip_parts(info.filename), info) for info in infos]
        skill_entries = [(parts, info) for parts, info in entries if parts[-1] == "SKILL.md"]
        if not skill_entries:
            raise HTTPException(status_code=400, detail="技能压缩包必须包含 SKILL.md")

        root_prefix: tuple[str, ...] = ()
        if not any(len(parts) == 1 for parts, _info in skill_entries):
            first_skill_parts = skill_entries[0][0]
            root_prefix = tuple(first_skill_parts[:-1])
            if not root_prefix or any(tuple(parts[: len(root_prefix)]) != root_prefix for parts, _info in entries):
                raise HTTPException(status_code=400, detail="SKILL.md 必须位于压缩包根目录或唯一顶层目录")

        tmp_dir = tempfile.TemporaryDirectory(prefix="openqa-skill-")
        target_dir = Path(tmp_dir.name)
        skill_md_path: Path | None = None
        for parts, info in entries:
            relative_parts = parts[len(root_prefix):] if root_prefix else parts
            if not relative_parts:
                continue
            target_path = target_dir.joinpath(*relative_parts)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(archive.read(info))
            if relative_parts == ["SKILL.md"]:
                skill_md_path = target_path

        if not skill_md_path or not skill_md_path.exists():
            tmp_dir.cleanup()
            raise HTTPException(status_code=400, detail="技能压缩包必须包含 SKILL.md")
        try:
            skill_content = skill_md_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            tmp_dir.cleanup()
            raise HTTPException(status_code=400, detail="SKILL.md 必须是 UTF-8 文本") from exc

    fallback_name = Path(filename).stem or "未命名技能"
    name, description = _parse_skill_metadata(skill_content, fallback_name)
    return tmp_dir, target_dir, name[:120], description[:500] or f"由压缩包 {filename} 上传生成", skill_content


@router.get("")
async def get_skills(user: dict = Depends(require_permission("skill:list"))):
    return await list_skills()


@router.post("")
async def create_skill(payload: SkillPayload, user: dict = Depends(require_permission("skill:list"))):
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
    user: dict = Depends(require_permission("skill:list")),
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
async def remove_skill(skill_id: int, user: dict = Depends(require_permission("skill:list"))):
    deleted = await delete_skill(skill_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="技能不存在")
    return {"ok": True}


@router.post("/upload")
async def upload_skill(file: UploadFile = File(...), user: dict = Depends(require_permission("skill:list"))):
    filename = file.filename or "未命名技能.txt"
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".txt"
    if suffix not in ALLOWED_SKILL_SUFFIXES:
        raise HTTPException(status_code=400, detail="仅支持 zip、txt、md、markdown、json 文件")

    content_bytes = await file.read()
    if suffix == ".zip":
        tmp_dir, source_dir, name, description, content = _extract_skill_zip(content_bytes, filename)
        try:
            try:
                saved = await save_skill(
                    name=name,
                    description=description,
                    content=content,
                    enabled=True,
                )
                replace_agent_skill_dir(saved, source_dir)
                return saved
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            tmp_dir.cleanup()

    if len(content_bytes) > MAX_SKILL_FILE_SIZE:
        raise HTTPException(status_code=400, detail="技能文件不能超过 512KB")

    try:
        content = content_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="技能文件必须是 UTF-8 文本") from exc

    name = filename.rsplit(".", 1)[0].strip() or "未命名技能"
    try:
        return await save_skill(
            name=name[:120],
            description=f"由文件 {filename} 上传生成",
            content=content,
            enabled=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
