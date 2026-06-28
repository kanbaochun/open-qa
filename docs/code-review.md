# Open QA 代码 Review

评审时间：2026-06-28
评审范围：`backend/app`、`frontend/src`、`README.md`、`docker-compose.yml`、`backend/pyproject.toml`

## 结论概览

当前代码已经从最初的通用 RAG 原型扩展为一套“后台配置 + 多机器人咨询 + 知识库解析 + pgvector 检索 + 图谱检索预留 + 质检/标注/敏感词/服务记录”的业务系统。主流程能看出清晰分层，前后端模块也基本按 `api / services / core / models / schemas` 和 `views / stores / api / components` 组织。

但仓库里仍有几类需要优先处理的问题：敏感配置硬编码、认证 token secret 固定、README 与现状不一致、文档解析队列仅适合单进程、解析并发配置取错字段、Agent 共享工作目录有并发污染风险、后端大服务文件职责过宽、前端会话仍主要落 localStorage、自动任务/解析任务缺少分布式锁和可观测性。

建议优先级：先处理安全和配置，其次修复队列/并发类真实 bug，再做服务拆分和测试补齐。

## 主要发现

### P0：敏感配置和密钥进入代码与示例配置

涉及文件：

- `backend/app/config.py`
- `backend/.env.example`
- `docker-compose.yml`
- `backend/app/core/security.py`

问题：

- `LLM_API_KEY`、`EMBEDDING_API_KEY`、`DB_URL`、`MINIO_SECRET_KEY` 在 `Settings`、`.env.example` 和 compose 文件中都有真实或类真实默认值。
- `TOKEN_SECRET = "open-qa-local-auth-secret"` 写死在代码里。虽然当前账号体系已接入数据库用户表和 `token_version`，但所有环境共享同一签名密钥仍会导致 token 可跨环境互通，也不便于轮换。
- MinIO root 密码和应用配置使用同一类明文默认值，后续很容易被复制到测试/生产环境。

建议：

- 敏感字段改为必填环境变量，默认值只保留明显不可用占位符。
- 增加 `TOKEN_SECRET`/`SECRET_KEY` 配置项，并在启动时校验生产环境不得使用默认 secret。
- `.env.example` 只写变量名和占位格式，不写真实服务地址、真实 key 或真实密码。
- 对已进入提交历史的 key/password 做轮换。

### P0：README 多处描述仍停留在 Milvus 版本，和当前 pgvector 实现不一致

涉及文件：

- `README.md`
- `backend/app/models/knowledge.py`
- `backend/app/services/doc_service.py`
- `backend/pyproject.toml`

问题：

- 当前 `DocumentChunk`、FAQ chunk、图谱实体/事件 embedding 都使用 `pgvector.sqlalchemy.Vector` 存在 PostgreSQL 中，不存在 `backend/app/core/vector_store.py`，也没有 Milvus collection 创建/删除逻辑。
- README 仍写“写入 Milvus collection”“删除 Milvus 向量”“Milvus sparse 字段”“VectorStore.ensure_collection()”，会误导部署和排障。
- `pymilvus` 仍在依赖中，但代码主链路未使用，属于依赖和文档的漂移。

建议：

- README 统一改为 PostgreSQL + pgvector。
- 明确 `collection_name` 当前只是知识库逻辑标识，不是外部 Milvus collection。
- 如果确定不再使用 Milvus，清理 `pymilvus` 依赖和相关文档；如果要保留 Milvus 路线，应补回明确的 vector store 抽象。

### P1：文档解析队列并发配置使用了错误字段

涉及文件：

- `backend/app/services/parse_queue.py`
- `backend/app/config.py`

问题：

`start_parse_worker()` 使用 `settings.DOCUMENT_CHUNK_WORKER_CONCURRENCY` 作为解析 worker 数量。当前默认配置里 `DOCUMENT_PARSE_WORKER_CONCURRENCY=2`、`DOCUMENT_CHUNK_WORKER_CONCURRENCY=10`，结果解析队列会启动 10 个 worker，而不是预期的 2 个。

影响：

- 远程解析服务、MinIO、数据库和 embedding 服务可能被意外打满。
- 线上调小 `DOCUMENT_PARSE_WORKER_CONCURRENCY` 不会生效，容易误判限流策略。

建议：

- 解析队列 worker 数使用 `DOCUMENT_PARSE_WORKER_CONCURRENCY`。
- 切片/embedding 内部并发再单独使用 `DOCUMENT_CHUNK_WORKER_CONCURRENCY` 或 `LLM_CHUNK_CONCURRENCY`。
- 给启动日志同时打印 parse/chunk 两类并发，减少配置误读。

