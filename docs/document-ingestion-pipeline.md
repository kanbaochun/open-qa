# 文档解析、切片与落库流程

> 本文按当前仓库代码梳理，最后核对日期：2026-08-04。重点描述已实际生效的主链路，并单独标出“代码存在但主流程未使用”的能力和已知问题。

## 1. 先说结论

当前文档入库分成两个独立阶段：

1. **上传阶段**只校验文件、保存原文件并创建 `documents` 记录，状态为 `uploaded`，不会自动解析。
2. **解析阶段**由用户单独触发。接口先将文档标记为 `queued`，再放入进程内异步队列；worker 依次完成 MinIO 下载、内容解析、切片、摘要生成、Embedding 和数据库写入。

当前实际存储关系如下：

| 数据 | 实际落点 | 说明 |
| --- | --- | --- |
| 原始文件 | 本地 `backend/uploads/` + MinIO | 同一份原文件保存两份；解析时以 MinIO 为准 |
| 解析后的完整 Markdown | PostgreSQL `documents.parsed_markdown` | 解析完成、进入切片前即保存；可在切片页面预览或下载 |
| 解析产生的图片 | MinIO `images/...` | URL 被写回 Markdown，最终随切片正文落库 |
| 文档元数据和状态 | PostgreSQL `documents` | 包括文件名、MinIO 地址、状态、切片数和错误信息 |
| 切片、摘要、检索文本 | PostgreSQL `document_chunks` | 每个切片一行 |
| 稠密向量 | PostgreSQL `document_chunks.embedding` | `pgvector Vector(1024)` |

虽然 `AGENTS.md` 和依赖中仍有 Milvus 痕迹，但当前主链路没有 Milvus 客户端、collection 创建或 Milvus 写入逻辑。`knowledge_bases.collection_name` 目前只是保留的逻辑标识。本文所说的“向量落库”均指 **PostgreSQL + pgvector**。

## 2. 主流程总览

```mermaid
flowchart TD
    A[前端选择文件] --> B[POST /api/knowledge/bases/{kb_id}/documents]
    B --> C[扩展名校验]
    C --> D[写 backend/uploads/UUID.ext]
    D --> E[上传原文件到 MinIO files/...]
    E --> F[插入 documents: uploaded]

    F --> G[用户触发 parse 或 parse-batch]
    G --> H[documents: queued]
    H --> I[进程内 asyncio.Queue]
    I --> J[parse worker]
    J --> K[从 MinIO 下载原文件]
    K --> L[documents: parsing]
    L --> M{文件类型}
    M -->|CSV/XLSX| N[按表格记录直接构造切片]
    M -->|其他格式| O[解析成 Markdown]
    O --> O1[保存完整 Markdown 与解析元数据]
    O1 --> P[documents: chunking]
    N --> P
    P --> Q[生成 ChunkItem: summary + content]
    Q --> R[组装 search_chunk]
    R --> S[Embedding 服务批量向量化]
    S --> T[事务内删除旧切片并插入新切片]
    T --> U[documents: completed + chunk_count]

    C -.失败.-> X[请求失败或 documents: failed]
    K -.失败.-> X
    O -.失败.-> X
    Q -.失败.-> X
    S -.失败.-> X
    T -.失败.-> X
```

主入口与实现文件：

| 层次 | 文件 | 关键入口 |
| --- | --- | --- |
| API | `backend/app/api/knowledge.py` | `upload_document`、`parse_kb_document`、`parse_kb_documents_batch` |
| 上传和解析服务 | `backend/app/services/doc_service.py` | `save_document_bytes`、`parse_document_to_kb` |
| 后台队列 | `backend/app/services/parse_queue.py` | `enqueue_document_parse`、`_parse_worker` |
| 原文件/图片存储 | `backend/app/core/minio_storage.py` | `upload_file_bytes`、`upload_image_bytes`、`download_object_bytes` |
| Embedding | `backend/app/core/embedding.py` | `get_embeddings` |
| ORM | `backend/app/models/knowledge.py` | `Document`、`DocumentChunk` |
| 启停恢复 | `backend/app/main.py` | `lifespan` |

