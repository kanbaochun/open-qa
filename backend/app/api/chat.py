import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from starlette.responses import StreamingResponse
from app.core.agent import stream_agent_response
from app.core.security import get_current_user
from app.models.base import async_session
from app.models.knowledge import KnowledgeBase
from app.core.tools import get_rewrite_prompt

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
    content = str(body.get("content", "")).strip()
    knowledge_base_ids = _parse_int_list(body.get("knowledge_base_ids"), "knowledge_base_ids")
    chat_history = _parse_history(body.get("history"))

    # get_rewrite_prompt(chat_history)
    if not content:
        raise HTTPException(status_code=400, detail="Content is required")

    await _ensure_knowledge_bases(knowledge_base_ids)

    async def event_stream():
        try:
            # messages = [*chat_history, {"role": "user", "content": content}]
            rewrite_query = get_rewrite_prompt(chat_history=chat_history, cur_question=content)
            messages = [{"role": "user", "content": rewrite_query}]
            async for event_type, data in stream_agent_response(
                messages,
                knowledge_base_ids=knowledge_base_ids,
            ):
                yield _sse_event(event_type, data)
        except Exception as e:
            logger.exception("Chat stream error")
            yield _sse_event("error", {"message": str(e)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