### P1：进程内解析队列不适合多 worker 或多实例部署

涉及文件：

- `backend/app/services/parse_queue.py`
- `backend/app/main.py`

问题：

解析队列使用进程内 `asyncio.Queue` 和内存 `_queued_doc_ids`。当 uvicorn/gunicorn 开多 worker，或部署多个后端实例时，同一文档可能被重复消费；进程重启时内存队列也会丢失。启动时重捞 `queued/parsing/chunking` 可以缓解异常退出，但不能解决多实例互斥。

建议：

- 短期增加 `document_parse_jobs` 表，用 `FOR UPDATE SKIP LOCKED` 做 DB-backed job runner。
- 中期迁移到 Celery/RQ/Arq + Redis 或统一任务系统。
- 文档表保存业务状态，任务表保存重试次数、错误详情、worker 标识、耗时、下次重试时间。

### P1：Agent 共享工作目录存在并发污染风险

涉及文件：

- `backend/app/core/agent.py`
- `backend/app/services/skill_service.py`
- `backend/app/services/llm_wiki_service.py`

问题：

普通 Agent 默认使用共享 `backend/app/data/tmp`，LLM Wiki 使用固定 `LLM_WIKI_DIR`。`sync_agent_skill_files()` 每次会删除并重建工作目录下的技能虚拟目录。多个 SSE 请求并发时，后一个请求可能删除前一个请求正在使用的技能文件；LLM Wiki 触发又依赖关键词判断，进一步放大共享目录风险。

建议：

- 普通对话为每次请求创建独立 run 目录，例如 `data/tmp/agent-runs/{request_id}`，结束后清理。
- 技能文件使用只读版本化目录或复制到请求级目录，避免删除共享目录。
- LLM Wiki 目录仅用于明确的 Wiki 管理入口，不建议靠普通用户问题关键词自动切换。

### P1：后端大服务和厚路由继续放大维护成本

涉及文件：

- `backend/app/services/doc_service.py`
- `backend/app/api/knowledge.py`
- `backend/app/services/annotation_service.py`

问题：

- `doc_service.py` 已超过 2500 行，覆盖上传、解析、Office 转换、图片回填、切片、FAQ、embedding、检索、删除清理、Excel 行转 chunk 等多条链路。
- `knowledge.py` 超过 1100 行，路由层包含 HTML 预览、CSV/FAQ 导入、切片编辑、检索、图谱任务等实现细节。
- `annotation_service.py` 同时混有文件兜底存储、数据库模型、自动标注调度、LLM 判定、证据检索等逻辑。

建议拆分：

- `document_storage_service.py`：本地文件、MinIO 原文件、图片对象、删除清理。
- `document_parser_service.py`：远程解析、markitdown、Office 转 PDF。
- `chunking_service.py`：切片策略和 chunk DTO。
- `embedding_service.py`：批量向量化、限流、重试。
- `retrieval_service.py`：pgvector、BM25、混合召回、图谱召回入口。
- `faq_service.py`：FAQ CRUD、导入导出、FAQ chunk。
- `document_ingestion_service.py`：解析入库编排。
- `renderers/document_preview.py`：预览 HTML/Markdown 清洗。

### P1：异步接口中仍混用同步外部调用

涉及文件：

- `backend/app/core/embedding.py`
- `backend/app/services/doc_service.py`
- `backend/app/services/graph_retrieval_service.py`

问题：

Embedding client 使用同步 OpenAI SDK，并在多处通过 `asyncio.to_thread(get_embeddings, ...)` 包装；但 `search_chunks_by_embedding()` 中仍直接调用 `get_embeddings([query])[0]`，会阻塞事件循环。MinIO、Office 转换、markitdown、LLM 切片等阻塞点也分散在服务层。

建议：

- Embedding 封装为 async client，或统一通过 bounded thread pool 调用。
- 对所有外部服务建立统一超时、重试、并发限制和错误类型。
- 检索路径尤其要避免同步 embedding 阻塞 SSE 请求。

### P1：CORS 与 token 存储策略偏宽

涉及文件：

- `backend/app/main.py`
- `frontend/src/stores/auth.ts`
- `frontend/src/api/client.ts`

问题：

- FastAPI CORS 当前 `allow_origins=["*"]` 且 `allow_credentials=True`。这个组合在浏览器侧行为并不理想，也不适合生产。
- 前端 token、用户资料、权限菜单均存在 localStorage，一旦出现 XSS，token 容易被读取。

建议：

