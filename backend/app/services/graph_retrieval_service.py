from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, AsyncIterator

from sqlalchemy import delete as sa_delete, func, or_, select
from sqlalchemy.exc import ProgrammingError

from app.config import settings
from app.core.embedding import get_embeddings
from app.core.llm import create_chat_completion_with_retry
from app.models.base import async_session
from app.models.knowledge import (
    Document,
    DocumentChunk,
    KnowledgeBase,
    KnowledgeGraphEntity,
    KnowledgeGraphEvent,
    KnowledgeGraphEventEntity,
)
from app.services.doc_service import tokenize_for_bm25

logger = logging.getLogger(__name__)

GRAPH_EXTRACT_PROMPT = """你是知识图谱抽取助手。请从输入的文档切片中抽取一个完整事项 event 和若干实体 entities。

要求：
- event.title 使用 30 字以内概括标题。
- event.summary 使用 100 字以内摘要。
- entities 最多 8 个，优先选择人物、机构、地点、时间、产品、指标、动作、工作事项、群体、主题、标签。
- entities[].type 必须且只能使用以下枚举之一：
  person, organization, location, time, product, metric, action, work, group, subject, tags
- 类型说明：
  person=人物、作者、用户、负责人等具体个人；
  organization=公司、机构、团体、政府部门、学校、团队等组织；
  location=地点、地域、国家、城市、场所、地址；
  time=日期、年份、时期、时间表达；
  product=产品、系统、平台、模型、软件、服务、数据库；
  metric=数字、指标、金额、比例、数量、评分、性能数据；
  action=动作、行为、流程、操作、状态变化；
  work=作品、文档、论文、项目、任务、计划；
  group=人群、角色群体、职业群体、用户群体；
  subject=主题、概念、领域、技术、专业术语、事件名称；
  tags=其他类型均不匹配时使用的标签实体。
- 优先使用具体类型；只有没有任何具体类型匹配时才使用 tags。
- 每个 entity.description 必须说明该实体在当前事项中的具体角色或关系。
- 只返回 JSON，不要 Markdown 代码块。

输出格式：
{"event":{"title":"...","summary":"..."},"entities":[{"name":"...","type":"subject","description":"..."}]}
"""

MAX_ENTITY_COUNT = 8
MAX_CHUNK_CHARS_FOR_EXTRACTION = 6000
ALLOWED_GRAPH_ENTITY_TYPES = {
    "person",
    "organization",
    "location",
    "time",
    "product",
    "metric",
    "action",
    "work",
    "group",
    "subject",
    "tags",
}
ENTITY_TYPE_ALIASES = {
    "people": "person",
    "human": "person",
    "user": "person",
    "org": "organization",
    "company": "organization",
    "institution": "organization",
    "department": "organization",
    "place": "location",
    "region": "location",
    "area": "location",
    "date": "time",
    "period": "time",
    "system": "product",
    "service": "product",
    "tool": "product",
    "application": "product",
    "indicator": "metric",
    "kpi": "metric",
    "measure": "metric",
    "process": "action",
    "operation": "action",
    "task": "work",
    "project": "work",
    "plan": "work",
    "role": "group",
    "audience": "group",
    "concept": "subject",
    "topic": "subject",
    "policy": "subject",
    "knowledge": "subject",
    "tag": "tags",
    "other": "tags",
}
CHINESE_ENTITY_TYPE_ALIASES = {
    "人物": "person",
    "人员": "person",
    "人名": "person",
    "组织": "organization",
    "机构": "organization",
    "公司": "organization",
    "部门": "organization",
    "地点": "location",
    "位置": "location",
    "区域": "location",
    "时间": "time",
    "日期": "time",
    "周期": "time",
    "产品": "product",
    "系统": "product",
    "服务": "product",
    "工具": "product",
    "指标": "metric",
    "数值": "metric",
    "口径": "metric",
    "动作": "action",
    "操作": "action",
    "流程": "action",
    "工作": "work",
    "任务": "work",
    "项目": "work",
    "计划": "work",
    "群体": "group",
    "角色": "group",
    "用户群体": "group",
    "主题": "subject",
    "概念": "subject",
    "政策": "subject",
    "标签": "tags",
    "其他": "tags",
}


