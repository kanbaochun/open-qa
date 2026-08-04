# Open QA 项目说明

## 1. 项目概况

Open QA 是一个通用知识问答系统，提供普通 LLM 对话、基于知识库的 RAG 问答、咨询机器人配置、质检标注和后台管理能力。系统支持上传文档构建知识库，将文档解析为 Markdown、抽取图片、切分为检索片段、写入 PostgreSQL/pgvector，并在对话时通过智能体工具检索知识片段后生成回答。

当前主要能力：

- LLM 流式对话，支持保存会话、消息、思考内容和工具调用结果。
- 知识库管理，支持创建、列表、详情、删除和切片配置。
- 文档管理，支持上传、预览、下载、解析、切片配置、查看切片和删除。
- 文档解析，支持远程解析服务返回 Markdown、表格和图片。
- 图片入库，解析图片上传到 MinIO，并在切片 Markdown 中替换为可访问图片 URL。
- RAG 检索，文档切片向量化后写入 PostgreSQL/pgvector，智能体可调用向量检索、BM25 检索和图谱检索工具辅助回答。
- 咨询机器人配置，支持机器人欢迎语、提示词、知识库绑定、敏感词策略和服务记录。
- 后台管理能力，包含账号权限、菜单权限、质检反馈、自动标注、敏感词库、技能管理等模块。
- 删除清理，删除文档或知识库时会清理数据库记录、本地文件、向量字段关联数据、MinIO 原文件和解析图片。

## 2. 技术架构

### 2.1 技术栈

| 层面          | 技术                              |
|-------------|---------------------------------|
| 后端框架        | FastAPI、异步接口、SSE 流式响应           |
| 后端 ORM      | SQLAlchemy Async                |
| 数据库/向量数据库        | PostgreSQL + pgvector           |
| 数据迁移        | Alembic                         |
| 对象存储        | MinIO                           |
| Embedding   | text-embedding-v4，OpenAI 兼容接口 |
| LLM         | qwen3.6-flash，DashScope OpenAI 兼容接口 |
| Agent       | deepagents、langchain-openai、LangGraph stream |
| 文档解析        | 远程解析服务 / markitdown / Office 转 PDF |
| 前端          | Vue 3、Vite、TypeScript           |
| UI          | Element Plus                    |
| 状态管理        | Pinia                           |
| Markdown 渲染 | marked、DOMPurify                |
| 依赖管理        | uv、npm                          |

### 2.2 分层结构

```text
frontend
  views/components -> stores -> api client

backend
  api -> services -> core
  api -> schemas
  services -> models
  services -> core
```

后端分层职责：

- `api/`：HTTP 路由、参数校验、SSE 响应、后台任务触发。
- `services/`：业务编排，例如对话 CRUD、文档上传解析、切片、删除清理。
- `core/`：LLM、Embedding、MinIO、Agent 工具、安全认证等基础能力。
- `models/`：SQLAlchemy ORM。
- `schemas/`：Pydantic 请求和响应模型。

前端分层职责：

- `views/`：页面级组件，包括对话页、知识库列表、知识详情页。
- `components/`：侧边栏、消息气泡、输入框、上传组件等。
- `stores/`：Pinia 状态，管理会话、消息、文档、切片和轮询。
- `api/`：axios/fetch 封装，包含 SSE 解析。

### 2.3 核心数据流

文档入库流程：

```text
上传文件
-> 后端保存本地临时文件
-> 上传原文件到 MinIO files/<uid>_<原文件名>
-> 写入 documents 记录，状态 uploaded
-> 用户触发解析
-> 后台任务从 MinIO 下载原文件
-> 调用远程文档解析服务，获取 Markdown 和图片
-> 图片上传到 MinIO images/<文件名>_<uid>/<uid>_<图片名>
-> Markdown 图片引用替换为 MinIO URL
-> 按切片策略生成 chunk
-> 写入 document_chunks
-> 调用 Embedding
-> 写入 document_chunks.embedding(pgvector)
-> 更新 documents.status = completed
```

对话问答流程：

