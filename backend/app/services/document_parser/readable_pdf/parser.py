"""MinerU-inspired native text PDF parsing without Pipeline, OCR, or VLM."""

from __future__ import annotations

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import html
from io import BytesIO
import logging
import math
from pathlib import Path
import re
import statistics
import time
from typing import Any, Callable

from PIL import Image

from app.config import settings
from app.core.minio_storage import object_name_from_public_url, upload_image_bytes
from app.services.document_parser.base import ContentBlock, ParsedAsset, ParsedDocument, ParsedPage
from app.services.document_parser.errors import (
    DocumentLimitError,
    ReadablePdfError,
    UnreadablePdfError,
    UnsupportedDocumentError,
)
from app.services.document_parser.readable_pdf.markdown import render_readable_pdf_markdown
from app.services.document_parser.readable_pdf.quality import assess_text_layer, normalize_pdf_text

logger = logging.getLogger(__name__)

PARSER_VERSION = "openqa-readable-pdf-2"
PAGE_NUMBER_RE = re.compile(r"^(?:第\s*)?[-—–]?\s*\d+\s*[-—–]?(?:\s*页)?$", re.I)
LIST_RE = re.compile(r"^(?:[-*•●○▪]|\d+[.)、]|[（(]?[一二三四五六七八九十]+[)）、.])\s*")


@dataclass(frozen=True)
class _Line:
    text: str
    bbox: tuple[float, float, float, float]
    size: float
    signature: str
    edge: str | None = None


def _inside_bbox(char: dict[str, Any], bbox: tuple[float, float, float, float]) -> bool:
    x = (float(char.get("x0", 0)) + float(char.get("x1", 0))) / 2
    y = (float(char.get("top", 0)) + float(char.get("bottom", 0))) / 2
    return bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3]


def _is_artifact_char(char: dict[str, Any]) -> bool:
    """PDF Artifact marked content is pagination or decoration, not document content."""
    return str(char.get("tag") or "").strip().lower() == "artifact"


def _char_rotation(char: dict[str, Any]) -> float:
    matrix = char.get("matrix")
    if not isinstance(matrix, (tuple, list)) or len(matrix) < 2:
        return 0.0
    try:
        return math.degrees(math.atan2(float(matrix[1]), float(matrix[0])))
    except (TypeError, ValueError):
        return 0.0


def _looks_like_watermark_char(char: dict[str, Any], page) -> bool:
    text = str(char.get("text") or "").strip()
    if not text:
        return False
    width = max(1.0, float(page.width or 0))
    height = max(1.0, float(page.height or 0))
    center_x = (float(char.get("x0", 0)) + float(char.get("x1", 0))) / 2 / width
    center_y = (float(char.get("top", 0)) + float(char.get("bottom", 0))) / 2 / height
    if not (0.08 <= center_x <= 0.92 and 0.08 <= center_y <= 0.92):
        return False
    rotation = abs(_char_rotation(char)) % 180
    rotated = 8 <= rotation <= 172
    font_size = float(char.get("size", 0) or 0)
    large = font_size >= max(18.0, min(width, height) * 0.035)
    return rotated or large


def _watermark_char_signature(char: dict[str, Any], page) -> tuple[Any, ...]:
    """Build a layout-stable signature for repeated watermark characters."""
    width = max(1.0, float(page.width or 0))
    height = max(1.0, float(page.height or 0))
    center_x = (float(char.get("x0", 0)) + float(char.get("x1", 0))) / 2 / width
    center_y = (float(char.get("top", 0)) + float(char.get("bottom", 0))) / 2 / height
    font_name = str(char.get("fontname") or "").split("+")[-1]
    return (
        str(char.get("text") or "").strip(),
        font_name,
        round(center_x, 2),
        round(center_y, 2),
        round(float(char.get("size", 0) or 0) / height, 3),
        round(_char_rotation(char) / 5) * 5,
    )


