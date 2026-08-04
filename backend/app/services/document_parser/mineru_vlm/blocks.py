"""Validation and geometry helpers for VLM layout blocks."""

from __future__ import annotations

import math
import re
from html.parser import HTMLParser
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.services.document_parser.base import ContentBlock
from app.services.document_parser.errors import ModelOutputError

BLOCK_TYPES = {
    "title",
    "text",
    "list",
    "equation",
    "table",
    "image",
    "chart",
    "code",
    "header",
    "footer",
    "page_number",
    "page_footnote",
    "aside_text",
}
DISCARDED_BLOCK_TYPES = {"header", "footer", "page_number"}
ASSET_BLOCK_TYPES = {"image", "chart", "table", "equation"}
VALID_ANGLES = {0, 90, 180, 270}
MAX_BLOCKS_PER_PAGE = 500
MAX_BLOCK_CONTENT_CHARS = 100_000
ALLOWED_METADATA_KEYS = {
    "heading_level",
    "is_inline",
    "truncated",
    "merge_with_previous",
    "table_signature",
    "continuation",
    "score",
    "language",
}
ALLOWED_TABLE_TAGS = {"table", "thead", "tbody", "tfoot", "tr", "th", "td", "br", "p", "strong", "em"}
ALLOWED_TABLE_ATTRIBUTES = {"rowspan", "colspan"}


class _SafeTableHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        normalized = tag.lower()
        if normalized not in ALLOWED_TABLE_TAGS:
            return
        safe_attrs = []
        for name, value in attrs:
            if name.lower() not in ALLOWED_TABLE_ATTRIBUTES:
                continue
            try:
                numeric_value = min(100, max(1, int(value or "1")))
            except (TypeError, ValueError):
                continue
            safe_attrs.append(f'{name.lower()}="{numeric_value}"')
        suffix = f" {' '.join(safe_attrs)}" if safe_attrs else ""
        self.parts.append(f"<{normalized}{suffix}>")

    def handle_endtag(self, tag: str) -> None:
        normalized = tag.lower()
        if normalized in ALLOWED_TABLE_TAGS and normalized != "br":
            self.parts.append(f"</{normalized}>")

    def handle_data(self, data: str) -> None:
        import html

        self.parts.append(html.escape(data))


def _sanitize_table_html(value: str) -> str:
    if "<" not in value:
        return value
    parser = _SafeTableHtmlParser()
    parser.feed(value)
    parser.close()
    return "".join(parser.parts).strip()


class RawContentBlock(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str = "text"
    bbox: list[float] = Field(min_length=4, max_length=4)
    content: str | None = None
    angle: int = 0
    order: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


def _finite(value: float) -> bool:
    return math.isfinite(value)


def _normalized_bbox(
    bbox: list[float],
    page_width: int,
    page_height: int,
    coordinate_space: str,
) -> tuple[float, float, float, float] | None:
    if len(bbox) != 4 or not all(_finite(value) for value in bbox):
        return None
    x0, y0, x1, y1 = bbox
    if coordinate_space == "normalized_1000":
        x0, x1 = x0 * page_width / 1000.0, x1 * page_width / 1000.0
        y0, y1 = y0 * page_height / 1000.0, y1 * page_height / 1000.0
    x0, x1 = sorted((max(0.0, min(x0, page_width)), max(0.0, min(x1, page_width))))
    y0, y1 = sorted((max(0.0, min(y0, page_height)), max(0.0, min(y1, page_height))))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return (x0, y0, x1, y1)


def bbox_iou(
    left: tuple[float, float, float, float],
    right: tuple[float, float, float, float],
) -> float:
    x0 = max(left[0], right[0])
    y0 = max(left[1], right[1])
    x1 = min(left[2], right[2])
    y1 = min(left[3], right[3])
    intersection = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    if intersection <= 0:
        return 0.0
    left_area = (left[2] - left[0]) * (left[3] - left[1])
    right_area = (right[2] - right[0]) * (right[3] - right[1])
    return intersection / max(left_area + right_area - intersection, 1.0)


def sanitize_model_content(content: str | None, block_type: str) -> str | None:
    if not isinstance(content, str):
        return None
    value = content.strip()[:MAX_BLOCK_CONTENT_CHARS]
    if not value:
        return None
    if block_type in {"image", "chart"}:
        value = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", value)
        value = re.sub(r"data:image/[^\s]+", "", value, flags=re.I)
        value = re.sub(r"https?://\S+", "", value, flags=re.I)
        value = value.strip()
    elif block_type == "table":
        value = _sanitize_table_html(value)
    elif block_type == "code":
        value = value.replace("```", "''' ")
    return value or None


def _clean_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in metadata.items()
        if key in ALLOWED_METADATA_KEYS and isinstance(value, (str, int, float, bool, type(None)))
    }


def normalize_layout_blocks(
    payload: Any,
    page_index: int,
    page_width: int,
    page_height: int,
) -> list[ContentBlock]:
    if isinstance(payload, list):
        raw_items = payload
        coordinate_space = "normalized_1000"
    elif isinstance(payload, dict):
        raw_items = payload.get("blocks")
        coordinate_space = str(payload.get("coordinate_space") or "normalized_1000")
    else:
        raise ModelOutputError("VLM 布局结果不是 JSON 对象或数组")

    if not isinstance(raw_items, list):
        raise ModelOutputError("VLM 布局结果缺少 blocks 数组")
    if len(raw_items) > MAX_BLOCKS_PER_PAGE:
        raise ModelOutputError(f"VLM 单页块数量超过限制: {len(raw_items)}")

    normalized: list[ContentBlock] = []
    for raw_item in raw_items:
        try:
            item = RawContentBlock.model_validate(raw_item)
        except ValidationError:
            continue
        bbox = _normalized_bbox(item.bbox, page_width, page_height, coordinate_space)
        if bbox is None:
            continue
        original_type = item.type.strip().lower()
        block_type = original_type if original_type in BLOCK_TYPES else "text"
        metadata = _clean_metadata(item.metadata)
        if block_type != original_type:
            metadata["original_type"] = original_type[:80]
        angle = item.angle if item.angle in VALID_ANGLES else 0
        normalized.append(
            ContentBlock(
                type=block_type,
                bbox=bbox,
                content=sanitize_model_content(item.content, block_type),
                angle=angle,
                order=max(0, item.order),
                page_index=page_index,
                metadata=metadata,
            )
        )

    deduped: list[ContentBlock] = []
    for block in sorted(normalized, key=lambda value: (value.order, value.bbox[1], value.bbox[0])):
        duplicate_index = next(
            (
                index
                for index, existing in enumerate(deduped)
                if existing.type == block.type and bbox_iou(existing.bbox, block.bbox) >= 0.92
            ),
            None,
        )
        if duplicate_index is None:
            deduped.append(block)
            continue
        existing = deduped[duplicate_index]
        if len(block.content or "") > len(existing.content or ""):
            deduped[duplicate_index] = block

    return deduped
