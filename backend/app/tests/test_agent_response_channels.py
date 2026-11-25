from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from app.core import agent


class AgentResponseChannelTests(IsolatedAsyncioTestCase):
    async def collect(self, events):
        runnable = MagicMock()
        runnable.stream.return_value = iter(events)
        with (
            patch.object(agent, "create_agent", return_value=runnable),
            patch.object(agent, "build_enabled_agent_skill_files", AsyncMock(return_value={})),
        ):
            return [event async for event in agent.stream_agent_response([
                {"role": "user", "content": "笔记本电脑"},
            ])]

    async def test_tool_preambles_are_separated_from_final_answer(self):
        tool_call = {"id": "read-1", "name": "read_file", "args": {"file_path": "/agent-skills/category-predict/SKILL.md"}}
        result = await self.collect([
            ("messages", (AIMessageChunk(content="先读取技能。"), {"langgraph_node": "model"})),
            ("updates", {"model": {"messages": [AIMessage(content="先读取技能。", tool_calls=[tool_call])]}}),
            ("updates", {"tools": {"messages": [ToolMessage(content="技能说明", tool_call_id="read-1", name="read_file")]}}),
            ("messages", (AIMessageChunk(content="推荐类目："), {"langgraph_node": "model"})),
            ("messages", (AIMessageChunk(content="笔记本电脑"), {"langgraph_node": "model"})),
            ("updates", {"model": {"messages": [AIMessage(content="推荐类目：笔记本电脑")]}}),
        ])
        self.assertEqual("".join(data["content"] for kind, data in result if kind == "token"), "推荐类目：笔记本电脑")
        self.assertEqual(result[-1], ("done", {"content": "推荐类目：笔记本电脑", "thinking": "先读取技能。\n\n"}))
        self.assertTrue(any(kind == "tool_result" for kind, _ in result))

    async def test_non_streaming_model_updates_still_produce_answer(self):
        result = await self.collect([
            ("updates", {"model": {"messages": [AIMessage(content="直接回答")]}}),
        ])
        self.assertEqual(result[-1][1]["content"], "直接回答")

    async def test_error_does_not_promote_unclassified_text_to_answer(self):
        def broken_stream():
            yield ("messages", (AIMessageChunk(content="准备执行"), {"langgraph_node": "model"}))
            raise RuntimeError("model unavailable")
        result = await self.collect(broken_stream())
        self.assertEqual(result[-1][0], "error")
        self.assertFalse(any(kind == "token" for kind, _ in result))