def _filter_watermark_chars(pages: list[Any]) -> tuple[list[Any], dict[str, int]]:
    """Remove explicit artifacts and repeated central rotated/large text from extraction."""
    page_count = len(pages)
    occurrences: dict[tuple[Any, ...], set[int]] = defaultdict(set)
    for page_index, page in enumerate(pages):
        for char in page.chars or []:
            if _is_artifact_char(char) or not _looks_like_watermark_char(char, page):
                continue
            occurrences[_watermark_char_signature(char, page)].add(page_index)

    repeated_threshold = max(2, math.ceil(page_count * 0.6))
    repeated_signatures = {
        signature
        for signature, page_indices in occurrences.items()
        if len(page_indices) >= repeated_threshold
    }

    artifact_char_count = 0
    repeated_char_count = 0
    affected_pages: set[int] = set()
    filtered_pages: list[Any] = []
    for page_index, page in enumerate(pages):
        page_artifact_count = 0
        page_repeated_count = 0
        for char in page.chars or []:
            if _is_artifact_char(char):
                page_artifact_count += 1
            elif (
                _looks_like_watermark_char(char, page)
                and _watermark_char_signature(char, page) in repeated_signatures
            ):
                page_repeated_count += 1

        artifact_char_count += page_artifact_count
        repeated_char_count += page_repeated_count
        if page_artifact_count or page_repeated_count:
            affected_pages.add(page_index)

        filtered_pages.append(
            page.filter(
                lambda obj, current_page=page: not (
                    obj.get("object_type") == "char"
                    and (
                        _is_artifact_char(obj)
                        or (
                            _looks_like_watermark_char(obj, current_page)
                            and _watermark_char_signature(obj, current_page)
                            in repeated_signatures
                        )
                    )
                )
            )
        )

    return filtered_pages, {
        "removed_char_count": artifact_char_count + repeated_char_count,
        "artifact_char_count": artifact_char_count,
        "repeated_char_count": repeated_char_count,
        "affected_page_count": len(affected_pages),
    }


def _line_signature(text: str) -> str:
    value = re.sub(r"\d+", "#", text.lower())
    return re.sub(r"\s+", "", value)[:160]


def _join_chars(chars: list[dict[str, Any]]) -> str:
    result: list[str] = []
    previous_x1: float | None = None
    previous_size = 0.0
    for char in sorted(chars, key=lambda item: float(item.get("x0", 0))):
        value = str(char.get("text") or "")
        if not value:
            continue
        x0 = float(char.get("x0", 0))
        size = float(char.get("size", 0) or 0)
        if previous_x1 is not None and x0 - previous_x1 > max(2.0, previous_size * 0.45):
            result.append(" ")
        result.append(value)
        previous_x1 = float(char.get("x1", x0))
        previous_size = size
    return normalize_pdf_text("".join(result))


def _extract_lines(page, excluded_bboxes: list[tuple[float, float, float, float]]) -> list[_Line]:
    chars = [
        char
        for char in (page.chars or [])
        if not any(_inside_bbox(char, bbox) for bbox in excluded_bboxes)
    ]
    rows: list[list[dict[str, Any]]] = []
    for char in sorted(chars, key=lambda item: (float(item.get("top", 0)), float(item.get("x0", 0)))):
        top = float(char.get("top", 0))
        if not rows:
            rows.append([char])
            continue
        row_top = statistics.median(float(item.get("top", 0)) for item in rows[-1])
        tolerance = max(2.0, float(char.get("size", 0) or 0) * 0.3)
        if abs(top - row_top) <= tolerance:
            rows[-1].append(char)
        else:
            rows.append([char])

    lines: list[_Line] = []
    page_height = float(page.height or 0)
    edge_margin = min(72.0, max(32.0, page_height * 0.075)) if page_height else 0
    for row in rows:
        text = _join_chars(row)
        if not text:
            continue
        bbox = (
            min(float(item.get("x0", 0)) for item in row),
            min(float(item.get("top", 0)) for item in row),
            max(float(item.get("x1", 0)) for item in row),
            max(float(item.get("bottom", 0)) for item in row),
        )
        sizes = [float(item.get("size", 0) or 0) for item in row]
        edge = "header" if bbox[3] <= edge_margin else "footer" if bbox[1] >= page_height - edge_margin else None
        lines.append(
            _Line(
                text=text,
                bbox=bbox,
                size=statistics.median(sizes) if sizes else 0,
                signature=_line_signature(text),
                edge=edge,
            )
        )
    return lines


