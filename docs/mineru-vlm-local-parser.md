# 内嵌 MinerU VLM 解析器使用说明

## 默认行为与快速切换

默认由可读 PDF 解析器进行文本层抽取，扫描件自动进入 VLM：

```env
DOCUMENT_PARSE_ENGINE=readable_pdf
DOCUMENT_READABLE_PDF_FALLBACK=mineru_vlm
DOCUMENT_VLM_PROTOCOL=generic_json
DOCUMENT_VLM_MODEL=qwen3.6-flash
```

启用内嵌 VLM：

```env
DOCUMENT_PARSE_ENGINE=mineru_vlm
DOCUMENT_VLM_PROTOCOL=generic_json
DOCUMENT_VLM_BASE_URL=https://your-openai-compatible-endpoint/v1
DOCUMENT_VLM_API_KEY=your-key
DOCUMENT_VLM_MODEL=qwen3.6-flash
```

如果以后切换到 MinerU 兼容模型：

```env
DOCUMENT_PARSE_ENGINE=mineru_vlm
DOCUMENT_VLM_PROTOCOL=mineru_two_step
DOCUMENT_VLM_MODEL=your-mineru-compatible-model
```

出现问题时可以恢复原解析链路：

```env
DOCUMENT_PARSE_ENGINE=markitdown
```

然后重启后端。无需回滚数据库，也不会改变现有文档、切片和向量表结构。

## 实际调用边界

“本地化”指文档解析编排全部内嵌 open-qa：PDFium 页面渲染、窗口控制、两阶段请求、bbox 校验、区域裁剪、MinIO 上传、后处理和 Markdown 生成均在本项目中完成。

VLM 权重不加载进 FastAPI 进程。解析器通过 OpenAI-compatible chat completions 调用 `DOCUMENT_VLM_BASE_URL`；这不是 MinerU API，也不要求部署任何 MinerU 服务。

## 文件路由

| 格式 | `mineru_vlm` 模式 |
| --- | --- |
| PDF | PDFium 渲染后走两阶段 VLM |
| PNG/JPG/JPEG/BMP/WEBP/TIFF/GIF | EXIF 旋转、RGB 归一化后按单页走 VLM |
| OFD 电子发票 | 保留原 XML 快速抽取 |
| 其他 OFD | 原逻辑转 PDF，再走 VLM |
| Markdown/TXT | 保留直接解码 |
| DOC/DOCX/WPS/ODS | 保留现有解析逻辑 |
| XLSX/CSV | 保留逐行表格切片，不调用 VLM |

## 回退规则

`DOCUMENT_VLM_FALLBACK=markitdown` 时，仅以下可重试故障回退旧解析器：

- 连接失败；
- 请求超时；
- HTTP 429；
- HTTP 5xx。

模型成功返回但 JSON、bbox 或版面结构非法时不会静默回退，而是将文档标为 `failed`，便于发现模型协议不兼容。回退行为会写入解析日志，包括请求引擎和失败类型，但不记录原文或 Base64 图片。

## 主要限制

- `mineru_two_step` 是 open-qa 自有 JSON 契约；目标模型必须能按提示返回该结构。
- 通用多模态模型只能称为兼容模式，不能等同于 MinerU2.5-Pro 的效果。
- 当前解析元数据写日志并随 `ParsedDocument` 在进程内传递，尚未新增 `documents.parse_metadata` 数据库字段。
- 完整 Markdown 尚未独立持久化；重新切片仍会重新解析原文件。
- 跨页正文只在模型显式标记截断/续接时合并；跨页表格保持保守，不确定时不合并。

## 关键配置

| 配置 | 默认值 | 说明 |
| --- | --- | --- |
| `DOCUMENT_VLM_PAGE_WINDOW` | `8` | 每个渲染窗口页数 |
| `DOCUMENT_VLM_CONCURRENCY` | `4` | 布局与块识别共享的模型请求并发 |
| `DOCUMENT_VLM_RENDER_DPI` | `200` | PDF 渲染 DPI，代码限制为 72–220 |
| `DOCUMENT_VLM_MAX_PAGES` | `300` | 最大页数 |
| `DOCUMENT_VLM_MAX_FILE_MB` | `200` | VLM 输入文件大小限制 |
| `DOCUMENT_VLM_MAX_PAGE_PIXELS` | `25000000` | 单页最大像素，超限等比缩小 |
| `DOCUMENT_VLM_MAX_TOTAL_PIXELS` | `1000000000` | 单文档累计渲染像素限制 |
| `DOCUMENT_VLM_MAX_RETRIES` | `2` | 网络/限流/服务故障和非法 JSON 的有限重试次数 |
| `DOCUMENT_VLM_SKIP_FAILED_PAGES` | `false` | 是否跳过坏页；默认整份失败以避免静默缺内容 |
| `DOCUMENT_VLM_STORE_MIDDLE_JSON` | `false` | 是否在进程内结果 metadata 中保留页级结构 |

## 模块入口

```text
app/services/document_parser/
├── base.py                 统一数据结构
├── registry.py             引擎选择与安全回退
└── mineru_vlm/
    ├── parser.py           主编排
    ├── pdf_renderer.py     PDF/图片渲染和限制
    ├── inference.py        两阶段模型请求
    ├── blocks.py           bbox/类型/重复块校验
    ├── assets.py           区域裁剪与 MinIO 上传
    ├── postprocess.py      阅读顺序和段落后处理
    └── markdown.py         Markdown 生成
```
