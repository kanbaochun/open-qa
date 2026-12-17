from __future__ import annotations

import json
import logging
import re
import csv
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from typing import Any

import httpx
from openai import AsyncOpenAI
from sqlalchemy import desc, select

from app.config import settings
from app.core.llm import create_chat_completion_with_retry
from app.models.annotation import Annotation, AnnotationTask, AutoAnnotationSetting
from app.models.base import async_session
from app.models.consult_page import ConsultPageConfig
from app.services.doc_service import search_chunks_by_bm25, search_chunks_by_embedding
from app.services.service_record_service import list_service_records

logger = logging.getLogger(__name__)

ANNOTATIONS_FILE = Path(__file__).resolve().parents[2] / "data" / "annotations.json"
ANNOTATION_TASKS_FILE = Path(__file__).resolve().parents[2] / "data" / "annotation-tasks.json"
CONSULT_CONFIG_FILE = Path(__file__).resolve().parents[2] / "data" / "consult-page-config.json"
STATUS_VALUES = {"pending", "correct", "error", "ignore", "new"}
ANNOTATION_EXPORT_COLUMNS = [
    ("updated_at", "更新时间"),
    ("status", "标注状态"),
    ("user_id", "用户ID"),
    ("user_type", "用户类型"),
    ("service_id", "服务ID"),
    ("user_message_id", "用户消息ID"),
    ("assistant_message_id", "机器人消息ID"),
    ("question", "咨询内容"),
    ("answer", "回复内容"),
    ("correct_answer", "正确答案"),
    ("recommended_answer", "推荐答案"),
    ("note", "备注"),
    ("annotated_by", "标注人"),
    ("created_at", "创建时间"),
]
AUTO_JUDGE_ALLOWED_DECISIONS = {"correct", "answer_error", "no_knowledge", "unclear_intent"}
AUTO_JUDGE_TOP_K = 5
AUTO_JUDGE_MAX_EVIDENCE_CHARS = 7000
AUTO_SETTING_MODEL_MODES = {"system", "openai_compatible", "anthropic"}
DEFAULT_AUTO_ANNOTATION_PROMPT = """你是知识问答系统的自动化标注智能体。请基于【检索到的知识库证据】判断【当前回答】是否正确。

只能输出 JSON 对象，不要输出 Markdown，不要输出解释性前后缀。

分类规则：
1. correct：用户问题意图明确，知识库证据能支撑当前回答，且当前回答没有关键事实错误。
2. answer_error：知识库证据中存在正确答案，但当前回答遗漏关键条件、答非所问、事实错误或与证据冲突。
3. no_knowledge：知识库证据不足以回答用户问题，或检索结果明显无关，需要补充知识。
4. unclear_intent：用户问题是寒暄、无明确业务意图、上下文缺失导致无法判断，应忽略。

输出 JSON 字段：
{
  "decision": "correct | answer_error | no_knowledge | unclear_intent",
  "reason": "一句话说明判断依据",
  "evidence_ids": ["使用到的证据编号，如 [1]"],
  "correct_answer": "若 answer_error，给出基于证据的正确答案；否则为空",
  "recommended_answer": "若 no_knowledge 或 answer_error 需要推荐回复，可给出；否则为空"
}

【用户问题】
{question}

【当前回答】
{answer}

【检索到的知识库证据】
{evidence}
"""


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