```text
用户发送消息
-> POST /api/chat/stream
-> 读取请求中的 history / knowledge_base_ids / robot_id
-> DeepAgent 流式运行
-> Agent 按需调用 vector_search / bm25_search / find_chunk_by_id
-> SSE 输出 token、thinking、tool_result、done
-> 咨询来源请求保存 ConsultationMetric / ServiceRecord
```

删除清理流程：

```text
删除文档或知识库
-> 收集 documents.minio_object_name
-> 从 document_chunks.chunk_content/search_chunk 中提取当前 MinIO bucket 的 Markdown 图片 URL
-> 删除 document_chunks
-> 通过 PostgreSQL 级联删除对应向量字段数据
-> 删除本地文件
-> 删除 documents / knowledge_bases
-> best-effort 删除 MinIO 原文件和图片
```

MinIO 删除失败只记录日志，不阻断数据库删除。

## 3. 接口介绍

后端统一挂载在 `/api` 下。后台管理接口主要依赖 `get_current_user` 做签名 token 鉴权，并通过数据库中的用户、角色、菜单和权限表控制访问；公开咨询接口提供 `public-*` 变体。

### 3.1 健康检查

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 应用健康检查 |
| GET | `/api/knowledge/health` | 知识库数量、文档数量检查 |

### 3.2 对话接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/chat/stream` | 需要登录的 Agent + RAG 流式对话 |
| POST | `/api/chat/public-stream` | 公开咨询 Agent + RAG 流式对话 |
| POST | `/api/chat/direct-stream` | 需要登录的纯 Agent 流式对话，不绑定知识库 |
| POST | `/api/chat/public-direct-stream` | 公开纯 Agent 流式对话，不绑定知识库 |

`/api/chat/stream` 请求示例：

```json
{
  "content": "请总结这份制度的核心流程",
  "knowledge_base_ids": [1],
  "history": [
    { "role": "user", "content": "这份制度适用哪些场景？" },
    { "role": "assistant", "content": "主要适用于..." }
  ],
  "robot_id": "default",
  "source": "consult"
}
```

SSE 事件：

| event | data | 说明 |
| --- | --- | --- |
| `token` | `{ "content": "..." }` | 模型回答增量 |
| `thinking` | `{ "content": "..." }` | 模型思考内容 |
| `tool_result` | `{ "name": "...", "args": {}, "content": "..." }` | 工具调用结果 |
| `done` | `{ "content": "...", "thinking": "..." }` | 流式结束 |
| `error` | `{ "message": "..." }` | 错误 |

### 3.3 知识库接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/knowledge/bases` | 创建知识库 |
| GET | `/api/knowledge/bases` | 知识库列表 |
| GET | `/api/knowledge/bases/{kb_id}` | 知识库详情 |
| PUT | `/api/knowledge/bases/{kb_id}/chunk-config` | 更新知识库默认切片配置 |
| DELETE | `/api/knowledge/bases/{kb_id}` | 删除知识库及其文档、切片、向量、MinIO 文件 |

创建知识库请求：

```json
{
  "name": "制度知识库",
  "description": "公司制度和流程文档"
}
```

切片配置请求：

```json
{
  "chunk_strategy": "markdown_llm",
  "chunk_config": {
    "max_char": 10000,
    "overlap_lines": 1
  }
}
```

支持的 `chunk_strategy`：

- `markdown_llm`：LLM 辅助 Markdown 语义切片。
- `fixed_length`：固定长度切片。
- `sentence`：按句子聚合。
- `paragraph`：按段落聚合。
- `recursive`：递归分隔符切片。

### 3.4 文档接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/knowledge/bases/{kb_id}/documents` | 上传文档 |
| GET | `/api/knowledge/bases/{kb_id}/documents` | 获取知识库下文档列表 |
| POST | `/api/knowledge/bases/{kb_id}/documents/{doc_id}/parse` | 触发后台解析 |
| PUT | `/api/knowledge/bases/{kb_id}/documents/{doc_id}/chunk-config` | 更新单文档切片配置 |
| DELETE | `/api/knowledge/bases/{kb_id}/documents/{doc_id}` | 删除文档及相关资源 |
| GET | `/api/knowledge/bases/{kb_id}/documents/{doc_id}/preview` | 预览本地文件 |
| GET | `/api/knowledge/bases/{kb_id}/documents/{doc_id}/download` | 下载本地文件 |
| GET | `/api/knowledge/documents/{doc_id}/chunks` | 查看文档切片 |

