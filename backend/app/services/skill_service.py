from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import desc, select

from app.models.base import async_session
from app.models.skill import Skill

logger = logging.getLogger(__name__)

SKILLS_FILE = Path(__file__).resolve().parents[2] / "data" / "skills.json"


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
            return _skill_to_dict(skill)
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
    return item


async def delete_skill(skill_id: int) -> bool:
    try:
        async with async_session() as session:
            skill = await session.get(Skill, skill_id)
            if not skill:
                return False
            await session.delete(skill)
            await session.commit()
            _save_file_skills(await list_skills())
            return True
    except Exception:
        logger.warning("Database unavailable for skills, deleting from file fallback")

    items = [_normalize_skill(item) for item in _load_file_skills()]
    next_items = [item for item in items if item["id"] != skill_id]
    _save_file_skills(next_items)
    return len(next_items) != len(items)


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