## 3. 阶段一：上传并登记文档

### 3.1 API 行为

- 文件上传：`POST /api/knowledge/bases/{kb_id}/documents`
- 在线创建 Markdown：`POST /api/knowledge/bases/{kb_id}/documents/markdown`
- 两个接口最终都调用 `save_document_bytes`。
- 上传成功只代表原文件与文档记录保存成功，返回状态为 `uploaded`。

后端按扩展名允许以下类型：

```text
pdf, doc, docx, docm, ppt, pptx, pptm, ofd, ods, wps,
md, markdown, txt,
xlsx, csv,
png, jpg, jpeg, gif, bmp, webp, tif, tiff
```

校验只看文件名扩展名，不检查 MIME 与文件魔数。前端限制 50 MB，但后端上传接口没有对应的大小限制，所以 50 MB 不是服务端安全边界。

### 3.2 保存顺序

`save_document_bytes` 的实际顺序是：

1. 查询知识库是否存在。
2. 校验扩展名。
3. 读取全部文件字节到内存。
4. 写本地 `backend/uploads/{uuid}{ext}`。
5. 同步上传 MinIO；同步 SDK 通过 `asyncio.to_thread` 避免阻塞事件循环。
6. 插入 `documents` 记录并提交。

MinIO 原文件对象名形如：

```text
files/{uuid}_{安全化并截断后的原文件名.ext}
```

`documents` 初始关键字段：

| 字段 | 初值/来源 |
| --- | --- |
| `knowledge_base_id` | URL 中的知识库 ID |
| `filename` | 原文件名 |
| `file_type` | 去掉点号的扩展名 |
| `file_path` | 本地 UUID 文件路径 |
| `minio_object_name` / `minio_url` | MinIO 上传结果 |
| `status` | `uploaded` |
| `error_message` | `NULL` |
| `chunk_count` | `0` |
| `chunk_strategy` | `markdown_llm` |
| `chunk_config` | `{"max_char": 10000, "overlap_lines": 1}` |

### 3.3 上传阶段的事务边界

- MinIO 上传失败时会删除刚写入的本地文件，不创建数据库记录。
- 数据库插入发生在本地和 MinIO 写入之后；若数据库提交失败，当前代码没有补偿删除，可能留下本地文件和 MinIO 孤儿对象。
- 本地文件不是解析输入。解析阶段始终根据 `minio_object_name` 重新从 MinIO 下载，因此缺少 MinIO 信息的旧记录会被直接标记为 `failed`。

## 4. 阶段二：提交解析任务与状态机

### 4.1 单个与批量提交

- 单个解析：`POST /api/knowledge/bases/{kb_id}/documents/{doc_id}/parse`
- 批量解析：`POST /api/knowledge/bases/{kb_id}/documents/parse-batch`
- 两者均返回 HTTP `202 Accepted`，表示任务已接收，不表示解析已经完成。
- 前端每 2 秒轮询文档列表，最多 120 次，观察状态变化。

批量接口未传 `document_ids` 时，只选择 `uploaded` 和 `failed` 文档。显式传 ID 时可重新提交任意非活动状态文档。处于 `queued`、`parsing`、`chunking` 的文档不会重复计入 `queued` 数量，但仍会尝试放入队列；进程内集合会按 `doc_id` 去重。

### 4.2 状态变化

```text
uploaded ──提交解析──> queued ──worker开始解析──> parsing
    ^                                               │
    │                                               v
failed <──────────── 任一步异常 ─────────────── chunking
                                                    │
                                                    v
                                                completed
```

状态含义：

| 状态 | 含义 |
| --- | --- |
| `uploaded` | 原文件和文档记录已保存，尚未提交解析 |
| `queued` | 已提交后台队列，等待 worker |
| `parsing` | 正在下载/解析原文件，或占用解析并发槽 |
| `chunking` | 内容解析完成，正在切片、生成摘要、向量化并落库 |
| `completed` | 新切片写入完成，允许参与检索 |
| `failed` | 任一步失败；具体原因写入 `error_message` |

