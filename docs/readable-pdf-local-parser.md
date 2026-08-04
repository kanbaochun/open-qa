# 可读 PDF 本地解析器

## 定位

`readable_pdf` 是独立于旧解析链路和 `mineru_vlm` 的第三套实现，用于带可靠文本层的普通 PDF。它借鉴 MinerU 将解析结果统一为页、内容块、资源和 Markdown 的分层方式，但没有复制 MinerU 源码，也不导入或调用 MinerU Pipeline、OCR 模型、VLM 模型及 MinerU 服务。

处理流程：

```text
PDF 字节
  -> 文件大小和页数限制
  -> 过滤 Artifact 与跨页重复水印文字
  -> pdfplumber 检查过滤后的内嵌文本层质量
  -> 表格区域检测
  -> 文本行和坐标提取
  -> 重复页眉/页脚、页码过滤
  -> 标题、列表、正文、表格块归一化
  -> PDFium 裁剪内嵌图片并上传 MinIO
  -> ParsedDocument + Markdown
  -> 现有切片、Embedding 和入库过程
```

该过程只使用 PDF 自带的信息，不做 OCR，也不产生模型推测内容。扫描件或文本层质量不足时会抛出 `UnreadablePdfError`，注册器随后自动路由到 `mineru_vlm`，使用 `qwen3.6-flash` 解析页面图像。

## 切换方式

默认配置：

```env
DOCUMENT_PARSE_ENGINE=readable_pdf
DOCUMENT_OFFICE_PARSE_MODE=pdf
DOCUMENT_READABLE_PDF_FALLBACK=mineru_vlm
DOCUMENT_VLM_PROTOCOL=generic_json
DOCUMENT_VLM_MODEL=qwen3.6-flash
```

处理路径如下：

```text
可读 PDF -> readable_pdf
扫描 PDF/无可靠文本层 -> mineru_vlm -> qwen3.6-flash
doc/docx/docm/ppt/pptx/pptm -> LibreOffice -> PDF -> 上述同一流程
其他文件格式 -> 原有解析逻辑
```

需要快速回滚到原解析逻辑时：

```env
DOCUMENT_PARSE_ENGINE=markitdown
```

也可以设置 `DOCUMENT_PARSE_ENGINE=mineru_vlm` 强制所有 PDF（包括 Office 转换产物）使用 VLM。修改配置后重启后端即可。三套解析器返回相同的 `ParsedDocument`，后续切片、Embedding、数据库和向量入库代码不需要切换或迁移。若需让 Office 恢复原来的独立解析路径，设置 `DOCUMENT_OFFICE_PARSE_MODE=legacy`；该开关不影响 PDF、Markdown、TXT、OFD 和表格文件。

只有 `UnreadablePdfError` 会触发扫描件路由。依赖缺失、PDF 损坏、资源限制或解析器内部错误不会被误判成扫描件。

## 可读性判断

解析器逐页统计有效字符、控制字符、替换字符和有效字符比例。默认要求：

- 全文至少 `20` 个有效字符；
- 至少 `50%` 的页面具有可靠文本层；
- 有效字符占可见字符的比例不低于 `35%`；
- 单页控制字符和替换字符噪声不高于 `8%`。

阈值均可配置，空白页允许存在，但扫描页占比过高时整份文档会被判定为不可读，避免静默生成缺失内容。

## 水印过滤

解析器在文本质量检查、表格提取和 Markdown 渲染之前过滤文字水印：

1. PDF 明确标记为 `Artifact` 的字符直接排除。根据 PDF 语义，这类内容属于页眉页脚、水印或版式装饰，不属于正文。
2. 对未标记的水印，按字符内容、字体、归一化页面坐标、字号和旋转角生成签名；同一签名出现在至少 `60%` 页面，且位于页面主体区域并具备旋转或大字号特征时排除。
3. 普通正文即使包含与水印相同的词，只要字号、位置或旋转特征不同，仍会保留。

解析元数据中的 `watermark_filter` 记录移除字符数、Artifact 字符数、重复水印字符数和受影响页数，不保存水印原文。当前解析器版本为 `openqa-readable-pdf-2`。

## 配置

| 配置 | 默认值 | 说明 |
| --- | --- | --- |
| `DOCUMENT_READABLE_PDF_MAX_PAGES` | `500` | 最大页数 |
| `DOCUMENT_READABLE_PDF_MAX_FILE_MB` | `200` | 最大文件大小 |
| `DOCUMENT_READABLE_PDF_MIN_TEXT_CHARS` | `20` | 全文最少有效字符 |
| `DOCUMENT_READABLE_PDF_MIN_READABLE_PAGE_RATIO` | `0.5` | 最低可读页比例 |
| `DOCUMENT_READABLE_PDF_EXTRACT_IMAGES` | `true` | 是否裁剪并上传 PDF 内嵌图片 |
| `DOCUMENT_READABLE_PDF_IMAGE_DPI` | `144` | 图片裁剪渲染 DPI，限制为 72–220 |
| `DOCUMENT_READABLE_PDF_FALLBACK` | `mineru_vlm` | 文本层不可读时使用的解析器 |

## 能力边界

- 适合电子版合同、制度文件、说明书和常规报告。
- 可提取规则表格，但不具备模型级复杂表格重建能力。
- 不做 OCR，纯扫描 PDF 应使用 `mineru_vlm`。
- 多栏、复杂浮动布局、公式密集或图表密集文档建议使用 `mineru_vlm`。
