# Open QA 项目说明

## 1. 项目概况

Open QA 是一个通用知识问答系统，提供普通 LLM 对话和基于知识库的问答能力。系统支持上传文档构建知识库，将文档解析为 Markdown、抽取图片、切分为检索片段、写入向量库，并在对话时通过智能体工具检索知识片段后生成回答。

当前主要能力：

- LLM 流式对话，支持保存会话、消息、思考内容和工具调用结果。
- 知识库管理，支持创建、列表、详情、删除和切片配置。
- 文档管理，支持上传、预览、下载、解析、切片配置、查看切片和删除。
- 文档解析，支持远程解析服务返回 Markdown、表格和图片。
- 图片入库，解析图片上传到 MinIO，并在切片 Markdown 中替换为可访问图片 URL。
- RAG 检索，文档切片向量化后写入 Milvus，智能体可调用检索工具辅助回答。
- 删除清理，删除文档或知识库时会清理数据库记录、本地文件、Milvus 向量、MinIO 原文件和解析图片。

## 2. 技术架构

### 2.1 技术栈

| 层面          | 技术                              |
|-------------|---------------------------------|
| 后端框架        | FastAPI、异步接口、SSE 流式响应           |
| 后端 ORM      | SQLAlchemy Async                |
| 数据库/向量数据库        | PostgreSQL                      |
| 数据迁移        | Alembic                         |
| 对象存储        | MinIO                           |
| Embedding   | bge-m3                          |
| LLM         | DeepSeek-v4-pro，DashScope OpenAI 兼容接口 |
| Agent       | deepagents、langchain-openai、LangGraph stream |
| 文档解析        | mineU文档解析服务                  |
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
- `core/`：LLM、Embedding、Milvus、MinIO、Agent 工具等基础能力。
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
-> 写入 Milvus collection
-> 更新 documents.status = completed
```

对话问答流程：

```text
用户发送消息
-> POST /api/chat/stream
-> 保存 user message
-> 读取会话历史
-> DeepAgent 流式运行
-> Agent 按需调用 vector_search / bm25_search / find_chunk_by_id
-> SSE 输出 token、thinking、tool_result、done
-> 保存 assistant message、thinking、tool_calls
-> 新会话自动生成标题
```

删除清理流程：

```text
删除文档或知识库
-> 收集 documents.minio_object_name
-> 从 document_chunks.content 中提取当前 MinIO bucket 的 Markdown 图片 URL
-> 删除 document_chunks
-> 删除 Milvus 中 fileId 对应向量
-> 删除本地文件
-> 删除 documents / knowledge_bases
-> best-effort 删除 MinIO 原文件和图片
```

MinIO 删除失败只记录日志，不阻断数据库删除。

## 3. 接口介绍

后端统一挂载在 `/api` 下。当前认证依赖 `get_current_user`，认证模块处于预留/简化状态。

### 3.1 健康检查

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 应用健康检查 |
| GET | `/api/knowledge/health` | 知识库数量、文档数量检查 |

### 3.2 对话接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/chat/conversations` | 创建会话，body: `{ "title": "New Chat" }` |
| GET | `/api/chat/conversations?limit=50&offset=0` | 获取会话列表 |
| GET | `/api/chat/conversations/{conv_id}` | 获取会话详情和消息 |
| PATCH | `/api/chat/conversations/{conv_id}` | 更新会话标题 |
| DELETE | `/api/chat/conversations/{conv_id}` | 删除会话 |
| GET | `/api/chat/conversations/{conv_id}/messages` | 获取会话消息 |
| POST | `/api/chat/stream` | Agent 流式对话 |
| POST | `/api/chat/rag` | RAG 对话入口，当前复用 `/stream` |

`/api/chat/stream` 请求示例：