重新解析时，提交阶段就会清空 `error_message`、`chunk_count` 以及上一版 Markdown 解析结果，避免预览到与本次任务不一致的旧中间产物。旧切片并不会在此时删除，而是在新向量全部生成成功之后，于落库事务中统一替换。

### 4.3 队列模型与重启恢复

当前队列是单进程内的 `asyncio.Queue`：

- worker 数由 `DOCUMENT_PARSE_WORKER_CONCURRENCY` 控制，默认 2。
- `parse_document_to_kb` 内还有同一并发数的 semaphore，限制真正进入解析区的任务数。
- 应用启动时会查询状态仍为 `queued/parsing/chunking` 的文档并重新入队。
- 应用关闭时只取消 worker；任务状态不会主动回滚，下一次启动依赖上述重入队机制恢复。

这套模型只适合单进程/单实例。多 worker 或多实例部署时，每个进程都有独立队列和去重集合，可能重复处理同一文档；代码注释也明确建议届时改用 Redis/Celery 或数据库任务表。

## 5. 文档解析：统一产出 Markdown

除 CSV/XLSX 外，解析目标都是 Markdown 字符串。不同格式的实际分支如下：

| 格式 | 当前解析路径 | 重要细节 |
| --- | --- | --- |
| `.md/.markdown/.txt` | 直接解码 | 先尝试 `utf-8-sig`，失败后用 UTF-8 replacement 字符容错；不自动识别 GBK 等编码 |
| `.doc/.docx/.docm` | 默认 LibreOffice 转 PDF，再走 PDF 解析 | `DOCUMENT_OFFICE_PARSE_MODE=pdf` 时调用 `soffice --headless`；转换后的 PDF 使用 `DOCUMENT_PARSE_ENGINE`，可读文本走 `readable_pdf`，扫描内容自动回退 VLM |
| `.ppt/.pptx/.pptm` | 默认 LibreOffice 转 PDF，再走 PDF 解析 | 每张幻灯片转换为 PDF 页面，后续与普通 PDF 共用解析、图片、切片和落库过程 |
| `.wps` | 本地 WPS 分支 | 若是 docx-like ZIP 则按 DOCX 解析；否则从二进制中抽取 UTF-16LE/ASCII 可读文本，扫描件、加密或复杂压缩内容可能失败 |
| `.pdf` | 可读 PDF 本地解析，扫描版回退 MinerU VLM | `pdfplumber` 提取正文和表格，过滤页眉页脚区域；图片经 PyMuPDF/pdfplumber 渲染并上传 MinIO；文本层不可读时切换 `mineru_vlm`，默认使用 `qwen3.6-flash` |
| `.ofd` | 电子发票 XML 优先，否则转 PDF | 当前优先只识别 `original_invoice.xml` 并结构化为 Markdown；其他 OFD 回退 easyofd 转 PDF，再进入 PDF 分支 |
| `.ods` | MarkItDown | 作为普通文档解析，不走逐行表格切片 |
| 图片 | MarkItDown + LLM 图片描述 | 使用专门中文提示词描述主体、文字、表格、票据等，关闭思考取决于配置 |
| `.csv/.xlsx` | 不生成完整 Markdown | 直接进入“每条记录一个切片”的表格专用流程，详见第 6.2 节 |

PDF 本地解析的结构：

- 第一层标题取 PDF metadata title，缺失时取文件名。
- Markdown 不生成人为的 `第 N 页` 标题；页码只保留在内部页级结构和日志元数据中。
- 页面上下约 7.5%（最少 32、最多 72 个 PDF 坐标单位）作为页眉页脚区域过滤。
- 识别到的表格从正文字符中排除，再整体转为 HTML `<table>`，避免正文与表格重复。
- 抽取图片时会过滤不可解码和近乎纯黑的异常图片；单张图片失败不会中断整份 PDF。

所有解析图片上传至独立的 `images/{随机目录}/...`，最终 URL 嵌入 Markdown。完整 Markdown 会在解析成功后、切片开始前写入 `documents.parsed_markdown`，因此即使后续切片或 Embedding 失败，仍可查看本次成功产出的解析中间结果，无需通过切片反向拼接全文。

### 5.1 已存在但未进入主链路的解析代码

