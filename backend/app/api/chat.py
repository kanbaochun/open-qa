import json
import logging
import re
import time
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import ProgrammingError
from starlette.responses import StreamingResponse
from app.config import settings
from app.core.agent import stream_agent_response
from app.core.hindsight_memory import build_memory_bank_id
from app.core.security import get_current_user, get_optional_current_user
from app.api.consult_page import (
    ensure_public_robot_enabled,
    get_robot_model_config,
    get_robot_prompt_config,
    get_robot_sensitive_word_config,
)
from app.models.base import async_session
from app.models.chat import ConsultationMetric
from app.models.knowledge import KnowledgeBase
from app.services.service_record_service import create_service_record
from app.services.hindsight_memory_service import enqueue_turn_memory
from app.services.sensitive_word_service import find_sensitive_word

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

MAX_IMAGE_COUNT = 5
MAX_IMAGE_DATA_URL_LENGTH = 12 * 1024 * 1024
IMAGE_DATA_URL_RE = re.compile(
    r"^data:image/(png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=\r\n]+$",
    re.IGNORECASE,
)


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _sse_data(data: dict | str) -> str:
    if isinstance(data, str):
        payload = data
    else:
        payload = json.dumps(data, ensure_ascii=False)
    return f"data: {payload}\n\n"


def _is_missing_table_error(exc: Exception, table_name: str) -> bool:
    if not isinstance(exc, ProgrammingError):
        return False
    error_text = str(exc)
    return table_name in error_text and "UndefinedTableError" in error_text


def _parse_int_list(value, field_name: str) -> list[int]:
    if value in (None, ""):
        return []
    raw_items = value if isinstance(value, list) else [value]
    ids: list[int] = []
    for item in raw_items:
        try:
            parsed = int(item)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"{field_name} 必须是数字数组") from exc
        if parsed not in ids:
            ids.append(parsed)
    return ids


def _parse_history(value) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []

    history: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            continue
        if content.strip():
            history.append({"role": role, "content": content})
    return history


def _parse_image_inputs(value) -> list[dict[str, str]]:
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise HTTPException(status_code=400, detail="images 必须是数组")
    if len(value) > MAX_IMAGE_COUNT:
        raise HTTPException(status_code=400, detail=f"最多只能上传 {MAX_IMAGE_COUNT} 张图片")

    images: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        data_url = str(item.get("data_url") or item.get("dataUrl") or "").strip()
        if not data_url:
            continue
        if len(data_url) > MAX_IMAGE_DATA_URL_LENGTH or not IMAGE_DATA_URL_RE.match(data_url):
            raise HTTPException(status_code=400, detail="图片格式不支持，仅支持 png、jpg、jpeg、webp、gif")
        images.append({"data_url": data_url})
    return images


def _build_user_message(content: str, images: list[dict[str, str]]) -> dict[str, Any]:
    if not images:
        return {"role": "user", "content": content}

    blocks: list[dict[str, Any]] = []
    if content:
        blocks.append({"type": "text", "text": content})
    for image in images:
        blocks.append({"type": "image_url", "image_url": {"url": image["data_url"]}})
    return {"role": "user", "content": blocks}


def _ensure_multimodal_allowed(images: list[dict[str, str]], model_config: dict[str, Any]) -> None:
    if not images:
        return
    if str(model_config.get("modelType") or "").lower() != "multimodal":
        raise HTTPException(status_code=400, detail="当前机器人未配置多模态模型，不能发送图片")
    if not str(model_config.get("model") or "").strip():
        raise HTTPException(status_code=400, detail="当前机器人未配置多模态模型，不能发送图片")


async def _sensitive_block_reply(content: str, robot_id: str | None) -> str | None:
    config = await get_robot_sensitive_word_config(robot_id or None)
    if not config.get("enabled"):
        return None
    word_set_ids = config.get("wordSetIds") or []
    if not word_set_ids:
        return None
    matched_word = await find_sensitive_word(content, word_set_ids)
    if not matched_word:
        return None
    return str(config.get("replyText") or "很抱歉，您的问题包含暂不支持处理的内容。请调整表述后重新提问。")


