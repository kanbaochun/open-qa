# MinerU VLM 解析逻辑内嵌 open-qa 方案

## 1. 目标与结论

本方案不部署 `mineru-api`、`mineru-router`、`mineru-openai-server`，也不通过 HTTP 调用 MinerU 服务。目标是在 open-qa 后端内部实现 MinerU 非 pipeline/VLM 路线的核心文档解析逻辑，并直接接入现有文档入库流程：

```text
上传文件
  -> open-qa 内嵌 VLM 解析器
  -> Markdown + 图片 + 页级结构化结果
  -> 现有 Markdown 切片
  -> Embedding
  -> PostgreSQL + pgvector
```

建议采用“参考 MinerU 3.4 VLM 链路、按 open-qa 接口重写”的方式，而不是把 MinerU 整个包复制进仓库。只移植 PDF/图片解析所需的页面渲染、两阶段 VLM 推理、版面块归一化、图片裁剪、段落与跨页表格后处理、Markdown 生成逻辑；不引入 pipeline、CLI、FastAPI 服务、Router、Gradio、模型下载器和 Office 全套解析器。

该方案技术上可行，但必须区分两层能力：

- 文档解析编排：可以直接写入 open-qa，完全不需要 MinerU 服务。
- VLM 模型能力：仍需要一个可调用的多模态模型。使用 MinerU2.5-Pro 兼容模型和协议时，才能较完整复现 MinerU VLM 效果；如果只使用项目当前的 `qwen3.6-flash`，需要实现通用 JSON 版面抽取提示词，能完成解析但不能等同于 MinerU2.5-Pro 的精度与稳定性。

## 2. 当前项目基础

open-qa 已具备可复用的完整入库后半段：

- `backend/app/services/parse_queue.py`：文档解析队列和并发限制。
- `backend/app/services/doc_service.py::parse_document_to_kb`：下载源文件、更新状态、调用解析器、切片、向量化和落库。
- `backend/app/services/doc_service.py::build_document_chunk_items`：Markdown 结构/LLM 切片。
- `backend/app/core/minio_storage.py`：原文件和解析图片存储。
- `backend/app/core/embedding.py`：Embedding 调用。
- `backend/app/models/knowledge.py::DocumentChunk`：切片和 pgvector 向量存储。

当前真正需要替换的只有“文件字节 -> Markdown”这一段。`parse_document_to_kb()` 当前固定调用 `parse_document_content()`；项目中虽然残留 `parse_document_bytes_with_remote_service()` 和 MinerU 风格表单/结果解析函数，但主流程没有调用。内嵌实现完成后，这批远程服务配置和死代码应删除，避免同时维护两套含义相近的接口。

## 3. 范围边界

### 3.1 本期实现

- PDF，包括文本 PDF、扫描 PDF、混合 PDF。
- PNG、JPG、JPEG、BMP、WEBP、TIFF 等图片；单图按单页文档处理。
- OFD 保留现有发票/XML 快速抽取；抽取失败后转 PDF，再进入 VLM 解析。
- 页级布局、阅读顺序、标题、正文、列表、公式、表格、图片、图表、代码块和页眉页脚识别。
- 图片/图表/表格区域裁剪并上传 MinIO。
- Markdown 和内部结构化结果生成。
- 解析超时、重试、取消、进度和失败原因。

### 3.2 继续使用现有实现

- Markdown/TXT：直接解码，不调用 VLM。
- DOCX/WPS：继续使用当前原生解析逻辑，后续单独评估是否迁移 MinerU Office 路线。
- XLSX/CSV：继续使用当前表格专用切片，避免先转 Markdown 再丢失工作表/行列语义。
- 电子发票 OFD：保留现有结构化 XML 提取优先级。

### 3.3 明确不引入

- MinerU pipeline 模型和 OCR 小模型链路。
- `mineru-api`、`mineru-router`、`mineru-openai-server`、CLI、Gradio。
- MinerU 自动模型下载和用户目录配置写入。
- 本期不把 vLLM、LMDeploy 或 MLX 推理引擎嵌入 open-qa 进程。
- 不复制 MinerU 的输出目录、调试 PDF 和全套命令行参数体系。

