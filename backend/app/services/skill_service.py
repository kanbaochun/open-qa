from __future__ import annotations

import json
import logging
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import desc, select

from app.models.base import async_session
from app.models.skill import Skill

logger = logging.getLogger(__name__)

SKILLS_FILE = Path(__file__).resolve().parents[2] / "data" / "skills.json"
AGENT_SKILLS_DIR = Path(__file__).resolve().parents[2] / "data" / "agent-skills"
AGENT_SKILLS_VIRTUAL_ROOT = "/agent-skills"
AGENT_SKILL_PACKAGE_MARKER = ".uploaded-package.json"
AGENT_SKILL_NAME_RE = re.compile(r"^[^/\\:\x00-\x1f\x7f]+$")


def _now() -> str:
    return datetime.now().isoformat()


def _load_file_skills() -> list[dict[str, Any]]:
    if not SKILLS_FILE.exists():
        return []
    try:
        data = json.loads(SKILLS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        logger.exception("Failed to load skills file")
        return []


def _save_file_skills(items: list[dict[str, Any]]) -> None:
    SKILLS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SKILLS_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _legacy_agent_skill_name(skill_id: int) -> str:
    return f"skill-{int(skill_id)}"


def _parse_skill_markdown_metadata(content: str) -> dict[str, str]:
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}

    metadata: dict[str, str] = {}
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        key, separator, value = stripped.partition(":")
        if not separator:
            continue
        key = key.strip()
        if key in {"name", "description"}:
            metadata[key] = value.strip().strip("\"'")
    return metadata


def _is_safe_agent_skill_name(name: str) -> bool:
    return bool(name and name not in {".", ".."} and AGENT_SKILL_NAME_RE.fullmatch(name))


def _agent_skill_name(skill: dict[str, Any]) -> str:
    skill_id = int(skill.get("id") or 0)
    content = str(skill.get("content") or "")
    manifest_name = _parse_skill_markdown_metadata(content).get("name", "").strip()
    fallback_name = str(skill.get("name") or "").strip()
    name = manifest_name or fallback_name or _legacy_agent_skill_name(skill_id)
    if not _is_safe_agent_skill_name(name):
        raise ValueError("SKILL.md 中的 name 不能包含路径分隔符、控制字符或保留目录名")
    return name


def _agent_skill_dir(skill: dict[str, Any]) -> Path:
    return AGENT_SKILLS_DIR / _agent_skill_name(skill)


def _legacy_agent_skill_dir(skill_id: int) -> Path:
    return AGENT_SKILLS_DIR / _legacy_agent_skill_name(skill_id)


def _agent_skill_path(skill: dict[str, Any]) -> Path:
    return _agent_skill_dir(skill) / "SKILL.md"


def _agent_skill_virtual_path(skill: dict[str, Any], relative_path: str = "SKILL.md") -> str:
    return f"{AGENT_SKILLS_VIRTUAL_ROOT}/{_agent_skill_name(skill)}/{relative_path}"


def _yaml_string(value: str) -> str:
    return json.dumps(str(value or ""), ensure_ascii=False)


def _normalize_skill_markdown_frontmatter(content: str, expected_name: str, description: str = "") -> str:
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return content + ("\n" if content and not content.endswith("\n") else "")

    end_index = -1
    name_index = -1
    description_index = -1
    for index in range(1, len(lines)):
        stripped = lines[index].strip()
        if stripped == "---":
            end_index = index
            break
        if stripped.startswith("name:"):
            name_index = index
        elif stripped.startswith("description:"):
            description_index = index

    if end_index < 0:
        return content + ("\n" if content and not content.endswith("\n") else "")

    metadata = _parse_skill_markdown_metadata(content)
    normalized_name = _yaml_string(expected_name)
    normalized_description = _yaml_string((metadata.get("description") or description)[:1024])

    if name_index >= 0:
        lines[name_index] = f"name: {normalized_name}"
    else:
        lines.insert(1, f"name: {normalized_name}")
        end_index += 1
        if description_index >= 0:
            description_index += 1

    if normalized_description != '""':
        if description_index >= 0:
            lines[description_index] = f"description: {normalized_description}"
        else:
            lines.insert(2, f"description: {normalized_description}")

    return "\n".join(lines) + "\n"


def _render_agent_skill_markdown(skill: dict[str, Any]) -> str:
    name = _agent_skill_name(skill)
    display_name = str(skill.get("name") or name).strip() or name
    description = str(skill.get("description") or display_name).strip() or display_name
    content = str(skill.get("content") or "").strip()
    if _parse_skill_markdown_metadata(content).get("name"):
        return _normalize_skill_markdown_frontmatter(content, name, description)

    return "\n".join(
        [
            "---",
            f"name: {name}",
            f"description: {_yaml_string(description[:1024])}",
            "metadata:",
            f"  display_name: {_yaml_string(display_name)}",
            "---",
            "",
            f"# {display_name}",
            "",
            content,
            "",
        ]
    )


