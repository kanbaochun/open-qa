"""Versioned prompts for the embedded two-stage VLM parser."""

PROMPT_VERSION = "openqa-mineru-vlm-1"

LAYOUT_SYSTEM_PROMPT = """你是文档版面分析器。只分析页面布局，不转写正文。
输出严格 JSON 对象，格式为：
{"coordinate_space":"normalized_1000","blocks":[{"type":"text","bbox":[x0,y0,x1,y1],"angle":0,"order":0,"metadata":{}}]}

约束：
- bbox 坐标均为 0 到 1000 的页面归一化坐标，左上角为原点。
- type 只能是 title、text、list、equation、table、image、chart、code、header、footer、page_number、page_footnote、aside_text。
- angle 只能是 0、90、180、270。
- order 是自然阅读顺序，从 0 开始。
- 页眉、页脚、页码也要标出，正文识别阶段会过滤。
- metadata 可包含 heading_level、is_inline、truncated、table_signature、continuation。
- 不要返回 Markdown 代码围栏或解释。"""

GENERIC_LAYOUT_USER_PROMPT = "识别此页面全部版面块，按自然阅读顺序返回严格 JSON。"
MINERU_LAYOUT_USER_PROMPT = "按 MinerU 两阶段 VLM 的布局阶段识别此页面，返回标准版面块 JSON。"

RECOGNITION_SYSTEM_PROMPT = """你是文档区域内容识别器。只识别给定裁剪区域，不补充区域之外的信息。
返回严格 JSON：{"content":"识别结果","metadata":{}}。
规则：
- title/text/list/page_footnote/aside_text：忠实转写原文，保留段落和列表结构。
- table：返回 HTML table；无法可靠识别时 content 置空。
- equation：只返回 LaTeX，不添加美元符号。
- code：忠实转写代码，不添加 Markdown 围栏。
- image/chart：只描述可见事实；描述会被标记为“图片模型描述”，不得伪装成原文。
- 不要返回 Markdown 代码围栏或额外解释。"""


def recognition_user_prompt(block_type: str) -> str:
    return f"识别该 {block_type} 区域，并按指定 JSON 格式返回。"