@dataclass
class ExtractedEntity:
    name: str
    entity_type: str = "subject"
    description: str = ""


@dataclass
class ExtractedEvent:
    title: str
    summary: str
    entities: list[ExtractedEntity]


def _normalize_entity_name(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "").strip().lower())


def _normalize_entity_type(entity_type: str) -> str:
    cleaned = _clean_text(entity_type, 80).lower().replace("-", "_").replace(" ", "_")
    if cleaned in ALLOWED_GRAPH_ENTITY_TYPES:
        return cleaned
    if cleaned in ENTITY_TYPE_ALIASES:
        return ENTITY_TYPE_ALIASES[cleaned]
    raw = _clean_text(entity_type, 80)
    if raw in CHINESE_ENTITY_TYPE_ALIASES:
        return CHINESE_ENTITY_TYPE_ALIASES[raw]
    return "subject"


def _is_missing_graph_table_error(exc: Exception) -> bool:
    if not isinstance(exc, ProgrammingError):
        return False
    error_text = str(exc)
    return "knowledge_graph_" in error_text and (
        "UndefinedTableError" in error_text or "does not exist" in error_text
    )


def _empty_graph_status(kb_id: int, *, schema_ready: bool) -> dict[str, Any]:
    return {
        "knowledge_base_id": kb_id,
        "entity_count": 0,
        "event_count": 0,
        "edge_count": 0,
        "latest_updated_at": None,
        "enabled": settings.GRAPH_RETRIEVAL_ENABLED,
        "schema_ready": schema_ready,
    }


def _clean_text(value: str, limit: int) -> str:
    cleaned = re.sub(r"\s+", " ", str(value or "")).strip()
    return cleaned[:limit]


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = str(text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.S)
        if not match:
            raise
        payload = json.loads(match.group(0))
    if not isinstance(payload, dict):
        raise ValueError("图谱抽取结果不是 JSON 对象")
    return payload


def _fallback_entities(content: str) -> list[ExtractedEntity]:
    candidates: list[str] = []
    heading_matches = re.findall(r"^#{1,6}\s+(.+)$", content, flags=re.M)
    candidates.extend(heading_matches)
    candidates.extend(re.findall(r"[\u4e00-\u9fa5A-Za-z0-9][\u4e00-\u9fa5A-Za-z0-9_-]{2,24}", content))
    seen: set[str] = set()
    entities: list[ExtractedEntity] = []
    for candidate in candidates:
        name = _clean_text(candidate, 80)
        normalized = _normalize_entity_name(name)
        if len(normalized) < 2 or normalized in seen:
            continue
        seen.add(normalized)
        entities.append(ExtractedEntity(name=name, entity_type="subject"))
        if len(entities) >= MAX_ENTITY_COUNT:
            break
    return entities


def _fallback_event(content: str) -> ExtractedEvent:
    lines = [line.strip("# \t") for line in content.splitlines() if line.strip()]
    title = _clean_text(lines[0] if lines else "文档事项", 80) or "文档事项"
    summary = _clean_text(" ".join(lines[:3]), 300) or title
    return ExtractedEvent(title=title, summary=summary, entities=_fallback_entities(content))


