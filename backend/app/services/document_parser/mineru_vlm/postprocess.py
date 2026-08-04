"""Conservative reading-order and paragraph post-processing."""

from __future__ import annotations

from app.services.document_parser.base import ContentBlock, ParsedPage
from app.services.document_parser.mineru_vlm.blocks import DISCARDED_BLOCK_TYPES

TEXT_TYPES = {"text", "aside_text", "page_footnote"}
TERMINAL_PUNCTUATION = set("。！？.!?；;：:")


def _horizontal_overlap(left: ContentBlock, right: ContentBlock) -> float:
    overlap = max(0.0, min(left.bbox[2], right.bbox[2]) - max(left.bbox[0], right.bbox[0]))
    width = min(left.bbox[2] - left.bbox[0], right.bbox[2] - right.bbox[0])
    return overlap / max(width, 1.0)


def _can_merge_text(left: ContentBlock, right: ContentBlock, page_height: int) -> bool:
    if left.type not in TEXT_TYPES or right.type != left.type:
        return False
    if not left.content or not right.content:
        return False
    gap = right.bbox[1] - left.bbox[3]
    return -2 <= gap <= page_height * 0.025 and _horizontal_overlap(left, right) >= 0.55


def _merge_page_blocks(page: ParsedPage) -> list[ContentBlock]:
    visible = [block for block in page.blocks if block.type not in DISCARDED_BLOCK_TYPES]
    ordered = sorted(visible, key=lambda block: (block.order, block.bbox[1], block.bbox[0]))
    merged: list[ContentBlock] = []
    for block in ordered:
        if merged and _can_merge_text(merged[-1], block, page.height):
            previous = merged[-1]
            separator = "" if previous.content and previous.content.endswith("-") else "\n"
            previous_content = (previous.content or "").removesuffix("-")
            previous.content = f"{previous_content}{separator}{block.content or ''}".strip()
            previous.bbox = (
                min(previous.bbox[0], block.bbox[0]),
                min(previous.bbox[1], block.bbox[1]),
                max(previous.bbox[2], block.bbox[2]),
                max(previous.bbox[3], block.bbox[3]),
            )
            continue
        merged.append(block)
    return merged


def _merge_cross_page_text(pages: list[ParsedPage]) -> None:
    for previous_page, current_page in zip(pages, pages[1:]):
        if not previous_page.blocks or not current_page.blocks:
            continue
        previous = previous_page.blocks[-1]
        current = current_page.blocks[0]
        explicit = bool(current.metadata.get("merge_with_previous") or previous.metadata.get("truncated"))
        hyphenated = bool(previous.content and previous.content.endswith("-"))
        if (
            previous.type in TEXT_TYPES
            and current.type == previous.type
            and previous.content
            and current.content
            and (explicit or hyphenated)
            and previous.content[-1] not in TERMINAL_PUNCTUATION
        ):
            previous.content = (
                previous.content.removesuffix("-")
                + ("" if hyphenated else "\n")
                + current.content
            )
            current.metadata["merged_into_previous_page"] = True


def process_document_pages(pages: list[ParsedPage]) -> list[ParsedPage]:
    processed = [
        ParsedPage(
            page_index=page.page_index,
            width=page.width,
            height=page.height,
            blocks=_merge_page_blocks(page),
            metadata=dict(page.metadata),
        )
        for page in sorted(pages, key=lambda value: value.page_index)
    ]
    _merge_cross_page_text(processed)
    for page in processed:
        page.blocks = [
            block for block in page.blocks if not block.metadata.get("merged_into_previous_page")
        ]
    return processed
