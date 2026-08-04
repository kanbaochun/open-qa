"""LangChain DeepAgent setup — agent creation and streaming."""

import asyncio
import json
import logging
import shutil
from pathlib import Path
from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, ToolMessage
from deepagents import create_deep_agent
from deepagents.backends import LocalShellBackend
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from app.config import settings
from app.core.hindsight_memory import (
    HINDSIGHT_PRIVATE_TOOL_NAMES,
    MEMORY_USAGE_PROMPT,
    append_memory_context,
    create_memory_tools,
    current_user_query,
    hindsight_should_inject,
    recall_memory_context,
    trim_messages_to_recent_turns,
)
from app.schemas.agent_prompt import AGENT_SYSTEM_PROMPT
from app.services.doc_service import (
    get_chunk_search_items_by_document_and_indices,
    search_chunks_by_bm25,
    search_chunks_by_embedding,
)
from app.services.graph_retrieval_service import graph_search as search_knowledge_graph
from app.services.llm_wiki_service import LLM_WIKI_DIR, ensure_llm_wiki_dirs
from app.services.skill_service import AGENT_SKILLS_VIRTUAL_ROOT, build_enabled_agent_skill_files, search_enabled_skills

logger = logging.getLogger(__name__)

AGENT_TMP_DIR = Path(__file__).resolve().parents[2] / "data" / "tmp"
LLM_WIKI_TRIGGERS = (
    "llm-wiki",
    "wiki",
    "ingest",
    "摄取",
    "导入资料",
    "query:",
    "问 wiki",
    "health",
    "健康检查",
    "lint",
    "build graph",
    "构建图谱",
    "graph report",
    "图谱报告",
)

NO_REPEAT_TOOL_CALL_PROMPT = """

## 工具调用约束
* 同一轮回答中，同名且参数完全相同的工具调用只允许执行一次。
* 已获得检索结果后，应直接基于现有结果回答；不要为了确认而重复调用同一个工具。
"""

MARKDOWN_LINK_FORMAT_PROMPT = """

## Markdown 链接格式约束
* 网页地址必须使用 `[链接文字](https://example.com)` 格式。
* 不要用中文全角括号直接包裹裸 URL。
* 句号、逗号、括号等标点必须放在 Markdown 链接之外。
"""


def _normalize_tool_args(args: Any) -> str:
    try:
        return json.dumps(args or {}, ensure_ascii=False, sort_keys=True, default=str)
    except TypeError:
        return str(args or {})


def _tool_call_signature(tool_call: dict[str, Any]) -> tuple[str, str]:
    return (
        str(tool_call.get("name") or ""),
        _normalize_tool_args(tool_call.get("args") or {}),
    )


def _compact_repeated_tool_rounds(messages: list[Any]) -> list[Any]:
    """Drop consecutive duplicate tool-call rounds before sending history to models.

    Some OpenAI-compatible providers reject a request when the conversation history
    contains several consecutive AI tool calls with the same name and arguments.
    DeepAgent can produce that pattern while trying to re-check retrieval results,
    so keep only the latest duplicate round in the model-facing request.
    """
    compacted: list[Any] = []
    last_tool_round_signature: tuple[tuple[str, str], ...] | None = None
    last_tool_round_start: int | None = None
    index = 0

    while index < len(messages):
        message = messages[index]
        tool_calls = getattr(message, "tool_calls", None) or []
        if isinstance(message, AIMessage) and tool_calls:
            round_messages = [message]
            tool_call_ids = {
                str(tool_call.get("id") or "")
                for tool_call in tool_calls
                if tool_call.get("id")
            }
            next_index = index + 1
            while next_index < len(messages):
                next_message = messages[next_index]
                if not isinstance(next_message, ToolMessage):
                    break
                if tool_call_ids and next_message.tool_call_id not in tool_call_ids:
                    break
                round_messages.append(next_message)
                next_index += 1

            signature = tuple(_tool_call_signature(tool_call) for tool_call in tool_calls)
            if signature and signature == last_tool_round_signature and last_tool_round_start is not None:
                del compacted[last_tool_round_start:]
                compacted.extend(round_messages)
            else:
                last_tool_round_start = len(compacted)
                compacted.extend(round_messages)
                last_tool_round_signature = signature
            index = next_index
            continue

        compacted.append(message)
        if not isinstance(message, ToolMessage):
            last_tool_round_signature = None
            last_tool_round_start = None
        index += 1

    return compacted