- `DOCUMENT_PARSE_URL` 及一组远程解析表单配置仍在，但 `parse_document_content` 不调用远程解析服务。
- `DOCUMENT_OFFICE_PARSE_MODE=legacy` 时不会在统一入口预转换 Office 文件，原字节和文件名会直接交回旧解析注册器；原有 DOCX/PPTX/MarkItDown 等实现未删除。
- 通用 OFD XML 文本抽取函数存在，但 `parse_ofd_content_to_markdown_sync` 当前只调用电子发票抽取。
- `.odt/.rtf` 有友好的错误函数或前端展示痕迹，但后端扩展名校验会更早拒绝这些格式。

## 6. 切片流程

中间结构统一为：

```python
ChunkItem(summary: str, content: str)
```

### 6.1 普通文档的当前实际策略

当前 worker 在 `parse_document_to_kb` 中直接使用：

```text
strategy = markdown_llm
max_char = 10000
overlap_lines = 1
```

普通文档首先按长度分流：

- 去除首尾空白后不超过 2000 字符：不再切分，整篇作为一个切片；调用 LLM 生成 50 字以内摘要，失败则使用“文档片段”。
- 超过 2000 字符：进入 `markdown_llm` 切片。

`markdown_llm` 的步骤：

1. 按原始行切分，并为每行加上从 0 开始的行号。
2. 按 `max_char=10000` 组成多个送给 LLM 的批次。
3. 相邻批次回退 1 行形成重叠。
4. LLM 返回 JSON 数组，每项包含 50 字以内 `summary` 和 `[start, end]` 行号范围。
5. 清理代码围栏、去重完全相同的范围、兼容部分 LLM 使用闭区间的返回方式。
6. 用 `[start, end)` 从原文切出 `content`。

LLM 切片调用受 `LLM_CHUNK_CONCURRENCY` 控制，并硬限制最大 10。若所有批次都未产出有效范围，则整体回退到按段落、每块约 1000 字符；若只有部分批次失败，当前代码不会为失败批次单独补切，存在局部内容漏切风险。

代码还实现了以下策略，并允许 API 配置：

| 策略 | 算法概述 |
| --- | --- |
| `markdown_structure` | 识别 Markdown 标题、中文“第 X 章/节”和多级编号；按章节路径切分，保护 fenced code/table/image block；小块在同父级内合并 |
| `fixed_length` | 按字符数滑窗切分，可设置字符重叠 |
| `sentence` | 按中英文句末标点聚合到目标长度 |
| `paragraph` | 按空行分段后聚合 |
| `recursive` | 依次尝试空行、换行、句号、空格、字符级分隔 |

但这些策略目前存在配置接线问题，见第 10 节；通过知识库或文档配置接口保存后，worker 仍会硬编码使用默认 `markdown_llm`。

### 6.2 CSV/XLSX 专用切片

表格不经过 Markdown 解析，也不使用普通文档策略，而是每个数据行生成一个切片：

1. 忽略全空行和行尾空单元格。
2. 第一条非空行作为表头；空表头补成“第 N 列”。
3. 后续每行转为带缩进的 JSON 对象，作为 `chunk_content`。
4. XLSX 只处理可见 worksheet；有多个可见 sheet 时，在 JSON 中增加 `工作表` 字段。
5. 若工作簿含公式，则优先使用保留公式表达式的版本；否则使用 `data_only=True` 读取的缓存值。
6. 每一行再调用 LLM 生成摘要；失败时回退到“文件名 [工作表] 第 N 行”。

表格的粒度固定为一行，不读取知识库/文档切片策略。

### 6.3 检索文本与向量输入

每个 `ChunkItem` 会被格式化成：

```text
【文件名】
不含扩展名的文件名

【切片摘要】
摘要

【切片正文】
正文
```

这份文本保存为 `search_chunk`，同时作为 Embedding 输入。向量服务调用规则：

- OpenAI/OpenAI-compatible `/embeddings` 协议。
- 默认维度严格校验为 1024。
- 每批最多 10 条。
- 每条输入最多 `EMBEDDING_MAX_CHARS`，默认 8000 字符；超出部分在调用前直接截断。
- 服务地址、模型和 API key 可由运行时 embedding 配置覆盖环境变量。