## 4. 参考的 MinerU VLM 主链路

MinerU 3.4 的 VLM 解析主干可以归纳为：

1. 使用 `pypdfium2` 打开 PDF。
2. 按 processing window 渲染页面为 PIL 图片。
3. 对每批页面调用 `MinerUClient.batch_two_step_extract()` 或异步版本。
4. 将模型返回的 `ContentBlock` 转为页级中间结构。
5. 按 bbox 裁剪图片、表格、图表和行间公式区域。
6. 构建段落，合并被截断正文，合并跨页表格，修正标题层级。
7. 根据中间结构生成 Markdown 和 content list。

参考源码：

- [`vlm_analyze.py`](https://github.com/opendatalab/MinerU/blob/master/mineru/backend/vlm/vlm_analyze.py)：模型生命周期、分页窗口、同步/异步批量推理。
- [`model_output_to_middle_json.py`](https://github.com/opendatalab/MinerU/blob/master/mineru/backend/vlm/model_output_to_middle_json.py)：模型块到页级结构、区域裁剪和跨页后处理。
- [`pdf_image_tools.py`](https://github.com/opendatalab/MinerU/blob/master/mineru/utils/pdf_image_tools.py)：PDF 页面渲染和图片裁剪。
- [`vlm_middle_json_mkcontent.py`](https://github.com/opendatalab/MinerU/blob/master/mineru/backend/vlm/vlm_middle_json_mkcontent.py)：Markdown/content list 生成。
- [`mineru-vl-utils`](https://github.com/opendatalab/mineru-vl-utils)：两阶段布局检测与块内容识别协议。

open-qa 不应直接保留这些模块的全局环境变量、文件 Writer、模型自动下载和 CLI 输出逻辑，而应将其中的算法步骤改写为显式依赖、内存对象和项目现有 MinIO 接口。

## 5. 目标架构

```mermaid
flowchart TD
    A["Document bytes"] --> B["ParserRegistry"]
    B -->|PDF/Image/OFD fallback| C["MineruVlmParser"]
    B -->|TXT/MD/DOCX/XLSX/WPS| D["Existing parsers"]
    C --> E["PdfPageRenderer"]
    E --> F["VlmInferenceAdapter"]
    F --> G["Page ContentBlock list"]
    G --> H["BlockNormalizer"]
    H --> I["DocumentPostProcessor"]
    I --> J["AssetExtractor -> MinIO"]
    I --> K["MarkdownRenderer"]
    J --> L["ParsedDocument"]
    K --> L
    L --> M["Existing chunking and embedding"]
```

建议新增目录：

```text
backend/app/services/document_parser/
├── __init__.py
├── base.py                  # Parser 协议、ParsedDocument、ParsedPage、ContentBlock
├── registry.py              # 按扩展名和配置选择解析器
├── errors.py                # 可重试/不可重试/超时/模型输出错误
└── mineru_vlm/
    ├── parser.py            # VLM 解析主编排
    ├── pdf_renderer.py      # PDFium 分页渲染、页数/像素限制、资源释放
    ├── inference.py         # VLM 推理适配器接口和并发控制
    ├── mineru_protocol.py   # MinerU 两阶段协议适配
    ├── generic_protocol.py  # 通用多模态模型 JSON 协议
    ├── prompts.py           # 版面检测/区域识别提示词及版本
    ├── blocks.py            # 类型、bbox、angle、reading order 校验
    ├── normalize.py         # 模型输出修复、坐标映射、重叠/越界处理
    ├── assets.py            # 区域裁剪、编码、MinIO 上传
    ├── postprocess.py       # 段落、标题、列表、跨页表格合并
    └── markdown.py          # Markdown 和 content list 生成
```

不要把新逻辑继续堆进已经很大的 `doc_service.py`。`doc_service.py` 只保留入库编排，通过 `ParserRegistry.parse(content, filename)` 获取统一结果。

## 6. 统一内部数据结构

解析器不直接返回字符串，统一返回：

```python
@dataclass
class ParsedDocument:
    markdown: str
    pages: list[ParsedPage]
    assets: list[ParsedAsset]
    parser: str
    parser_version: str
    model: str
    metadata: dict[str, Any]

@dataclass
class ParsedPage:
    page_index: int
    width: int
    height: int
    blocks: list[ContentBlock]

@dataclass
class ContentBlock:
    type: str
    bbox: tuple[float, float, float, float]
    content: str | None
    angle: int
    order: int
    page_index: int
    metadata: dict[str, Any]
```

内部 bbox 统一使用页面绝对坐标；仅在保存调试结果或对外输出时映射到 `0..1000`。块类型先限定为：

```text
title, text, list, equation, table, image, chart,
code, header, footer, page_number, page_footnote, aside_text
```

模型返回值必须经过 Pydantic/显式校验，不能将模型 JSON 直接传给 Markdown 渲染器。校验至少包括：

- bbox 长度、数值类型、坐标顺序和页面边界。
- angle 只能为 `0/90/180/270`。
- 未知 type 映射为 `text` 或进入 discarded blocks。
- HTML 表格和 Markdown 内容长度上限。
- 重复块、严重重叠块和空块过滤。
- 图片引用必须来自本次解析生成的资产，禁止模型构造任意 URL。

## 7. VLM 推理适配

### 7.1 MinerU 两阶段协议适配器

目标是复现 MinerU VLM 的核心推理方式：

1. 页面级布局检测：返回块类型、bbox、旋转角度和阅读顺序。
2. 按块裁剪图像。
3. 根据块类型执行文字、表格、公式、图片/图表描述识别。
4. 合并为标准 `ContentBlock`。

适用于提供 MinerU2.5-Pro 或兼容协议的 OpenAI-compatible 模型端点。这里调用的是已有模型服务，不是 MinerU 服务，因此无需部署任何 MinerU 组件。

如果为了降低首期工作量使用 `mineru-vl-utils`，应把它视为临时依赖并锁定版本；最终目标仍是将实际使用的客户端协议代码收敛到 `mineru_protocol.py`，避免 MinerU 上游内部 API 变化直接影响 open-qa。

### 7.2 通用多模态适配器

复用现有 `LLM_MULTIMODAL_BASE_URL/API_KEY/MODEL`，通过 OpenAI-compatible chat completions 发送页面图片和严格 JSON schema 提示词。

通用模型建议仍使用两阶段方式，避免单次页面请求同时完成布局、OCR、表格、公式和图片描述导致输出过长：

- 第一阶段只返回布局块。
- 第二阶段按块类型识别内容。
- 表格要求返回 HTML 或 Markdown table。
- 公式要求返回 LaTeX。
- image/chart 根据配置返回描述，不把描述伪装成 OCR 原文。

该适配器是兼容路径，不应命名为“MinerU 精度模式”。管理端和解析元数据中要记录实际协议与模型。

### 7.3 模型调用约束

- 页面窗口默认 `8`，而不是照搬 MinerU 默认 `64`；远程通用 VLM 的限流和上下文成本不同。
- 块识别并发默认 `4`，由独立 semaphore 控制。
- 每页最大像素数和最长边需要限制，超限等比例缩放。
- 页面级失败允许有限次数重试；不能因一页失败无限重跑整份文档。
- 解析任务取消时必须取消未完成请求并释放 PIL/PDFium 资源。
- 模型响应保留脱敏后的 request id、耗时、重试次数和 token usage，不记录文件原文或 Base64 图片。

## 8. 页面渲染与资产处理

使用 `pypdfium2`，不继续使用当前 PDF 文本抽取函数承担 VLM 渲染职责。实现要求：

- 默认 200 DPI，可配置 144–220 DPI。
- 分窗口渲染，窗口处理结束立即关闭 PIL 图片。
- 为 PDFium 调用增加锁或进程隔离，避免多任务下原生库崩溃污染主进程。
- 设置单页渲染超时、文档最大页数、最大总像素数和最大文件大小。
- 对损坏页记录 page-level error；根据配置选择失败整份文档或跳过该页。
- 图片文件输入先做 EXIF 旋转、颜色空间转 RGB，再包装为单页。

对 `image/table/chart/equation` 块按 bbox 裁剪。资产不写临时永久目录，优先在内存中编码后直接调用 `upload_image_bytes()` 上传 MinIO。Markdown 中只写 MinIO URL。建议资产对象名包含：

```text
document-id / page-index / block-type / content-hash
```

这样重试时可以幂等覆盖/复用，文档删除时也能按前缀清理。

## 9. 后处理和 Markdown 生成

### 9.1 阅读顺序

优先使用模型返回 order；缺失时按布局补排：

1. 识别跨栏标题。
2. 对正文块做栏聚类。
3. 栏内按 y、x 排序。
4. 页眉、页脚、页码进入 discarded blocks，默认不写检索 Markdown。

### 9.2 段落与标题

- 合并同一栏内相邻、字体/类型兼容且间距合理的文本块。
- 处理跨页断句和连字符，但保留页面来源范围。
- 标题层级优先使用模型结果；缺失时根据编号模式、位置和相对大小推断。
- 列表项保持列表结构，避免合并成普通段落。

### 9.3 表格和公式

- 表格内部统一保存 HTML，Markdown 渲染阶段根据复杂度选择 HTML 或 Markdown table。
- 基于列数、表头、左右边界和跨页位置合并跨页表格。
- 合并必须设置置信阈值；不确定时保留为两张表，不能错误拼接。
- 行间公式输出 `$$...$$`，行内公式输出 `$...$`。
- 模型没有识别出的表格区域仍保留裁剪图，避免信息完全丢失。

### 9.4 图片和图表

- Markdown 先输出裁剪图链接。
- `image_analysis=true` 且模型返回描述时，在图片后输出可检索的描述文本。
- 描述必须带显式标记，例如“图片模型描述”，防止回答阶段将推测内容当成文档原文。
- `search_chunk` 可以包含描述；原文引用展示应能区分 OCR/原文和模型描述。

## 10. 与现有入库链路的改造

`parse_document_to_kb()` 调整为：

```python
parsed = await parser_registry.parse(content, filename)
text = parsed.markdown
chunk_items = await build_document_chunk_items(text, ...)
```

建议同时改造另一个同步上传并解析入口，当前 `doc_service.py` 中至少有两处直接调用 `parse_document_content()`，必须统一经过 registry，避免后台队列和旧上传接口产生不同结果。

解析状态建议扩展为：

```text
queued -> rendering -> analyzing -> postprocessing -> chunking -> completed
```

为了控制首期迁移量，数据库仍可只保存现有 `queued/parsing/chunking/completed/failed`；细分阶段通过日志或 `parse_metadata` 保存。生产化建议给 `documents` 增加：

- `parse_engine`
- `parse_model`
- `parse_version`
- `parse_metadata JSONB`
- `parsed_markdown_object_name`
- `parse_started_at`
- `parse_finished_at`

完整 Markdown 建议额外写入 MinIO。这样修改切片策略时可以直接重新切片，不必再次调用昂贵的 VLM。

## 11. 配置设计

移除远程 MinerU API 相关配置：

```text
DOCUMENT_PARSE_URL
DOCUMENT_PARSE_SERVER_URL
DOCUMENT_PARSE_BACKEND
DOCUMENT_PARSE_RETURN_*
DOCUMENT_PARSE_RESPONSE_FORMAT_ZIP
```

新增：

```env
DOCUMENT_PARSE_ENGINE=mineru_vlm
DOCUMENT_VLM_PROTOCOL=mineru_two_step
DOCUMENT_VLM_BASE_URL=
DOCUMENT_VLM_API_KEY=
DOCUMENT_VLM_MODEL=MinerU2.5-Pro-2605-1.2B
DOCUMENT_VLM_TIMEOUT_SECONDS=180
DOCUMENT_VLM_MAX_RETRIES=2
DOCUMENT_VLM_PAGE_WINDOW=8
DOCUMENT_VLM_CONCURRENCY=4
DOCUMENT_VLM_RENDER_DPI=200
DOCUMENT_VLM_MAX_PAGES=300
DOCUMENT_VLM_MAX_FILE_MB=200
DOCUMENT_VLM_IMAGE_ANALYSIS=true
DOCUMENT_VLM_TABLE_ENABLE=true
DOCUMENT_VLM_FORMULA_ENABLE=true
DOCUMENT_VLM_FALLBACK=markitdown
DOCUMENT_VLM_STORE_MIDDLE_JSON=false
```

`DOCUMENT_VLM_BASE_URL/API_KEY/MODEL` 可以默认回退到 `LLM_MULTIMODAL_*`，但应保留独立配置，便于文档解析模型与聊天多模态模型分别限流、计费和升级。

fallback 只对明确允许的错误生效：模型服务不可用、限流、超时可以回退；模型返回了低质量但格式合法的结果不能静默回退。所有回退都必须写入 `parse_metadata` 和日志。

## 12. 依赖策略

基础依赖：

- `pypdfium2`：页面渲染。
- `Pillow`：图像预处理和裁剪。
- `pydantic`：模型输出校验。
- `httpx` 或现有 OpenAI SDK：多模态模型调用。
- 优先评估 `opencv-python-headless`，避免服务器缺少 `libGL.so.1`；如果算法不需要 OpenCV，则不引入。

不把 `torch`、`transformers`、`vllm` 加到 open-qa 默认依赖。若未来要求模型也在同一进程本地运行，应单独立项，因为它会改变后端镜像大小、GPU 资源管理、worker 启动方式和故障隔离模型。

## 13. 许可证与来源管理

MinerU 当前使用基于 Apache 2.0 并附加条件的 MinerU Open Source License。直接复制或改写源码时必须在实施前完成以下动作：

1. 固定参考基线到明确 tag 和 commit，不能长期对着 `master` 手工同步。
2. 对逐行复制或实质性改编的文件保留原版权头，并标注本项目修改内容。
3. 在仓库增加 `THIRD_PARTY_NOTICES.md` 或 `docs/third-party/mineru.md`，记录来源文件、commit、许可证和本地目标文件映射。
4. 保留 MinerU License 文本，并由法务确认附加条款适用方式。
5. 如果 open-qa 作为面向第三方的在线服务，界面或公开文档需要显著标明使用了 MinerU。
6. 若集团合并口径达到许可证规定的 MAU 或月收入门槛，需要单独商业许可。

参考：[MinerU Open Source License](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md)。本节是工程合规清单，不替代法律意见。

为了降低后续许可证和升级成本，推荐“算法步骤重写 + 小范围注明来源”，不要整目录 vendor MinerU。

## 14. 实施阶段

### 阶段 0：基线和样本集，1–2 天

- 固定 MinerU 3.4 的具体 tag/commit。
- 建立上游文件到本地模块的来源映射。
- 收集 30–50 份真实样本：文本 PDF、扫描 PDF、多栏、复杂表格、公式、图表、旋转页、损坏页、长文档。
- 保存当前 MarkItDown 解析结果作为基线。

### 阶段 1：统一解析接口和 PDF 渲染，2–3 天

- 新增 `ParsedDocument`、Parser 协议和 Registry。
- 实现 PDF/image 页面渲染、窗口、限制、取消和资源释放。
- 接入 MinIO 资产 Writer。
- 暂不切换生产默认解析器。

### 阶段 2：VLM 两阶段推理，3–5 天

- 实现 MinerU 协议或通用多模态协议适配器。
- 完成 layout -> crop -> recognition -> ContentBlock。
- 加入 JSON 修复、schema 校验、重试和并发控制。
- 用 fake VLM 完成确定性契约测试。

### 阶段 3：后处理和 Markdown，4–6 天

- 阅读顺序、段落和标题层级。
- 表格/公式/图片/代码输出。
- 跨页正文与跨页表格合并。
- 输出 Markdown、content list 和可选 middle JSON。

### 阶段 4：入库集成，2–3 天

- 两处现有解析入口统一接入 Registry。
- 增加配置、状态、日志和完整 Markdown 存储。
- 删除未使用的 MinerU HTTP 表单与响应适配代码。
- 增加 `mineru_vlm -> markitdown` 可观测回退。

### 阶段 5：质量验证和灰度，3–5 天

- 金标/人工评测。
- 长文档内存、并发、取消和失败恢复测试。
- 先按知识库或文件类型灰度，再切换默认解析器。

完整生产化预计 14–24 个开发日。若首期只实现 PDF/图片、通用 VLM、基础 Markdown，不做跨页表格和完整结构化结果，可压缩为 7–10 个开发日，但应明确标记为 MVP。

## 15. 测试与验收

### 15.1 单元测试

- bbox 归一化、旋转和越界裁剪。
- 多栏阅读顺序。
- 重复/重叠块消解。
- 标题层级和列表生成。
- HTML/Markdown 表格生成。
- 跨页段落和跨页表格合并。
- 图片上传失败和清理。
- 非法/截断模型 JSON 修复与拒绝。

### 15.2 契约测试

- 使用 fake VLM 固定响应，不依赖真实模型服务。
- 验证模型请求图片尺寸、schema、超时和重试参数。
- 验证所有协议适配器输出相同 `ParsedDocument` 结构。

### 15.3 集成测试

- PDF -> Markdown -> chunk -> embedding -> `DocumentChunk`。
- 图片/OFD fallback 路径。
- 解析失败后文档状态和错误信息。
- 重试不产生重复 MinIO 资产。
- 重新切片不重新调用 VLM。

### 15.4 质量指标

- 正文：字符错误率、段落完整率、阅读顺序错误数。
- 表格：行列结构正确率或 TEDS。
- 公式：LaTeX 可解析率和人工正确率。
- 图片/图表：召回率、裁剪完整率、描述事实性抽检。
- RAG：固定问答集 Recall@K、答案正确率和引用页准确率。
- 性能：页/秒、单页 P95、文档 P95、峰值内存、模型 token/费用。

验收底线：

- 运行时没有 `mineru-api` 或其他 MinerU 服务依赖。
- open-qa 不导入 `mineru` 包也能完成主路径解析。
- PDF/图片能输出非空 Markdown，图片引用可访问。
- 解析结果可进入现有切片、Embedding 和 pgvector 检索。
- 单页失败、超时、取消不会泄漏 PDFium/PIL 资源。
- 许可证、来源 commit 和本地改动记录完整。

## 16. 风险与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| 只移植代码但使用通用 VLM | 解析效果与 MinerU 宣传指标不一致 | 明确协议/模型标识，建立自己的质量基线 |
| 上游逻辑变化快 | 手工同步困难 | 固定 tag/commit，每季度按来源映射评估升级 |
| PDFium/图像库原生崩溃 | 后端进程退出 | 限制并发；必要时把渲染放入受控子进程，但仍属于 open-qa 内部实现 |
| 长文档页面/块请求过多 | 内存、延迟和费用失控 | 窗口处理、页数/像素限制、可取消任务、完整 Markdown 缓存 |
| 模型 JSON 不稳定 | 解析失败或结构污染 | schema、有限 JSON 修复、页级重试、失败可观测 |
| 跨页合并错误 | 表格和正文语义被破坏 | 置信阈值、保守不合并、保存页级结构供排查 |
| 模型描述被当作原文 | RAG 产生错误引用 | 内容标记、元数据区分 OCR/模型描述、引用展示区分来源 |
| 直接复制源码许可证遗漏 | 合规风险 | 版权头、第三方清单、许可证文本和法务确认 |

## 17. 推荐决策

推荐批准以下实现边界：

1. 第一版只覆盖 PDF、图片和 OFD 转 PDF fallback。
2. 在 open-qa 中重写 MinerU VLM 编排和后处理，不部署、不调用 MinerU 服务。
3. 推理层同时定义 `mineru_two_step` 与 `generic_json` 接口；生产模型未确定前，不把具体模型耦合进解析器。
4. 保留 DOCX/WPS/XLSX/CSV 当前路径，避免一次改动全部格式。
5. 完整 Markdown 存 MinIO，后续切片配置变化不重复付出 VLM 成本。
6. 先完成许可证/来源基线，再开始复制或改写上游实现。

这个边界能保留 MinerU VLM 路线最有价值的复杂 PDF/图片解析能力，同时避免引入 MinerU 服务部署、pipeline 依赖和整套框架维护负担。