```json
{
  "content": "请总结这份制度的核心流程",
  "conversation_id": 1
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
| `parsing` | 正在解析 |
| `chunking` | 正在切片和入库 |
| `completed` | 解析完成 |
| `failed` | 解析失败 |

上传限制：

- 当前允许扩展名：`.pdf`、`.doc`、`.docx`、`.ppt`、`.pptx`、`.md`、`.txt`、`.markdown`。
- `.doc` 和 `.ppt` 解析前会通过 LibreOffice 转换为 PDF，部署环境需要安装 `soffice` 或 `libreoffice` 并加入 `PATH`。
- 前端部分上传入口也包含 Excel 展示逻辑，但后端 `ALLOWED_EXTENSIONS` 当前未放开 `.xlsx`。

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
  "chunk_index": 0,
  "content": "【文件名】\\n制度\\n\\n【切片摘要】...",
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
| `collection_name` | varchar(200) unique | Milvus collection 名称 |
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
| `chunk_index` | integer | 切片序号 |
| `content` | text | 切片内容，包含文件名、摘要、正文和 Markdown 图片/表格 |
| `created_at` | timestamptz | 创建时间 |

### 4.6 Milvus 向量数据

每个知识库有独立 collection，名称来自 `knowledge_bases.collection_name`。默认 collection 为配置项 `COLLECTION_NAME`。

字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | INT64 auto id | 主键 |
| `embeddings` | FLOAT_VECTOR | 向量，维度来自 embedding 模型 |
| `fileId` | VARCHAR | 文档 ID |
| `fileName` | VARCHAR | 文件名 |
| `chunkId` | VARCHAR | 切片序号 |
| `chunk` | VARCHAR | 切片内容 |

索引：

- `embeddings` 使用 COSINE 相似度。

## 5. 核心功能模块

### 5.1 对话与 Agent

相关文件：

- `backend/app/api/chat.py`
- `backend/app/services/chat_service.py`
- `backend/app/core/agent.py`
- `backend/app/core/tools.py`

能力说明：

- 会话 CRUD 和消息持久化。
- SSE 流式响应，支持 token、thinking、tool_result。
- DeepAgent 按需调用知识检索工具。
- 工具调用和思考内容会保存到 assistant message。
- 新会话首轮对话后会尝试自动生成标题。

Agent 工具：

- `vector_search(query, topK)`：语义向量检索。
- `bm25_search(query, topK)`：关键词检索，当前依赖 Milvus sparse 字段。
- `find_chunk_by_id(fileId, chunkId, topK)`：按文件和切片 ID 精确查询上下文。

### 5.2 知识库管理

相关文件：

- `backend/app/api/knowledge.py`
- `frontend/src/views/KnowledgeView.vue`
- `frontend/src/views/KnowledgeDetailView.vue`
- `frontend/src/stores/knowledge.ts`

能力说明：

- 创建知识库时生成独立 Milvus collection 名称。
- 知识库列表返回文档数量。
- 支持知识库级默认切片策略配置。
- 删除知识库会删除其下所有文档、切片、向量和 MinIO 对象。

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
- `backend/app/core/vector_store.py`
- `backend/app/core/tools.py`

能力说明：

- 文档切片通过 bge-m3 embedding 服务转向量。
- 向量写入 Milvus，字段包含 fileId、fileName、chunkId、chunk。
- 删除文档时按 fileId 删除对应向量。
- Agent 可在对话中调用检索工具获取相关片段。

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
| `EMBEDDING_MODEL` | Embedding 模型名 |
| `MILVUS_URI` | Milvus 地址 |
| `MILVUS_DB_NAME` | Milvus database |
| `COLLECTION_NAME` | 默认 collection |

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

### 6.3 文档解析配置

| 变量 | 说明 |
| --- | --- |
| `DOCUMENT_PARSE_URL` | 远程文档解析服务地址 |
| `DOCUMENT_PARSE_RETURN_MD` | 是否返回 Markdown |
| `DOCUMENT_PARSE_RETURN_IMAGES` | 是否返回图片 |
| `DOCUMENT_PARSE_TABLE_ENABLE` | 是否启用表格解析 |
| `DOCUMENT_PARSE_FORMULA_ENABLE` | 是否启用公式解析 |
| `DOCUMENT_PARSE_TIMEOUT_SECONDS` | 解析超时时间 |
| `DOCUMENT_CONVERT_TIMEOUT_SECONDS` | Office 旧格式转 PDF 超时时间 |

### 6.4 LLM 切片配置

| 变量 | 说明 |
| --- | --- |
| `LLM_CHUNK_MAX_CHAR` | LLM 切片单批最大字符数 |
| `LLM_CHUNK_OVERLAP_LINES` | 批次重叠行数 |
| `LLM_CHUNK_TEMPERATURE` | 切片 LLM temperature |
| `LLM_CHUNK_TOP_K` | 切片 LLM top_k |
| `LLM_CHUNK_ENABLE_THINKING` | 切片时是否开启 thinking |

## 7. 启动与验证

### 7.1 后端

```bash
cd backend
uv sync --extra dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

后端地址：

- API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`

### 7.2 前端

```bash
cd frontend
npm install
npm run dev
```

前端地址：

- `http://localhost:5173`

### 7.3 常用检查

```bash
cd backend
uv run python -m pytest app/tests/test_minio_cleanup.py app/tests/test_doc_chunk_segments.py
uv run python -m compileall app

cd frontend
npm run build
```

## 8. 当前注意事项

- 后端允许的上传扩展名不包含 `.xlsx`，如需 Excel 入库需要同步修改 `ALLOWED_EXTENSIONS`、解析链路和前端 accept。
- `/api/chat/rag` 当前复用 Agent 流式接口，不是单独的传统 RAG prompt 拼接接口。
- `bm25_search` 当前使用 Milvus 的 `sparse` 字段，但 `VectorStore.ensure_collection()` 中主要定义了 dense vector 字段，若要稳定使用 BM25，需要补齐 sparse schema 和入库逻辑。
- MinIO 删除是 best-effort，删除失败不会回滚数据库删除。
- `preview` 和 `download` 当前读取后端本地文件路径，不直接从 MinIO 返回。
- `auth` 模块为预留能力，当前项目还没有完整用户体系。