需要注意：默认 LLM 切片允许约 10000 字符，`search_chunk` 还包含文件名和摘要，但 Embedding 默认只取前 8000 字符。因此数据库保存的是完整正文，向量可能没有覆盖切片尾部。

## 7. 数据库落库

### 7.1 表关系

```text
knowledge_bases 1 ───── N documents 1 ───── N document_chunks
                                            │
                                            └── embedding Vector(1024)
```

`document_chunks` 每行字段：

| 字段 | 含义 |
| --- | --- |
| `document_id` | 所属文档 |
| `filename` | 冗余保存原文件名，便于检索结果展示 |
| `chunk_index` | 从 0 开始的文档内顺序 |
| `total_chunks` | 本次解析的总切片数，每行冗余保存 |
| `summary` | LLM 或结构规则生成的摘要 |
| `chunk_content` | 原始切片正文 |
| `search_chunk` | 文件名 + 摘要 + 正文组成的检索文本 |
| `embedding` | 1024 维 pgvector 向量 |
| `created_at` | 插入时间 |

当前只有 `document_id` 普通索引；没有 `(document_id, chunk_index)` 唯一约束，也没有 HNSW/IVFFlat 向量索引。向量查询直接按 cosine distance 排序，数据量增大后需要单独评估索引策略。

`documents` 同时保存解析中间结果：

| 字段 | 含义 |
| --- | --- |
| `parsed_markdown` | 解析器输出的完整 Markdown，不放入文档列表响应 |
| `parse_engine` | 实际解析器，例如 `readable_pdf`、`mineru_vlm` |
| `parse_model` | VLM 等解析路径使用的模型；本地解析可为空 |
| `parse_version` | 解析器实现版本 |
| `parse_metadata` | 页数、路由原因等结构化解析元数据 |
| `parsed_at` | 本次解析产物写入时间 |

文档列表只返回 `has_parsed_markdown` 和解析器摘要信息，避免把大段 Markdown 混入分页响应。正文通过独立接口按需读取：

- `GET /api/knowledge/documents/{doc_id}/markdown`：返回数据库中的 Markdown 与解析元数据，用于前端预览。
- `GET /api/knowledge/documents/{doc_id}/markdown/download`：以 UTF-8 `text/markdown` 附件下载，文件名为 `{原文件名}-parsed.md`。

两个接口都会校验当前用户对所属知识库的可见性，不存在、无权限或尚未产出 Markdown 时返回 404。前端在“查看切片”抽屉提供预览和下载按钮；预览使用与切片一致的 Markdown 渲染及 HTML 清洗逻辑。

### 7.2 替换旧切片

Embedding 全部生成且数量校验一致后，才开启新数据库会话：

1. 删除该文档的所有旧 `document_chunks`。
2. 按顺序插入所有新切片和向量。
3. 一次提交完成替换。
4. 另开会话将文档更新为 `completed` 并写入 `chunk_count`。

删除旧切片和插入新切片处于同一事务，因此插入失败时数据库事务会回滚，旧切片一般仍在。但文档随后会被标记为 `failed`，而 BM25、向量检索和切片读取都只查询 `documents.status == "completed"`，所以旧切片不会继续参与检索。

“切片事务提交”和“文档 completed 状态提交”是两个事务。若前者成功、后者失败，可能出现新切片已存在但文档状态为 `failed` 的中间不一致状态，重新解析可覆盖恢复。

## 8. 失败、重试与删除

### 8.1 失败处理

解析主流程任一异常都会：

- 将 `documents.status` 更新为 `failed`；
- 将异常文本写入 `documents.error_message`；
- 重新抛出异常，由 worker 记录日志并继续消费下一个任务。

没有自动退避重试或最大重试次数。用户可以再次调用单个/批量解析接口；应用重启只自动恢复仍处于活动状态的任务，不会自动重试已经是 `failed` 的文档。

### 8.2 删除

删除文档时：