def _annotation_stats(items: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(items)
    correct = sum(1 for item in items if item.get("status") == "correct")
    error = sum(1 for item in items if item.get("status") == "error")
    ignore = sum(1 for item in items if item.get("status") == "ignore")
    pending = sum(1 for item in items if item.get("status") == "pending")
    new = sum(1 for item in items if item.get("status") == "new")
    judged = correct + error
    accuracy = round((correct / judged) * 100, 2) if judged else 0.0
    return {
        "total": total,
        "correct": correct,
        "error": error,
        "ignore": ignore,
        "pending": pending,
        "new": new,
        "accuracy": accuracy,
    }


def _filter_annotations(items: list[dict[str, Any]], status: str = "", keyword: str = "") -> list[dict[str, Any]]:
    filtered = items
    if status:
        filtered = [item for item in filtered if item.get("status") == status]

    if keyword:
        lowered = keyword.lower()
        filtered = [
            item for item in filtered
            if any(
                lowered in str(item.get(field, "")).lower()
                for field in ("user_id", "service_id", "user_message_id", "assistant_message_id", "question", "answer")
            )
        ]
    return filtered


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


def _extract_robot_knowledge_base_map(config: dict[str, Any] | None) -> dict[str, list[int]]:
    if not isinstance(config, dict):
        return {}

    robots = config.get("robots")
    if not isinstance(robots, list):
        robots = [config]

    result: dict[str, list[int]] = {}
    for robot in robots:
        if not isinstance(robot, dict) or robot.get("enabled") is False:
            continue
        robot_id = str(robot.get("id") or "").strip()
        if not robot_id:
            continue
        kb_ids: list[int] = []
        for item in robot.get("knowledgeBaseIds", []):
            try:
                parsed = int(item)
            except (TypeError, ValueError):
                continue
            if parsed > 0 and parsed not in kb_ids:
                kb_ids.append(parsed)
        result[robot_id] = kb_ids
    return result


async def _get_robot_knowledge_base_map() -> dict[str, list[int]]:
    try:
        async with async_session() as session:
            result = await session.execute(
                select(ConsultPageConfig).where(ConsultPageConfig.key == "default")
            )
            item = result.scalar_one_or_none()
            kb_map = _extract_robot_knowledge_base_map(item.config if item else None)
            if kb_map:
                return kb_map
    except Exception:
        logger.warning("Database unavailable for consult config, using file fallback")

    return _extract_robot_knowledge_base_map(_load_file_consult_config())


def _get_record_knowledge_base_ids(record: dict[str, Any], kb_map: dict[str, list[int]], setting: AutoAnnotationSetting) -> list[int]:
    robot_id = (setting.robot_id or "").strip() or str(record.get("robot_id") or "").strip()
    if not robot_id:
        return []
    return kb_map.get(robot_id, [])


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


def _setting_to_dict(item: AutoAnnotationSetting) -> dict[str, Any]:
    return {
        "id": item.id,
        "enabled": item.enabled,
        "running": item.running,
        "schedule_time": item.schedule_time,
        "limit": item.limit,
        "recent_hours": item.recent_hours,
        "robot_id": item.robot_id,
        "user_type": item.user_type,
        "model_mode": item.model_mode,
        "model_name": item.model_name,
        "api_base_url": item.api_base_url,
        "api_key_set": bool(item.api_key),
        "prompt": item.prompt or DEFAULT_AUTO_ANNOTATION_PROMPT,
        "last_run_at": item.last_run_at.isoformat() if item.last_run_at else "",
        "last_task_id": item.last_task_id,
        "last_result": item.last_result or {},
        "created_at": item.created_at.isoformat() if item.created_at else "",
        "updated_at": item.updated_at.isoformat() if item.updated_at else "",
    }


async def _ensure_auto_annotation_setting(session) -> AutoAnnotationSetting:
    result = await session.execute(select(AutoAnnotationSetting).order_by(AutoAnnotationSetting.id).limit(1))
    item = result.scalar_one_or_none()
    if item:
        if not item.prompt:
            item.prompt = DEFAULT_AUTO_ANNOTATION_PROMPT
        return item
    item = AutoAnnotationSetting(prompt=DEFAULT_AUTO_ANNOTATION_PROMPT)
    session.add(item)
    await session.flush()
    return item


def _clean_schedule_time(value: str) -> str:
    value = str(value or "").strip()
    if not re.match(r"^\d{2}:\d{2}$", value):
        return "02:00"
    hour, minute = [int(part) for part in value.split(":")]
    if hour > 23 or minute > 59:
        return "02:00"
    return value


def _clean_positive_int(value: Any, default: int, min_value: int, max_value: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(min_value, min(parsed, max_value))


async def get_auto_annotation_setting() -> dict[str, Any]:
    async with async_session() as session:
        item = await _ensure_auto_annotation_setting(session)
        await session.commit()
        await session.refresh(item)
        return _setting_to_dict(item)


async def update_auto_annotation_setting(payload: dict[str, Any]) -> dict[str, Any]:
    async with async_session() as session:
        item = await _ensure_auto_annotation_setting(session)
        item.schedule_time = _clean_schedule_time(payload.get("schedule_time", item.schedule_time))
        item.limit = _clean_positive_int(payload.get("limit", item.limit), 200, 1, 200)
        item.recent_hours = _clean_positive_int(payload.get("recent_hours", item.recent_hours), 24, 0, 24 * 30)
        item.robot_id = str(payload.get("robot_id", item.robot_id) or "").strip()[:120]
        item.user_type = str(payload.get("user_type", item.user_type) or "").strip()[:30]
        model_mode = str(payload.get("model_mode", item.model_mode) or "system").strip()
        item.model_mode = model_mode if model_mode in AUTO_SETTING_MODEL_MODES else "system"
        item.model_name = str(payload.get("model_name", item.model_name) or "").strip()[:120]
        item.api_base_url = str(payload.get("api_base_url", item.api_base_url) or "").strip()[:500]
        api_key = str(payload.get("api_key") or "").strip()
        if api_key:
            item.api_key = api_key
        prompt = str(payload.get("prompt") or "").strip()
        item.prompt = prompt or DEFAULT_AUTO_ANNOTATION_PROMPT
        await session.commit()
        await session.refresh(item)
        return _setting_to_dict(item)


async def start_auto_annotation() -> dict[str, Any]:
    async with async_session() as session:
        item = await _ensure_auto_annotation_setting(session)
        item.enabled = True
        await session.commit()
        await session.refresh(item)
        return _setting_to_dict(item)


async def stop_auto_annotation() -> dict[str, Any]:
    async with async_session() as session:
        item = await _ensure_auto_annotation_setting(session)
        item.enabled = False
        item.running = False
        await session.commit()
        await session.refresh(item)
        return _setting_to_dict(item)


async def _is_auto_annotation_enabled() -> bool:
    async with async_session() as session:
        item = await _ensure_auto_annotation_setting(session)
        return bool(item.enabled)


def _format_prompt(template: str, question: str, answer: str, evidence_text: str) -> str:
    template = (template or DEFAULT_AUTO_ANNOTATION_PROMPT).strip()
    replacements = {
        "{question}": question,
        "{answer}": answer,
        "{evidence}": evidence_text,
    }
    prompt = template
    for key, value in replacements.items():
        prompt = prompt.replace(key, value)
    if "{question}" not in template and "{answer}" not in template and "{evidence}" not in template:
        prompt = f"""{prompt}

【用户问题】
{question}

【当前回答】
{answer}

【检索到的知识库证据】
{evidence_text}
"""
    return prompt


async def _call_auto_annotation_model(setting: AutoAnnotationSetting, prompt: str) -> str:
    messages = [
        {"role": "system", "content": "你是严谨的自动化标注智能体，只输出合法 JSON。"},
        {"role": "user", "content": prompt},
    ]
    model = (setting.model_name or settings.LLM_TEXT_MODEL or settings.LLM_MODEL).strip()
    if setting.model_mode == "anthropic":
        base_url = (setting.api_base_url or "https://api.anthropic.com").strip().rstrip("/")
        url = base_url if base_url.endswith("/v1/messages") else f"{base_url}/v1/messages"
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            response = await client.post(
                url,
                headers={
                    "x-api-key": (setting.api_key or settings.LLM_TEXT_API_KEY or settings.LLM_API_KEY).strip(),
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": 1200,
                    "system": messages[0]["content"],
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            response.raise_for_status()
            data = response.json()
            content = data.get("content")
            if isinstance(content, list):
                return "".join(str(item.get("text") or "") for item in content if isinstance(item, dict))
            return str(content or "")
    if setting.model_mode == "openai_compatible":
        client = AsyncOpenAI(
            api_key=(setting.api_key or settings.LLM_TEXT_API_KEY or settings.LLM_API_KEY).strip(),
            base_url=(setting.api_base_url or settings.LLM_TEXT_BASE_URL or settings.LLM_BASE_URL).strip(),
        )
        response = await client.chat.completions.create(
            model=model,
            messages=messages,
            stream=False,
            extra_body={"enable_thinking": False},
        )
    else:
        response = await create_chat_completion_with_retry(model=model, messages=messages, stream=False)
    return response.choices[0].message.content or ""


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


async def auto_judge(
    record: dict[str, Any],
    kb_ids: list[int] | None = None,
    setting: AutoAnnotationSetting | None = None,
) -> dict[str, str]:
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

    evidence_text = _format_evidence(evidence)
    prompt = _format_prompt(
        setting.prompt if setting else DEFAULT_AUTO_ANNOTATION_PROMPT,
        question,
        answer,
        evidence_text,
    )

    try:
        response = await _call_auto_annotation_model(setting, prompt) if setting else await _call_auto_annotation_model(
            AutoAnnotationSetting(prompt=DEFAULT_AUTO_ANNOTATION_PROMPT),
            prompt,
        )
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

    stats = _annotation_stats(items)
    items = _filter_annotations(items, status=status, keyword=keyword)
    items.sort(key=lambda item: (item.get("updated_at", ""), item.get("id", 0)), reverse=True)
    return {"items": items[offset: offset + limit], "total": len(items), "stats": stats}


async def export_annotations_csv(
    mode: str,
    task_id: str,
    status: str = "",
    keyword: str = "",
) -> str:
    result = await list_annotations(
        mode=mode,
        task_id=task_id,
        status=status,
        keyword=keyword,
        limit=200,
        offset=0,
    )
    total = int(result.get("total") or 0)
    first_items = result.get("items") if isinstance(result, dict) else []
    rows: list[dict[str, Any]] = list(first_items) if isinstance(first_items, list) else []
    while len(rows) < total:
        page = await list_annotations(
            mode=mode,
            task_id=task_id,
            status=status,
            keyword=keyword,
            limit=200,
            offset=len(rows),
        )
        page_items = page.get("items") if isinstance(page, dict) else []
        if not isinstance(page_items, list) or not page_items:
            break
        rows.extend(page_items)

    output = StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow([label for _key, label in ANNOTATION_EXPORT_COLUMNS])
    for item in rows:
        writer.writerow([item.get(key, "") for key, _label in ANNOTATION_EXPORT_COLUMNS])
    return output.getvalue()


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


def _parse_record_datetime(value: str) -> datetime | None:
    value = str(value or "").strip()
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _filter_auto_annotation_records(records: list[dict[str, Any]], setting: AutoAnnotationSetting) -> list[dict[str, Any]]:
    filtered = records
    if setting.robot_id:
        filtered = [record for record in filtered if str(record.get("robot_id") or "") == setting.robot_id]
    if setting.recent_hours > 0:
        kept: list[dict[str, Any]] = []
        for record in filtered:
            created_at = _parse_record_datetime(str(record.get("created_at") or ""))
            if not created_at:
                kept.append(record)
                continue
            now = datetime.now(created_at.tzinfo) if created_at.tzinfo else datetime.now()
            if created_at >= now - timedelta(hours=setting.recent_hours):
                kept.append(record)
        filtered = kept
    return filtered[: setting.limit]


async def _set_auto_annotation_running(running: bool, result: dict[str, Any] | None = None) -> None:
    async with async_session() as session:
        item = await _ensure_auto_annotation_setting(session)
        item.running = running
        if result is not None:
            item.last_run_at = datetime.now()
            item.last_task_id = str(result.get("task_id") or "")
            item.last_result = result
        await session.commit()


async def _load_auto_annotation_setting() -> AutoAnnotationSetting:
    async with async_session() as session:
        item = await _ensure_auto_annotation_setting(session)
        await session.commit()
        await session.refresh(item)
        return item


async def run_auto_annotation(limit: int | None = None, respect_enabled: bool = False) -> dict[str, Any]:
    setting = await _load_auto_annotation_setting()
    if setting.running:
        return {
            "processed": 0,
            "task_id": setting.last_task_id,
            "skipped": True,
            "message": "自动标注任务正在执行中",
        }

    run_limit = _clean_positive_int(limit or setting.limit, setting.limit, 1, 200)
    await _set_auto_annotation_running(True)
    task: dict[str, Any] | None = None
    count = 0
    skipped_no_kb = 0
    try:
        records = (await list_service_records(
            user_type=setting.user_type,
            limit=run_limit,
            offset=0,
        ))["items"]
        records = _filter_auto_annotation_records(records, setting)
        kb_map = await _get_robot_knowledge_base_map()
        task_key = datetime.now().strftime("%Y%m%d%H%M%S")
        task = await ensure_annotation_task(
            mode="auto",
            task_key=task_key,
            name=f"{datetime.now().strftime('%Y-%m-%d %H:%M')} 自动标注任务",
            total_count=len(records),
            status="running",
        )
        for record in records:
            if respect_enabled and not await _is_auto_annotation_enabled():
                break
            kb_ids = _get_record_knowledge_base_ids(record, kb_map, setting)
            if not kb_ids:
                skipped_no_kb += 1
            judged = await auto_judge(record, kb_ids, setting)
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

        enabled = await _is_auto_annotation_enabled()
        status = "done" if enabled or not respect_enabled else "pending"
        task = await ensure_annotation_task(
            mode="auto",
            task_key=task["task_key"],
            name=task["name"],
            total_count=count,
            status=status,
        )
        result = {"processed": count, "task_id": task["task_id"], "skipped_no_kb": skipped_no_kb}
        await _set_auto_annotation_running(False, result)
        return result
    except Exception:
        logger.exception("Auto annotation run failed")
        if task:
            await ensure_annotation_task(
                mode="auto",
                task_key=task["task_key"],
                name=task["name"],
                total_count=count,
                status="failed",
            )
        result = {"processed": count, "task_id": task["task_id"] if task else "", "failed": True}
        await _set_auto_annotation_running(False, result)
        raise


async def run_scheduled_auto_annotation_if_due() -> dict[str, Any] | None:
    setting = await _load_auto_annotation_setting()
    if not setting.enabled or setting.running:
        return None

    now = datetime.now()
    schedule_time = _clean_schedule_time(setting.schedule_time)
    hour, minute = [int(part) for part in schedule_time.split(":")]
    should_run_today = now.hour == hour and now.minute == minute
    if not should_run_today:
        return None
    if setting.last_run_at:
        last_run = setting.last_run_at
        if last_run.tzinfo:
            last_run = last_run.astimezone(now.astimezone().tzinfo).replace(tzinfo=None)
        if last_run.date() == now.date():
            return None
    return await run_auto_annotation(setting.limit, respect_enabled=True)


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
