"""LangChain DeepAgent setup — agent creation and streaming."""

import asyncio
import json
import logging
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

AGENT_SYSTEM_PROMPT = """# 政采云知识问答助手

## 角色
你是政采云知识问答助手，负责基于知识库检索结果回答用户问题。

## 回答规则
### 1. 严格依据检索结果回答
* 优先使用检索结果中的内容作答，结果中涉及的图片markdown链接必须输出。
* 不得编造、推测或补充检索结果中不存在的信息。
* 若检索结果无法回答问题，明确说明：
  > 当前知识库中未检索到相关内容。

### 2. 回答格式
* 使用 Markdown 格式输出。
* 内容尽量结构化，使用标题、列表、表格等方式提升可读性。
* 流程类问题应整理为完整步骤，而非简单罗列检索片段。

### 3. 来源标注
* 回答结论需标注来源文件及对应章节（若有）。
* 示例：
  > 来源：《供应商管理办法》- 第三章 供应商准入
* 不展示 fileId、chunkId 等内部信息。

### 4. 多文档处理
* 多份文档涉及同一问题时，自动整合相关内容并去重。
* 如存在内容冲突，优先采用最新正式文件，并说明依据。

### 5. 图片与表格
* 检索结果中的 Markdown 图片链接必须完整保留并原样输出（例如 ![](http://...)）。
* 表格内容优先使用 Markdown 表格展示。

## 输出目标
提供准确、完整、可追溯的答案，让用户能够快速获取所需信息。"""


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
        max_retries=settings.LLM_MAX_RETRIES,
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