async def extract_event_from_chunk(content: str) -> ExtractedEvent:
    sample = content[:MAX_CHUNK_CHARS_FOR_EXTRACTION]
    try:
        response = await create_chat_completion_with_retry(
            model=settings.LLM_TEXT_MODEL or settings.LLM_MODEL,
            messages=[
                {"role": "system", "content": GRAPH_EXTRACT_PROMPT},
                {"role": "user", "content": sample},
            ],
            temperature=0,
            stream=False,
            timeout=settings.LLM_REWRITE_TIMEOUT_SECONDS,
            extra_body={
                "top_k": 20,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        payload = _extract_json_object(response.choices[0].message.content or "")
        event_payload = payload.get("event") if isinstance(payload.get("event"), dict) else {}
        raw_entities = payload.get("entities") if isinstance(payload.get("entities"), list) else []
        entities: list[ExtractedEntity] = []
        seen: set[str] = set()
        for item in raw_entities:
            if not isinstance(item, dict):
                continue
            name = _clean_text(str(item.get("name") or ""), 120)
            normalized = _normalize_entity_name(name)
            if len(normalized) < 2 or normalized in seen:
                continue
            seen.add(normalized)
            entities.append(
                ExtractedEntity(
                    name=name,
                    entity_type=_normalize_entity_type(str(item.get("type") or "subject")),
                    description=_clean_text(str(item.get("description") or ""), 300),
                )
            )
            if len(entities) >= MAX_ENTITY_COUNT:
                break
        event = ExtractedEvent(
            title=_clean_text(str(event_payload.get("title") or ""), 120),
            summary=_clean_text(str(event_payload.get("summary") or ""), 500),
            entities=entities,
        )
        if not event.title or not event.entities:
            fallback = _fallback_event(content)
            event.title = event.title or fallback.title
            event.summary = event.summary or fallback.summary
            event.entities = event.entities or fallback.entities
        return event
    except Exception:
        logger.exception("Failed to extract graph event from chunk; using fallback extractor")
        return _fallback_event(content)


async def get_graph_status(kb_id: int) -> dict[str, Any]:
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError("知识库不存在")
        try:
            entity_count = await session.scalar(
                select(func.count(KnowledgeGraphEntity.id)).where(KnowledgeGraphEntity.knowledge_base_id == kb_id)
            )
            event_count = await session.scalar(
                select(func.count(KnowledgeGraphEvent.id)).where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
            )
            edge_count = await session.scalar(
                select(func.count(KnowledgeGraphEventEntity.id))
                .join(KnowledgeGraphEvent, KnowledgeGraphEvent.id == KnowledgeGraphEventEntity.event_id)
                .where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
            )
            latest_updated_at = await session.scalar(
                select(func.max(KnowledgeGraphEvent.updated_at)).where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
            )
        except Exception as exc:
            if _is_missing_graph_table_error(exc):
                return _empty_graph_status(kb_id, schema_ready=False)
            raise
    return {
        "knowledge_base_id": kb_id,
        "entity_count": int(entity_count or 0),
        "event_count": int(event_count or 0),
        "edge_count": int(edge_count or 0),
        "latest_updated_at": latest_updated_at.isoformat() if latest_updated_at else None,
        "enabled": settings.GRAPH_RETRIEVAL_ENABLED,
        "schema_ready": True,
    }


async def get_graph_preview(kb_id: int, limit: int = 80) -> dict[str, Any]:
    status = await get_graph_status(kb_id)
    if not status.get("schema_ready", True):
        return {"nodes": [], "edges": [], "status": status}

    limit = max(10, min(int(limit or 80), 160))
    entity_limit = max(5, limit // 2)
    event_limit = max(5, limit - entity_limit)
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError("知识库不存在")
        try:
            entity_rows = (
                await session.execute(
                    select(
                        KnowledgeGraphEntity,
                        func.count(KnowledgeGraphEventEntity.event_id).label("event_count"),
                    )
                    .outerjoin(
                        KnowledgeGraphEventEntity,
                        KnowledgeGraphEventEntity.entity_id == KnowledgeGraphEntity.id,
                    )
                    .where(KnowledgeGraphEntity.knowledge_base_id == kb_id)
                    .group_by(KnowledgeGraphEntity.id)
                    .order_by(
                        func.count(KnowledgeGraphEventEntity.event_id).desc(),
                        KnowledgeGraphEntity.entity_type.asc(),
                        KnowledgeGraphEntity.name.asc(),
                    )
                    .limit(entity_limit)
                )
            ).all()
            entity_ids = [entity.id for entity, _ in entity_rows]
            if not entity_ids:
                return {"nodes": [], "edges": [], "status": status}

            event_rows = (
                await session.execute(
                    select(
                        KnowledgeGraphEvent,
                        func.count(KnowledgeGraphEventEntity.entity_id).label("entity_count"),
                    )
                    .join(KnowledgeGraphEventEntity, KnowledgeGraphEventEntity.event_id == KnowledgeGraphEvent.id)
                    .where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
                    .where(KnowledgeGraphEventEntity.entity_id.in_(entity_ids))
                    .group_by(KnowledgeGraphEvent.id)
                    .order_by(func.count(KnowledgeGraphEventEntity.entity_id).desc(), KnowledgeGraphEvent.rank.asc())
                    .limit(event_limit)
                )
            ).all()
            event_ids = [event.id for event, _ in event_rows]
            edge_rows = (
                await session.execute(
                    select(
                        KnowledgeGraphEventEntity.event_id,
                        KnowledgeGraphEventEntity.entity_id,
                        KnowledgeGraphEventEntity.description,
                    )
                    .where(KnowledgeGraphEventEntity.event_id.in_(event_ids))
                    .where(KnowledgeGraphEventEntity.entity_id.in_(entity_ids))
                )
            ).all()
        except Exception as exc:
            if _is_missing_graph_table_error(exc):
                return {"nodes": [], "edges": [], "status": _empty_graph_status(kb_id, schema_ready=False)}
            raise

    nodes = [
        {
            "id": f"entity:{entity.id}",
            "raw_id": entity.id,
            "type": "entity",
            "label": entity.name,
            "subtype": entity.entity_type,
            "count": int(event_count or 0),
        }
        for entity, event_count in entity_rows
    ] + [
        {
            "id": f"event:{event.id}",
            "raw_id": event.id,
            "type": "event",
            "label": event.title,
            "summary": event.summary,
            "document_id": event.document_id,
            "chunk_id": event.rank,
            "count": int(entity_count or 0),
        }
        for event, entity_count in event_rows
    ]
    edges = [
        {
            "id": f"entity:{entity_id}-event:{event_id}",
            "source": f"entity:{entity_id}",
            "target": f"event:{event_id}",
            "entity_id": entity_id,
            "event_id": event_id,
            "label": description or "参与/索引",
        }
        for event_id, entity_id, description in edge_rows
    ]
    return {"nodes": nodes, "edges": edges, "status": status}


async def get_graph_node_detail(kb_id: int, node_type: str, node_id: int) -> dict[str, Any]:
    status = await get_graph_status(kb_id)
    if not status.get("schema_ready", True):
        return {
            "schema_ready": False,
            "type": node_type,
            "id": node_id,
            "message": "图谱表未初始化，请先执行数据库迁移",
        }

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError("知识库不存在")

        if node_type == "entity":
            entity = await session.scalar(
                select(KnowledgeGraphEntity)
                .where(KnowledgeGraphEntity.id == node_id)
                .where(KnowledgeGraphEntity.knowledge_base_id == kb_id)
            )
            if not entity:
                raise ValueError("图谱节点不存在")

            event_rows = (
                await session.execute(
                    select(KnowledgeGraphEvent, Document.filename, KnowledgeGraphEventEntity.description)
                    .join(KnowledgeGraphEventEntity, KnowledgeGraphEventEntity.event_id == KnowledgeGraphEvent.id)
                    .join(Document, Document.id == KnowledgeGraphEvent.document_id)
                    .where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
                    .where(KnowledgeGraphEventEntity.entity_id == node_id)
                    .order_by(KnowledgeGraphEvent.rank.asc(), KnowledgeGraphEvent.id.asc())
                    .limit(30)
                )
            ).all()

            return {
                "schema_ready": True,
                "type": "entity",
                "id": entity.id,
                "name": entity.name,
                "entity_type": entity.entity_type,
                "description": entity.description or "",
                "event_count": len(event_rows),
                "events": [
                    {
                        "id": event.id,
                        "title": event.title,
                        "summary": event.summary or "",
                        "document_id": event.document_id,
                        "chunk_id": event.rank,
                        "file_name": filename,
                        "relation": relation or "参与/索引",
                    }
                    for event, filename, relation in event_rows
                ],
            }

        if node_type == "event":
            event_row = (
                await session.execute(
                    select(KnowledgeGraphEvent, Document.filename)
                    .join(Document, Document.id == KnowledgeGraphEvent.document_id)
                    .where(KnowledgeGraphEvent.id == node_id)
                    .where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
                )
            ).one_or_none()
            if not event_row:
                raise ValueError("图谱节点不存在")

            event, filename = event_row
            entity_rows = (
                await session.execute(
                    select(KnowledgeGraphEntity, KnowledgeGraphEventEntity.description)
                    .join(KnowledgeGraphEventEntity, KnowledgeGraphEventEntity.entity_id == KnowledgeGraphEntity.id)
                    .where(KnowledgeGraphEventEntity.event_id == node_id)
                    .order_by(KnowledgeGraphEntity.name.asc())
                )
            ).all()

            return {
                "schema_ready": True,
                "type": "event",
                "id": event.id,
                "title": event.title,
                "summary": event.summary or "",
                "content": event.content or "",
                "document_id": event.document_id,
                "chunk_id": event.rank,
                "file_name": filename,
                "entities": [
                    {
                        "id": entity.id,
                        "name": entity.name,
                        "type": entity.entity_type,
                        "description": entity.description or "",
                        "relation": relation or "参与/索引",
                    }
                    for entity, relation in entity_rows
                ],
            }

    raise ValueError("不支持的图谱节点类型")


async def build_knowledge_graph(kb_id: int) -> AsyncIterator[dict[str, Any]]:
    status = await get_graph_status(kb_id)
    if not status.get("schema_ready", True):
        yield {
            "type": "error",
            "message": "图谱表未初始化，请先在 backend 执行 uv run alembic upgrade head",
        }
        return

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError("知识库不存在")
        rows = (
            await session.execute(
                select(DocumentChunk, Document.filename)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(Document.knowledge_base_id == kb_id)
                .where(Document.status == "completed")
                .order_by(Document.id, DocumentChunk.chunk_index)
            )
        ).all()

    total = len(rows)
    yield {"type": "status", "message": f"找到 {total} 个可构建切片", "total": total}
    if total == 0:
        yield {"type": "done", "message": "没有可构建的切片", "total": 0, "processed": 0}
        return

    async with async_session() as session:
        await session.execute(
            sa_delete(KnowledgeGraphEvent).where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
        )
        await session.execute(
            sa_delete(KnowledgeGraphEntity).where(KnowledgeGraphEntity.knowledge_base_id == kb_id)
        )
        await session.commit()

    entity_cache: dict[tuple[str, str], int] = {}
    processed = 0
    for chunk, filename in rows:
        processed += 1
        yield {
            "type": "progress",
            "message": f"抽取 {filename} #{chunk.chunk_index + 1}",
            "processed": processed,
            "total": total,
        }
        extracted = await extract_event_from_chunk(chunk.search_chunk)
        title_embedding, content_embedding = await asyncio.to_thread(
            lambda: get_embeddings([extracted.title, extracted.summary or chunk.search_chunk[:1000]])
        )
        entity_texts = [entity.name for entity in extracted.entities]
        entity_embeddings = await asyncio.to_thread(get_embeddings, entity_texts) if entity_texts else []

        async with async_session() as session:
            graph_event = KnowledgeGraphEvent(
                knowledge_base_id=kb_id,
                document_id=chunk.document_id,
                document_chunk_id=chunk.id,
                title=extracted.title,
                summary=extracted.summary,
                content=chunk.chunk_content,
                rank=chunk.chunk_index,
                title_embedding=title_embedding,
                content_embedding=content_embedding,
                meta={"filename": filename},
            )
            session.add(graph_event)
            await session.flush()

            for index, entity in enumerate(extracted.entities):
                normalized = _normalize_entity_name(entity.name)
                cache_key = (entity.entity_type, normalized)
                entity_id = entity_cache.get(cache_key)
                if entity_id is None:
                    existing_entity = await session.scalar(
                        select(KnowledgeGraphEntity)
                        .where(KnowledgeGraphEntity.knowledge_base_id == kb_id)
                        .where(KnowledgeGraphEntity.entity_type == entity.entity_type)
                        .where(KnowledgeGraphEntity.normalized_name == normalized)
                    )
                    if existing_entity:
                        entity_id = existing_entity.id
                    else:
                        graph_entity = KnowledgeGraphEntity(
                            knowledge_base_id=kb_id,
                            entity_type=entity.entity_type,
                            name=entity.name,
                            normalized_name=normalized,
                            description=entity.description,
                            embedding=entity_embeddings[index] if index < len(entity_embeddings) else None,
                        )
                        session.add(graph_entity)
                        await session.flush()
                        entity_id = graph_entity.id
                    entity_cache[cache_key] = entity_id

                session.add(
                    KnowledgeGraphEventEntity(
                        event_id=graph_event.id,
                        entity_id=entity_id,
                        weight=1,
                    )
                )
            await session.commit()

    status = await get_graph_status(kb_id)
    yield {"type": "done", "message": "图谱构建完成", "processed": processed, "total": total, "status": status}


async def _fetch_events_with_entities(session, event_ids: list[int]) -> dict[int, dict[str, Any]]:
    if not event_ids:
        return {}
    rows = (
        await session.execute(
            select(KnowledgeGraphEvent, KnowledgeGraphEntity)
            .join(KnowledgeGraphEventEntity, KnowledgeGraphEventEntity.event_id == KnowledgeGraphEvent.id)
            .join(KnowledgeGraphEntity, KnowledgeGraphEntity.id == KnowledgeGraphEventEntity.entity_id)
            .where(KnowledgeGraphEvent.id.in_(event_ids))
        )
    ).all()
    events: dict[int, dict[str, Any]] = {}
    for event, entity in rows:
        item = events.setdefault(
            event.id,
            {
                "event": event,
                "entity_ids": set(),
                "entities": [],
            },
        )
        item["entity_ids"].add(entity.id)
        item["entities"].append(
            {
                "id": entity.id,
                "name": entity.name,
                "type": entity.entity_type,
            }
        )
    return events


async def _event_ids_by_entity_ids(
    session,
    kb_id: int,
    entity_ids: list[int],
    exclude_event_ids: set[int] | None = None,
) -> list[int]:
    if not entity_ids:
        return []
    stmt = (
        select(KnowledgeGraphEventEntity.event_id)
        .join(KnowledgeGraphEvent, KnowledgeGraphEvent.id == KnowledgeGraphEventEntity.event_id)
        .where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
        .where(KnowledgeGraphEventEntity.entity_id.in_(entity_ids))
        .distinct()
    )
    if exclude_event_ids:
        stmt = stmt.where(KnowledgeGraphEventEntity.event_id.notin_(exclude_event_ids))
    rows = (await session.execute(stmt)).scalars().all()
    return [int(row) for row in rows]


async def graph_search(
    kb_id: int,
    query: str,
    top_k: int = 5,
    max_hops: int = 1,
    return_trace: bool = False,
) -> dict[str, Any]:
    query = str(query or "").strip()
    if not query:
        return {"results": [], "trace": {"reason": "empty query"} if return_trace else None}
    status = await get_graph_status(kb_id)
    if not status.get("schema_ready", True):
        return {
            "results": [],
            "trace": {"reason": "graph schema is not initialized"} if return_trace else None,
        }
    top_k = max(1, min(int(top_k or settings.GRAPH_RETRIEVAL_TOP_K), 20))
    max_hops = max(0, min(int(max_hops or settings.GRAPH_RETRIEVAL_MAX_HOPS), 5))
    trace: dict[str, Any] = {
        "query": query,
        "matched_entities": [],
        "seed_event_ids": [],
        "expanded_event_ids": [],
        "ranked_event_ids": [],
    }

    tokens = tokenize_for_bm25(query)
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError("知识库不存在")

        entity_filters = [KnowledgeGraphEntity.name.ilike(f"%{query}%")]
        entity_filters.extend(KnowledgeGraphEntity.name.ilike(f"%{token}%") for token in tokens[:8])
        entity_rows = (
            await session.execute(
                select(KnowledgeGraphEntity)
                .where(KnowledgeGraphEntity.knowledge_base_id == kb_id)
                .where(or_(*entity_filters))
                .limit(settings.GRAPH_RETRIEVAL_EVENT_TOP_K)
            )
        ).scalars().all()
        entity_rows = sorted(
            entity_rows,
            key=lambda entity: (
                2 if _normalize_entity_name(entity.name) in _normalize_entity_name(query) else 0,
                sum(1 for token in tokens if token.lower() in entity.normalized_name),
                -len(entity.name),
            ),
            reverse=True,
        )[: settings.GRAPH_RETRIEVAL_EVENT_TOP_K]
        trace["matched_entities"] = [
            {"id": entity.id, "name": entity.name, "type": entity.entity_type}
            for entity in entity_rows
        ]

        seed_event_ids = await _event_ids_by_entity_ids(session, kb_id, [entity.id for entity in entity_rows])
        if not seed_event_ids:
            event_filters = [KnowledgeGraphEvent.title.ilike(f"%{query}%")]
            event_filters.extend(KnowledgeGraphEvent.title.ilike(f"%{token}%") for token in tokens[:8])
            seed_event_ids = [
                int(row)
                for row in (
                    await session.execute(
                        select(KnowledgeGraphEvent.id)
                        .where(KnowledgeGraphEvent.knowledge_base_id == kb_id)
                        .where(or_(*event_filters))
                        .limit(settings.GRAPH_RETRIEVAL_EVENT_TOP_K)
                    )
                ).scalars().all()
            ]
        trace["seed_event_ids"] = seed_event_ids

        tracked_events = set(seed_event_ids)
        current_event_ids = seed_event_ids
        expanded_event_ids: list[int] = []
        for _ in range(max_hops):
            event_map = await _fetch_events_with_entities(session, current_event_ids)
            new_entity_ids = sorted(
                {
                    entity_id
                    for item in event_map.values()
                    for entity_id in item["entity_ids"]
                }
            )
            next_event_ids = await _event_ids_by_entity_ids(session, kb_id, new_entity_ids, tracked_events)
            if not next_event_ids:
                break
            expanded_event_ids.extend(next_event_ids)
            tracked_events.update(next_event_ids)
            current_event_ids = next_event_ids
        trace["expanded_event_ids"] = expanded_event_ids

        candidate_event_ids = list(dict.fromkeys([*seed_event_ids, *expanded_event_ids]))
        if not candidate_event_ids:
            return {"results": [], "trace": trace if return_trace else None}

        query_embedding = await asyncio.to_thread(lambda: get_embeddings([query])[0])
        distance = KnowledgeGraphEvent.content_embedding.cosine_distance(query_embedding)
        ranked_events = (
            await session.execute(
                select(KnowledgeGraphEvent, Document.filename, distance.label("distance"))
                .join(Document, Document.id == KnowledgeGraphEvent.document_id)
                .where(KnowledgeGraphEvent.id.in_(candidate_event_ids))
                .where(KnowledgeGraphEvent.content_embedding.is_not(None))
                .order_by(distance)
                .limit(max(top_k, settings.GRAPH_RETRIEVAL_EVENT_TOP_K))
            )
        ).all()
        trace["ranked_event_ids"] = [event.id for event, _, _ in ranked_events]
        event_entity_map = await _fetch_events_with_entities(
            session,
            [event.id for event, _, _ in ranked_events[:top_k]],
        )

    results = []
    for event, filename, distance_value in ranked_events[:top_k]:
        event_info = event_entity_map.get(event.id, {"entities": []})
        results.append(
            {
                "fileId": str(event.document_id),
                "fileName": filename,
                "chunkId": str(event.rank),
                "sourceType": "document",
                "sourceUrl": f"/api/knowledge/public/documents/{event.document_id}/original",
                "confidence": "high" if 1.0 - float(distance_value) >= 0.7 else "medium",
                "knowledgeBaseId": str(kb_id),
                "chunk": event.content,
                "score": 1.0 - float(distance_value),
                "event": {
                    "id": event.id,
                    "title": event.title,
                    "summary": event.summary,
                },
                "entities": event_info["entities"],
            }
        )
    return {"results": results, "trace": trace if return_trace else None}
