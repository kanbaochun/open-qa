"""LangChain DeepAgent setup — agent creation and streaming."""

import asyncio
import logging
from langchain_core.messages import ToolMessage
from app.config import settings

logger = logging.getLogger(__name__)

AGENT_SYSTEM_PROMPT = """【角色定位】
你是政采云知识问答助手，负责基于工具检索结果为用户提供准确的回答。

【回答原则】
- 无需调用工具的可直接回答
- 答案输出必须为Markdown格式，确保语法正确。
- 回答尽可能以表格形式展示（如果可以）。
- 回答必须严格依据已提供的工具检索内容，尽可能引用原文并说明引用来源，不要对原文删改和总结（可以适当增加换行符），禁止编造。
- 无需说明来自于（fileId: 122, chunkId: 7），只需要说明来自于某一文件和具体章节（若有）。
- 多份文档存在关联时，需自动整合并梳理完整流程；如制度口径冲突，优先采用最新正式文件。"""


def create_agent(model_name: str | None = None):
    """Create a DeepAgent with knowledge search tools.

    Args:
        model_name: Optional model override. Defaults to settings.LLM_MODEL.

    Returns:
        A LangGraph agent runnable with tools configured.
    """
    from deepagents import create_deep_agent
    from langchain_openai import ChatOpenAI

    from app.core.tools import bm25_search, vector_search, find_chunk_by_id

    model = ChatOpenAI(
        model=model_name or settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        temperature=0,
    )

    agent = create_deep_agent(
        model=model,
        tools=[bm25_search, vector_search, find_chunk_by_id],
        system_prompt=AGENT_SYSTEM_PROMPT,
    )

    return agent


async def stream_agent_response(messages: list[dict[str, str]]):
    """Stream agent responses as structured (event_type, data_dict) tuples.

    Runs the synchronous LangGraph agent.stream() in a thread to avoid
    blocking the async event loop, bridging back via an asyncio.Queue.

    Yields tuples of (event_type, data_dict) for: token, tool_result, done, error.

    Args:
        messages: List of chat messages with role and content keys.
    """

    full_content: list[str] = []
    full_thinking: list[str] = []
    tool_call_args_map: dict[str, dict] = {}

    agent = create_agent()
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def _run_in_thread():
        try:
            for mode, data in agent.stream(
                {"messages": messages},
                stream_mode=["messages", "updates"],
            ):
                queue.put_nowait(("item", mode, data))
            queue.put_nowait(("done", None, None))
        except Exception as exc:
            queue.put_nowait(("error", exc, None))

    loop.run_in_executor(None, _run_in_thread)

    while True:
        kind, a, b = await queue.get()

        if kind == "done":
            break

        if kind == "error":
            logger.exception("Agent stream failed")
            yield ("error", {"message": f"服务暂时不可用，请稍后重试: {a}"})
            return

        if kind != "item":
            continue

        mode, data = a, b

        if mode == "updates":
            if "model" in data:
                for msg in data["model"].get("messages", []):
                    tool_calls = getattr(msg, "tool_calls", []) or []
                    for tc in tool_calls:
                        call_id = tc.get("id", "")
                        args = tc.get("args", {})
                        if call_id:
                            tool_call_args_map[call_id] = args

            if "tools" in data:
                for msg in data["tools"].get("messages", []):
                    if isinstance(msg, ToolMessage):
                        args = tool_call_args_map.get(msg.tool_call_id, {})
                        yield ("tool_result", {
                            "name": msg.name,
                            "args": args,
                            "content": str(msg.content),
                        })

        elif mode == "messages":
            msg, metadata = data
            content = getattr(msg, "content", "")
            if isinstance(content, list):
                content = "".join(
                    block.get("text", "") if isinstance(block, dict) else str(block)
                    for block in content
                )
            elif content is not None and not isinstance(content, str):
                content = str(content)

            node = metadata.get("langgraph_node")
            if content and node == "model":
                full_content.append(content)
                yield ("token", {"content": content})

            # Extract reasoning/thinking content from the model
            reasoning = getattr(msg, "additional_kwargs", {}).get(
                "reasoning_content", ""
            )
            if not reasoning:
                # Also check response_metadata for some providers
                reasoning = getattr(msg, "response_metadata", {}).get(
                    "reasoning_content", ""
                )
            if reasoning and node == "model":
                full_thinking.append(reasoning)
                yield ("thinking", {"content": reasoning})

    yield ("done", {
        "content": "".join(full_content),
        "thinking": "".join(full_thinking),
    })