文档状态：

| 状态 | 说明 |
| --- | --- |
| `uploaded` | 已上传，等待解析 |
| `queued` | 已进入后台解析队列 |
| `parsing` | 正在解析 |
| `chunking` | 正在切片和入库 |
| `completed` | 解析完成 |
| `failed` | 解析失败 |

上传限制：

- 当前允许扩展名由 `backend/app/services/doc_service.py` 中的 `ALLOWED_EXTENSIONS` 控制，常用类型包含 PDF、Word、PPT、Markdown、TXT、OFD 和 Excel。
- `.doc` 和 `.ppt` 老格式不支持直接解析，请先转换为 `.docx` 和 `.pptx` 后上传；`.odt` 和 `.rtf` 当前不支持。
- Excel 会按工作表和行记录转换为可检索文本片段，适合作为结构化问答资料导入。

### 3.5 主要响应模型

`KnowledgeBaseResponse`：

```json
{
  "id": 1,
  "name": "制度知识库",
  "description": "",
  "collection_name": "kb_xxx",
  "chunk_strategy": "markdown_llm",
  "chunk_config": {},
  "created_at": "2026-05-29T10:00:00+08:00",
  "updated_at": "2026-05-29T10:00:00+08:00",
  "document_count": 3
}
```

`DocumentResponse`：

```json
{
  "id": 1,
  "knowledge_base_id": 1,
  "filename": "制度.pdf",
  "file_type": "pdf",
  "minio_object_name": "files/<uid>_制度.pdf",
  "minio_url": "http://.../open-qa/files/<uid>_制度.pdf",
  "status": "completed",
  "chunk_count": 12,
  "chunk_strategy": "markdown_llm",
  "chunk_config": {},
  "created_at": "2026-05-29T10:00:00+08:00"
}
```

`ChunkResponse`：

```json
{
  "id": 1,
  "document_id": 1,
  "filename": "制度.pdf",
  "chunk_index": 0,
  "total_chunks": 12,
  "summary": "流程适用范围和办理节点摘要",
  "chunk_content": "切片正文 Markdown...",
  "search_chunk": "用于检索的文本...",
  "created_at": "2026-05-29T10:00:00+08:00"
}
```

## 4. 数据库设计

### 4.1 conversations

会话表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | integer PK | 会话 ID |
| `title` | varchar(255) | 会话标题 |
| `created_at` | timestamptz | 创建时间 |
| `updated_at` | timestamptz | 更新时间 |

关系：

- `Conversation.messages` 一对多关联 `messages`，级联删除。

### 4.2 messages

消息表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | integer PK | 消息 ID |
| `conversation_id` | integer FK | 所属会话 |
| `role` | varchar(50) | `user` / `assistant` |
| `content` | text | 消息正文 |
| `thinking` | text nullable | 模型思考内容 |
| `tool_calls` | json nullable | 工具调用结果 |
| `created_at` | timestamptz | 创建时间 |

### 4.3 knowledge_bases

知识库表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | integer PK | 知识库 ID |
| `name` | varchar(200) | 知识库名称 |
| `description` | varchar(500) | 描述 |
| `collection_name` | varchar(200) unique | 知识库逻辑标识，历史字段名保留 |
| `chunk_strategy` | varchar(50) | 默认切片策略 |
| `chunk_config` | jsonb | 默认切片配置 |
| `created_at` | timestamptz | 创建时间 |
| `updated_at` | timestamptz | 更新时间 |

### 4.4 documents

文档表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | integer PK | 文档 ID |
| `knowledge_base_id` | integer FK | 所属知识库 |
| `filename` | varchar(500) | 原始文件名 |
| `file_type` | varchar(50) | 文件类型 |
| `file_path` | varchar(1000) | 后端本地保存路径 |
| `minio_object_name` | varchar(1000) nullable | MinIO 原文件对象名 |
| `minio_url` | varchar(1000) nullable | MinIO 原文件公开 URL |
| `status` | varchar(50) | 文档处理状态 |
| `chunk_count` | integer | 切片数量 |
| `chunk_strategy` | varchar(50) | 文档级切片策略 |
| `chunk_config` | jsonb | 文档级切片配置 |
| `created_at` | timestamptz | 创建时间 |