def _table_to_html(rows: list[list[str | None]]) -> str:
    rendered: list[str] = []
    for row in rows:
        if not row or not any((cell or "").strip() for cell in row):
            continue
        cells = "".join(
            f"<td>{html.escape((cell or '').strip()).replace(chr(10), '<br>')}</td>"
            for cell in row
        )
        rendered.append(f"  <tr>{cells}</tr>")
    return "\n".join(["<table>", *rendered, "</table>"]) if rendered else ""


class ReadablePdfParser:
    def __init__(
        self,
        *,
        max_pages: int = 500,
        max_file_mb: int = 200,
        min_text_chars: int = 20,
        min_readable_page_ratio: float = 0.5,
        extract_images: bool = True,
        image_dpi: int = 144,
        image_prefix: str = "images",
        asset_uploader: Callable[..., str] = upload_image_bytes,
    ) -> None:
        self.max_pages = max(1, max_pages)
        self.max_file_bytes = max(1, max_file_mb) * 1024 * 1024
        self.min_text_chars = max(1, min_text_chars)
        self.min_readable_page_ratio = min(1.0, max(0.0, min_readable_page_ratio))
        self.extract_images = extract_images
        self.image_dpi = min(220, max(72, image_dpi))
        self.image_prefix = image_prefix.strip("/")
        self.asset_uploader = asset_uploader

    @classmethod
    def from_settings(cls) -> "ReadablePdfParser":
        return cls(
            max_pages=settings.DOCUMENT_READABLE_PDF_MAX_PAGES,
            max_file_mb=settings.DOCUMENT_READABLE_PDF_MAX_FILE_MB,
            min_text_chars=settings.DOCUMENT_READABLE_PDF_MIN_TEXT_CHARS,
            min_readable_page_ratio=settings.DOCUMENT_READABLE_PDF_MIN_READABLE_PAGE_RATIO,
            extract_images=settings.DOCUMENT_READABLE_PDF_EXTRACT_IMAGES,
            image_dpi=settings.DOCUMENT_READABLE_PDF_IMAGE_DPI,
            image_prefix=settings.MINIO_IMAGE_PREFIX,
        )

    def _render_image_crop(self, pdfium_document, page_index: int, page, image: dict[str, Any]) -> bytes | None:
        scale = self.image_dpi / 72
        pdfium_page = pdfium_document[page_index]
        bitmap = pdfium_page.render(scale=scale)
        rendered = bitmap.to_pil()
        try:
            sx = rendered.width / max(1.0, float(page.width))
            sy = rendered.height / max(1.0, float(page.height))
            crop_box = (
                max(0, math.floor(float(image.get("x0", 0)) * sx)),
                max(0, math.floor(float(image.get("top", 0)) * sy)),
                min(rendered.width, math.ceil(float(image.get("x1", page.width)) * sx)),
                min(rendered.height, math.ceil(float(image.get("bottom", page.height)) * sy)),
            )
            if crop_box[2] <= crop_box[0] or crop_box[3] <= crop_box[1]:
                return None
            crop = rendered.crop(crop_box).convert("RGB")
            try:
                output = BytesIO()
                crop.save(output, format="PNG", optimize=True)
                return output.getvalue()
            finally:
                crop.close()
        finally:
            rendered.close()
            bitmap.close()
            pdfium_page.close()

    def _extract_assets(self, pdfium_document, page_index: int, page, source_hash: str) -> tuple[list[ContentBlock], list[ParsedAsset]]:
        blocks: list[ContentBlock] = []
        assets: list[ParsedAsset] = []
        if not self.extract_images:
            return blocks, assets
        folder = f"{self.image_prefix}/readable-pdf/{source_hash[:20]}"
        for image_index, image in enumerate(page.images or [], start=1):
            bbox = (
                float(image.get("x0", 0)),
                float(image.get("top", 0)),
                float(image.get("x1", page.width)),
                float(image.get("bottom", page.height)),
            )
            try:
                content = self._render_image_crop(pdfium_document, page_index, page, image)
                if not content:
                    continue
                digest = hashlib.sha256(content).hexdigest()
                filename = f"p{page_index + 1:04d}-image-{image_index:03d}-{digest[:12]}.png"
                url = self.asset_uploader(
                    content,
                    ".png",
                    "image/png",
                    folder=folder,
                    filename=filename,
                    compact_name=True,
                )
                block = ContentBlock("image", bbox, None, 0, 0, page_index, {"asset_url": url})
                blocks.append(block)
                assets.append(
                    ParsedAsset(
                        page_index=page_index,
                        block_type="image",
                        bbox=bbox,
                        url=url,
                        object_name=object_name_from_public_url(url),
                        content_hash=digest,
                    )
                )
            except Exception:
                logger.warning(
                    "Readable PDF image extraction failed: page=%s image=%s",
                    page_index + 1,
                    image_index,
                    exc_info=True,
                )
        return blocks, assets

    def _parse_sync(self, content: bytes, filename: str) -> ParsedDocument:
        if Path(filename).suffix.lower() != ".pdf":
            raise UnsupportedDocumentError("readable_pdf 解析器只支持 PDF")
        if len(content) > self.max_file_bytes:
            raise DocumentLimitError(f"PDF 文件超过 {self.max_file_bytes // 1024 // 1024}MB 限制")

        try:
            import pdfplumber
            import pypdfium2 as pdfium
        except ModuleNotFoundError as exc:
            raise ReadablePdfError("可读 PDF 解析依赖未安装，请同步后端依赖") from exc

        started = time.monotonic()
        source_hash = hashlib.sha256(content).hexdigest()
        try:
            plumber_pdf = pdfplumber.open(BytesIO(content))
        except Exception as exc:
            raise ReadablePdfError(f"无法打开 PDF: {exc}") from exc

        pdfium_document = None
        try:
            page_count = len(plumber_pdf.pages)
            if page_count <= 0:
                raise UnreadablePdfError("PDF 不包含页面")
            if page_count > self.max_pages:
                raise DocumentLimitError(f"PDF 页数 {page_count} 超过 {self.max_pages} 页限制")

            filtered_pages, watermark_filter = _filter_watermark_chars(plumber_pdf.pages)
            page_texts = [(page.extract_text() or "") for page in filtered_pages]
            quality = assess_text_layer(
                page_texts,
                min_text_chars=self.min_text_chars,
                min_readable_page_ratio=self.min_readable_page_ratio,
            )
            if not quality.accepted:
                raise UnreadablePdfError(
                    "PDF 文本层不可读，建议切换 mineru_vlm；"
                    f"有效字符={quality.signal_chars}，可读页比例={quality.readable_page_ratio:.0%}"
                )

            page_tables: list[list[Any]] = []
            page_lines: list[list[_Line]] = []
            for page in filtered_pages:
                try:
                    tables = [
                        table
                        for table in page.find_tables()
                        if len([row for row in table.extract() if row and any((cell or "").strip() for cell in row)]) >= 2
                    ]
                except Exception:
                    logger.warning("Readable PDF table detection failed; continuing with text", exc_info=True)
                    tables = []
                page_tables.append(tables)
                page_lines.append(_extract_lines(page, [tuple(map(float, table.bbox)) for table in tables]))

            edge_counts: Counter[str] = Counter()
            for lines in page_lines:
                edge_counts.update(
                    {
                        line.signature
                        for line in lines
                        if line.edge
                        and line.signature
                        and not PAGE_NUMBER_RE.fullmatch(line.text.strip())
                    }
                )
            repeated_threshold = max(2, math.ceil(page_count * 0.5))
            repeated_edges = {signature for signature, count in edge_counts.items() if count >= repeated_threshold}

            if self.extract_images and any(page.images for page in filtered_pages):
                try:
                    pdfium_document = pdfium.PdfDocument(BytesIO(content))
                except Exception:
                    logger.warning("PDFium could not open PDF; images will be skipped", exc_info=True)

            pages: list[ParsedPage] = []
            assets: list[ParsedAsset] = []
            for page_index, (page, tables, lines) in enumerate(zip(filtered_pages, page_tables, page_lines)):
                blocks: list[ContentBlock] = []
                body_sizes = [line.size for line in lines if not line.edge and line.size > 0]
                median_size = statistics.median(body_sizes) if body_sizes else 0
                for line in lines:
                    discarded_type = None
                    if PAGE_NUMBER_RE.fullmatch(line.text.strip()):
                        discarded_type = "page_number"
                    elif line.edge and line.signature in repeated_edges:
                        discarded_type = line.edge
                    block_type = discarded_type or (
                        "title"
                        if median_size and line.size >= median_size * 1.35
                        else "list" if LIST_RE.match(line.text) else "text"
                    )
                    metadata = {"font_size": round(line.size, 2)}
                    if block_type == "title":
                        metadata["heading_level"] = 3
                    blocks.append(ContentBlock(block_type, line.bbox, line.text, 0, 0, page_index, metadata))

                for table in tables:
                    table_html = _table_to_html(table.extract())
                    if table_html:
                        blocks.append(
                            ContentBlock(
                                "table",
                                tuple(map(float, table.bbox)),
                                table_html,
                                0,
                                0,
                                page_index,
                            )
                        )

                if pdfium_document is not None and page.images:
                    image_blocks, image_assets = self._extract_assets(
                        pdfium_document, page_index, page, source_hash
                    )
                    blocks.extend(image_blocks)
                    assets.extend(image_assets)

                blocks.sort(key=lambda item: (item.bbox[1], item.bbox[0], item.type))
                for order, block in enumerate(blocks):
                    block.order = order
                pages.append(
                    ParsedPage(
                        page_index=page_index,
                        width=round(float(page.width)),
                        height=round(float(page.height)),
                        blocks=blocks,
                        metadata={"source_text_chars": len(page_texts[page_index])},
                    )
                )

            metadata = plumber_pdf.metadata or {}
            title = str(metadata.get("Title") or metadata.get("title") or "").strip()
            if title.lower() in {"untitled", "unknown"}:
                title = ""
            markdown = render_readable_pdf_markdown(pages, filename, title)
            if not markdown.strip():
                raise UnreadablePdfError("可读 PDF 解析后没有生成有效 Markdown")
            return ParsedDocument(
                markdown=markdown,
                pages=pages,
                assets=assets,
                parser="readable_pdf",
                parser_version=PARSER_VERSION,
                model="",
                metadata={
                    "source_sha256": source_hash,
                    "page_count": page_count,
                    "asset_count": len(assets),
                    "text_layer_quality": quality.to_dict(),
                    "watermark_filter": watermark_filter,
                    "repeated_header_footer_count": len(repeated_edges),
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                    "pipeline_used": False,
                    "vlm_used": False,
                },
            )
        finally:
            if pdfium_document is not None:
                pdfium_document.close()
            plumber_pdf.close()

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        return await asyncio.to_thread(self._parse_sync, content, filename)
