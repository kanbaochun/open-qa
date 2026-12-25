from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessageChunk
from starlette.requests import Request

from app.api import chat
from app.core import agent
from app.core.security import get_optional_current_user


async def test_optional_auth_keeps_public_request_anonymous_without_token():
    request = Request({"type": "http", "query_string": b"", "headers": []})
    assert await get_optional_current_user(request, None) is None


@pytest.mark.parametrize("knowledge_base_ids", [[], [7]])
async def test_chat_passes_session_history_and_saves_answer(monkeypatch, knowledge_base_ids):
    history = [
        {"role": role, "content": f"{role}-{i}"}
        for i in range(8)
        for role in ("user", "assistant")
    ]
    body = {
        "content": "继续",
        "history": history,
        "knowledge_base_ids": knowledge_base_ids,
        "service_id": "session",
        "user_id": "untrusted",
    }
    for name, value in [
        ("ensure_public_robot_enabled", None),
        ("_ensure_knowledge_bases", None),
        ("get_robot_prompt_config", {"answer": "回答问题"}),
        ("get_robot_model_config", {}),
        ("_sensitive_block_reply", None),
        ("create_service_record", None),
    ]:
        monkeypatch.setattr(chat, name, AsyncMock(return_value=value))
    session = MagicMock()
    session.commit = AsyncMock()
    session_factory = MagicMock()
    session_factory.return_value.__aenter__.return_value = session
    monkeypatch.setattr(chat, "async_session", session_factory)
    monkeypatch.setattr(agent, "build_enabled_agent_skill_files", AsyncMock(return_value={}))

    async def stream(state, stream_mode):
        assert state["messages"] == [*history, {"role": "user", "content": "继续"}]
        yield "messages", (AIMessageChunk(content="ok"), {"langgraph_node": "model"})

    create_agent = MagicMock()
    create_agent.return_value.astream = stream
    monkeypatch.setattr(agent, "create_agent", create_agent)
    endpoint = chat.public_stream_chat_endpoint if knowledge_base_ids else chat.public_direct_stream_chat_endpoint
    response = await endpoint(body, user={"id": 42})
    chunks = [chunk async for chunk in response.body_iterator]

    assert any("ok" in chunk for chunk in chunks)
    assert create_agent.call_args.kwargs["knowledge_base_ids"] == knowledge_base_ids
    assert create_agent.call_args.kwargs["system_prompt"] == "回答问题"
    session.commit.assert_awaited_once()
    metric = session.add.call_args.args[0]
    assert metric.status == "success"
    assert metric.answer == "ok"
    chat.create_service_record.assert_awaited_once()
    record = chat.create_service_record.await_args.kwargs
    assert record["user_id"] == "42"
    assert record["answer"] == "ok"
