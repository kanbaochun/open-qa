from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import desc, select

from app.core.llm import chat
from app.models.annotation import Annotation, AnnotationTask
from app.models.base import async_session
from app.models.consult_page import ConsultPageConfig
from app.models.knowledge import KnowledgeBase
from app.services.doc_service import search_chunks_by_bm25, search_chunks_by_embedding
from app.services.service_record_service import list_service_records

logger = logging.getLogger(__name__)

ANNOTATIONS_FILE = Path(__file__).resolve().parents[2] / "data" / "annotations.json"
ANNOTATION_TASKS_FILE = Path(__file__).resolve().parents[2] / "data" / "annotation-tasks.json"
CONSULT_CONFIG_FILE = Path(__file__).resolve().parents[2] / "data" / "consult-page-config.json"
STATUS_VALUES = {"pending", "correct", "error", "ignore", "new"}
AUTO_JUDGE_ALLOWED_DECISIONS = {"correct", "answer_error", "no_knowledge", "unclear_intent"}
AUTO_JUDGE_TOP_K = 5
AUTO_JUDGE_MAX_EVIDENCE_CHARS = 7000


def _now() -> str:
    return datetime.now().isoformat()


def _load_file_annotations() -> list[dict[str, Any]]:
    if not ANNOTATIONS_FILE.exists():
        return []
    try:
        data = json.loads(ANNOTATIONS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        logger.exception("Failed to load annotations file")
        return []


def _load_file_tasks() -> list[dict[str, Any]]:
    if not ANNOTATION_TASKS_FILE.exists():
        return []
    try:
        data = json.loads(ANNOTATION_TASKS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        logger.exception("Failed to load annotation tasks file")
        return []


def _save_file_annotations(items: list[dict[str, Any]]) -> None:
    ANNOTATIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ANNOTATIONS_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _save_file_tasks(items: list[dict[str, Any]]) -> None:
    ANNOTATION_TASKS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ANNOTATION_TASKS_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _annotation_to_dict(item: Annotation) -> dict[str, Any]:
    return {
        "id": item.id,
        "task_id": item.task_id,
        "service_record_id": item.service_record_id,
        "service_id": item.service_id,
        "user_message_id": item.user_message_id,
        "assistant_message_id": item.assistant_message_id,
        "user_id": item.user_id,
        "user_type": item.user_type,
        "question": item.question,
        "answer": item.answer or "",
        "mode": item.mode,
        "status": item.status,
        "correct_answer": item.correct_answer or "",
        "recommended_answer": item.recommended_answer or "",
        "note": item.note or "",
        "annotated_by": item.annotated_by or "",
        "created_at": item.created_at.isoformat() if item.created_at else "",
        "updated_at": item.updated_at.isoformat() if item.updated_at else "",
    }


def _normalize(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(item.get("id") or 0),
        "task_id": str(item.get("task_id") or f"legacy_{item.get('mode') or 'manual'}"),
        "service_record_id": int(item.get("service_record_id") or 0),
        "service_id": str(item.get("service_id") or ""),
        "user_message_id": str(item.get("user_message_id") or f"legacy_user_{item.get('service_record_id') or 0}"),
        "assistant_message_id": str(item.get("assistant_message_id") or f"legacy_assistant_{item.get('service_record_id') or 0}"),
        "user_id": str(item.get("user_id") or ""),
        "user_type": str(item.get("user_type") or "guest"),
        "question": str(item.get("question") or ""),
        "answer": str(item.get("answer") or ""),
        "mode": str(item.get("mode") or "manual"),
        "status": str(item.get("status") or "pending"),
        "correct_answer": str(item.get("correct_answer") or ""),
        "recommended_answer": str(item.get("recommended_answer") or ""),
        "note": str(item.get("note") or ""),
        "annotated_by": str(item.get("annotated_by") or ""),
        "created_at": str(item.get("created_at") or _now()),
        "updated_at": str(item.get("updated_at") or _now()),
    }


def _task_to_dict(item: AnnotationTask) -> dict[str, Any]:
    return {
        "id": item.id,
        "task_id": item.task_id,
        "task_key": item.task_key,
        "mode": item.mode,
        "name": item.name,
        "status": item.status,
        "total_count": item.total_count,
        "created_at": item.created_at.isoformat() if item.created_at else "",
        "updated_at": item.updated_at.isoformat() if item.updated_at else "",
    }


def _normalize_task(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(item.get("id") or 0),
        "task_id": str(item.get("task_id") or ""),
        "task_key": str(item.get("task_key") or ""),
        "mode": str(item.get("mode") or "manual"),
        "name": str(item.get("name") or "标注任务"),
        "status": str(item.get("status") or "done"),
        "total_count": int(item.get("total_count") or 0),
        "created_at": str(item.get("created_at") or _now()),
        "updated_at": str(item.get("updated_at") or _now()),
    }


def _is_unclear_intent(question: str) -> bool:
    normalized = re.sub(r"\s+", "", question).lower()
    if not normalized:
        return True
    return normalized in {
        "谢谢",
        "好的",
        "好",
        "嗯",
        "ok",
        "收到",
        "知道了",
        "可以",
        "你好",
        "您好",
    }


def _load_file_consult_config() -> dict[str, Any] | None:
    if not CONSULT_CONFIG_FILE.exists():
        return None
    try:
        data = json.loads(CONSULT_CONFIG_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        logger.exception("Failed to load consult page config for auto annotation")
        return None


def _extract_robot_knowledge_base_ids(config: dict[str, Any] | None) -> list[int]:
    if not isinstance(config, dict):
        return []

    robots = config.get("robots")
    if not isinstance(robots, list):
        robots = [config]

    kb_ids: list[int] = []
    for robot in robots:
        if not isinstance(robot, dict) or robot.get("enabled") is False:
            continue
        for item in robot.get("knowledgeBaseIds", []):
            try:
                parsed = int(item)
            except (TypeError, ValueError):
                continue
            if parsed > 0 and parsed not in kb_ids:
                kb_ids.append(parsed)
    return kb_ids


async def _get_auto_annotation_knowledge_base_ids() -> list[int]:
    try:
        async with async_session() as session:
            result = await session.execute(
                select(ConsultPageConfig).where(ConsultPageConfig.key == "default")
            )
            item = result.scalar_one_or_none()
            kb_ids = _extract_robot_knowledge_base_ids(item.config if item else None)
            if kb_ids:
                return kb_ids
    except Exception:
        logger.warning("Database unavailable for consult config, using file fallback")

    kb_ids = _extract_robot_knowledge_base_ids(_load_file_consult_config())
    if kb_ids:
        return kb_ids

    try:
        async with async_session() as session:
            rows = (await session.execute(select(KnowledgeBase.id))).scalars().all()
            return [int(row) for row in rows]
    except Exception:
        logger.warning("Database unavailable for knowledge bases during auto annotation")
        return []


def _dedupe_evidence(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict[str, Any]] = []
    for item in sorted(items, key=lambda row: float(row.get("score") or 0), reverse=True):
        key = (
            str(item.get("knowledge_base_id") or ""),
            str(item.get("source_type") or ""),
            str(item.get("id") or ""),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


async def _retrieve_annotation_evidence(question: str, kb_ids: list[int]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for kb_id in kb_ids:
        try:
            bm25_items = await search_chunks_by_bm25(kb_id, question, AUTO_JUDGE_TOP_K)
            for item in bm25_items:
                item["knowledge_base_id"] = kb_id
                item["retrieval"] = "bm25"
            results.extend(bm25_items)
        except Exception:
            logger.exception("Auto annotation BM25 retrieval failed for kb_id=%s", kb_id)

        try:
            vector_items = await search_chunks_by_embedding(kb_id, question, AUTO_JUDGE_TOP_K)
            for item in vector_items:
                item["knowledge_base_id"] = kb_id
                item["retrieval"] = "vector"
            results.extend(vector_items)
        except Exception:
            logger.exception("Auto annotation vector retrieval failed for kb_id=%s", kb_id)

    return _dedupe_evidence(results)[:AUTO_JUDGE_TOP_K]


def _format_evidence(evidence: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    remaining = AUTO_JUDGE_MAX_EVIDENCE_CHARS
    for index, item in enumerate(evidence, start=1):
        content = str(item.get("search_chunk") or item.get("chunk_content") or "").strip()
        if not content:
            continue
        header = (
            f"[{index}] knowledgeBaseId={item.get('knowledge_base_id', '')}; "
            f"source={item.get('filename', '')}; chunkId={item.get('id', '')}; "
            f"score={float(item.get('score') or 0):.4f}"
        )
        text = f"{header}\n{content}"
        if len(text) > remaining:
            text = text[:remaining]
        blocks.append(text)
        remaining -= len(text)
        if remaining <= 0:
            break
    return "\n\n".join(blocks)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _map_agent_decision(decision: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, str]:
    raw_decision = str(decision.get("decision") or "").strip()
    if raw_decision not in AUTO_JUDGE_ALLOWED_DECISIONS:
        raw_decision = "unclear_intent"

    reason = str(decision.get("reason") or "").strip()
    corrected_answer = str(decision.get("correct_answer") or "").strip()
    recommended_answer = str(decision.get("recommended_answer") or "").strip()
    evidence_ids = decision.get("evidence_ids")
    if isinstance(evidence_ids, list):
        evidence_text = "，证据：" + "、".join(str(item) for item in evidence_ids[:5])
    else:
        evidence_text = ""

    if raw_decision == "correct":
        return {
            "status": "correct",
            "correct_answer": "",
            "recommended_answer": "",
            "note": f"智能体判断：答案正确。{reason}{evidence_text}".strip(),
        }
    if raw_decision == "answer_error":
        return {
            "status": "error",
            "correct_answer": corrected_answer or recommended_answer or "请人工根据知识库证据补充正确答案。",
            "recommended_answer": recommended_answer,
            "note": f"智能体判断：知识库存在答案，但当前回答错误。{reason}{evidence_text}".strip(),
        }
    if raw_decision == "no_knowledge":
        return {
            "status": "new",
            "correct_answer": "",
            "recommended_answer": recommended_answer,
            "note": f"智能体判断：没有检索到可支撑知识，需要补充知识。{reason}".strip(),
        }

    return {
        "status": "ignore",
        "correct_answer": "",
        "recommended_answer": "",
        "note": f"智能体判断：意图不明，忽略。{reason}".strip(),
    }


async def auto_judge(record: dict[str, Any], kb_ids: list[int] | None = None) -> dict[str, str]:
    question = str(record.get("question") or "").strip()
    answer = str(record.get("answer") or "").strip()
    lowered = f"{question}\n{answer}".lower()

    if _is_unclear_intent(question):
        return {"status": "ignore", "correct_answer": "", "recommended_answer": "", "note": "寒暄或无有效咨询意图"}
    if not answer or "服务暂时不可用" in answer or "error" in lowered or "异常" in answer:
        return {
            "status": "error",
            "correct_answer": "请人工补充正确答案。",
            "recommended_answer": "",
            "note": "自动判断为无有效回复或回复异常",
        }

    evidence = await _retrieve_annotation_evidence(question, kb_ids or [])
    if not evidence:
        return {
            "status": "new",
            "correct_answer": "",
            "recommended_answer": "",
            "note": "智能体判断前未检索到可用知识，标记为没有知识",
        }

    prompt = f"""你是知识问答系统的自动化标注智能体。请基于【检索到的知识库证据】判断【当前回答】是否正确。

只能输出 JSON 对象，不要输出 Markdown，不要输出解释性前后缀。

分类规则：
1. correct：用户问题意图明确，知识库证据能支撑当前回答，且当前回答没有关键事实错误。
2. answer_error：知识库证据中存在正确答案，但当前回答遗漏关键条件、答非所问、事实错误或与证据冲突。
3. no_knowledge：知识库证据不足以回答用户问题，或检索结果明显无关，需要补充知识。
4. unclear_intent：用户问题是寒暄、无明确业务意图、上下文缺失导致无法判断，应忽略。

输出 JSON 字段：
{{
  "decision": "correct | answer_error | no_knowledge | unclear_intent",
  "reason": "一句话说明判断依据",
  "evidence_ids": ["使用到的证据编号，如 [1]"],
  "correct_answer": "若 answer_error，给出基于证据的正确答案；否则为空",
  "recommended_answer": "若 no_knowledge 或 answer_error 需要推荐回复，可给出；否则为空"
}}

【用户问题】
{question}

【当前回答】
{answer}

【检索到的知识库证据】
{_format_evidence(evidence)}
"""

    try:
        response = await chat([
            {"role": "system", "content": "你是严谨的自动化标注智能体，只输出合法 JSON。"},
            {"role": "user", "content": prompt},
        ])
        parsed = _extract_json_object(response)
        if parsed:
            return _map_agent_decision(parsed, evidence)
        logger.warning("Auto annotation LLM returned non-JSON response: %s", response[:500])
    except Exception:
        logger.exception("Auto annotation LLM judge failed")

    return {
        "status": "pending",
        "correct_answer": "",
        "recommended_answer": "",
        "note": "智能体自动判断失败，请人工复核",
    }


async def list_annotation_tasks(mode: str) -> dict[str, Any]:
    try:
        async with async_session() as session:
            rows = (
                await session.execute(
                    select(AnnotationTask)
                    .where(AnnotationTask.mode == mode)
                    .order_by(desc(AnnotationTask.updated_at), desc(AnnotationTask.id))
                )
            ).scalars().all()
            items = [_task_to_dict(row) for row in rows]
            _save_file_tasks(await _all_db_tasks())
            return {"items": items, "total": len(items)}
    except Exception:
        logger.warning("Database unavailable for annotation tasks, using file fallback")
    items = [_normalize_task(item) for item in _load_file_tasks() if _normalize_task(item)["mode"] == mode]
    items.sort(key=lambda item: (item.get("updated_at", ""), item.get("id", 0)), reverse=True)
    return {"items": items, "total": len(items)}


async def _all_db_tasks() -> list[dict[str, Any]]:
    async with async_session() as session:
        rows = (await session.execute(select(AnnotationTask))).scalars().all()
        return [_task_to_dict(row) for row in rows]


async def ensure_annotation_task(
    mode: str,
    task_key: str,
    name: str,
    total_count: int = 0,
    status: str = "done",
) -> dict[str, Any]:
    task_id = f"{mode}_{task_key}"
    try:
        async with async_session() as session:
            result = await session.execute(
                select(AnnotationTask).where(
                    AnnotationTask.mode == mode,
                    AnnotationTask.task_key == task_key,
                )
            )
            task = result.scalar_one_or_none()
            if task:
                task.total_count = total_count
                task.status = status
                task.name = name
            else:
                task = AnnotationTask(
                    task_id=task_id,
                    task_key=task_key,
                    mode=mode,
                    name=name,
                    status=status,
                    total_count=total_count,
                )
                session.add(task)
            await session.commit()
            await session.refresh(task)
            _save_file_tasks(await _all_db_tasks())
            return _task_to_dict(task)
    except Exception:
        logger.warning("Database unavailable for annotation task, saved to file fallback")

    tasks = [_normalize_task(item) for item in _load_file_tasks()]
    now = _now()
    for task in tasks:
        if task["mode"] == mode and task["task_key"] == task_key:
            task.update({"name": name, "status": status, "total_count": total_count, "updated_at": now})
            _save_file_tasks(tasks)
            return task
    task = {
        "id": max([item["id"] for item in tasks] or [0]) + 1,
        "task_id": task_id,
        "task_key": task_key,
        "mode": mode,
        "name": name,
        "status": status,
        "total_count": total_count,
        "created_at": now,
        "updated_at": now,
    }
    tasks.insert(0, task)
    _save_file_tasks(tasks)
    return task


async def list_annotations(
    mode: str,
    task_id: str,
    status: str = "",
    keyword: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    try:
        async with async_session() as session:
            stmt = select(Annotation).where(Annotation.mode == mode, Annotation.task_id == task_id).order_by(desc(Annotation.updated_at), desc(Annotation.id))
            if status:
                stmt = stmt.where(Annotation.status == status)
            rows = (await session.execute(stmt)).scalars().all()
            items = [_annotation_to_dict(row) for row in rows]
            _save_file_annotations(await _all_db_annotations())
    except Exception:
        logger.warning("Database unavailable for annotations, using file fallback")
        items = [
            _normalize(item)
            for item in _load_file_annotations()
            if _normalize(item)["mode"] == mode and _normalize(item)["task_id"] == task_id
        ]
        if status:
            items = [item for item in items if item["status"] == status]

    if keyword:
        lowered = keyword.lower()
        items = [
            item for item in items
            if any(
                lowered in str(item.get(field, "")).lower()
                for field in ("user_id", "service_id", "user_message_id", "assistant_message_id", "question", "answer")
            )
        ]
    items.sort(key=lambda item: (item.get("updated_at", ""), item.get("id", 0)), reverse=True)
    return {"items": items[offset: offset + limit], "total": len(items)}


async def _all_db_annotations() -> list[dict[str, Any]]:
    async with async_session() as session:
        rows = (await session.execute(select(Annotation))).scalars().all()
        return [_annotation_to_dict(row) for row in rows]


async def upsert_annotation(data: dict[str, Any]) -> dict[str, Any]:
    normalized = _normalize(data)
    if normalized["status"] not in STATUS_VALUES:
        normalized["status"] = "pending"

    try:
        async with async_session() as session:
            item = None
            if normalized["id"]:
                item = await session.get(Annotation, normalized["id"])
            if not item:
                result = await session.execute(
                    select(Annotation).where(
                        Annotation.service_record_id == normalized["service_record_id"],
                        Annotation.mode == normalized["mode"],
                        Annotation.task_id == normalized["task_id"],
                    )
                )
                item = result.scalar_one_or_none()
            if item:
                for key in ("status", "correct_answer", "recommended_answer", "note", "annotated_by"):
                    setattr(item, key, normalized[key])
            else:
                item = Annotation(**{k: normalized[k] for k in (
                    "task_id", "service_record_id", "service_id", "user_message_id", "assistant_message_id", "user_id", "user_type", "question", "answer",
                    "mode", "status", "correct_answer", "recommended_answer", "note", "annotated_by",
                )})
                session.add(item)
            await session.commit()
            await session.refresh(item)
            _save_file_annotations(await _all_db_annotations())
            return _annotation_to_dict(item)
    except Exception:
        logger.warning("Database unavailable for annotations, saved to file fallback")

    items = [_normalize(item) for item in _load_file_annotations()]
    for item in items:
        if (
            item["id"] == normalized["id"]
            or (
                item["service_record_id"] == normalized["service_record_id"]
                and item["mode"] == normalized["mode"]
                and item["task_id"] == normalized["task_id"]
            )
        ):
            for key in ("status", "correct_answer", "recommended_answer", "note", "annotated_by"):
                item[key] = normalized[key]
            item["updated_at"] = _now()
            _save_file_annotations(items)
            return item
    normalized["id"] = max([item["id"] for item in items] or [0]) + 1
    normalized["created_at"] = _now()
    normalized["updated_at"] = _now()
    items.insert(0, normalized)
    _save_file_annotations(items)
    return normalized


async def run_auto_annotation(limit: int = 500) -> dict[str, Any]:
    records = (await list_service_records(limit=limit, offset=0))["items"]
    kb_ids = await _get_auto_annotation_knowledge_base_ids()
    today = datetime.now().strftime("%Y-%m-%d")
    task = await ensure_annotation_task(
        mode="auto",
        task_key=today,
        name=f"{today} 自动标注任务",
        total_count=len(records),
    )
    count = 0
    for record in records:
        judged = await auto_judge(record, kb_ids)
        await upsert_annotation({
            "task_id": task["task_id"],
            "service_record_id": record["id"],
            "service_id": record["service_id"],
            "user_message_id": record.get("user_message_id", f"legacy_user_{record['id']}"),
            "assistant_message_id": record.get("assistant_message_id", f"legacy_assistant_{record['id']}"),
            "user_id": record["user_id"],
            "user_type": record["user_type"],
            "question": record["question"],
            "answer": record.get("answer", ""),
            "mode": "auto",
            **judged,
            "annotated_by": "system",
        })
        count += 1
    return {"processed": count, "task_id": task["task_id"]}


async def extract_manual_annotations(limit: int = 20) -> dict[str, Any]:
    records = (await list_service_records(limit=limit, offset=0))["items"]
    task_key = datetime.now().strftime("%Y%m%d%H%M%S")
    task = await ensure_annotation_task(
        mode="manual",
        task_key=task_key,
        name=f"{datetime.now().strftime('%Y-%m-%d %H:%M')} 手工标注任务",
        total_count=len(records),
    )
    count = 0
    for record in records:
        await upsert_annotation({
            "task_id": task["task_id"],
            "service_record_id": record["id"],
            "service_id": record["service_id"],
            "user_message_id": record.get("user_message_id", f"legacy_user_{record['id']}"),
            "assistant_message_id": record.get("assistant_message_id", f"legacy_assistant_{record['id']}"),
            "user_id": record["user_id"],
            "user_type": record["user_type"],
            "question": record["question"],
            "answer": record.get("answer", ""),
            "mode": "manual",
            "status": "pending",
            "correct_answer": "",
            "recommended_answer": "",
            "note": "",
            "annotated_by": "",
        })
        count += 1
    return {"extracted": count, "task_id": task["task_id"]}
