"""LangChain DeepAgent setup — agent creation and streaming."""

import asyncio
import json
import logging
import re
from langchain_core.messages import ToolMessage
from app.config import settings
from deepagents import create_deep_agent
from langchain_openai import ChatOpenAI

from app.services.doc_service import (
    get_chunk_search_items_by_document_and_indices,
    search_chunks_by_bm25,
    search_chunks_by_embedding,
)

logger = logging.getLogger(__name__)


def format_tool_content_for_client(content) -> str:
    if isinstance(content, str):
        return content
    try:
        return json.dumps(content, ensure_ascii=False)
    except TypeError:
        return str(content)

AGENT_SYSTEM_PROMPT = """【角色定位】
你是政采云知识问答助手，负责基于工具检索结果为用户提供准确的回答。

【回答原则】
- 无需调用工具的可直接回答。
- 回答必须严格依据已提供的工具检索内容，尽可能引用原文并说明引用来源，不要对原文删改和总结（可以适当增加换行符），禁止编造。
- 如果工具检索内容中包含 Markdown 图片（例如 ![](http://...)），回答相关步骤或内容时必须将这些图片 Markdown 原样输出（若未引用到则无需输出），不能改写、删除或只描述图片。
- 答案输出必须为Markdown格式，回答尽可能以表格形式展示，确保语法正确（如标题、列表、链接完整）。
- 无需说明来自于（fileId: 122, chunkId: 7），只需要说明来自于某一文件和具体章节（若有）。
- 多份文档存在关联时，需自动整合并梳理完整流程；如制度口径冲突，优先采用最新正式文件。"""


def create_agent(
    model_name: str | None = None,
    knowledge_base_id: int | None = None,
    knowledge_base_ids: list[int] | None = None,
    tool_loop: asyncio.AbstractEventLoop | None = None,
):
    """Create a DeepAgent with knowledge search tools.

    Args:
        model_name: Optional model override. Defaults to settings.LLM_MODEL.

    Returns:
        A LangGraph agent runnable with tools configured.
    """

    scoped_knowledge_base_ids = list(dict.fromkeys(knowledge_base_ids or []))
    if knowledge_base_id is not None and not scoped_knowledge_base_ids:
        scoped_knowledge_base_ids = [knowledge_base_id]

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
                "knowledgeBaseId": str(item.get("knowledge_base_id", "")),
                "chunk": item["content"],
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
        功能：
        全文检索，从知识库中召回与查询语句最相关的文本片段

        参数:
            query (str): 用户输入的查询问题/检索关键词
            topK (int, optional): 返回最相关的文本片段数量，默认值为 5

        返回:
            list[dict]: 检索结果列表，每个元素为一个字典，包含单条文本片段的完整信息，字典结构如下：
                fileId (str): 文档唯一标识ID
                fileName (str): 文档原始文件名
                chunkId (str): 文本分块唯一ID
                chunk (str): 知识库中的文本片段内容（包含标题、表格、规则说明等完整文本）

        示例返回:
            [
                {
                    "fileId": "40",
                    "fileName": "政采云营收确认说明-2026",
                    "chunkId": "0",
                    "chunk": "# 政采云股份有限公司\n# 2026 年营收确认规则..."
                },
                ...
            ]
        """
        if not scoped_knowledge_base_ids:
            return []
        items = run_tool_query(
            search_all_knowledge_bases(search_chunks_by_bm25, query, normalize_top_k(topK))
        )
        return to_tool_results(items)

    def vector_search(query: str, topK: int = 5):
        """
        功能：
        基于语义相似度的向量检索，从知识库中召回与查询问题最相关的文本片段

        参数:
            query (str): 用户输入的查询问题
            topK (int, optional): 返回最相关的文本片段数量，默认值为 5

        返回:
            list[dict]: 检索结果列表，每个元素为一个字典，包含单条文本片段的完整信息，字典结构如下：
                fileId (str): 文档唯一标识ID
                fileName (str): 文档原始文件名
                chunkId (str): 文本分块唯一ID
                chunk (str): 知识库中的文本片段内容（包含标题、表格、规则说明等完整文本）

        示例返回:
            [
                {
                    "fileId": "40",
                    "fileName": "政采云营收确认说明-2026",
                    "chunkId": "0",
                    "chunk": "# 政采云股份有限公司\n# 2026 年营收确认规则..."
                },
                ...
            ]
        """
        if not scoped_knowledge_base_ids:
            return []
        items = run_tool_query(
            search_all_knowledge_bases(search_chunks_by_embedding, query, normalize_top_k(topK))
        )
        return to_tool_results(items)

    def find_chunk_by_id(fileId: str, chunkId: list[str], topK: int = 5):
        """
        功能：
        基于fileId和chunkId精准的搜索文档。

        说明：
        chunkId是有顺序的，chunkId-1是上一个文本分块，int(chunkId)+1是下一个文档分块，当发现vector_search或bm25_search搜索结果中上下文有缺失可以使用精准搜索。

        参数:
            fileId (str): 文件id
            chunkId (list[str]): 文本分块id
            topK (int, optional): 返回最相关的文本片段数量，默认值为 5
        返回:
            list[dict]: 检索结果列表，每个元素为一个字典，包含单条文本片段的完整信息，字典结构如下：
                fileId (str): 文档唯一标识ID
                fileName (str): 文档原始文件名
                chunkId (str): 文本分块唯一ID
                chunk (str): 知识库中的文本片段内容（包含标题、表格、规则说明等完整文本）

        示例返回:
            [
                {
                    "fileId": "40",
                    "fileName": "政采云营收确认说明-2026",
                    "chunkId": "0",
                    "chunk": "# 政采云股份有限公司\n# 2026 年营收确认规则..."
                },
                ...
            ]
        """
        if not scoped_knowledge_base_ids:
            return []

        try:
            document_id = int(fileId)
        except (TypeError, ValueError):
            return [{"error": "fileId 必须是数字"}]

        raw_chunk_ids = chunkId if isinstance(chunkId, list) else [chunkId]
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


async def stream_agent_response(
    messages: list[dict[str, str]],
    knowledge_base_id: int | None = None,
    knowledge_base_ids: list[int] | None = None,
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
    tool_image_urls: list[str] = []
    tool_call_args_map: dict[str, dict] = {}
    loop = asyncio.get_running_loop()

    agent = create_agent(
        knowledge_base_id=knowledge_base_id,
        knowledge_base_ids=knowledge_base_ids,
        tool_loop=loop,
    )
    queue: asyncio.Queue = asyncio.Queue()

    def _run_in_thread():
        def emit(item):
            loop.call_soon_threadsafe(queue.put_nowait, item)

        try:
            for mode, data in agent.stream(
                {"messages": messages},
                stream_mode=["messages", "updates"],
            ):
                emit(("item", mode, data))
            emit(("done", None, None))
        except Exception as exc:
            emit(("error", exc, None))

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
                        content = format_tool_content_for_client(msg.content)
                        for url in re.findall(r"!\[[^\]]*\]\((https?://[^)\s]+)\)", content):
                            if url not in tool_image_urls:
                                tool_image_urls.append(url)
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
    missing_images = [url for url in tool_image_urls if url not in content]
    if missing_images:
        image_markdown = "\n\n" + "\n\n".join(f"![]({url})" for url in missing_images)
        full_content.append(image_markdown)
        content += image_markdown
        yield ("token", {"content": image_markdown})

    yield ("done", {
        "content": content,
        "thinking": "".join(full_thinking),
    })