MinIO 原文件对象名规则：

```text
files/<uid>_<原文件名>
```

### 4.5 document_chunks

文档切片表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | integer PK | 切片 ID |
| `document_id` | integer FK | 所属文档 |
| `filename` | varchar(500) | 文件名 |
| `chunk_index` | integer | 切片序号 |
| `total_chunks` | integer | 文档总切片数 |
| `summary` | text | 切片摘要 |
| `chunk_content` | text | 切片正文，包含 Markdown 图片/表格 |
| `search_chunk` | text | 用于检索的拼接文本 |
| `embedding` | vector(EMBEDDING_DIM) nullable | pgvector 向量 |
| `created_at` | timestamptz | 创建时间 |

### 4.6 pgvector 向量数据

当前向量直接存储在 PostgreSQL 的 pgvector 字段中，主要包括：

- `document_chunks.embedding`：文档切片向量。
- `knowledge_faq_chunks.embedding`：FAQ 问答向量。
- `knowledge_graph_entities.embedding`：图谱实体向量。
- `knowledge_graph_events.title_embedding` / `content_embedding`：图谱事件向量。

向量维度来自 `EMBEDDING_DIM`，当前默认 1024。检索时使用 pgvector 的 cosine distance 排序。

## 5. 核心功能模块

### 5.1 对话与 Agent

相关文件：

- `backend/app/api/chat.py`
- `backend/app/core/agent.py`
- `backend/app/services/doc_service.py`
- `backend/app/services/graph_retrieval_service.py`
- `backend/app/services/service_record_service.py`

能力说明：

- 管理端和咨询端 SSE 流式对话。
- SSE 流式响应，支持 token、thinking、tool_result。
- DeepAgent 按需调用知识检索工具。
- 咨询端会保存服务记录和咨询指标。
- 前端当前仍以 localStorage 保存会话历史，并在请求时把 `history` 传给后端。

Agent 工具：

- `vector_search(query, topK)`：基于 pgvector cosine distance 的语义向量检索。
- `bm25_search(query, topK)`：基于 `jieba + rank-bm25` 的关键词检索。
- `find_chunk_by_id(document_id, chunk_index, topK)`：按文件和切片 ID 精确查询上下文。
- `search_uploaded_skills(query, topK)`：检索后台维护的可用技能。
- `graph_search(query, topK, maxHops)`：启用 `GRAPH_RETRIEVAL_ENABLED` 后可用的知识图谱检索。

### 5.2 知识库管理

相关文件：

- `backend/app/api/knowledge.py`
- `frontend/src/views/KnowledgeView.vue`
- `frontend/src/views/KnowledgeDetailView.vue`
- `frontend/src/stores/knowledge.ts`

能力说明：

- 创建知识库时生成 `collection_name` 作为逻辑标识。
- 知识库列表返回文档数量。
- 支持知识库级默认切片策略配置。
- 删除知识库会删除其下所有文档、切片、FAQ、图谱数据和 MinIO 对象。

### 5.3 文档上传与对象存储

相关文件：

- `backend/app/services/doc_service.py`
- `backend/app/core/minio_storage.py`

能力说明：

- 上传文件先落本地 `backend/uploads/`。
- 原文件同步上传 MinIO，固定存储在 `files/` 前缀下。
- 原文件对象名包含 uid 和原文件名，便于排查和避免重名。
- 解析图片存储在按文件名和 uid 生成的目录下。

对象名示例：

```text
files/9c0a..._制度.pdf
images/制度_3b1f.../a7e2..._table_1.png
```

### 5.4 文档解析、图片和表格

相关文件：

- `backend/app/services/doc_service.py`
- `frontend/src/views/KnowledgeDetailView.vue`

能力说明：