1. 查询文档及其切片。
2. 从切片 Markdown 中收集属于本系统 MinIO 域名/桶的图片对象名。
3. 删除数据库切片、删除本地原文件、删除文档记录并提交。
4. 数据库提交后，以 best effort 删除 MinIO 原文件和解析图片。

因此 MinIO 删除失败不会回滚数据库删除，只记录日志，可能留下对象存储垃圾。删除整个知识库时会逐文档执行相同清理，再删除知识库记录。

## 9. 与检索和知识图谱的边界

- 文档解析完成后即可被 BM25 和向量检索使用；两者都只读取 `completed` 文档。
- BM25 每次查询会把知识库全部 `search_chunk` 载入内存，用 jieba 分词后临时构建 `BM25Okapi`，没有持久化稀疏索引。
- 向量检索直接使用 pgvector 的 cosine distance 排序。
- 知识图谱不会随文档解析自动构建。`POST /api/knowledge/bases/{kb_id}/graph/build` 是单独流程，以已完成的 `document_chunks` 为输入。
- 重新解析会删除旧 `document_chunks`，从而通过外键级联删除关联的知识图谱 event 和 event-entity 关系；图谱不会自动重建，已有 entity 还可能暂时保留。
- 手工编辑切片时会重新生成摘要、`search_chunk` 和 embedding；不会自动重建已有知识图谱，因此图谱可能与切片新内容不一致。

## 10. 当前实现中需要特别注意的问题

以下不是设计猜测，而是按当前代码路径可直接观察到的行为。

### P0：切片配置保存了，但解析 worker 没有读取

- 知识库有 `chunk_strategy/chunk_config`，并提供更新接口。
- 文档也有同名字段，并提供单文档更新接口。
- 但上传时文档总是写默认值；`parse_document_to_kb` 又直接把局部变量硬编码为默认 `markdown_llm + 10000/1`，既不读 `doc`，也不读 `kb`。

结果是 UI/API 看起来能配置 `markdown_structure/fixed_length/...`，实际重新解析仍走默认 LLM 切片。建议明确配置继承规则，例如“文档配置优先，未设置时继承知识库”，并在 worker 中读取同一份归一化配置。

### P0：Embedding 截断可能丢失切片尾部语义

默认切片可达约 10000 字符，Embedding 输入默认截断到 8000 字符，而且前面还拼接了文件名与摘要。应统一这两个上限，或在过长时进一步拆块，避免正文尾部完全不参与向量表示。

### P1：进程内队列不支持多实例一致性

队列去重只在本进程有效，数据库也没有任务租约、抢占或幂等锁。部署多个 Uvicorn worker/副本时可能重复解析和互相覆盖切片。

### P1：解析结果已保存当前版本，但尚未版本化

当前会保存最新一次完整 Markdown、解析器/模型/版本和解析元数据，可用于预览、下载和定位切片问题；重新解析开始时会清空旧结果，并在新解析成功后覆盖。系统尚未保留历史版本，也尚未提供“直接使用已存 Markdown 重新切片”的入口。迁移前已完成的旧文档不会自动回填，需重新解析后才会出现预览和下载按钮。

### P1：LLM 分批切片可能局部漏内容

LLM 返回范围的完整覆盖主要靠 prompt 约束。代码会把最后一个范围延伸到全文末尾，但不会填补中间缺口；单个批次返回非法 JSON 时也只丢弃该批结果。建议在代码层校验 `[0, total_lines)` 无缝覆盖，并对缺口做确定性回退切片。

### P1：上传缺少服务端大小与内容校验

后端一次性把整个上传读入内存，只校验扩展名。建议增加请求体/文件大小上限、文件签名检测，并为压缩类格式设置解压资源限制。

### P1：重新解析和失败解析可能遗留图片对象

解析 PDF/DOCX 等格式时，图片会在切片落库前上传 MinIO。若后续切片、Embedding 或数据库写入失败，这些新图片没有补偿清理。重新解析成功时，旧切片被直接替换，也没有先回收旧切片引用的图片；以后删除文档只能收集当前切片引用，历史图片可能永久成为孤儿对象。

### P2：存储补偿与状态提交仍有缝隙