async def _ensure_knowledge_bases(knowledge_base_ids: list[int]) -> None:
    async with async_session() as session:
        for knowledge_base_id in knowledge_base_ids:
            kb = await session.get(KnowledgeBase, knowledge_base_id)
            if not kb:
                raise HTTPException(status_code=404, detail="知识库不存在")


@router.post("/stream")
async def stream_chat_endpoint(body: dict, user: dict = Depends(get_current_user)):
    return await _stream_chat(body, authenticated_user=user)


@router.post("/public-stream")
async def public_stream_chat_endpoint(
    body: dict,
    user: dict[str, Any] | None = Depends(get_optional_current_user),
):
    return await _stream_chat(body, authenticated_user=user)


@router.post("/direct-stream")
async def direct_stream_chat_endpoint(body: dict, user: dict = Depends(get_current_user)):
    return await _stream_direct_chat(body, source="admin", authenticated_user=user)


@router.post("/public-direct-stream")
async def public_direct_stream_chat_endpoint(
    body: dict,
    user: dict[str, Any] | None = Depends(get_optional_current_user),
):
    return await _stream_direct_chat(body, source="consult", authenticated_user=user)


def _resolve_memory_identity(
    *,
    authenticated_user: dict[str, Any] | None,
    request_source: str,
    requested_user_id: str,
    requested_user_type: str,
) -> tuple[str, str] | None:
    if authenticated_user:
        user_id = str(authenticated_user.get("id") or "").strip()
        return (f"account:{user_id}", "formal") if user_id else None
    if request_source != "consult" or not settings.HINDSIGHT_PUBLIC_LONG_TERM_ENABLED:
        return None
    if requested_user_type == "guest" and not settings.HINDSIGHT_PERSIST_GUESTS:
        return None
    return (f"public:{requested_user_id}", requested_user_type) if requested_user_id else None