class RepeatedToolCallCompactionMiddleware(AgentMiddleware):
    """Make provider-bound model history tolerant of repeated DeepAgent tool calls."""

    def wrap_model_call(self, request: ModelRequest, handler) -> ModelResponse | AIMessage:
        compacted_messages = _compact_repeated_tool_rounds(request.messages)
        if len(compacted_messages) != len(request.messages):
            logger.info(
                "Compacted repeated tool-call rounds before model request: %s -> %s",
                len(request.messages),
                len(compacted_messages),
            )
            request = ModelRequest(
                model=request.model,
                messages=compacted_messages,
                system_message=request.system_message,
                tool_choice=request.tool_choice,
                tools=request.tools,
                response_format=request.response_format,
                state=request.state,
                runtime=request.runtime,
                model_settings=request.model_settings,
            )
        return handler(request)


def format_tool_content_for_client(content) -> str:
    if isinstance(content, str):
        return content
    try:
        return json.dumps(content, ensure_ascii=False)
    except TypeError:
        return str(content)


def sync_agent_skill_files(
    agent_skill_files: dict[str, dict[str, str]] | None,
    work_dir: Path,
) -> None:
    """Materialize virtual skill files under the DeepAgent working directory."""
    work_dir.mkdir(parents=True, exist_ok=True)
    skill_root = work_dir / AGENT_SKILLS_VIRTUAL_ROOT.strip("/")
    if skill_root.exists():
        shutil.rmtree(skill_root)
    skill_root.mkdir(parents=True, exist_ok=True)

    for virtual_path, file_info in (agent_skill_files or {}).items():
        relative_path = virtual_path.removeprefix(f"{AGENT_SKILLS_VIRTUAL_ROOT}/")
        if relative_path == virtual_path or not relative_path or ".." in Path(relative_path).parts:
            continue
        target_path = skill_root / relative_path
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(
            str(file_info.get("content") or ""),
            encoding=file_info.get("encoding") or "utf-8",
        )


def should_use_llm_wiki_dir(messages: list[dict]) -> bool:
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        raw_content = message.get("content")
        if isinstance(raw_content, list):
            content = " ".join(
                str(item.get("text") or "")
                for item in raw_content
                if isinstance(item, dict) and item.get("type") == "text"
            ).lower()
        else:
            content = str(raw_content or "").lower()
        return any(trigger in content for trigger in LLM_WIKI_TRIGGERS)
    return False