- 数据库创建文档失败会遗留本地/MinIO 原文件。
- 数据库删除成功但 MinIO 删除失败会遗留对象。
- 删除流程会在数据库提交前先删除本地原文件；若提交失败，数据库记录可能仍在但本地副本已经消失。
- 切片事务与 `completed` 状态事务分开提交。

可以用 outbox/清理任务、幂等对象键和单事务状态更新降低不一致概率。

### P2：仍有部分格式声明与实际能力不完全一致

- 前端提示包含 ODT/RTF，但后端不允许上传。
- Word/PowerPoint 六类格式已统一接入 LibreOffice→PDF，并保留 `legacy` 回滚路径。
- `DOCUMENT_PARSE_URL` 等远程解析配置仍保留，但主链路不使用。
- `pymilvus` 依赖和 `collection_name` 命名仍易让人误以为向量写入 Milvus。

建议统一前端提示、后端白名单、依赖和部署文档，避免运维按失效配置排障。

## 11. 排障检查顺序

出现“文档一直不完成”时，建议按状态定位：

| 停留/结果 | 优先检查 |
| --- | --- |
| 上传接口失败 | 文件扩展名、MinIO 连通性与桶权限、本地 `backend/uploads` 写权限 |
| `uploaded` | 是否调用了解析接口；上传本身不会自动解析 |
| 长时间 `queued` | parse worker 是否启动、是否多进程部署、进程日志、worker 并发是否被长任务占满 |
| `parsing` | MinIO 下载、PDF/OFD/MarkItDown 依赖、扫描件 OCR、解析超时、图片上传 MinIO |
| `chunking` | LLM 切片/摘要接口、Embedding 接口、并发限制、输入长度 |
| `failed` | 直接查看 `documents.error_message`，同时结合 worker exception 日志 |
| `completed` 但搜不到 | `chunk_count`、`document_chunks.embedding` 是否非空且 1024 维、Embedding 是否截断、查询是否选对知识库 |

关键配置项：

| 配置 | 作用 |
| --- | --- |
| `DOCUMENT_PARSE_WORKER_CONCURRENCY` | 进程内解析 worker 数及解析 semaphore 上限 |
| `DOCUMENT_PARSE_TIMEOUT_SECONDS` | MarkItDown LLM 客户端/遗留远程解析请求超时 |
| `DOCUMENT_OFFICE_PARSE_MODE` | `pdf`：Office 先转 PDF；`legacy`：恢复原有独立格式解析分支 |
| `DOCUMENT_PARSE_EXTRACT_PDF_IMAGES` | 是否提取并上传 PDF 图片 |
| `DOCUMENT_PARSE_MARKITDOWN_ENABLE_PLUGINS` | 是否启用 MarkItDown 插件/OCR 能力 |
| `LLM_CHUNK_CONCURRENCY` | LLM 切片和表格摘要并发，代码硬上限 10 |
| `LLM_CHUNK_TEMPERATURE/TOP_K` | LLM 切片与摘要采样参数 |
| `EMBEDDING_DIM` | pgvector 列和服务响应的预期维度，当前为 1024 |
| `EMBEDDING_MAX_CHARS` | 每条向量化文本的截断长度 |
| `EMBEDDING_BATCH_SIZE` | Embedding 批大小，代码硬上限 10 |
| `MINIO_*` | 原文件和解析图片的对象存储配置 |

## 12. 建议的改造顺序

1. 修复 worker 对知识库/文档切片配置的读取，并补配置继承与策略单测。
2. 增加 LLM 行号范围的无缝覆盖校验和批次级确定性回退。
3. 对齐切片上限与 Embedding 上限，消除静默截断。
4. 将队列改为具备数据库租约或外部 broker 的可靠任务系统，确保多实例幂等。
5. 在现有最新解析结果之上增加版本历史，并支持直接使用已存 Markdown 重新切片。
6. 为解析图片增加任务级对象清单和成功/失败补偿清理。
7. 补服务端文件大小、魔数和压缩资源限制，并按数据量规划 pgvector ANN 索引。
8. 清理 Milvus、远程解析和格式支持方面的历史残留，统一前后端能力声明。