- 后端调用远程文档解析服务，要求返回 Markdown 和图片。
- 图片支持 dict/list/base64/data URL 多种返回形态。
- 后端将图片上传到 MinIO，并替换 Markdown 中的图片引用。
- 前端查看切片时使用 `marked + DOMPurify` 渲染 Markdown，因此表格和图片可以直接显示。
- 切片详情按切片序号折叠展示，默认全部折叠。

### 5.5 文档切片

相关文件：

- `backend/app/services/doc_service.py`

切片策略：

- `markdown_llm`：通过 LLM 返回 Markdown 行号区间，适合保留章节、表格和语义完整性。
- `fixed_length`：按固定字符数切片，支持 overlap。
- `sentence`：按句号、问号、感叹号等句子边界聚合。
- `paragraph`：按段落聚合。
- `recursive`：按分隔符递归切分。

格式化后的切片包含：

```text
【文件名】
xxx

【切片摘要】
xxx

【切片正文】
xxx
```

### 5.6 向量入库与检索

相关文件：

- `backend/app/core/embedding.py`
- `backend/app/services/doc_service.py`
- `backend/app/services/graph_retrieval_service.py`

能力说明：

- 文档切片通过 OpenAI 兼容 embedding 服务转向量。
- 向量写入 PostgreSQL pgvector 字段，文档、FAQ 和图谱数据分别保存自己的 embedding。
- 删除文档时通过数据库外键和清理逻辑删除相关切片、FAQ chunk、图谱事件和向量字段数据。
- Agent 可在对话中调用向量检索、BM25 检索、精确切片查询和图谱检索工具获取相关片段。

### 5.7 前端交互

相关文件：

- `frontend/src/views/ChatView.vue`
- `frontend/src/views/KnowledgeView.vue`
- `frontend/src/views/KnowledgeDetailView.vue`
- `frontend/src/components/ThinkingPanel.vue`
- `frontend/src/components/ChatMessage.vue`

能力说明：

- 对话页支持流式输出、Markdown 渲染、思考面板和工具调用详情。
- 知识库列表支持搜索、新建、删除。
- 知识详情页支持文件搜索、上传、预览、解析、查看切片、切片配置、下载、删除。
- 文档解析后前端通过轮询刷新状态。
- 切片抽屉支持 Markdown 图片、表格和折叠查看。

## 6. 配置说明

配置来自 `backend/app/config.py` 和 `backend/.env`。

### 6.1 基础配置

| 变量 | 说明 |
| --- | --- |
| `DB_URL` | PostgreSQL 连接串 |
| `LLM_API_KEY` | LLM API Key |
| `LLM_BASE_URL` | OpenAI 兼容 LLM 地址 |
| `LLM_MODEL` | LLM 模型名 |
| `EMBEDDING_URL` | Embedding 服务地址 |
| `EMBEDDING_API_KEY` | Embedding API Key，未配置时可回退到 LLM API Key |
| `EMBEDDING_BASE_URL` | OpenAI 兼容 Embedding base URL |
| `EMBEDDING_MODEL` | Embedding 模型名 |
| `EMBEDDING_DIM` | 向量维度，需与 pgvector 字段维度一致 |
| `EMBEDDING_BATCH_SIZE` | 单批 embedding 数量 |

### 6.2 MinIO 配置

| 变量 | 说明 |
| --- | --- |
| `MINIO_ENDPOINT` | MinIO endpoint |
| `MINIO_ACCESS_KEY` | 访问 key |
| `MINIO_SECRET_KEY` | Secret key |
| `MINIO_BUCKET` | bucket 名 |
| `MINIO_FILE_PREFIX` | 原文件前缀，当前规范为 `files` |
| `MINIO_IMAGE_PREFIX` | 解析图片前缀，当前为 `images` |
| `MINIO_SECURE` | 是否 HTTPS |
| `MINIO_PUBLIC_BASE_URL` | 对外访问 MinIO 的 base URL |

### 6.3 Office 原文件预览配置

| 变量 | 说明 |
| --- | --- |
| `SOFFICE_BINARY` | `soffice`/LibreOffice 可执行文件路径，留空时自动查找 |
| `OFFICE_PREVIEW_LIBRARY_PATH` | LibreOffice 依赖库路径，动态库缺失时配置，多个路径用系统路径分隔符连接 |