def create_agent(
    model_name: str | None = None,
    model_config: dict | None = None,
    knowledge_base_id: int | None = None,
    knowledge_base_ids: list[int] | None = None,
    tool_loop: asyncio.AbstractEventLoop | None = None,
    system_prompt: str | None = None,
    agent_skill_files: dict[str, dict[str, str]] | None = None,
    work_dir: Path | None = None,
    memory_bank_id: str | None = None,
):
    """Create a DeepAgent with knowledge search tools.

    Args:
        model_name: Optional model override. Defaults to the configured text model.

    Returns:
        A LangGraph agent runnable with tools configured.
    """

    scoped_knowledge_base_ids = list(dict.fromkeys(knowledge_base_ids or []))
    if knowledge_base_id is not None and not scoped_knowledge_base_ids:
        scoped_knowledge_base_ids = [knowledge_base_id]

    llm_protocol = str((model_config or {}).get("protocol") or "openai").strip().lower()
    if llm_protocol not in {"openai", "openai-compatible", "dashscope-compatible", "anthropic"}:
        raise ValueError(f"暂不支持的模型协议: {llm_protocol}")
    fallback_model = settings.LLM_TEXT_MODEL or settings.LLM_MODEL
    fallback_api_key = settings.LLM_TEXT_API_KEY or settings.LLM_API_KEY
    fallback_base_url = settings.LLM_TEXT_BASE_URL or settings.LLM_BASE_URL
    llm_model = model_name or str((model_config or {}).get("model") or fallback_model).strip()
    llm_api_key = str((model_config or {}).get("apiKey") or fallback_api_key).strip()
    llm_base_url = str((model_config or {}).get("baseUrl") or fallback_base_url).strip()

    def normalize_top_k(top_k: int) -> int:
        try:
            return max(1, min(int(top_k), 20))
        except (TypeError, ValueError):
            return 5

    def run_tool_query(coro):
        if tool_loop and tool_loop.is_running():
            return asyncio.run_coroutine_threadsafe(coro, tool_loop).result()
        return asyncio.run(coro)

    def to_tool_results(items: list[dict]) -> list[dict]:
        return [
            {
                "fileId": str(item["document_id"]),
                "fileName": item["filename"],
                "chunkId": str(item["chunk_index"]),
                "sourceType": item.get("source_type") or "document",
                "sourceUrl": item.get("source_url") or f"/api/knowledge/public/documents/{item['document_id']}/original",
                "confidence": item.get("score"),
                "knowledgeBaseId": item.get("knowledge_base_id"),
                "chunk": item.get("search_chunk") or item["chunk_content"],
                "document_id": item["document_id"],
                "chunk_index": item["chunk_index"],
                "total_chunks": item["total_chunks"],
                "filename": item["filename"],
                "summary": item["summary"],
                "chunk_content": item["chunk_content"],
                "search_chunk": item.get("search_chunk") or "",
            }
            for item in items
        ]

    async def search_all_knowledge_bases(search_fn, query: str, top_k: int) -> list[dict]:
        items: list[dict] = []
        for kb_id in scoped_knowledge_base_ids:
            kb_items = await search_fn(kb_id, query, top_k)
            for item in kb_items:
                item["knowledge_base_id"] = kb_id
            items.extend(kb_items)
        return sorted(
            items,
            key=lambda row: float(row.get("score", 0)),
            reverse=True,
        )[:top_k]

    def bm25_search(query: str, topK: int = 5):
        """
        函数功能：
            全文检索，从知识库中召回与查询语句最相关的文本片段

        请求参数:
            query (str): 用户的问题/检索关键词
            topK (int, optional): 返回最相关的文本片段数量，默认值为 5
        返回参数:
            list[dict]: 文档切片列表，每个元素包含：
                document_id (int): 文档唯一标识ID
                chunk_index (int): 文本分块序号
                total_chunks (int): 文档总切片数
                filename (str): 文档原始文件名
                summary (str): 切片摘要/总结
                chunk_content (str): 切片正文
        """
        if not scoped_knowledge_base_ids:
            return []
        items = run_tool_query(
            search_all_knowledge_bases(search_chunks_by_bm25, query, normalize_top_k(topK))
        )
        return to_tool_results(items)

    def vector_search(query: str, topK: int = 5):
        """
        函数功能：
            基于语义相似度的向量检索，从知识库中召回与查询问题最相关的文本片段

        请求参数:
            query (str): 用户的问题/用户的意图
            topK (int, optional): 返回最相关的文本片段数量，默认值为 5

        返回参数:
            list[dict]: 文档切片列表，每个元素包含：
                document_id (int): 文档唯一标识ID
                chunk_index (int): 文本分块序号
                total_chunks (int): 文档总切片数
                filename (str): 文档原始文件名
                summary (str): 切片摘要/总结
                chunk_content (str): 切片正文
        """
        if not scoped_knowledge_base_ids:
            return []
        items = run_tool_query(
            search_all_knowledge_bases(search_chunks_by_embedding, query, normalize_top_k(topK))
        )
        return to_tool_results(items)

    def find_chunk_by_id(document_id: str, chunk_index: list[str], topK: int = 5):
        """
        函数功能：
        基于fileId和chunkId精准的搜索文档。

        关键说明：
        chunkId是有顺序的，chunkId-1是上一个文本分块，int(chunkId)+1是下一个文档分块，当发现vector_search或bm25_search搜索结果中上下文有缺失可以使用精准搜索。

        请求参数:
            document_id (str): 文件id
            chunk_index (list[str]): 文本分块id
            topK (int, optional): 返回最相关的文本片段数量，默认值为 5
        返回参数:
            list[dict]: 文档切片列表，每个元素包含：
                document_id (int): 文档唯一标识ID
                chunk_index (int): 文本分块序号
                total_chunks (int): 文档总切片数
                filename (str): 文档原始文件名
                summary (str): 切片摘要/总结
                chunk_content (str): 切片正文
        """
        if not scoped_knowledge_base_ids:
            return []

        try:
            document_id = int(document_id)
        except (TypeError, ValueError):
            return [{"error": "fileId 必须是数字"}]

        raw_chunk_ids = chunk_index if isinstance(chunk_index, list) else [chunk_index]
        chunk_indices = []
        for item in raw_chunk_ids[:normalize_top_k(topK)]:
            try:
                chunk_indices.append(int(item))
            except (TypeError, ValueError):
                continue
        if not chunk_indices:
            return [{"error": "chunkId 必须包含至少一个数字"}]

        items = []
        for kb_id in scoped_knowledge_base_ids:
            kb_items = run_tool_query(
                get_chunk_search_items_by_document_and_indices(
                    kb_id,
                    document_id,
                    chunk_indices,
                )
            )
            for item in kb_items:
                item["knowledge_base_id"] = kb_id
            items.extend(kb_items)
        return to_tool_results(items)

    def search_uploaded_skills(query: str, topK: int = 5):
        """
        函数功能：
        检索后台维护的可调用技能。技能通常包含平台操作流程、固定话术、业务规则、接口说明或特定任务的执行步骤。
        当用户问题涉及某个已维护技能时，应先调用本工具获取技能内容，再结合技能内容回答。

        请求参数:
            query (str): 用户问题或需要匹配的技能关键词
            topK (int, optional): 返回技能数量，默认值为 5

        返回:
            list[dict]: 技能列表，每个元素包含：
                skillId: 技能 ID
                name: 技能名称
                description: 技能描述
                content: 技能正文，可作为回答依据或执行步骤
        """
        items = run_tool_query(search_enabled_skills(query, normalize_top_k(topK)))
        return [
            {
                "skillId": str(item["id"]),
                "name": item["name"],
                "description": item["description"],
                "content": item["content"],
            }
            for item in items
        ]

    def graph_search(query: str, topK: int = 5, maxHops: int = 1):
        """
        函数功能：
        基于知识图谱的多跳检索。从知识库图谱实体命中出发，召回相关事项 event，并沿 event-entity 关系扩展候选事项，最后回取原文切片。

        适用场景：
        当用户问题涉及多个实体之间的关系、流程链路、跨章节关联、原因/影响/依赖等多跳问题时，优先或补充调用本工具。

        请求参数:
            query (str): 用户输入的问题
            topK (int, optional): 返回片段数量，默认值为 5
            maxHops (int, optional): 图谱扩展跳数，默认值为 1

        返回参数:
            list[dict]: 与 bm25_search/vector_search 兼容的检索结果，额外包含 event、entities、trace 字段。
        """
        if not settings.GRAPH_RETRIEVAL_ENABLED:
            return [{"error": "图谱检索未启用"}]
        if not scoped_knowledge_base_ids:
            return []
        items: list[dict] = []
        for kb_id in scoped_knowledge_base_ids:
            result = run_tool_query(
                search_knowledge_graph(
                    kb_id,
                    query,
                    top_k=normalize_top_k(topK),
                    max_hops=maxHops,
                    return_trace=True,
                )
            )
            for item in result.get("results", []):
                item["trace"] = result.get("trace")
                items.append(item)
        return sorted(items, key=lambda row: float(row.get("score", 0)), reverse=True)[:normalize_top_k(topK)]

    if llm_protocol == "anthropic":
        model = ChatAnthropic(
            model_name=llm_model,
            api_key=llm_api_key,
            base_url=llm_base_url or None,
            temperature=0,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_retries=settings.LLM_MAX_RETRIES,
        )
    else:
        model = ChatOpenAI(
            model=llm_model,
            api_key=llm_api_key,
            base_url=llm_base_url,
            temperature=0,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_retries=settings.LLM_MAX_RETRIES,
            extra_body={
                "top_k": 20,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )

    selected_work_dir = work_dir or AGENT_TMP_DIR
    if selected_work_dir == LLM_WIKI_DIR:
        ensure_llm_wiki_dirs()
    sync_agent_skill_files(agent_skill_files, selected_work_dir)

    tools = [bm25_search, vector_search, find_chunk_by_id, search_uploaded_skills]
    if settings.GRAPH_RETRIEVAL_ENABLED:
        tools.append(graph_search)
    memory_tools = create_memory_tools(memory_bank_id)
    tools.extend(memory_tools)

    combined_system_prompt = (
        (system_prompt or AGENT_SYSTEM_PROMPT)
        + (MEMORY_USAGE_PROMPT if memory_tools and MEMORY_USAGE_PROMPT not in (system_prompt or "") else "")
        + NO_REPEAT_TOOL_CALL_PROMPT
        + MARKDOWN_LINK_FORMAT_PROMPT
    )

    agent = create_deep_agent(
        model=model,
        tools=tools,
        system_prompt=combined_system_prompt,
        middleware=[RepeatedToolCallCompactionMiddleware()],
        backend=LocalShellBackend(root_dir=selected_work_dir, virtual_mode=True, inherit_env=True),
        skills=[(AGENT_SKILLS_VIRTUAL_ROOT, "Uploaded")] if agent_skill_files else None,
    )

    return agent


async def stream_agent_response(
    messages: list[dict],
    knowledge_base_id: int | None = None,
    knowledge_base_ids: list[int] | None = None,
    system_prompt: str | None = None,
    model_config: dict | None = None,
    memory_bank_id: str | None = None,
):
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
    loop = asyncio.get_running_loop()
    agent_skill_files, memory_context = await asyncio.gather(
        build_enabled_agent_skill_files(),
        recall_memory_context(memory_bank_id, current_user_query(messages)),
    )
    work_dir = LLM_WIKI_DIR if should_use_llm_wiki_dir(messages) else AGENT_TMP_DIR
    effective_system_prompt = append_memory_context(system_prompt or AGENT_SYSTEM_PROMPT, memory_context)
    effective_messages = (
        trim_messages_to_recent_turns(messages)
        if memory_bank_id and hindsight_should_inject()
        else messages
    )

    agent = create_agent(
        knowledge_base_id=knowledge_base_id,
        knowledge_base_ids=knowledge_base_ids,
        tool_loop=loop,
        system_prompt=effective_system_prompt,
        model_config=model_config,
        agent_skill_files=agent_skill_files,
        work_dir=work_dir,
        memory_bank_id=memory_bank_id,
    )
    queue: asyncio.Queue = asyncio.Queue()

    def _run_in_thread():
        def emit(item):
            loop.call_soon_threadsafe(queue.put_nowait, item)

        try:
            for mode, data in agent.stream(
                {"messages": effective_messages, "files": agent_skill_files},
                stream_mode=["messages", "updates"],
            ):
                emit(("item", mode, data))
            emit(("done", None, None))
        except Exception as exc:
            emit(("error", exc, None))

    loop.run_in_executor(None, _run_in_thread)

    while True:
        try:
            kind, a, b = await asyncio.wait_for(
                queue.get(),
                timeout=settings.LLM_STREAM_IDLE_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            logger.error(
                "Agent stream timed out after %.1f seconds without data",
                settings.LLM_STREAM_IDLE_TIMEOUT_SECONDS,
            )
            yield ("error", {"message": "模型服务响应超时，请稍后重试"})
            return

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
                        if msg.name in HINDSIGHT_PRIVATE_TOOL_NAMES:
                            continue
                        args = tool_call_args_map.get(msg.tool_call_id, {})
                        content = format_tool_content_for_client(msg.content)
                        yield ("tool_result", {
                            "name": msg.name,
                            "args": args,
                            "content": content,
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

    content = "".join(full_content)
    yield ("done", {
        "content": content,
        "thinking": "".join(full_thinking),
    })
