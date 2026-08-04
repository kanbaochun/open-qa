# MinerU 来源与许可证记录

## 采用方式

open-qa 的 `backend/app/services/document_parser/mineru_vlm/` 是按 MinerU VLM 的算法步骤重新设计的本地编排实现：

- 不导入 `mineru` Python 包；
- 不部署或调用 `mineru-api`、router、CLI、Gradio；
- 不复制 MinerU 的模型下载、pipeline、文件 Writer 和推理引擎代码；
- 复用的是“PDFium 渲染 → 布局检测 → 区域识别 → 块归一化 → 后处理 → Markdown”的架构思路。

当前没有逐行复制 MinerU 源文件。若以后引入实质性源码改编，必须在本文件追加原版权头、具体行级来源和修改说明。

`backend/app/services/document_parser/readable_pdf/` 同样只参考 MinerU 的统一页级结构、阅读顺序、页眉页脚过滤和 Markdown 输出思想；实际文本层检查、文本/表格抽取和图片裁剪均按 open-qa 接口独立实现，运行时不依赖 MinerU、Pipeline、OCR 或 VLM。

## 固定参考基线

- 上游仓库：<https://github.com/opendatalab/MinerU>
- Tag：`mineru-3.2.1-released`
- Release commit（GitHub 展示短 SHA）：`9697823`
- 核对日期：2026-08-04

方案文档原先提到 MinerU 3.4，但实施时官方 releases 中可核验的最新稳定版本为 3.2.1，因此不使用无法核验的 3.4 作为来源基线。

## 来源映射

| 上游参考文件 | open-qa 对应实现 | 参考内容 |
| --- | --- | --- |
| `mineru/backend/vlm/vlm_analyze.py` | `mineru_vlm/parser.py`、`inference.py` | 分页窗口、两阶段 VLM 编排 |
| `mineru/backend/vlm/model_output_to_middle_json.py` | `blocks.py`、`normalize.py`、`postprocess.py` | 块归一化和页级后处理思路 |
| `mineru/utils/pdf_image_tools.py` | `pdf_renderer.py`、`assets.py` | 200 DPI PDFium 渲染、区域裁剪和资源释放思路 |
| `mineru/backend/vlm/vlm_middle_json_mkcontent.py` | `markdown.py` | 中间块到 Markdown 的映射思路 |

## 许可证

MinerU 使用基于 Apache License 2.0 并带附加条件的 MinerU Open Source License：

- 许可证原文：<https://github.com/opendatalab/MinerU/blob/mineru-3.2.1-released/LICENSE.md>
- 上游当前许可证：<https://github.com/opendatalab/MinerU/blob/master/LICENSE.md>

附加条件包括商业许可门槛和面向第三方在线服务时的显著归属标识义务。该记录是工程来源清单，不替代法律意见；上线前仍需由法务确认适用方式。
