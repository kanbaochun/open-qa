"""Render normalized VLM pages into retrieval-friendly Markdown."""

from __future__ import annotations

import re

from app.services.document_parser.base import ContentBlock, ParsedPage


def _title_markdown(block: ContentBlock) -> str:
    try:
        level = int(block.metadata.get("heading_level") or 2)
    except (TypeError, ValueError):
        level = 2
    level = min(6, max(1, level))
    return f"{'#' * level} {block.content or ''}".strip()


def _list_markdown(content: str) -> str:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    return "\n".join(
        line if re.match(r"^(?:[-*+] |\d+[.)、]\s*)", line) else f"- {line}"
        for line in lines
    )


def render_block(block: ContentBlock) -> str:
    content = (block.content or "").strip()
    asset_url = str(block.metadata.get("asset_url") or "").strip()
    if block.type == "title":
        return _title_markdown(block) if content else ""
    if block.type == "list":
        return _list_markdown(content) if content else ""
    if block.type == "equation":
        pieces = [f"![公式区域]({asset_url})" if asset_url else ""]
        if content:
            pieces.append(content if content.startswith("$$") else f"$$\n{content}\n$$")
        return "\n\n".join(piece for piece in pieces if piece)
    if block.type == "table":
        pieces = [f"![表格区域]({asset_url})" if asset_url else ""]
        if content:
            pieces.append(content)
        return "\n\n".join(piece for piece in pieces if piece)
    if block.type in {"image", "chart"}:
        label = "图表" if block.type == "chart" else "图片"
        pieces = [f"![{label}]({asset_url})" if asset_url else ""]
        if content:
            pieces.append(f"> {label}模型描述：{content}")
        return "\n\n".join(piece for piece in pieces if piece)
    if block.type == "code":
        return f"```\n{content}\n```" if content else ""
    if block.type in {"aside_text", "page_footnote"}:
        return "\n".join(f"> {line}" for line in content.splitlines()) if content else ""
    return content


def render_document_markdown(pages: list[ParsedPage]) -> str:
    page_markdown: list[str] = []
    for page in pages:
        blocks = [render_block(block) for block in page.blocks]
        body = "\n\n".join(block for block in blocks if block.strip())
        if body:
            page_markdown.append(f"<!-- page:{page.page_index + 1} -->\n\n{body}")
    return "\n\n".join(page_markdown).strip()
