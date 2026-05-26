import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from starlette.responses import StreamingResponse

from app.core.agent import stream_agent_response
from app.core.llm import chat
from app.core.security import get_current_user
from app.schemas.chat import (
    ConversationListResponse,
    ConversationResponse,
    MessageCreate,
)
from app.services import chat_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _sse_event(event: str, data: dict) -> str:
    """Format a Server-Sent Events chunk with JSON data."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/conversations", response_model=ConversationResponse)
async def create_conversation(
    body: dict, user: dict = Depends(get_current_user)
):
    title = body.get("title", "New Chat")
    return await chat_service.create_conversation(title)


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    limit: int = 50, offset: int = 0, user: dict = Depends(get_current_user)
):
    return await chat_service.list_conversations(limit, offset)


@router.get("/conversations/{conv_id}", response_model=ConversationResponse)
async def get_conversation(
    conv_id: int, user: dict = Depends(get_current_user)
):
    conv = await chat_service.get_conversation(conv_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = await chat_service.get_messages(conv_id)
    conv.messages = messages
    return conv


@router.delete("/conversations/{conv_id}")
async def delete_conversation(
    conv_id: int, user: dict = Depends(get_current_user)
):
    deleted = await chat_service.delete_conversation(conv_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"detail": "deleted"}


@router.patch("/conversations/{conv_id}")
async def update_conversation_title(
    conv_id: int, body: dict, user: dict = Depends(get_current_user)
):
    title = body.get("title", "")
    conv = await chat_service.update_conversation_title(conv_id, title)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@router.get("/conversations/{conv_id}/messages")
async def get_messages(
    conv_id: int, user: dict = Depends(get_current_user)
):
    return await chat_service.get_messages(conv_id)


@router.post("/stream")
async def stream_chat_endpoint(
    body: dict, user: dict = Depends(get_current_user)
):
    """Unified streaming endpoint using DeepAgent with tool calling.

    Accepts SSE via the agent, which can invoke knowledge search tools
    automatically when needed.
    """
    content = body.get("content", "")
    conversation_id = body.get("conversation_id")

    if not content.strip():
        raise HTTPException(status_code=400, detail="Content is required")

    if not conversation_id:
        conv = await chat_service.create_conversation("New Chat")
        conversation_id = conv.id

    await chat_service.add_message(
        MessageCreate(content=content, conversation_id=conversation_id, role="user")
    )

    history = await chat_service.get_messages(conversation_id)
    messages = [
        {"role": m.role, "content": m.content}
        for m in history
        if m.role in ("user", "assistant")
    ]

    async def event_stream():
        full_response = ""
        full_thinking = ""
        collected_tool_calls = []
        try:
            async for event_type, data in stream_agent_response(messages):
                if event_type == "token":
                    full_response += data.get("content", "")
                elif event_type == "thinking":
                    full_thinking += data.get("content", "")
                elif event_type == "tool_result":
                    collected_tool_calls.append(data)
                yield _sse_event(event_type, data)
        except Exception as e:
            logger.exception("Agent stream error")
            yield _sse_event("error", {"message": str(e)})

        # Always save the assistant response — even partial ones
        if full_response:
            await chat_service.add_message(
                MessageCreate(
                    content=full_response,
                    conversation_id=conversation_id,
                    role="assistant",
                    thinking=full_thinking or None,
                    tool_calls=collected_tool_calls or None,
                )
            )

        # Auto-title new conversations from first user message
        msgs = await chat_service.get_messages(conversation_id)
        if len(msgs) <= 2:
            try:
                title_msg = [
                    {"role": "system", "content": "Summarize the user message into a short title (max 20 chars). Reply with only the title, no quotes."},
                    {"role": "user", "content": content},
                ]
                title = (await chat(title_msg)).strip()[:50]
                await chat_service.update_conversation_title(conversation_id, title)
            except Exception:
                pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/rag")
async def stream_rag_endpoint(
    body: dict, user: dict = Depends(get_current_user)
):
    """RAG endpoint — uses the same agent under the hood."""
    return await stream_chat_endpoint(body, user)