### 6.4 文档解析配置

| 变量 | 说明 |
| --- | --- |
| `DOCUMENT_PARSE_URL` | 远程文档解析服务地址 |
| `DOCUMENT_PARSE_RETURN_MD` | 是否返回 Markdown |
| `DOCUMENT_PARSE_RETURN_IMAGES` | 是否返回图片 |
| `DOCUMENT_PARSE_TABLE_ENABLE` | 是否启用表格解析 |
| `DOCUMENT_PARSE_FORMULA_ENABLE` | 是否启用公式解析 |
| `DOCUMENT_PARSE_TIMEOUT_SECONDS` | 解析超时时间 |
| `DOCUMENT_PARSE_WORKER_CONCURRENCY` | 后台解析任务并发数 |
| `DOCUMENT_CHUNK_WORKER_CONCURRENCY` | 文档切片/入库链路并发配置 |
| `DOCUMENT_PARSE_ENGINE` | 解析引擎，例如 `markitdown` |

### 6.5 LLM 切片配置

| 变量 | 说明 |
| --- | --- |
| `LLM_CHUNK_MAX_CHAR` | LLM 切片单批最大字符数 |
| `LLM_CHUNK_OVERLAP_LINES` | 批次重叠行数 |
| `LLM_CHUNK_TEMPERATURE` | 切片 LLM temperature |
| `LLM_CHUNK_TOP_K` | 切片 LLM top_k |
| `LLM_CHUNK_ENABLE_THINKING` | 切片时是否开启 thinking |
| `LLM_CHUNK_CONCURRENCY` | LLM 切片并发数 |

### 6.6 图谱检索配置

| 变量 | 说明 |
| --- | --- |
| `GRAPH_RETRIEVAL_ENABLED` | 是否启用图谱检索工具 |
| `GRAPH_RETRIEVAL_TOP_K` | 图谱检索默认召回数量 |
| `GRAPH_RETRIEVAL_MAX_HOPS` | 图谱扩展跳数 |
| `GRAPH_RETRIEVAL_EVENT_TOP_K` | 图谱候选事件召回数量 |

## 7. 启动与验证

### 7.1 基础服务

```bash
docker compose up -d
```

当前 `docker-compose.yml` 会启动 PostgreSQL(pgvector 镜像)、MinIO 和 MinIO bucket 初始化任务。

### 7.2 后端

```bash
cd backend
uv sync --extra dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

后端地址：

- API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`

### 7.3 前端

```bash
cd frontend
npm install
npm run dev
```

前端地址：

- `https://localhost:8001`（开发环境使用自签名证书，首次访问需在浏览器中信任）

### 7.4 常用检查

```bash
cd backend
uv run python -m compileall app
uv run pytest

cd frontend
npm run build
```

## 8. 当前注意事项

- 当前向量主链路使用 PostgreSQL + pgvector，不需要单独部署 Milvus；`pymilvus` 仍在依赖中，属于待清理或待明确用途的历史依赖。
- `collection_name` 当前是知识库逻辑标识，并不对应外部 Milvus collection。
- `/api/chat/stream` 和 `/api/chat/public-stream` 是当前主要 RAG/Agent 流式接口；项目中没有独立的传统 `/api/chat/rag` prompt 拼接接口。
- `bm25_search` 使用 `jieba + rank-bm25` 在数据库取出的候选切片上计算关键词相关性，不依赖 Milvus sparse 字段。
- 文档解析队列当前是进程内 `asyncio.Queue`，适合单进程部署；多 worker 或多实例生产部署建议改为 DB/Redis 支持的持久化任务队列。
- Agent 普通对话和 LLM Wiki 存在共享工作目录使用场景，并发隔离需要继续加强。
- MinIO 删除是 best-effort，删除失败不会回滚数据库删除。
- `preview` 和 `download` 当前读取后端本地文件路径，不直接从 MinIO 返回。
- 认证已接入数据库账号、角色、菜单和权限，但 token secret 仍为代码默认值，生产部署前必须改为环境变量并轮换默认密钥。
- `backend/pyproject.toml` 当前限制 Python `>=3.12.12, <=3.12.13`，本地和 CI 需要使用一致版本。