async def _stream_direct_chat(
    body: dict,
    source: str,
    authenticated_user: dict[str, Any] | None = None,
):
    content = str(body.get("content", "")).strip()
    images = _parse_image_inputs(body.get("images"))
    chat_history = _parse_history(body.get("history"))
    request_source = str(body.get("source") or source).strip()[:50] or source
    service_id = str(body.get("service_id") or "").strip()[:80]
    user_message_id = str(body.get("user_message_id") or "").strip()[:120]
    user_id = str(body.get("user_id") or "").strip()[:120]
    user_type = str(body.get("user_type") or "guest").strip()[:30] or "guest"
    if authenticated_user:
        user_id = str(authenticated_user.get("id") or "").strip()[:120]
        user_type = "formal"
    assistant_message_id = str(body.get("assistant_message_id") or f"msg_assistant_{uuid4().hex}").strip()[:120]
    robot_id = str(body.get("robot_id") or "").strip()[:120]
    robot_name = str(body.get("robot_name") or "").strip()[:120]
    memory_identity = _resolve_memory_identity(
        authenticated_user=authenticated_user,
        request_source=request_source,
        requested_user_id=user_id,
        requested_user_type=user_type,
    )
    memory_bank_id = build_memory_bank_id(robot_id or "default", memory_identity[0]) if memory_identity else None

    if not content and not images:
        raise HTTPException(status_code=400, detail="Content is required")

    if request_source == "consult":
        await ensure_public_robot_enabled(robot_id or None)
    prompts = await get_robot_prompt_config(robot_id or None)
    model_config = await get_robot_model_config(robot_id or None, "multimodal" if images else "text")
    _ensure_multimodal_allowed(images, model_config)
    blocked_reply = await _sensitive_block_reply(content, robot_id)

    async def save_metric(
        answer: str | None,
        response_ms: int | None,
        status: str,
        error_message: str | None = None,
    ) -> None:
        try:
            async with async_session() as session:
                session.add(
                    ConsultationMetric(
                        source=request_source,
                        robot_id=robot_id,
                        robot_name=robot_name,
                        question=content or "[图片]",
                        answer=answer,
                        response_ms=response_ms,
                        status=status,
                        error_message=error_message,
                        knowledge_base_ids=[],
                    )
                )
                await session.commit()
        except Exception as exc:
            if _is_missing_table_error(exc, "consultation_metrics"):
                logger.warning("Skip saving direct chat metric: consultation_metrics table does not exist")
                return
            logger.exception("Failed to save direct chat metric")

    async def save_service_record(answer: str | None) -> None:
        if request_source != "consult":
            return
        if not service_id or not user_id:
            return
        try:
            await create_service_record(
                service_id=service_id,
                user_message_id=user_message_id,
                assistant_message_id=assistant_message_id,
                robot_id=robot_id,
                robot_name=robot_name,
                user_id=user_id,
                user_type=user_type,
                question=content or "[图片]",
                answer=answer or "",
            )
        except Exception:
            logger.exception("Failed to save direct chat service record")

    async def event_stream():
        started_at = time.perf_counter()
        answer = ""
        status = "success"
        error_message = None
        try:
            if blocked_reply:
                answer = blocked_reply
                yield _sse_data({"content": blocked_reply})
                yield _sse_data("[DONE]")
            else:
                messages = [*chat_history, _build_user_message(content, images)]
                async for event_type, data in stream_agent_response(
                    messages,
                    knowledge_base_ids=[],
                    system_prompt=prompts.get("answer"),
                    model_config=model_config,
                    memory_bank_id=memory_bank_id,
                ):
                    if event_type == "token":
                        chunk = str(data.get("content", ""))
                        answer += chunk
                        yield _sse_data({"content": chunk})
                    elif event_type == "done":
                        answer = str(data.get("content") or answer)
                    elif event_type == "error":
                        status = "error"
                        error_message = str(data.get("message", "服务暂时不可用"))
                        yield _sse_data({"error": error_message, "message": error_message})
                if not error_message:
                    yield _sse_data("[DONE]")
        except Exception as e:
            logger.exception("Direct chat stream error")
            status = "error"
            error_message = str(e)
            yield _sse_data({"error": str(e), "message": str(e)})
        finally:
            response_ms = int((time.perf_counter() - started_at) * 1000)
            await save_metric(
                answer=answer or None,
                response_ms=response_ms,
                status=status,
                error_message=error_message,
            )
            await save_service_record(answer or error_message)
            if status == "success" and not blocked_reply and answer:
                await enqueue_turn_memory(
                    bank_id=memory_bank_id,
                    service_id=service_id,
                    user_message_id=user_message_id,
                    assistant_message_id=assistant_message_id,
                    robot_id=robot_id or "default",
                    user_id=memory_identity[0] if memory_identity else "",
                    user_type=memory_identity[1] if memory_identity else user_type,
                    question=content or "[图片]",
                    answer=answer,
                )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


