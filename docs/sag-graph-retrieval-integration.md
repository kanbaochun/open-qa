# open-qa 与 SAG 图谱检索融合说明

## 背景

本次参考 [Zleap-AI/SAG](https://github.com/Zleap-AI/SAG/tree/main) `main` 分支 commit `c369f046e401e37e4d680c2672e0699ffddb2d24`，在 open-qa 中新增一条旁路图谱检索能力。实现目标是补充多实体、多跳、流程关系型问题的召回能力，不替换现有文档解析、BM25、向量检索、聊天 SSE 和知识库管理流程。

## 架构异同

open-qa 当前主链路是文档中心的 RAG：

- 文档上传后解析为 Markdown，再按策略切片。
- `DocumentChunk` 存储原文切片和 embedding。
- 检索工具包括 BM25、pgvector 向量检索、按文件和 chunk 精确回取。
- DeepAgent 通过工具调用检索知识库，聊天接口保持现有 SSE 输出。

SAG 是图谱增强检索工作台：

- 以项目/source 组织资料，文档切片后抽取 event 和 entities。
- 核心结构是 `chunk -> event`、`chunk -> entities`、`event <-> entities`。
- 检索从实体或事件召回出发，经 `event_entities` 多跳扩展，粗排/重排后回到原文 chunk。
- SAG 自带 Fastify API、React 工作台、MCP Server 和搜索 trace。

本项目没有直接移植 SAG 的 TypeScript 服务和 React UI，而是在 open-qa 的 Python/FastAPI/PostgreSQL/pgvector 技术栈内实现 SAG 风格的轻量图谱索引与 fast mode 检索。

## 已新增能力

### 数据层

新增三张图谱表，不修改原有知识库表：

- `knowledge_graph_entities`：实体索引，绑定 `knowledge_base_id`。
- `knowledge_graph_events`：事项索引，绑定 `knowledge_base_id`、`document_id`、`document_chunk_id`。
- `knowledge_graph_event_entities`：事项和实体关系边。

图谱表通过外键绑定现有知识库、文档和切片，删除知识库或文档时会级联清理图谱数据。重复构建采用重建式索引，先删除指定知识库旧图谱，再重新抽取，避免重复实体和重复 event。

### 后端 API

新增接口挂在现有 `/api/knowledge` 下：

- `GET /api/knowledge/bases/{kb_id}/graph/status`
  返回实体数、事项数、关系数、最近构建时间和配置启用状态。
- `POST /api/knowledge/bases/{kb_id}/graph/build`
  管理员触发图谱构建，使用 SSE 返回构建进度。
- `POST /api/knowledge/bases/{kb_id}/graph/search`
  输入 `query`、`top_k`、`max_hops`、`return_trace`，返回图谱召回的原文切片、命中 event、entities 和 trace。

构建流程会从已完成解析的 `DocumentChunk` 抽取一个 event 和最多 8 个实体。抽取优先使用项目本地 LLM 配置；单个 chunk 抽取失败时使用轻量兜底抽取，避免整个构建任务中断。

### Agent 工具

`create_agent` 新增可选工具 `graph_search(query, topK=5, maxHops=1)`。该工具默认不暴露，只有 `GRAPH_RETRIEVAL_ENABLED=true` 时才加入 DeepAgent 工具列表。

返回字段兼容现有 `bm25_search` 和 `vector_search` 的工具结果：

- `fileId`
- `fileName`
- `chunkId`
- `sourceType`
- `sourceUrl`
- `confidence`
- `knowledgeBaseId`
- `chunk`

同时额外返回 `event`、`entities`、`trace`，便于回答多跳关系问题时解释命中路径。

### 前端管理

知识库详情页新增“图谱检索”页签：

- 查看图谱状态：实体、事项、关系、最近构建时间。
- 管理员可点击“构建图谱”，实时查看 SSE 进度。
- 图谱预览遵循 SAG 的 event/entity 二部图结构：实体节点通过 `event_entities` 边指向事项节点，边语义是“实体参与/索引事项”，不绘制传统 KG 的实体-关系-实体三元组。
- 输入问题执行图谱检索，可配置返回数量、扩展跳数、是否返回 trace。
- 检索结果展示 event 摘要、相关实体、原文片段预览和原文入口。

该页签独立于“文件知识”和“常见问题”，不改变现有文件列表、解析按钮、切片配置和切片抽屉。

## 配置

新增配置默认关闭：

```env
GRAPH_RETRIEVAL_ENABLED=false
GRAPH_RETRIEVAL_TOP_K=5
GRAPH_RETRIEVAL_MAX_HOPS=1
GRAPH_RETRIEVAL_EVENT_TOP_K=30
```

默认关闭时：

- 后台图谱构建和图谱检索 API 仍可用于管理和调试。
- DeepAgent 不暴露 `graph_search` 工具。
- 现有 BM25、向量检索和聊天问答行为不变。

需要让 Agent 在问答中主动使用图谱检索时，将 `GRAPH_RETRIEVAL_ENABLED=true` 写入后端 `.env` 并重启服务。

## 检索流程

图谱检索 fast mode 的当前实现：

1. 使用用户 query 在实体名称中做关键词匹配。
2. 通过实体找到关联 event。
3. 按 `max_hops` 沿 event 的实体继续扩展候选 event。
4. 对候选 event 使用 query embedding 与 event content embedding 做粗排。
5. 回取 event 绑定的原文 chunk，返回给前端或 Agent。

如果实体没有命中，会降级用 event 标题关键词召回；如果仍无命中，则返回空结果，不影响现有 BM25/vector 检索。

## 验证建议

后端：

```bash
cd /Users/zcy/Desktop/open-qa/backend
uv run alembic upgrade head
python3 -m pytest
```

前端：

```bash
cd /Users/zcy/Desktop/open-qa/frontend
npm run build
```

手工验证：

1. 进入某个已有已解析文档的知识库详情页。
2. 打开“图谱检索”页签。
3. 点击“构建图谱”，确认进度日志最终显示完成。
4. 输入涉及多个实体或流程关系的问题，确认能返回 event、实体和原文片段。
5. 回到“文件知识”页签，确认原有上传、解析、查看切片功能不受影响。
