from __future__ import annotations

from typing import Any

from sqlalchemy import desc, select

from app.models.base import async_session
from app.models.sensitive_word import SensitiveWordSet


def _set_to_dict(item: SensitiveWordSet) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "words": item.words,
        "enabled": item.enabled,
        "word_count": len(parse_words(item.words)),
        "created_at": item.created_at.isoformat() if item.created_at else "",
        "updated_at": item.updated_at.isoformat() if item.updated_at else "",
    }


def parse_words(raw: str) -> list[str]:
    words: list[str] = []
    seen: set[str] = set()
    for line in str(raw or "").splitlines():
        word = line.strip()
        if not word or word.startswith("#"):
            continue
        key = word.lower()
        if key in seen:
            continue
        seen.add(key)
        words.append(word)
    return words


async def list_sensitive_word_sets(include_disabled: bool = True) -> list[dict[str, Any]]:
    async with async_session() as session:
        stmt = select(SensitiveWordSet).order_by(desc(SensitiveWordSet.updated_at), desc(SensitiveWordSet.id))
        if not include_disabled:
            stmt = stmt.where(SensitiveWordSet.enabled.is_(True))
        rows = (await session.execute(stmt)).scalars().all()
    return [_set_to_dict(row) for row in rows]


async def save_sensitive_word_set(
    name: str,
    words: str,
    description: str = "",
    enabled: bool = True,
    set_id: int | None = None,
) -> dict[str, Any]:
    name = name.strip()
    description = description.strip()
    normalized_words = "\n".join(parse_words(words))
    if not name:
        raise ValueError("敏感词库名称不能为空")
    if not normalized_words:
        raise ValueError("敏感词不能为空")

    async with async_session() as session:
        item = await session.get(SensitiveWordSet, set_id) if set_id else None
        if item:
            item.name = name
            item.description = description
            item.words = normalized_words
            item.enabled = enabled
        else:
            item = SensitiveWordSet(
                name=name,
                description=description,
                words=normalized_words,
                enabled=enabled,
            )
            session.add(item)
        await session.commit()
        await session.refresh(item)
        return _set_to_dict(item)


async def delete_sensitive_word_set(set_id: int) -> bool:
    async with async_session() as session:
        item = await session.get(SensitiveWordSet, set_id)
        if not item:
            return False
        await session.delete(item)
        await session.commit()
        return True


async def find_sensitive_word(content: str, word_set_ids: list[int] | None = None) -> str | None:
    text = str(content or "").lower()
    if not text:
        return None

    async with async_session() as session:
        stmt = select(SensitiveWordSet).where(SensitiveWordSet.enabled.is_(True))
        if word_set_ids:
            stmt = stmt.where(SensitiveWordSet.id.in_(word_set_ids))
        rows = (await session.execute(stmt)).scalars().all()

    for item in rows:
        for word in parse_words(item.words):
            if word.lower() in text:
                return word
    return None