def _sync_agent_skill_file(skill: dict[str, Any]) -> None:
    skill_id = int(skill.get("id") or 0)
    if skill_id <= 0:
        return
    target_dir = _ensure_agent_skill_dir(skill)
    path = target_dir / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_render_agent_skill_markdown(skill), encoding="utf-8")


def _normalize_agent_skill_markdown_name(skill: dict[str, Any]) -> None:
    path = _agent_skill_path(skill)
    if not path.exists():
        return

    expected_name = _agent_skill_name(skill)
    content = path.read_text(encoding="utf-8")
    normalized_content = _normalize_skill_markdown_frontmatter(
        content,
        expected_name,
        str(skill.get("description") or ""),
    )
    if normalized_content != content:
        path.write_text(normalized_content, encoding="utf-8")


def _ensure_agent_skill_dir(skill: dict[str, Any]) -> Path:
    skill_id = int(skill.get("id") or 0)
    target_dir = _agent_skill_dir(skill)
    legacy_dir = _legacy_agent_skill_dir(skill_id)
    if legacy_dir.exists() and legacy_dir != target_dir:
        if target_dir.exists():
            shutil.rmtree(legacy_dir)
        else:
            legacy_dir.rename(target_dir)
    return target_dir


def replace_agent_skill_dir(skill: dict[str, Any], source_dir: Path) -> None:
    target_dir = _agent_skill_dir(skill)
    if target_dir.exists():
        shutil.rmtree(target_dir)
    legacy_dir = _legacy_agent_skill_dir(int(skill.get("id") or 0))
    if legacy_dir.exists() and legacy_dir != target_dir:
        shutil.rmtree(legacy_dir)
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_dir, target_dir)
    _normalize_agent_skill_markdown_name(skill)
    (target_dir / AGENT_SKILL_PACKAGE_MARKER).write_text(
        json.dumps(
            {
                "uploaded_at": _now(),
                "skill_id": int(skill.get("id") or 0),
                "name": _agent_skill_name(skill),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _safe_sync_agent_skill_file(skill: dict[str, Any]) -> None:
    try:
        _sync_agent_skill_file(skill)
    except Exception:
        logger.exception("Failed to sync agent skill file for skill %s", skill.get("id"))


def _delete_agent_skill_dir(skill: dict[str, Any] | int) -> None:
    if isinstance(skill, int):
        paths = [_legacy_agent_skill_dir(skill)]
    else:
        skill_id = int(skill.get("id") or 0)
        paths = [_agent_skill_dir(skill), _legacy_agent_skill_dir(skill_id)]
    for path in dict.fromkeys(paths):
        if path.exists():
            shutil.rmtree(path)


def _safe_delete_agent_skill_dir(skill: dict[str, Any] | int) -> None:
    try:
        _delete_agent_skill_dir(skill)
    except Exception:
        logger.exception("Failed to delete agent skill directory for skill %s", skill)


def _normalize_skill(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(item.get("id") or 0),
        "name": str(item.get("name") or "").strip(),
        "description": str(item.get("description") or "").strip(),
        "content": str(item.get("content") or "").strip(),
        "enabled": bool(item.get("enabled", True)),
        "created_at": str(item.get("created_at") or _now()),
        "updated_at": str(item.get("updated_at") or _now()),
    }


def _skill_to_dict(skill: Skill) -> dict[str, Any]:
    return {
        "id": skill.id,
        "name": skill.name,
        "description": skill.description,
        "content": skill.content,
        "enabled": skill.enabled,
        "created_at": skill.created_at.isoformat() if skill.created_at else "",
        "updated_at": skill.updated_at.isoformat() if skill.updated_at else "",
    }


async def list_skills(include_disabled: bool = True) -> list[dict[str, Any]]:
    try:
        async with async_session() as session:
            stmt = select(Skill).order_by(desc(Skill.updated_at), desc(Skill.id))
            if not include_disabled:
                stmt = stmt.where(Skill.enabled.is_(True))
            rows = (await session.execute(stmt)).scalars().all()
            items = [_skill_to_dict(row) for row in rows]
            _save_file_skills(items)
            return items
    except Exception:
        logger.warning("Database unavailable for skills, using file fallback")

    items = [_normalize_skill(item) for item in _load_file_skills()]
    if not include_disabled:
        items = [item for item in items if item["enabled"]]
    return sorted(items, key=lambda row: (row.get("updated_at", ""), row.get("id", 0)), reverse=True)


async def save_skill(
    name: str,
    description: str,
    content: str,
    enabled: bool = True,
    skill_id: int | None = None,
) -> dict[str, Any]:
    name = name.strip()
    description = description.strip()
    content = content.strip()
    if not name:
        raise ValueError("技能名称不能为空")
    if not content:
        raise ValueError("技能内容不能为空")
    _agent_skill_name({"id": skill_id or 0, "name": name, "content": content})

    try:
        async with async_session() as session:
            skill = await session.get(Skill, skill_id) if skill_id else None
            if skill:
                skill.name = name
                skill.description = description
                skill.content = content
                skill.enabled = enabled
            else:
                skill = Skill(name=name, description=description, content=content, enabled=enabled)
                session.add(skill)
            await session.commit()
            await session.refresh(skill)
            items = await list_skills()
            _save_file_skills(items)
            result = _skill_to_dict(skill)
            _safe_sync_agent_skill_file(result)
            return result
    except Exception:
        logger.warning("Database unavailable for skills, saved to file fallback")

    items = [_normalize_skill(item) for item in _load_file_skills()]
    now = _now()
    if skill_id:
        for item in items:
            if item["id"] == skill_id:
                item.update(
                    {
                        "name": name,
                        "description": description,
                        "content": content,
                        "enabled": enabled,
                        "updated_at": now,
                    }
                )
                _save_file_skills(items)
                _safe_sync_agent_skill_file(item)
                return item

    next_id = max([item["id"] for item in items] or [0]) + 1
    item = {
        "id": next_id,
        "name": name,
        "description": description,
        "content": content,
        "enabled": enabled,
        "created_at": now,
        "updated_at": now,
    }
    items.insert(0, item)
    _save_file_skills(items)
    _safe_sync_agent_skill_file(item)
    return item


async def delete_skill(skill_id: int) -> bool:
    try:
        async with async_session() as session:
            skill = await session.get(Skill, skill_id)
            if not skill:
                return False
            deleted_skill = _skill_to_dict(skill)
            await session.delete(skill)
            await session.commit()
            _save_file_skills(await list_skills())
            _safe_delete_agent_skill_dir(deleted_skill)
            return True
    except Exception:
        logger.warning("Database unavailable for skills, deleting from file fallback")

    items = [_normalize_skill(item) for item in _load_file_skills()]
    next_items = [item for item in items if item["id"] != skill_id]
    _save_file_skills(next_items)
    deleted = len(next_items) != len(items)
    if deleted:
        deleted_item = next((item for item in items if item["id"] == skill_id), skill_id)
        _safe_delete_agent_skill_dir(deleted_item)
    return deleted


async def build_enabled_agent_skill_files() -> dict[str, dict[str, str]]:
    files: dict[str, dict[str, str]] = {}
    for skill in await list_skills(include_disabled=False):
        skill_id = int(skill.get("id") or 0)
        if skill_id <= 0:
            continue
        try:
            skill_dir = _ensure_agent_skill_dir(skill)
        except ValueError:
            logger.exception("Invalid agent skill name for skill %s", skill_id)
            continue
        if not (skill_dir / AGENT_SKILL_PACKAGE_MARKER).exists():
            _safe_sync_agent_skill_file(skill)
        else:
            try:
                _normalize_agent_skill_markdown_name(skill)
            except Exception:
                logger.exception("Failed to normalize packaged skill file for skill %s", skill_id)

        if not skill_dir.exists():
            continue

        for path in sorted(skill_dir.rglob("*")):
            if not path.is_file() or path.name == AGENT_SKILL_PACKAGE_MARKER or "__pycache__" in path.parts:
                continue
            try:
                relative_path = path.relative_to(skill_dir).as_posix()
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                logger.warning("Skipping non-UTF-8 skill file: %s", path)
                continue
            except Exception:
                logger.exception("Failed to read agent skill file for skill %s: %s", skill_id, path)
                continue

            files[_agent_skill_virtual_path(skill, relative_path)] = {
                "content": content,
                "encoding": "utf-8",
                "modified_at": str(skill.get("updated_at") or _now()),
            }
    return files


def _score_skill(query: str, skill: dict[str, Any]) -> int:
    query = query.strip().lower()
    haystacks = [
        (str(skill.get("name", "")).lower(), 12),
        (str(skill.get("description", "")).lower(), 6),
        (str(skill.get("content", "")).lower(), 2),
    ]
    if not query:
        return 1
    score = 0
    for part in [query, *query.split()]:
        if not part:
            continue
        for text, weight in haystacks:
            if part in text:
                score += weight
    return score


async def search_enabled_skills(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    skills = await list_skills(include_disabled=False)
    scored = [
        (item, _score_skill(query, item))
        for item in skills
    ]
    scored = [row for row in scored if row[1] > 0]
    scored.sort(key=lambda row: (row[1], row[0].get("updated_at", "")), reverse=True)
    return [item for item, _score in scored[: max(1, min(int(top_k or 5), 10))]]