- 增加 `CORS_ORIGINS` 配置，生产环境显式列出允许域名。
- token 考虑 httpOnly Cookie 或至少缩短 TTL、增加 refresh/rotation。
- 配合 CSP、DOMPurify 使用边界和依赖升级策略降低 XSS 风险。

### P2：前端对话数据仍主要保存在 localStorage

涉及文件：

- `frontend/src/stores/chat.ts`
- `backend/app/models/chat.py`
- `backend/app/api/chat.py`

问题：

前端 `openqa.chat.conversations` 保存完整对话、thinking 和 tool calls。后端虽然有会话/消息模型的迁移痕迹，但当前主对话流接口主要接收前端传来的 `history`，没有真正以服务端会话为主。

影响：

- 浏览器容量上限和序列化成本会随对话变大而暴露。
- 无法跨设备恢复，服务端审计和质检难以复用完整上下文。
- localStorage 数据和服务端服务记录/质检记录可能出现不一致。

建议：

- 聊天接口接收 `conversation_id`，后端持久化 user/assistant 消息、thinking、tool calls。
- 前端 Pinia 只保留当前页面状态和短期缓存。
- 咨询端游客会话可以保留短期本地缓存，但应和服务端 `service_records` 建立可追踪关联。

### P2：API schema 仍不完整

涉及文件：

- `backend/app/api/chat.py`
- `backend/app/api/consult_page.py`
- `backend/app/services/quality_service.py`

问题：

`/api/chat/stream`、`/api/chat/public-stream`、`/api/chat/direct-stream` 等核心接口仍直接接收 `body: dict`，手工解析 `content/history/source/user_type/robot_id/knowledge_base_ids`。这会让 OpenAPI 文档不准确，前端类型也难以自动同步。

建议：

- 为 chat stream/direct stream 定义 Pydantic 请求模型。
- 为 SSE event payload 定义结构化模型或至少维护 TypeScript/Python 对齐文档。
- 对 `source`、`user_type`、`robot_id`、`knowledge_base_ids` 做枚举、长度和权限约束。

### P2：自动标注调度缺少跨实例锁

涉及文件：

- `backend/app/main.py`
- `backend/app/services/annotation_service.py`

问题：

应用启动后每个进程都会创建 `_annotation_scheduler()`，每 60 秒调用 `run_scheduled_auto_annotation_if_due()`。在多 worker/多实例部署时，可能重复触发自动标注。当前设置表可以记录 running 状态，但没有看到数据库级锁或任务租约机制。

建议：

- 调度任务与 API 服务解耦，单独部署 worker/scheduler。
- 或在 DB 中增加 advisory lock / lease 字段，确保同一时间只有一个实例执行。
- 标注任务增加幂等键，避免重复生成。

### P2：依赖、运行版本和测试体系需要收敛

涉及文件：

- `backend/pyproject.toml`
- `frontend/package.json`
- `backend/app/tests`

问题：

- Python 版本限制为 `>=3.12.12, <=3.12.13`，过窄，不利于本地和 CI 复现。
- `pymilvus` 与当前 pgvector 主链路不匹配。
- `backend/app/tests` 多为手工脚本/实验脚本，缺少可自动断言的 pytest 测试。
- README 旧的测试命令引用了不存在的测试文件。

建议：

- 若确认使用 Python 3.12，改为 `>=3.12,<3.13`；如需支持 3.10+，要实际跑依赖兼容性。
- 清理未使用依赖或补齐使用说明。
- 补最小测试集：配置加载、认证、知识库 CRUD、切片策略、pgvector 检索、SSE parser、解析队列状态机。

## 建议落地顺序

1. 安全配置治理：移除真实 key/password，新增 `TOKEN_SECRET` 配置，更新 `.env.example`。
2. 文档校准：README 全部改为 PostgreSQL + pgvector，清理 Milvus 残留描述。
3. 真实 bug 修复：解析 worker 使用 `DOCUMENT_PARSE_WORKER_CONCURRENCY`。
4. 并发隔离：解析任务改 DB-backed job；Agent 请求级工作目录。
5. 服务拆分：先从 `doc_service.py` 抽 storage/parser/chunking/retrieval。
6. 测试补齐：先覆盖解析队列、检索、认证和 chat SSE 这些高风险链路。

## 验证建议

```bash
cd backend
uv sync --extra dev
uv run alembic upgrade head
uv run python -m compileall app
uv run pytest

cd ../frontend
npm install
npm run build
```

本次 review 重点是静态代码阅读和文档校准，未连接真实 PostgreSQL、MinIO、LLM、Embedding 服务做端到端验证。
