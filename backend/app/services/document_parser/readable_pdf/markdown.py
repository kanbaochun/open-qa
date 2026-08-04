"""Render local text-layer PDF blocks to ingestion-compatible Markdown."""

from __future__ import annotations

from pathlib import Path

from app.services.document_parser.base import ParsedPage


def render_readable_pdf_markdown(pages: list[ParsedPage], filename: str, title: str = "") -> str:
    document_title = title.strip() or Path(filename).stem or "文档"
    parts = [f"# {document_title}", ""]
    for page in pages:
        parts.extend([f"## 第 {page.page_index + 1} 页", ""])
        for block in sorted(page.blocks, key=lambda item: (item.order, item.bbox[1], item.bbox[0])):
            content = (block.content or "").strip()
            if block.type in {"header", "footer", "page_number"}:
                continue
            if block.type == "image":
                url = str(block.metadata.get("asset_url") or "").strip()
                if url:
                    parts.extend([f"![第 {page.page_index + 1} 页图片]({url})", ""])
            elif not content:
                continue
            elif block.type == "title":
                level = min(6, max(3, int(block.metadata.get("heading_level", 3))))
                parts.extend([f"{'#' * level} {content}", ""])
            elif block.type == "list":
                parts.extend([content, ""])
            elif block.type == "table":
                parts.extend([content, ""])
            else:
                parts.extend([content, ""])
    return "\n".join(parts).rstrip()
