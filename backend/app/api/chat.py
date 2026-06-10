import asyncio
import json
import logging
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from starlette.responses import StreamingResponse
from app.config import settings
from app.core.agent import stream_agent_response
from app.core.security import get_current_user
from app.models.base import async_session
from app.models.chat import ConsultationMetric
from app.models.knowledge import KnowledgeBase
from app.core.tools import get_rewrite_prompt
from app.services.service_record_service import create_service_record

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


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


async def _ensure_knowledge_bases(knowledge_base_ids: list[int]) -> None:
    async with async_session() as session:
        for knowledge_base_id in knowledge_base_ids:
            kb = await session.get(KnowledgeBase, knowledge_base_id)
            if not kb:
                raise HTTPException(status_code=404, detail="知识库不存在")


@router.post("/stream")
async def stream_chat_endpoint(body: dict, user: dict = Depends(get_current_user)):
    return await _stream_chat(body)


@router.post("/public-stream")
async def public_stream_chat_endpoint(body: dict):
    return await _stream_chat(body)


async def _stream_chat(body: dict):
    content = str(body.get("content", "")).strip()
    knowledge_base_ids = _parse_int_list(body.get("knowledge_base_ids"), "knowledge_base_ids")
    chat_history = _parse_history(body.get("history"))
    source = str(body.get("source") or "consult").strip()[:50] or "consult"
    service_id = str(body.get("service_id") or "").strip()[:80]
    user_message_id = str(body.get("user_message_id") or "").strip()[:120]
    user_id = str(body.get("user_id") or "").strip()[:120]
    user_type = str(body.get("user_type") or "guest").strip()[:30] or "guest"
    assistant_message_id = str(body.get("assistant_message_id") or f"msg_assistant_{uuid4().hex}").strip()[:120]

    # get_rewrite_prompt(chat_history)
    if not content:
        raise HTTPException(status_code=400, detail="Content is required")

    await _ensure_knowledge_bases(knowledge_base_ids)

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
                        question=content,
                        answer=answer,
                        response_ms=response_ms,
                        status=status,
                        error_message=error_message,
                        knowledge_base_ids=knowledge_base_ids,
                    )
                )
                await session.commit()
        except Exception:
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
                user_id=user_id,
                user_type=user_type,
                question=content,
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
            # messages = [*chat_history, {"role": "user", "content": content}]
            try:
                rewrite_query = await asyncio.wait_for(
                    asyncio.to_thread(
                        get_rewrite_prompt,
                        chat_history=chat_history,
                        cur_question=content,
                    ),
                    timeout=settings.LLM_REWRITE_TIMEOUT_SECONDS,
                )
            except Exception:
                logger.exception("Question rewrite failed, using original question")
                rewrite_query = content
            messages = [{"role": "user", "content": rewrite_query}]
            async for event_type, data in stream_agent_response(
                messages,
                knowledge_base_ids=knowledge_base_ids,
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

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