async def _stream_chat(body: dict, authenticated_user: dict[str, Any] | None = None):
    content = str(body.get("content", "")).strip()
    images = _parse_image_inputs(body.get("images"))
    knowledge_base_ids = _parse_int_list(body.get("knowledge_base_ids"), "knowledge_base_ids")
    chat_history = _parse_history(body.get("history"))
    source = str(body.get("source") or "consult").strip()[:50] or "consult"
    service_id = str(body.get("service_id") or "").strip()[:80]
    user_message_id = str(body.get("user_message_id") or "").strip()[:120]
    user_id = str(body.get("user_id") or "").strip()[:120]
    user_type = str(body.get("user_type") or "guest").strip()[:30] or "guest"
    if authenticated_user:
        user_id = str(authenticated_user.get("id") or "").strip()[:120]
        user_type = "formal"
    assistant_message_id = str(body.get("assistant_message_id") or f"msg_assistant_{uuid4().hex}").strip()[:120]
    robot_id = str(body.get("robot_id") or "").strip()[:120]
    robot_name = str(body.get("robot_name") or "").strip()[:120]
    memory_identity = _resolve_memory_identity(
        authenticated_user=authenticated_user,
        request_source=source,
        requested_user_id=user_id,
        requested_user_type=user_type,
    )
    memory_bank_id = build_memory_bank_id(robot_id or "default", memory_identity[0]) if memory_identity else None

    if not content and not images:
        raise HTTPException(status_code=400, detail="Content is required")

    if source == "consult":
        await ensure_public_robot_enabled(robot_id or None)
    await _ensure_knowledge_bases(knowledge_base_ids)
    prompts = await get_robot_prompt_config(robot_id or None)
    model_config = await get_robot_model_config(robot_id or None, "multimodal" if images else "text")
    _ensure_multimodal_allowed(images, model_config)
    blocked_reply = await _sensitive_block_reply(content, robot_id)

    async def save_metric(
        answer: str | None,
        response_ms: int | None,
        status: str,
        error_message: str | None = None,
    ) -> None:
        try:
            async with async_session() as session:
                session.add(
                    ConsultationMetric(
                        source=source,
                        robot_id=robot_id,
                        robot_name=robot_name,
                        question=content or "[图片]",
                        answer=answer,
                        response_ms=response_ms,
                        status=status,
                        error_message=error_message,
                        knowledge_base_ids=knowledge_base_ids,
                    )
                )
                await session.commit()
        except Exception as exc:
            if _is_missing_table_error(exc, "consultation_metrics"):
                logger.warning("Skip saving consultation metric: consultation_metrics table does not exist")
                return
            logger.exception("Failed to save consultation metric")

    async def save_service_record(answer: str | None) -> None:
        if source != "consult":
            return
        if not service_id or not user_id:
            return
        try:
            await create_service_record(
                service_id=service_id,
                user_message_id=user_message_id,
                assistant_message_id=assistant_message_id,
                robot_id=robot_id,
                robot_name=robot_name,
                user_id=user_id,
                user_type=user_type,
                question=content or "[图片]",
                answer=answer or "",
            )
        except Exception:
            logger.exception("Failed to save service record")

    async def event_stream():
        started_at = time.perf_counter()
        answer = ""
        status = "success"
        error_message = None
        try:
            if blocked_reply:
                answer = blocked_reply
                yield _sse_event("token", {"content": blocked_reply})
                yield _sse_event("done", {"content": blocked_reply})
            else:
                messages = [*chat_history, _build_user_message(content, images)]
                async for event_type, data in stream_agent_response(
                    messages,
                    knowledge_base_ids=knowledge_base_ids,
                    system_prompt=prompts.get("answer"),
                    model_config=model_config,
                    memory_bank_id=memory_bank_id,
                ):
                    if event_type == "token":
                        answer += str(data.get("content", ""))
                    elif event_type == "done":
                        answer = str(data.get("content") or answer)
                    elif event_type == "error":
                        status = "error"
                        error_message = str(data.get("message", "服务暂时不可用"))
                    yield _sse_event(event_type, data)
        except Exception as e:
            logger.exception("Chat stream error")
            status = "error"
            error_message = str(e)
            yield _sse_event("error", {"message": str(e)})
        finally:
            response_ms = int((time.perf_counter() - started_at) * 1000)
            await save_metric(
                answer=answer or None,
                response_ms=response_ms,
                status=status,
                error_message=error_message,
            )
            await save_service_record(answer or error_message)
            if status == "success" and not blocked_reply and answer:
                await enqueue_turn_memory(
                    bank_id=memory_bank_id,
                    service_id=service_id,
                    user_message_id=user_message_id,
                    assistant_message_id=assistant_message_id,
                    robot_id=robot_id or "default",
                    user_id=memory_identity[0] if memory_identity else "",
                    user_type=memory_identity[1] if memory_identity else user_type,
                    question=content or "[图片]",
                    answer=answer,
                )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
