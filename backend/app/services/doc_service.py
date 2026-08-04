"""Document ingestion, parsing, chunking, and deletion service."""

import asyncio
import base64
import csv
from dataclasses import dataclass
from datetime import date, datetime, timezone
import html
from html.parser import HTMLParser
from io import BytesIO, StringIO
import logging
import json
import mimetypes
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

import httpx
import jieba
from rank_bm25 import BM25Okapi
from sqlalchemy import delete as sa_delete, func, select

from app.config import settings
from app.core.embedding import get_embeddings
from app.core.llm import create_chat_completion_with_retry
from app.core.minio_storage import (
    delete_objects,
    download_object_bytes,
    make_image_folder,
    object_name_from_public_url,
    upload_file_bytes,
    upload_image_bytes,
)
from app.models.base import async_session
from app.models.knowledge import Document, DocumentChunk, KnowledgeBase, KnowledgeFaq, KnowledgeFaqChunk
from app.schemas.knowledge import DocumentResponse, FaqKnowledgeResponse
from app.services.document_parser.base import ParsedDocument
from app.services.document_parser.registry import ParserRegistry

logger = logging.getLogger(__name__)
_document_parse_semaphore: asyncio.Semaphore | None = None
_document_parse_semaphore_limit = 0
_llm_chunk_semaphore: asyncio.Semaphore | None = None
_llm_chunk_semaphore_limit = 0

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".docm",
    ".ppt",
    ".pptx",
    ".pptm",
    ".ofd",
    ".ods",
    ".wps",
    ".md",
    ".txt",
    ".markdown",
    ".xlsx",
    ".csv",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".bmp",
    ".webp",
    ".tif",
    ".tiff",
}
TEXT_DIRECT_EXTENSIONS = {".md", ".markdown", ".txt"}
SPREADSHEET_EXTENSIONS = {".xlsx", ".csv"}
IMAGE_DIRECT_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
ACTIVE_PARSE_STATUSES = {"queued", "parsing", "chunking"}
OFD_EXTENSIONS_REQUIRING_PDF_CONVERSION = {".ofd"}
LEGACY_WORD_EXTENSIONS_REQUIRING_PDF_CONVERSION = {".doc"}
OFFICE_PDF_PARSE_EXTENSIONS = {".doc", ".docx", ".docm", ".ppt", ".pptx", ".pptm"}
OFFICE_EXTENSIONS_SUPPORTING_PDF_CONVERSION = OFFICE_PDF_PARSE_EXTENSIONS | {".ods"}
OOXML_EXTENSIONS_WITH_NATIVE_MARKDOWN = {".docx"}
WPS_EXTENSIONS_WITH_NATIVE_MARKDOWN = {".wps"}
LEGACY_OFFICE_EXTENSIONS_REQUIRING_UPGRADE = {".ppt"}
UNSUPPORTED_OFFICE_EXTENSIONS = {".odt", ".rtf"}
DOCUMENT_EXTENSIONS_REQUIRING_PDF_CONVERSION = (
    OFD_EXTENSIONS_REQUIRING_PDF_CONVERSION
    | LEGACY_WORD_EXTENSIONS_REQUIRING_PDF_CONVERSION
)
PDF_PIPELINE_EXTENSIONS = {".pdf"} | DOCUMENT_EXTENSIONS_REQUIRING_PDF_CONVERSION
MARKDOWN_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".svg"}
MIN_LEGACY_TEXT_LENGTH = 4
TEXT_SIGNAL_RE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff]")
NOISY_LEGACY_CHAR_RE = re.compile(r"[\u0590-\u08ff\u1000-\u2fff\ua000-\ud7ff\ue000-\uf8ff\ufff0-\uffff]")
DEFAULT_DOCUMENT_CHUNK_STRATEGY = "markdown_llm"
DEFAULT_DOCUMENT_CHUNK_CONFIG = {
    "max_char": 10000,
    "overlap_lines": 1,
}
MAX_LLM_CHUNK_CONCURRENCY = 10
MARKDOWN_STRUCTURE_CHUNK_CONFIG = {
    "max_chars": 8000,
    "min_chars": 600,
    "max_heading_level": 3,
}
MARKDOWN_STRUCTURE_MIN_MAX_CHARS = MARKDOWN_STRUCTURE_CHUNK_CONFIG["max_chars"]
SHORT_DOCUMENT_SINGLE_CHUNK_MAX_CHARS = 2000
PDF_HEADER_FOOTER_MARGIN_RATIO = 0.075
PDF_HEADER_FOOTER_MIN_MARGIN = 32.0
PDF_HEADER_FOOTER_MAX_MARGIN = 72.0
LLM_MARKDOWN_CHUNK_PROMPT = """【任务描述】
你是一个智能文档切分助手，按照【切分原则】对【输入文本】进行切分，严格按照【输出格式】回复。

【切分原则】
- 优先按照章节切分，保证单块语义完整、逻辑连贯。
- Markdown表格必须整块完整划分，严禁把一张表格拆成两段。
- 列表类型数据，如：1.xxxx、2.xxxxx、3.xxxx，不要把序号和内容xxx分开。
- QA问答对类型的数据，按照问答对分到一个chunk。
- 【输入文本】是一段包含连续文本内容的字符串，每行前面标有原始行号(见【示例输入】)。

【示例输入】
0: xxxxx
1: xxxxx
2: xxxxx
......

【输出格式】
[{"summary": "该段落总结标题50字以内", "index": [开始行号, 结束行号]},{"summary": "该段落总结标题50字以内", "index": [开始行号, 结束行号]}]
 
注意：
- 上一个段落的结束行号和下一个段落的开始行号一定相等，避免遗漏文字。
- 结束行号是开区间，切片范围包含开始行号，不包含结束行号；最后一个切片的结束行号必须等于总行数，确保覆盖到最后一行。
- 只返回 JSON 数组，不要返回 Markdown 代码块或额外解释。"""
MARKITDOWN_IMAGE_DESCRIPTION_PROMPT = """请用中文详细描述这张图片，要求：
- 说明图片中的主体、场景、文字、表格、图表、标识和关键细节。
- 如果图片包含文字，请尽量转写原文。
- 如果图片是截图、流程图、票据或表格，请按结构化方式描述其中信息。
- 只输出中文描述，不要使用英文标题。"""

UPLOAD_DIR = Path(__file__).parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


class _HtmlTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data.strip())

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def get_text(self) -> str:
        text = " ".join(" ".join(self.parts).split())
        return re.sub(r"\s*\n\s*", "\n", text).strip()


def get_document_parse_semaphore() -> asyncio.Semaphore:
    global _document_parse_semaphore, _document_parse_semaphore_limit

    limit = max(1, settings.DOCUMENT_PARSE_WORKER_CONCURRENCY)
    if _document_parse_semaphore is None or _document_parse_semaphore_limit != limit:
        _document_parse_semaphore = asyncio.Semaphore(limit)
        _document_parse_semaphore_limit = limit
    return _document_parse_semaphore


@dataclass
class ChunkItem:
    summary: str
    content: str


@dataclass
class MarkdownSection:
    level: int
    title: str
    path: str
    start_line: int
    end_line: int


def tokenize_for_bm25(text: str) -> list[str]:
    return [token.strip() for token in jieba.lcut(text) if token.strip()]


def validate_file(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"不支持的文件类型: {ext}，仅支持 {', '.join(ALLOWED_EXTENSIONS)}"
        )


def is_direct_text_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in TEXT_DIRECT_EXTENSIONS


def is_spreadsheet_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in SPREADSHEET_EXTENSIONS


def decode_text_content(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("utf-8", errors="replace")


def _form_bool(value: bool) -> str:
    return str(value).lower()


def build_document_parse_form() -> dict[str, str]:
    return {
        "image_analysis": _form_bool(settings.DOCUMENT_PARSE_IMAGE_ANALYSIS),
        "return_middle_json": _form_bool(settings.DOCUMENT_PARSE_RETURN_MIDDLE_JSON),
        "return_model_output": _form_bool(settings.DOCUMENT_PARSE_RETURN_MODEL_OUTPUT),
        "return_md": _form_bool(settings.DOCUMENT_PARSE_RETURN_MD),
        "return_images": _form_bool(settings.DOCUMENT_PARSE_RETURN_IMAGES),
        "end_page_id": str(settings.DOCUMENT_PARSE_END_PAGE_ID),
        "parse_method": settings.DOCUMENT_PARSE_PARSE_METHOD,
        "start_page_id": str(settings.DOCUMENT_PARSE_START_PAGE_ID),
        "lang_list": settings.DOCUMENT_PARSE_LANG_LIST,
        "server_url": settings.DOCUMENT_PARSE_SERVER_URL,
        "return_content_list": _form_bool(settings.DOCUMENT_PARSE_RETURN_CONTENT_LIST),
        "backend": settings.DOCUMENT_PARSE_BACKEND,
        "table_enable": _form_bool(settings.DOCUMENT_PARSE_TABLE_ENABLE),
        "response_format_zip": _form_bool(settings.DOCUMENT_PARSE_RESPONSE_FORMAT_ZIP),
        "return_original_file": _form_bool(settings.DOCUMENT_PARSE_RETURN_ORIGINAL_FILE),
        "formula_enable": _form_bool(settings.DOCUMENT_PARSE_FORMULA_ENABLE),
    }


def extract_markdown_from_parse_response(payload: dict) -> str:
    keys = (
        "md",
        "markdown",
        "md_content",
        "content",
        "text",
        "text_content",
    )
    candidates = [payload]
    for parent_key in ("data", "result", "results"):
        value = payload.get(parent_key)
        if isinstance(value, dict):
            candidates.append(value)
        elif isinstance(value, list):
            candidates.extend(item for item in value if isinstance(item, dict))

    for candidate in candidates:
        for key in keys:
            value = candidate.get(key)
            if isinstance(value, str) and value.strip():
                return value

    raise ValueError("文档解析服务未返回 Markdown 内容")


def get_parse_result_for_document(payload: dict, filename: str) -> dict:
    results = payload.get("results")
    if isinstance(results, dict) and results:
        stem = Path(filename).stem
        for key in (filename, stem):
            value = results.get(key)
            if isinstance(value, dict):
                return value

        for key, value in results.items():
            if Path(str(key)).stem == stem and isinstance(value, dict):
                return value

        first_value = next(iter(results.values()))
        if isinstance(first_value, dict):
            return first_value

    return payload


def _image_extension_from_media_type(media_type: str) -> str:
    extension = mimetypes.guess_extension(media_type)
    if extension == ".jpe":
        return ".jpg"
    return extension or ".jpg"


def _normalize_image_extension(extension: str) -> str:
    extension = extension.lower().strip()
    if extension and not extension.startswith("."):
        extension = f".{extension}"
    if extension == ".jpe":
        return ".jpg"
    return extension


def _is_allowed_markdown_image_extension(extension: str) -> bool:
    return _normalize_image_extension(extension) in MARKDOWN_IMAGE_EXTENSIONS


def _image_extension_from_name(name: str) -> str:
    return _normalize_image_extension(Path(str(name or "")).suffix)


def decode_base64_image(value: str) -> tuple[bytes, str, str]:
    media_type = "image/jpeg"
    data = value.strip()
    if data.startswith("data:"):
        match = re.match(r"^data:(?P<media>[^;]+);base64,(?P<data>.+)$", data, re.S)
        if not match:
            raise ValueError("Invalid image data URL")
        media_type = match.group("media")
        data = match.group("data")

    content = base64.b64decode(data, validate=False)
    return content, media_type, _image_extension_from_media_type(media_type)


def _markdown_image_refs(markdown: str) -> list[str]:
    return re.findall(r"!\[[^\]]*\]\(([^)]+)\)", markdown)


def upload_parse_images(images: dict | list | None, filename: str) -> dict[str, str]:
    image_urls: dict[str, str] = {}
    if not images:
        return image_urls

    image_folder = make_image_folder(filename)
    items: list[tuple[str, str]] = []
    if isinstance(images, dict):
        items = [
            (str(name), value)
            for name, value in images.items()
            if isinstance(value, str) and value.strip()
        ]
    elif isinstance(images, list):
        for idx, item in enumerate(images):
            if isinstance(item, dict):
                name = str(item.get("name") or item.get("filename") or f"image_{idx}")
                value = item.get("data") or item.get("base64") or item.get("content")
                if isinstance(value, str) and value.strip():
                    items.append((name, value))
            elif isinstance(item, str) and item.strip():
                items.append((f"image_{idx}", item))

    for idx, (name, value) in enumerate(items, start=1):
        content, media_type, extension = decode_base64_image(value)
        name_extension = _image_extension_from_name(name)
        if name_extension:
            extension = name_extension
        if not _is_allowed_markdown_image_extension(extension):
            logger.info("Skip parsed image with unsupported extension: %s", name)
            continue
        compact_filename = f"i{idx}{extension}"
        image_urls[name] = upload_image_bytes(
            content,
            extension,
            media_type,
            folder=image_folder,
            filename=compact_filename,
            compact_name=True,
        )

    return image_urls


def replace_markdown_images(markdown: str, image_urls: dict[str, str]) -> str:
    refs = _markdown_image_refs(markdown)
    basename_urls = {Path(name).name: url for name, url in image_urls.items()}
    sequential_urls = list(image_urls.values())
    ref_index = 0

    def replace(match: re.Match) -> str:
        nonlocal ref_index
        alt = match.group(1)
        src = match.group(2)
        current_ref_index = ref_index
        ref_index += 1
        src_basename = Path(src).name
        url = image_urls.get(src) or basename_urls.get(src_basename)
        if not url and len(refs) == len(sequential_urls):
            url = sequential_urls[current_ref_index]
        if not url:
            if not _is_allowed_markdown_image_extension(_image_extension_from_name(src)):
                return ""
            return match.group(0)
        return f"![{alt}]({url})"

    return re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", replace, markdown)


def extract_minio_object_names_from_markdown(markdown: str) -> set[str]:
    object_names: set[str] = set()
    for ref in _markdown_image_refs(markdown):
        object_name = object_name_from_public_url(ref)
        if object_name:
            object_names.add(object_name)
    return object_names


def extract_markdown_with_uploaded_images(payload: dict, filename: str) -> str:
    result = get_parse_result_for_document(payload, filename)
    markdown = extract_markdown_from_parse_response(result)
    image_urls = upload_parse_images(result.get("images"), filename)
    return replace_markdown_images(markdown, image_urls)


def _import_pdf_reader():
    try:
        from pypdf import PdfReader
    except ModuleNotFoundError:
        from PyPDF2 import PdfReader
    return PdfReader


def _normalize_pdf_text(text: str) -> str:
    normalized_lines: list[str] = []
    previous_blank = False

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for raw_line in text.splitlines():
        line = raw_line.replace("\t", " ").strip()
        line = re.sub(r"[ \u3000]{2,}", " ", line)
        if not line:
            if normalized_lines and not previous_blank:
                normalized_lines.append("")
            previous_blank = True
            continue
        normalized_lines.append(line)
        previous_blank = False

    while normalized_lines and not normalized_lines[-1]:
        normalized_lines.pop()
    return "\n".join(normalized_lines)


def _is_inside_bbox(item: dict, bbox: tuple[float, float, float, float]) -> bool:
    x0, top, x1, bottom = bbox
    item_x = (item["x0"] + item["x1"]) / 2
    item_y = (item["top"] + item["bottom"]) / 2
    return x0 <= item_x <= x1 and top <= item_y <= bottom


def _pdf_header_footer_margin(page) -> float:
    height = float(getattr(page, "height", 0) or 0)
    if height <= 0:
        return 0
    return min(
        PDF_HEADER_FOOTER_MAX_MARGIN,
        max(PDF_HEADER_FOOTER_MIN_MARGIN, height * PDF_HEADER_FOOTER_MARGIN_RATIO),
    )


def _pdf_item_vertical_center(item: dict) -> float | None:
    try:
        top = float(item["top"])
        bottom = float(item["bottom"])
    except (KeyError, TypeError, ValueError):
        return None
    return (top + bottom) / 2


def _is_pdf_header_footer_item(page, item: dict) -> bool:
    margin = _pdf_header_footer_margin(page)
    if margin <= 0:
        return False
    center = _pdf_item_vertical_center(item)
    if center is None:
        return False
    height = float(getattr(page, "height", 0) or 0)
    return center <= margin or center >= height - margin


def _is_pdf_header_footer_bbox(page, bbox: tuple[float, float, float, float]) -> bool:
    margin = _pdf_header_footer_margin(page)
    if margin <= 0:
        return False
    _x0, top, _x1, bottom = bbox
    center = (float(top) + float(bottom)) / 2
    height = float(getattr(page, "height", 0) or 0)
    return center <= margin or center >= height - margin


def _extract_pdf_text_without_tables(page, tables) -> str:
    from pdfplumber.utils import extract_text

    table_bboxes = [table.bbox for table in tables]
    chars = [
        char
        for char in page.chars
        if not _is_pdf_header_footer_item(page, char)
        and not any(_is_inside_bbox(char, bbox) for bbox in table_bboxes)
    ]
    if not chars:
        return ""
    return extract_text(chars, layout=True) or ""


def _pdf_table_to_html(table_data: list[list[str | None]]) -> str:
    rows: list[str] = []
    for row in table_data:
        if not row or not any((cell or "").strip() for cell in row):
            continue
        cells = []
        for cell in row:
            value = html.escape((cell or "").strip()).replace("\n", "<br>")
            cells.append(f"<td>{value}</td>")
        rows.append(f"  <tr>{''.join(cells)}</tr>")

    if not rows:
        return ""
    return "\n".join(["<table>", *rows, "</table>"])


def _is_probable_pdf_table(table) -> bool:
    table_data = table.extract()
    non_empty_rows = [
        row for row in table_data if row and any((cell or "").strip() for cell in row)
    ]
    max_columns = max((len(row) for row in non_empty_rows), default=0)
    return len(non_empty_rows) >= 2 and max_columns >= 2


def _is_readable_pdf(content: bytes) -> bool:
    try:
        import pdfplumber

        with pdfplumber.open(BytesIO(content)) as pdf:
            text_len = 0
            char_count = 0
            for page in pdf.pages:
                char_count += len(page.chars or [])
                text_len += len((page.extract_text() or "").strip())
                if char_count >= 20 or text_len >= 50:
                    return True
    except Exception:
        logger.exception("Failed to inspect PDF readability")
        return False
    return False


def _pdf_image_markdown_item(url: str) -> dict[str, str]:
    return {
        "url": url,
    }


def _office_normalize_text(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text.strip())


def _office_image_markdown(url: str, alt: str) -> str:
    return f"![{alt}]({url})"


def normalize_markitdown_image_markdown(markdown: str) -> str:
    replacements = {
        "ImageSize": "图片尺寸",
        "Title": "标题",
        "Caption": "图注",
        "Description": "图片描述",
        "Keywords": "关键词",
        "Artist": "创作者",
        "Author": "作者",
        "DateTimeOriginal": "原始拍摄时间",
        "CreateDate": "创建时间",
        "GPSPosition": "GPS 位置",
    }
    normalized = markdown
    for source, target in replacements.items():
        normalized = re.sub(rf"(?m)^{re.escape(source)}:", f"{target}：", normalized)
    normalized = re.sub(r"(?im)^#\s*Description\s*:?\s*$", "# 图片描述", normalized)
    return normalized


def _upload_office_image(
    image_data: bytes,
    extension: str,
    filename: str,
    image_index: int,
    alt: str,
) -> str:
    extension = _normalize_image_extension(extension)
    if not _is_allowed_markdown_image_extension(extension):
        logger.info("Skip office image with unsupported extension: %s", extension)
        return ""
    content_type = mimetypes.guess_type(f"image{extension}")[0] or "application/octet-stream"
    image_folder = make_image_folder(filename)
    output_name = f"i{image_index}{extension.lower()}"
    url = upload_image_bytes(
        image_data,
        extension,
        content_type,
        folder=image_folder,
        filename=output_name,
        compact_name=True,
    )
    return _office_image_markdown(url, alt)


def _office_table_to_html(rows: list[list[str]]) -> str:
    return _pdf_table_to_html(rows)


def _iter_docx_blocks(document):
    from docx.document import Document as DocxDocument
    from docx.oxml.ns import qn
    from docx.table import Table, _Cell
    from docx.text.paragraph import Paragraph

    parent = document.element.body if isinstance(document, DocxDocument) else document._tc
    for child in parent.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, document)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document)


def _docx_paragraph_images(paragraph, filename: str, image_state: dict[str, str], image_counter: list[int]) -> list[str]:
    from docx.oxml.ns import qn

    refs: list[str] = []
    blips = paragraph._p.xpath(".//a:blip")
    for blip in blips:
        rel_id = blip.get(qn("r:embed")) or blip.get(qn("r:link"))
        if not rel_id:
            continue
        if rel_id not in image_state:
            image_part = paragraph.part.related_parts.get(rel_id)
            if not image_part:
                continue
            extension = Path(image_part.partname).suffix or ".png"
            image_counter[0] += 1
            image_state[rel_id] = _upload_office_image(
                image_part.blob,
                extension,
                filename,
                image_counter[0],
                f"图片 {image_counter[0]}",
            )
        refs.append(image_state[rel_id])
    return refs


def _docx_table_to_rows(table) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            parts = [
                _office_normalize_text(paragraph.text)
                for paragraph in cell.paragraphs
                if _office_normalize_text(paragraph.text)
            ]
            cells.append("<br>".join(parts))
        rows.append(cells)
    return rows


def _docx_table_images_to_markdown(
    table,
    filename: str,
    image_state: dict[str, str],
    image_counter: list[int],
) -> list[str]:
    chunks: list[str] = []
    for row_index, row in enumerate(table.rows, start=1):
        for col_index, cell in enumerate(row.cells, start=1):
            for paragraph in cell.paragraphs:
                images = _docx_paragraph_images(paragraph, filename, image_state, image_counter)
                for image in images:
                    chunks.append(image.replace("![图片", f"![表格第 {row_index} 行第 {col_index} 列图片", 1))
    return chunks


def _docx_paragraph_to_markdown(
    paragraph,
    filename: str,
    image_state: dict[str, str],
    image_counter: list[int],
) -> str:
    text = _office_normalize_text(paragraph.text)
    style_name = (paragraph.style.name if paragraph.style is not None else "").lower()
    lines: list[str] = []

    if text:
        heading_match = re.match(r"heading\s+([1-6])", style_name)
        if heading_match:
            level = int(heading_match.group(1))
            lines.append(f"{'#' * level} {text}")
        elif style_name == "title":
            lines.append(f"# {text}")
        elif "list bullet" in style_name:
            lines.append(f"- {text}")
        elif "list number" in style_name:
            lines.append(f"1. {text}")
        else:
            lines.append(text)

    lines.extend(_docx_paragraph_images(paragraph, filename, image_state, image_counter))
    return "\n".join(lines)


def _parse_docx_to_markdown_sync(content: bytes, filename: str) -> str:
    try:
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ModuleNotFoundError as exc:
        raise ValueError("python-docx 未安装，无法解析 docx 文件") from exc

    document = Document(BytesIO(content))
    image_state: dict[str, str] = {}
    image_counter = [0]
    chunks: list[str] = []

    for block in _iter_docx_blocks(document):
        if isinstance(block, Paragraph):
            chunk = _docx_paragraph_to_markdown(block, filename, image_state, image_counter)
        elif isinstance(block, Table):
            table_chunks = [_office_table_to_html(_docx_table_to_rows(block))]
            table_chunks.extend(_docx_table_images_to_markdown(block, filename, image_state, image_counter))
            chunk = "\n\n".join(item for item in table_chunks if item.strip())
        else:
            chunk = ""

        if chunk.strip():
            chunks.append(chunk.strip())

    markdown = "\n\n".join(chunks).strip()
    if not markdown:
        raise ValueError("docx 文件未提取到 Markdown 内容")
    return markdown


def _pptx_shape_position(shape) -> tuple[int, int]:
    return (int(getattr(shape, "top", 0) or 0), int(getattr(shape, "left", 0) or 0))


def _pptx_shape_text(shape) -> str:
    if not getattr(shape, "has_text_frame", False):
        return ""
    return _office_normalize_text(shape.text)


def _pptx_table_to_rows(shape) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in shape.table.rows:
        rows.append([_office_normalize_text(cell.text) for cell in row.cells])
    return rows


def _extract_pptx_shape(
    shape,
    filename: str,
    slide_index: int,
    image_counter: list[int],
    picture_shape_type,
) -> list[str]:
    chunks: list[str] = []

    if hasattr(shape, "shapes"):
        for child in sorted(shape.shapes, key=_pptx_shape_position):
            chunks.extend(_extract_pptx_shape(child, filename, slide_index, image_counter, picture_shape_type))
        return chunks

    if getattr(shape, "has_table", False):
        table_html = _office_table_to_html(_pptx_table_to_rows(shape))
        if table_html:
            chunks.append(table_html)
        return chunks

    if getattr(shape, "shape_type", None) == picture_shape_type:
        image_counter[0] += 1
        extension = f".{shape.image.ext or 'png'}"
        chunks.append(
            _upload_office_image(
                shape.image.blob,
                extension,
                filename,
                image_counter[0],
                f"第 {slide_index} 页幻灯片图片 {image_counter[0]}",
            )
        )
        return chunks

    text = _pptx_shape_text(shape)
    if text:
        chunks.append(text)
    return chunks


def _parse_pptx_to_markdown_sync(content: bytes, filename: str) -> str:
    try:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
    except ModuleNotFoundError as exc:
        raise ValueError("python-pptx 未安装，无法解析 pptx 文件") from exc

    presentation = Presentation(BytesIO(content))
    slide_chunks: list[str] = []
    image_counter = [0]

    for slide_index, slide in enumerate(presentation.slides, start=1):
        title = _office_normalize_text(slide.shapes.title.text) if slide.shapes.title else ""
        header = f"## 第 {slide_index} 页幻灯片：{title}" if title else f"## 第 {slide_index} 页幻灯片"
        chunks = [header]

        for shape in sorted(slide.shapes, key=_pptx_shape_position):
            if slide.shapes.title is not None and shape == slide.shapes.title:
                continue
            chunks.extend(_extract_pptx_shape(shape, filename, slide_index, image_counter, MSO_SHAPE_TYPE.PICTURE))

        try:
            notes = _office_normalize_text(slide.notes_slide.notes_text_frame.text)
        except Exception:
            notes = ""
        if notes:
            chunks.append("### 备注\n\n" + notes)

        slide_chunks.append("\n\n".join(chunk for chunk in chunks if chunk.strip()))

    markdown = "\n\n---\n\n".join(slide_chunks).strip()
    if not markdown:
        raise ValueError("pptx 文件未提取到 Markdown 内容")
    return markdown


async def parse_ooxml_to_markdown(content: bytes, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".docx":
        return await asyncio.to_thread(_parse_docx_to_markdown_sync, content, filename)
    if ext == ".pptx":
        return await asyncio.to_thread(_parse_pptx_to_markdown_sync, content, filename)
    raise ValueError(f"不支持的 OOXML 文件类型: {filename}")


def _zip_members_from_bytes(content: bytes) -> set[str]:
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            return set(archive.namelist())
    except zipfile.BadZipFile:
        return set()


def _cleanup_legacy_line(value: str) -> str:
    value = value.strip()
    matches = list(TEXT_SIGNAL_RE.finditer(value))
    if not matches:
        return ""

    value = value[matches[0].start():matches[-1].end()].strip()
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", value))
    ascii_word_count = len(re.findall(r"[A-Za-z0-9]", value))
    if cjk_count < 2 and ascii_word_count < 6:
        return ""
    if NOISY_LEGACY_CHAR_RE.search(value):
        return ""

    signal_count = len(TEXT_SIGNAL_RE.findall(value))
    if signal_count / max(len(value), 1) < 0.35:
        return ""
    return value


def _cleanup_legacy_text(value: str) -> str:
    value = value.replace("\x00", "")
    value = value.replace("\x0b", "\n").replace("\x0c", "\n")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\u0000-\u0008\u000e-\u001f\u007f-\u009f]", "", value)
    value = re.sub(r"[ \t]{2,}", " ", value)
    value = re.sub(r"\n[ \t]+", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    lines = [_cleanup_legacy_line(line) for line in value.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _is_useful_legacy_text(value: str) -> bool:
    value = _cleanup_legacy_text(value)
    if not value or not TEXT_SIGNAL_RE.search(value):
        return False
    signal_chars = TEXT_SIGNAL_RE.findall(value)
    return len(signal_chars) / max(len(value), 1) >= 0.25


def _iter_utf16le_legacy_strings(content: bytes):
    for start_offset in (0, 1):
        start: int | None = None
        chars = bytearray()
        for index in range(start_offset, len(content) - 1, 2):
            codepoint = int.from_bytes(content[index:index + 2], "little", signed=False)
            is_printable = (
                codepoint in (9, 10, 11, 12, 13)
                or codepoint == 0x3000
                or 0x20 <= codepoint <= 0xD7FF
                or 0xE000 <= codepoint <= 0xFFFD
            )
            if is_printable:
                if start is None:
                    start = index
                chars.extend(content[index:index + 2])
                continue
            if start is not None and len(chars) >= MIN_LEGACY_TEXT_LENGTH * 2:
                text = chars.decode("utf-16le", errors="ignore")
                if _is_useful_legacy_text(text):
                    yield start, _cleanup_legacy_text(text)
            start = None
            chars.clear()
        if start is not None and len(chars) >= MIN_LEGACY_TEXT_LENGTH * 2:
            text = chars.decode("utf-16le", errors="ignore")
            if _is_useful_legacy_text(text):
                yield start, _cleanup_legacy_text(text)


def _iter_ascii_legacy_strings(content: bytes):
    start: int | None = None
    chars = bytearray()
    for index, byte in enumerate(content):
        is_printable = byte in (9, 10, 11, 12, 13) or 0x20 <= byte <= 0x7E
        if is_printable:
            if start is None:
                start = index
            chars.append(byte)
            continue
        if start is not None and len(chars) >= MIN_LEGACY_TEXT_LENGTH:
            text = chars.decode("utf-8", errors="ignore")
            if _is_useful_legacy_text(text):
                yield start, _cleanup_legacy_text(text)
        start = None
        chars.clear()
    if start is not None and len(chars) >= MIN_LEGACY_TEXT_LENGTH:
        text = chars.decode("utf-8", errors="ignore")
        if _is_useful_legacy_text(text):
            yield start, _cleanup_legacy_text(text)


def _extract_legacy_text_chunks(content: bytes) -> list[str]:
    candidates = [
        *_iter_utf16le_legacy_strings(content),
        *_iter_ascii_legacy_strings(content),
    ]
    chunks: list[str] = []
    seen: set[str] = set()
    for _position, text in sorted(candidates, key=lambda item: (item[0], -len(item[1]))):
        normalized_key = re.sub(r"\s+", " ", text).strip().lower()
        if not normalized_key or normalized_key in seen:
            continue
        if any(normalized_key in existing or existing in normalized_key for existing in seen):
            continue
        seen.add(normalized_key)
        chunks.append(text)
    return chunks


def _legacy_chunks_to_markdown(filename: str, chunks: list[str]) -> str:
    body = [f"# {Path(filename).stem or 'document'}"]
    previous = ""
    for chunk in chunks:
        chunk = _cleanup_legacy_text(chunk)
        if not chunk or chunk == previous:
            continue
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        if lines:
            body.append("\n".join(lines))
        previous = chunk
    return "\n\n".join(body).strip()


def _parse_legacy_wps_to_markdown_sync(content: bytes, filename: str, zip_checked: bool) -> str:
    chunks = _extract_legacy_text_chunks(content)
    if not chunks:
        zip_note = "不是 docx-like ZIP 结构" if zip_checked else "无法读取 ZIP 结构"
        raise ValueError(
            f"WPS 文件无法解析：{zip_note}，且老格式文本抽取未找到有效文本。"
            "文件可能是扫描图片、加密文档，或内容被复杂二进制结构压缩。"
        )
    markdown = _legacy_chunks_to_markdown(filename, chunks)
    if not markdown.strip():
        raise ValueError("WPS 文件无法解析：老格式文本抽取结果为空")
    return markdown


def _parse_wps_to_markdown_sync(content: bytes, filename: str) -> str:
    members = _zip_members_from_bytes(content)
    if "word/document.xml" in members:
        return _parse_docx_to_markdown_sync(content, filename)
    return _parse_legacy_wps_to_markdown_sync(content, filename, zip_checked=bool(members))


async def parse_wps_to_markdown(content: bytes, filename: str) -> str:
    return await asyncio.to_thread(_parse_wps_to_markdown_sync, content, filename)


def raise_legacy_office_upgrade_required(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    if ext == ".ppt":
        raise ValueError("当前不支持直接解析.ppt ，请先转换为 .pptx 格式后重新上传")
    raise ValueError(f"当前不支持直接解析 {ext or '该'} 老格式文件，请先转换为新版 Office 格式后重新上传。")


def raise_unsupported_office_format(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    raise ValueError(f"当前不支持解析 {ext} 文件，请转换为 .docx、.pdf、.wps、.xlsx、.csv、.md 或 .txt 后重新上传。")


def _flatten_pil_image_on_white(image) -> object:
    from PIL import Image

    if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        background.alpha_composite(rgba)
        return background.convert("RGB")
    if image.mode == "CMYK":
        return image.convert("RGB")
    if image.mode != "RGB":
        return image.convert("RGB")
    return image


def _pil_image_to_png_bytes(image) -> bytes:
    output = BytesIO()
    _flatten_pil_image_on_white(image).save(output, format="PNG")
    return output.getvalue()


def _normalize_extracted_pdf_image_bytes(image_data: bytes) -> bytes | None:
    try:
        from PIL import Image

        with Image.open(BytesIO(image_data)) as image:
            return _pil_image_to_png_bytes(image)
    except Exception:
        logger.debug("Failed to normalize extracted PDF image", exc_info=True)
        return None


def _is_probably_invalid_extracted_pdf_image(image_data: bytes) -> bool:
    try:
        from PIL import Image, ImageStat

        with Image.open(BytesIO(image_data)) as image:
            rgb = _flatten_pil_image_on_white(image)
            extrema = rgb.getextrema()
            if all(channel_min <= 3 and channel_max <= 3 for channel_min, channel_max in extrema):
                return True

            stat = ImageStat.Stat(rgb)
            # Only reject nearly uniform black output. The old broad dark-pixel
            # heuristic also discarded legitimate dark screenshots and photos.
            if max(stat.mean) <= 8 and max(stat.stddev) <= 4:
                return True
    except Exception:
        return False
    return False


def _upload_pdf_images(content: bytes, filename: str) -> dict[int, list[dict[str, str]]]:
    if not settings.DOCUMENT_PARSE_EXTRACT_PDF_IMAGES:
        return {}

    try:
        import pdfplumber
    except ModuleNotFoundError:
        logger.warning("pdfplumber 未安装，跳过 PDF 图片抽取")
        return {}

    image_folder = make_image_folder(filename)
    page_images: dict[int, list[dict[str, str]]] = {}
    pymupdf_document = None
    try:
        try:
            import pymupdf
        except ModuleNotFoundError:
            import fitz as pymupdf
        pymupdf_document = pymupdf.open(stream=content, filetype="pdf")
    except Exception:
        logger.debug("PyMuPDF unavailable for PDF image rendering", exc_info=True)

    try:
        with pdfplumber.open(BytesIO(content)) as pdf:
            for page_index, page in enumerate(pdf.pages, start=1):
                image_items: list[dict[str, str]] = []
                pymupdf_page = None
                if pymupdf_document is not None and page_index <= len(pymupdf_document):
                    pymupdf_page = pymupdf_document[page_index - 1]
                for image_index, image in enumerate(page.images or [], start=1):
                    try:
                        image_data = _extract_visible_pdf_image_bytes(
                            page,
                            pymupdf_page,
                            image,
                        )
                        if not image_data:
                            logger.warning(
                                "Skip undecodable or solid-black PDF image on page %s at index %s",
                                page_index,
                                image_index,
                            )
                            continue

                        output_name = f"p{page_index}-{image_index}.png"
                        url = upload_image_bytes(
                            image_data,
                            ".png",
                            "image/png",
                            folder=image_folder,
                            filename=output_name,
                            compact_name=True,
                        )
                        image_items.append(_pdf_image_markdown_item(url))
                    except Exception:
                        logger.warning(
                            "Failed to extract PDF image on page %s at index %s",
                            page_index,
                            image_index,
                            exc_info=True,
                        )
                page_images[page_index] = image_items
    finally:
        if pymupdf_document is not None:
            pymupdf_document.close()

    return page_images


def _pdfplumber_image_to_png_bytes(image: dict, image_module) -> bytes | None:
    stream = image.get("stream")
    if not stream:
        return None
    try:
        raw = stream.get_data()
        width, height = image.get("srcsize") or (image.get("width"), image.get("height"))
        width = int(width)
        height = int(height)
        colorspace = " ".join(str(item) for item in image.get("colorspace") or [])
        if "DeviceCMYK" in colorspace:
            mode = "CMYK"
        elif "DeviceGray" in colorspace or "DeviceGrey" in colorspace:
            mode = "L"
        else:
            mode = "RGB"

        expected_lengths = {
            "RGB": width * height * 3,
            "CMYK": width * height * 4,
            "L": width * height,
        }
        if len(raw) < expected_lengths[mode]:
            return None

        pil_image = image_module.frombytes(mode, (width, height), raw[: expected_lengths[mode]])
        return _pil_image_to_png_bytes(pil_image)
    except Exception:
        logger.debug("Failed to decode PDF image stream", exc_info=True)
        return None


def _pdfplumber_image_crop_to_png_bytes(page, image: dict) -> bytes | None:
    try:
        bbox = (
            float(image["x0"]),
            float(image["top"]),
            float(image["x1"]),
            float(image["bottom"]),
        )
        cropped = page.crop(bbox, strict=False)
        rendered = cropped.to_image(resolution=160, antialias=True)
        return _pil_image_to_png_bytes(rendered.original)
    except Exception:
        logger.debug("Failed to render PDF image crop", exc_info=True)
        return None


def _pymupdf_image_crop_to_png_bytes(page, image: dict) -> bytes | None:
    if page is None:
        return None
    try:
        try:
            import pymupdf
        except ModuleNotFoundError:
            import fitz as pymupdf

        page_rect = page.rect
        clip = pymupdf.Rect(
            max(0.0, float(image["x0"])),
            max(0.0, float(image["top"])),
            min(float(page_rect.width), float(image["x1"])),
            min(float(page_rect.height), float(image["bottom"])),
        )
        if clip.is_empty or clip.is_infinite:
            return None
        scale = 160 / 72
        pixmap = page.get_pixmap(
            matrix=pymupdf.Matrix(scale, scale),
            clip=clip,
            colorspace=pymupdf.csRGB,
            alpha=False,
        )
        return pixmap.tobytes("png")
    except Exception:
        logger.debug("Failed to render PDF image crop via PyMuPDF", exc_info=True)
        return None


def _extract_visible_pdf_image_bytes(pdfplumber_page, pymupdf_page, image: dict) -> bytes | None:
    candidates = [
        _pymupdf_image_crop_to_png_bytes(pymupdf_page, image),
        _pdfplumber_image_crop_to_png_bytes(pdfplumber_page, image),
    ]
    try:
        from PIL import Image

        candidates.append(_pdfplumber_image_to_png_bytes(image, Image))
    except ModuleNotFoundError:
        pass

    for image_data in candidates:
        if image_data and not _is_probably_invalid_extracted_pdf_image(image_data):
            return image_data
    return None


def _parse_readable_pdf_to_markdown_sync(content: bytes, filename: str) -> str | None:
    if not _is_readable_pdf(content):
        return None

    try:
        import pdfplumber
    except ModuleNotFoundError:
        logger.warning("pdfplumber 未安装，PDF 解析回退 MarkItDown")
        return None

    PdfReader = _import_pdf_reader()
    reader = PdfReader(BytesIO(content))
    metadata = getattr(reader, "metadata", None)
    title = getattr(metadata, "title", None) if metadata else None
    title = title or Path(filename).stem
    page_images = _upload_pdf_images(content, filename)
    parts = [f"# {title}", ""]

    with pdfplumber.open(BytesIO(content)) as pdf:
        for page_index, page in enumerate(pdf.pages, start=1):
            tables = [
                table
                for table in page.find_tables()
                if _is_probable_pdf_table(table)
                and not _is_pdf_header_footer_bbox(page, table.bbox)
            ]
            text = _normalize_pdf_text(_extract_pdf_text_without_tables(page, tables))
            if text:
                parts.extend([text, ""])
            else:
                parts.extend(["_本页未提取到可识别文本。_", ""])

            for table_index, table in enumerate(tables, start=1):
                table_html = _pdf_table_to_html(table.extract())
                if table_html:
                    parts.extend([f"### 表格 {table_index}", "", table_html, ""])

            for image_index, image_item in enumerate(page_images.get(page_index, []), start=1):
                image_url = image_item.get("url", "")
                if not image_url:
                    continue
                parts.append(f"![图片 {image_index}]({image_url})")
                parts.append("")

    markdown = "\n".join(parts).rstrip()
    return markdown if markdown.strip() else None


async def parse_readable_pdf_to_markdown(content: bytes, filename: str) -> str | None:
    return await asyncio.to_thread(_parse_readable_pdf_to_markdown_sync, content, filename)


async def parse_pdf_content(content: bytes, filename: str) -> str:
    markdown = await parse_readable_pdf_to_markdown(content, filename)
    if markdown:
        return markdown
    return await parse_document_with_markitdown(content, filename)


async def parse_document_with_remote_service(file_path: str, filename: str) -> dict:
    with open(file_path, "rb") as f:
        content = f.read()
    async with get_document_parse_semaphore():
        markdown = await parse_document_content(content, filename)
        return {"md": markdown}


def convert_ofd_to_pdf_bytes(content: bytes, filename: str) -> tuple[bytes, str]:
    pdf_filename = f"{Path(filename).stem or 'document'}.pdf"
    invoice_pdf = try_convert_einvoice_ofd_to_pdf(content)
    if invoice_pdf:
        return invoice_pdf, pdf_filename

    try:
        from easyofd.ofd import OFD
        from easyofd.draw.draw_pdf import DrawPDF
        from easyofd.parser_ofd.file_content_parser import ContentFileParser
    except ModuleNotFoundError as exc:
        raise ValueError("OFD 转 PDF 需要安装 easyofd，请先同步后端依赖") from exc

    ofd = OFD()
    try:
        register_reportlab_chinese_fonts()
        patch_easyofd_content_parser(ContentFileParser)
        patch_easyofd_pdf_drawer(DrawPDF)
        ofd_content = base64.b64encode(content).decode("ascii")
        ofd.read(ofd_content, fmt="b64")
        pdf_content = ofd.to_pdf()
    except Exception as exc:
        raise ValueError(f"OFD 文件转 PDF 失败，请检查 OFD 文件内容或 easyofd 兼容性: {exc}") from exc
    finally:
        try:
            ofd.del_data()
        except Exception:
            pass

    if not isinstance(pdf_content, (bytes, bytearray)) or not bytes(pdf_content).startswith(b"%PDF"):
        raise ValueError("OFD 文件转 PDF 失败，easyofd 未返回有效 PDF 内容")

    return bytes(pdf_content), pdf_filename


def _find_soffice_binary() -> str | None:
    env_binary = os.getenv("SOFFICE_BINARY") or os.getenv("LIBREOFFICE_BINARY")
    runtime_bin_root = Path.home() / ".cache" / "codex-runtimes"
    candidates = [
        env_binary,
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ]
    if runtime_bin_root.exists():
        candidates.extend(str(path) for path in runtime_bin_root.glob("*/dependencies/bin/soffice"))
    return next((path for path in candidates if path and Path(path).exists()), None)


def _office_preview_library_paths() -> list[str]:
    paths: list[str] = []
    configured = os.getenv("OFFICE_PREVIEW_LIBRARY_PATH", "")
    paths.extend(path for path in configured.split(os.pathsep) if path)

    runtime_root = Path.home() / ".cache" / "codex-runtimes"
    if runtime_root.exists():
        paths.extend(str(path) for path in runtime_root.glob("*/dependencies/native/*/*/lib"))
        paths.extend(str(path) for path in runtime_root.glob("*/dependencies/python/lib/python*/site-packages/PIL/.dylibs"))

    python_roots = [Path(sys.prefix), Path(sys.base_prefix)]
    paths.extend(str(root / "lib") for root in python_roots)
    try:
        paths.extend(str(Path(path) / "PIL" / ".dylibs") for path in site.getsitepackages())
    except Exception:
        pass

    unique_paths = list(dict.fromkeys(paths))
    return [path for path in unique_paths if Path(path).exists()]


def _office_preview_subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    library_paths = _office_preview_library_paths()
    for name in ("DYLD_LIBRARY_PATH", "LD_LIBRARY_PATH"):
        existing = env.get(name)
        combined_paths = [*library_paths]
        if existing:
            combined_paths.extend(path for path in existing.split(os.pathsep) if path)
        if combined_paths:
            env[name] = os.pathsep.join(list(dict.fromkeys(combined_paths)))
    return env


def convert_office_to_pdf_bytes(content: bytes, filename: str) -> tuple[bytes, str]:
    soffice = _find_soffice_binary()
    if not soffice:
        raise ValueError("Office 文件转 PDF 需要 LibreOffice/soffice，请安装 LibreOffice 或设置 SOFFICE_BINARY")

    source_name = Path(filename or "document").name
    source_ext = Path(source_name).suffix.lower()
    if source_ext not in OFFICE_EXTENSIONS_SUPPORTING_PDF_CONVERSION:
        raise ValueError(f"不支持转换为 PDF 的 Office 文件类型: {filename}")

    with tempfile.TemporaryDirectory(prefix="openqa_office_pdf_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        source_path = tmp_path / source_name
        output_dir = tmp_path / "out"
        profile_dir = tmp_path / "profile"
        output_dir.mkdir()
        profile_dir.mkdir()
        source_path.write_bytes(content)

        command = [
            soffice,
            "--headless",
            "--nologo",
            "--nofirststartwizard",
            "--nodefault",
            "--nolockcheck",
            f"-env:UserInstallation={profile_dir.as_uri()}",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output_dir),
            str(source_path),
        ]
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
                env=_office_preview_subprocess_env(),
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Office 文件转 PDF 超时") from exc

        pdf_path = output_dir / f"{source_path.stem}.pdf"
        if result.returncode != 0 or not pdf_path.exists():
            detail = (result.stderr or result.stdout or "").strip()
            message = "Office 文件转 PDF 失败"
            if detail:
                message = f"{message}: {detail[:500]}"
            if "Library not loaded" in detail or "cannot open shared object file" in detail:
                message = f"{message}。可通过 OFFICE_PREVIEW_LIBRARY_PATH 指定 LibreOffice 依赖库目录"
            raise ValueError(message)

        pdf_content = pdf_path.read_bytes()
        if not pdf_content.startswith(b"%PDF"):
            raise ValueError("Office 文件转 PDF 失败，未生成有效 PDF")
        return pdf_content, f"{Path(filename).stem or 'document'}.pdf"


def try_convert_einvoice_ofd_to_pdf(content: bytes) -> bytes | None:
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            invoice_name = next(
                (name for name in archive.namelist() if name.endswith("original_invoice.xml")),
                None,
            )
            if not invoice_name:
                return None
            invoice_xml = archive.read(invoice_name)
            qr_bytes = archive.read("Doc_0/Res/qr.png") if "Doc_0/Res/qr.png" in archive.namelist() else None
    except Exception:
        return None

    try:
        invoice = parse_einvoice_xml(invoice_xml)
        return draw_einvoice_pdf(invoice, qr_bytes)
    except Exception as exc:
        logger.warning("电子发票 OFD 专用转换失败，回退 easyofd: %s", exc)
        return None


def parse_einvoice_xml(invoice_xml: bytes) -> dict:
    root = ET.fromstring(invoice_xml)

    def text(name: str) -> str:
        element = root.find(f".//{{*}}{name}")
        return (element.text or "").strip() if element is not None else ""

    goods: list[dict[str, str]] = []
    for item in root.findall(".//{*}GoodsInfo"):
        def item_text(name: str) -> str:
            element = item.find(f".//{{*}}{name}")
            return (element.text or "").strip() if element is not None else ""

        goods.append(
            {
                "item": item_text("Item"),
                "spec": item_text("Specification"),
                "unit": item_text("MeasurementDimension"),
                "quantity": item_text("Quantity"),
                "price": item_text("Price"),
                "amount": item_text("Amount"),
                "tax_rate": item_text("TaxScheme"),
                "tax_amount": item_text("TaxAmount"),
            }
        )

    return {
        "invoice_code": text("InvoiceCode"),
        "invoice_no": text("InvoiceNo"),
        "issue_date": text("IssueDate"),
        "check_code": text("InvoiceCheckCode"),
        "machine_no": text("MachineNo"),
        "tax_control_code": text("TaxControlCode"),
        "buyer_name": text("BuyerName"),
        "buyer_tax_id": text("BuyerTaxID"),
        "buyer_addr_tel": text("BuyerAddrTel"),
        "buyer_account": text("BuyerFinancialAccount"),
        "seller_name": text("SellerName"),
        "seller_tax_id": text("SellerTaxID"),
        "seller_addr_tel": text("SellerAddrTel"),
        "seller_account": text("SellerFinancialAccount"),
        "total_amount": text("TaxExclusiveTotalAmount"),
        "total_tax": text("TaxTotalAmount"),
        "total_with_tax": text("TaxInclusiveTotalAmount"),
        "payee": text("Payee"),
        "checker": text("Checker"),
        "clerk": text("InvoiceClerk"),
        "goods": goods,
    }


def _invoice_markdown_row(label: str, value: str) -> str:
    value = (value or "").strip()
    return f"- {label}: {value}" if value else f"- {label}:"


def einvoice_to_markdown(invoice: dict, filename: str) -> str:
    title = Path(filename).stem or "OFD电子发票"
    lines = [
        f"# {title}",
        "",
        "## 发票信息",
        _invoice_markdown_row("发票代码", invoice.get("invoice_code", "")),
        _invoice_markdown_row("发票号码", invoice.get("invoice_no", "")),
        _invoice_markdown_row("开票日期", invoice.get("issue_date", "")),
        _invoice_markdown_row("校验码", invoice.get("check_code", "")),
        _invoice_markdown_row("机器编号", invoice.get("machine_no", "")),
        "",
        "## 购买方",
        _invoice_markdown_row("名称", invoice.get("buyer_name", "")),
        _invoice_markdown_row("纳税人识别号", invoice.get("buyer_tax_id", "")),
        _invoice_markdown_row("地址、电话", invoice.get("buyer_addr_tel", "")),
        _invoice_markdown_row("开户行及账号", invoice.get("buyer_account", "")),
        "",
        "## 销售方",
        _invoice_markdown_row("名称", invoice.get("seller_name", "")),
        _invoice_markdown_row("纳税人识别号", invoice.get("seller_tax_id", "")),
        _invoice_markdown_row("地址、电话", invoice.get("seller_addr_tel", "")),
        _invoice_markdown_row("开户行及账号", invoice.get("seller_account", "")),
        "",
        "## 金额",
        _invoice_markdown_row("合计金额", invoice.get("total_amount", "")),
        _invoice_markdown_row("合计税额", invoice.get("total_tax", "")),
        _invoice_markdown_row("价税合计", invoice.get("total_with_tax", "")),
        "",
        "## 明细",
        "| 项目名称 | 规格型号 | 单位 | 数量 | 单价 | 金额 | 税率 | 税额 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for goods in invoice.get("goods") or []:
        lines.append(
            "| "
            + " | ".join(
                [
                    str(goods.get("item") or ""),
                    str(goods.get("spec") or ""),
                    str(goods.get("unit") or ""),
                    str(goods.get("quantity") or ""),
                    str(goods.get("price") or ""),
                    str(goods.get("amount") or ""),
                    str(goods.get("tax_rate") or ""),
                    str(goods.get("tax_amount") or ""),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## 经办信息",
            _invoice_markdown_row("收款人", invoice.get("payee", "")),
            _invoice_markdown_row("复核", invoice.get("checker", "")),
            _invoice_markdown_row("开票人", invoice.get("clerk", "")),
        ]
    )
    return "\n".join(lines).strip()


def try_extract_einvoice_ofd_to_markdown(content: bytes, filename: str) -> str | None:
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            invoice_name = next(
                (name for name in archive.namelist() if name.endswith("original_invoice.xml")),
                None,
            )
            if not invoice_name:
                return None
            invoice_xml = archive.read(invoice_name)
        invoice = parse_einvoice_xml(invoice_xml)
        markdown = einvoice_to_markdown(invoice, filename)
        return markdown if markdown.strip() else None
    except Exception:
        logger.exception("电子发票 OFD XML 文本抽取失败，回退通用 OFD 文本抽取")
        return None


def _xml_local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _ofd_text_object_position(element: ET.Element) -> tuple[float, float]:
    boundary = element.attrib.get("Boundary", "")
    parts = boundary.split()
    try:
        x = float(parts[0])
        y = float(parts[1])
    except (IndexError, ValueError):
        x = 0.0
        y = 0.0
    return y, x


def _iter_ofd_xml_text_objects(xml_content: bytes):
    root = ET.fromstring(xml_content)
    for element in root.iter():
        if _xml_local_name(element.tag) != "TextObject":
            continue
        text_parts = [
            "".join(text_code.itertext()).strip()
            for text_code in element.iter()
            if _xml_local_name(text_code.tag) == "TextCode"
        ]
        text = " ".join(part for part in text_parts if part).strip()
        if not text:
            continue
        y, x = _ofd_text_object_position(element)
        yield y, x, text


def _is_ofd_content_xml(name: str) -> bool:
    normalized = name.replace("\\", "/")
    return normalized.endswith("/Content.xml") and (
        "/Pages/" in normalized or "/Tpls/" in normalized
    )


def _dedupe_ordered_lines(lines: list[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for line in lines:
        normalized = re.sub(r"\s+", " ", line).strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(normalized)
    return deduped


def try_extract_generic_ofd_text_to_markdown(content: bytes, filename: str) -> str | None:
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            text_items: list[tuple[float, float, str]] = []
            for name in archive.namelist():
                if not _is_ofd_content_xml(name):
                    continue
                try:
                    text_items.extend(_iter_ofd_xml_text_objects(archive.read(name)))
                except Exception:
                    logger.debug("跳过无法解析的 OFD Content XML: %s", name, exc_info=True)
    except zipfile.BadZipFile:
        return None
    except Exception:
        logger.exception("OFD XML 文本抽取失败")
        return None

    lines = _dedupe_ordered_lines([text for _y, _x, text in sorted(text_items)])
    if not lines:
        return None
    body = "\n".join(lines)
    signal_count = len(TEXT_SIGNAL_RE.findall(body))
    if signal_count < 10:
        return None
    title = Path(filename).stem or "OFD文档"
    return f"# {title}\n\n{body}"


def parse_ofd_content_to_markdown_sync(content: bytes, filename: str) -> str | None:
    return try_extract_einvoice_ofd_to_markdown(content, filename)


async def parse_ofd_content_to_markdown(content: bytes, filename: str) -> str | None:
    return await asyncio.to_thread(parse_ofd_content_to_markdown_sync, content, filename)


def draw_einvoice_pdf(invoice: dict, qr_bytes: bytes | None) -> bytes:
    from reportlab.lib.colors import HexColor, black, red
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    register_reportlab_chinese_fonts()

    page_width = 210 * 72 / 25.4
    page_height = 140 * 72 / 25.4
    pdf_io = BytesIO()
    c = canvas.Canvas(pdf_io, pagesize=(page_width, page_height))
    brown = HexColor("#9c5223")

    def pt_x(mm: float) -> float:
        return mm * 72 / 25.4

    def pt_y(mm: float) -> float:
        return page_height - mm * 72 / 25.4

    def set_font(size: float, color=black, font: str = "宋体") -> None:
        c.setFont(font, size)
        c.setFillColor(color)

    def text(x: float, y: float, value: str, size: float = 8, color=black, font: str = "宋体") -> None:
        if value:
            set_font(size, color, font)
            c.drawString(pt_x(x), pt_y(y), value)

    def right_text(x: float, y: float, value: str, size: float = 8, color=black) -> None:
        if value:
            set_font(size, color)
            c.drawRightString(pt_x(x), pt_y(y), value)

    def center_text(x: float, y: float, value: str, size: float = 8, color=black, font: str = "宋体") -> None:
        if value:
            set_font(size, color, font)
            c.drawCentredString(pt_x(x), pt_y(y), value)

    def line(x1: float, y1: float, x2: float, y2: float, color=brown, width: float = 0.45) -> None:
        c.setStrokeColor(color)
        c.setLineWidth(width)
        c.line(pt_x(x1), pt_y(y1), pt_x(x2), pt_y(y2))

    def rect(x: float, y: float, w: float, h: float, color=brown, width: float = 0.45) -> None:
        c.setStrokeColor(color)
        c.setLineWidth(width)
        c.rect(pt_x(x), pt_y(y + h), pt_x(w), pt_x(h), stroke=1, fill=0)

    def vertical_label(x: float, y: float, value: str, gap: float = 6.0) -> None:
        for index, char in enumerate(value):
            center_text(x, y + index * gap, char, 8, brown)

    # Header
    if qr_bytes:
        c.drawImage(ImageReader(BytesIO(qr_bytes)), pt_x(8.5), pt_y(23.5), pt_x(20), pt_x(20), mask="auto")
    center_text(105, 12, "重庆增值税电子普通发票", 16, brown, "楷体")
    line(68.5, 18.0, 141.5, 18.0)
    line(68.5, 19.2, 141.5, 19.2)
    text(5.5, 27.2, "机器编号：", 8, brown, "楷体")
    text(22.0, 27.2, invoice["machine_no"], 8)
    for y, label, value in [
        (10.5, "发票代码：", invoice["invoice_code"]),
        (16.0, "发票号码：", invoice["invoice_no"]),
        (21.5, "开票日期：", invoice["issue_date"]),
        (27.0, "校 验 码：", " ".join(re.findall(r".{1,5}", invoice["check_code"]))),
    ]:
        text(148.5, y, label, 8, brown, "楷体")
        text(164.0, y, value, 8)

    c.setStrokeColor(red)
    c.setLineWidth(1.4)
    c.ellipse(pt_x(91), pt_y(24), pt_x(119), pt_y(6), stroke=1, fill=0)
    c.ellipse(pt_x(94), pt_y(23), pt_x(116), pt_y(8), stroke=1, fill=0)
    center_text(105, 17.0, "全国统一发票监制章", 7, red, "宋体")
    center_text(105, 22.0, "重庆市税务局", 7, red, "宋体")

    # Main frame
    rect(4.5, 30, 201, 94)
    for y in [52, 96, 104]:
        line(4.5, y, 205.5, y)
    for x in [12.5, 56.5, 82.5, 94.5, 114.5, 134.5, 164.5, 175.5]:
        line(x, 52, x, 96)
    for x in [12.5, 119.5, 124.5]:
        line(x, 30, x, 52)
        line(x, 104, x, 124)

    vertical_label(8.5, 35, "购买方")
    vertical_label(8.5, 109, "销售方")
    vertical_label(122, 34, "密码区", 5.5)
    vertical_label(122, 111, "备注", 7)

    # Buyer and tax control block
    for y, label, value in [
        (34, "名        称：", invoice["buyer_name"]),
        (39, "纳税人识别号：", invoice["buyer_tax_id"]),
        (44, "地址、电话：", invoice["buyer_addr_tel"]),
        (49, "开户行及账号：", invoice["buyer_account"]),
    ]:
        text(14, y, label, 8, brown, "楷体")
        text(36, y, value, 8)
    tax_lines = [invoice["tax_control_code"][i : i + 27] for i in range(0, len(invoice["tax_control_code"]), 27)]
    for index, value in enumerate(tax_lines[:4]):
        text(130, 34 + index * 5.0, value, 10)

    # Goods table
    headers = [
        (28, "项目名称"),
        (69, "规格型号"),
        (88.5, "单位"),
        (104, "数量"),
        (124, "单价"),
        (149, "金额"),
        (170, "税率"),
        (190, "税额"),
    ]
    for x, value in headers:
        center_text(x, 56, value, 8, brown, "楷体")
    for index, goods in enumerate(invoice["goods"][:6]):
        y = 62 + index * 5
        text(5.5, y, goods["item"], 8)
        center_text(88.5, y, goods["unit"], 8)
        right_text(113.5, y, goods["quantity"], 8)
        right_text(133.5, y, goods["price"], 8)
        right_text(163.5, y, goods["amount"], 8)
        right_text(174.5, y, goods["tax_rate"], 8)
        right_text(204.5, y, goods["tax_amount"], 8)
    center_text(28, 94, "合        计", 8, brown, "楷体")
    right_text(163.5, 94, f"¥{invoice['total_amount']}", 8)
    right_text(204.5, 94, f"¥{invoice['total_tax']}", 8)
    text(18, 101, "价税合计（大写）", 8, brown, "楷体")
    text(63, 101, "叁佰壹拾捌圆整", 8)
    text(158, 101, "（小写）", 8, brown, "楷体")
    text(168, 101, f"¥{invoice['total_with_tax']}", 8)

    # Seller
    for y, label, value in [
        (108, "名        称：", invoice["seller_name"]),
        (113, "纳税人识别号：", invoice["seller_tax_id"]),
        (118, "地址、电话：", invoice["seller_addr_tel"]),
        (123, "开户行及账号：", invoice["seller_account"]),
    ]:
        text(14, y, label, 8, brown, "楷体")
        text(36, y, value, 8)

    text(8, 132, f"收款人：{invoice['payee']}", 8, brown, "楷体")
    text(66, 132, f"复核：{invoice['checker']}", 8, brown, "楷体")
    text(110, 132, f"开票人：{invoice['clerk']}", 8, brown, "楷体")

    c.showPage()
    c.save()
    pdf = pdf_io.getvalue()
    if not pdf.startswith(b"%PDF"):
        raise ValueError("电子发票 PDF 生成失败")
    return pdf


def register_reportlab_chinese_fonts() -> None:
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ModuleNotFoundError:
        return

    font_candidates = [
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/NISC18030.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
    ]
    aliases = [
        "宋体",
        "SimSun",
        "SWPMEH+SimSun",
        "SWDKON+SimSun",
        "楷体",
        "KaiTi",
        "SimHei",
        "黑体",
        "hei",
        "CourierNew",
        "CourierNewPSMT",
    ]

    available_font = next((path for path in font_candidates if Path(path).exists()), None)
    if not available_font:
        logger.warning("未找到可注册的中文字体，OFD 转 PDF 可能缺少文字")
        return

    registered = set(pdfmetrics.getRegisteredFontNames())
    for alias in aliases:
        if alias in registered:
            continue
        try:
            pdfmetrics.registerFont(TTFont(alias, available_font))
        except Exception as exc:
            logger.debug("注册字体 %s 失败: %s", alias, exc)


def patch_easyofd_content_parser(content_file_parser_class) -> None:
    if getattr(content_file_parser_class, "_openqa_content_parser_patch", False):
        return

    original_init = content_file_parser_class.__init__
    original_fetch_cell_info = content_file_parser_class.fetch_cell_info

    def init_allow_empty_xml(self, xml_obj):
        if not xml_obj:
            xml_obj = {"_openqa_empty": ""}
        original_init(self, xml_obj)

    def fetch_cell_info_with_default_id(self, row, text_object):
        if isinstance(row, dict) and "@ID" not in row:
            row = {**row, "@ID": ""}
        return original_fetch_cell_info(self, row, text_object)

    content_file_parser_class.__init__ = init_allow_empty_xml
    content_file_parser_class.fetch_cell_info = fetch_cell_info_with_default_id
    content_file_parser_class._openqa_content_parser_patch = True


def patch_easyofd_pdf_drawer(draw_pdf_class) -> None:
    if getattr(draw_pdf_class, "_openqa_draw_chars_patch", False):
        return

    def draw_chars_without_text_loss(self, canvas, text_list, fonts, page_size, drawparams):
        for line_dict in text_list:
            text = str(line_dict.get("text") or "")
            if not text.strip():
                continue

            pos = line_dict.get("pos") or [0, 0]
            x_offset = line_dict.get("X") or 0
            y_offset = line_dict.get("Y") or 0
            try:
                x = (float(pos[0]) + float(x_offset)) * self.OP
                y = (float(page_size[3]) - (float(pos[1]) + float(y_offset))) * self.OP
                font_size = float(line_dict.get("size") or 3.175) * self.OP
            except Exception:
                continue

            color = line_dict.get("color", ("",))
            if len(color) < 3:
                draw_param_id = line_dict.get("DrawParam", "")
                if draw_param_id:
                    color = drawparams.get(draw_param_id, {}).get("FillColor", {}).get("value", "")
            if not color or len(color) < 3:
                color = [0, 0, 0]

            try:
                canvas.setFillColorRGB(int(color[0]) / 255, int(color[1]) / 255, int(color[2]) / 255)
                canvas.setStrokeColorRGB(int(color[0]) / 255, int(color[1]) / 255, int(color[2]) / 255)
            except Exception:
                canvas.setFillColorRGB(0, 0, 0)
                canvas.setStrokeColorRGB(0, 0, 0)

            try:
                canvas.setFont("宋体", font_size)
            except Exception:
                canvas.setFont("Helvetica", font_size)
            canvas.drawString(x, y, text)

    draw_pdf_class.draw_chars = draw_chars_without_text_loss
    draw_pdf_class._openqa_draw_chars_patch = True


def convert_document_to_pdf_bytes(content: bytes, filename: str) -> tuple[bytes, str]:
    ext = Path(filename).suffix.lower()
    if ext in OFD_EXTENSIONS_REQUIRING_PDF_CONVERSION:
        return convert_ofd_to_pdf_bytes(content, filename)
    if ext in OFFICE_EXTENSIONS_SUPPORTING_PDF_CONVERSION:
        return convert_office_to_pdf_bytes(content, filename)
    return content, filename


def should_convert_office_to_pdf(filename: str) -> bool:
    if Path(filename).suffix.lower() not in OFFICE_PDF_PARSE_EXTENSIONS:
        return False
    mode = (settings.DOCUMENT_OFFICE_PARSE_MODE or "pdf").strip().lower()
    if mode not in {"pdf", "legacy"}:
        raise ValueError(
            "DOCUMENT_OFFICE_PARSE_MODE 仅支持 pdf 或 legacy，"
            f"当前值: {settings.DOCUMENT_OFFICE_PARSE_MODE}"
        )
    return mode == "pdf"


async def parse_document_for_mineu(content: bytes, filename: str) -> dict:
    parsed = await parse_document(content, filename, engine="mineru_vlm")
    return {
        "md": parsed.markdown,
        "parser": parsed.parser,
        "parser_version": parsed.parser_version,
        "model": parsed.model,
        "metadata": parsed.metadata,
    }


class _ThinkingOffCompletions:
    def __init__(self, completions) -> None:
        self._completions = completions

    def create(self, *args, **kwargs):
        extra_body = kwargs.pop("extra_body", {}) or {}
        extra_body["chat_template_kwargs"] = {
            **extra_body.get("chat_template_kwargs", {}),
            "enable_thinking": False,
        }
        kwargs["extra_body"] = extra_body
        return self._completions.create(*args, **kwargs)


class _ThinkingOffChat:
    def __init__(self, chat) -> None:
        self.completions = _ThinkingOffCompletions(chat.completions)


class _ThinkingOffClient:
    def __init__(self, client) -> None:
        self._client = client
        self.chat = _ThinkingOffChat(client.chat)

    def __getattr__(self, name: str):
        return getattr(self._client, name)


def _build_markitdown_llm_client():
    from openai import OpenAI

    client = OpenAI(
        api_key=settings.LLM_TEXT_API_KEY or settings.LLM_API_KEY,
        base_url=settings.LLM_TEXT_BASE_URL or settings.LLM_BASE_URL,
        timeout=settings.DOCUMENT_PARSE_TIMEOUT_SECONDS,
        max_retries=settings.LLM_MAX_RETRIES,
    )
    if settings.DOCUMENT_PARSE_MARKITDOWN_ENABLE_THINKING:
        return client
    return _ThinkingOffClient(client)


def _parse_document_with_markitdown_sync(content: bytes, filename: str) -> str:
    try:
        from markitdown import MarkItDown
    except ModuleNotFoundError as exc:
        raise ValueError("MarkItDown 未安装，请先同步后端依赖") from exc

    source_content = content
    source_filename = Path(filename).name or "document"
    source_ext = Path(source_filename).suffix.lower()
    if source_ext in DOCUMENT_EXTENSIONS_REQUIRING_PDF_CONVERSION:
        source_content, source_filename = convert_document_to_pdf_bytes(content, source_filename)
    is_direct_image = source_ext in IMAGE_DIRECT_EXTENSIONS

    with tempfile.TemporaryDirectory(prefix="openqa_markitdown_") as tmp_dir:
        source_path = Path(tmp_dir) / source_filename
        source_path.write_bytes(source_content)
        converter = MarkItDown(
            enable_plugins=settings.DOCUMENT_PARSE_MARKITDOWN_ENABLE_PLUGINS,
            llm_client=_build_markitdown_llm_client(),
            llm_model=settings.LLM_TEXT_MODEL or settings.LLM_MODEL,
            llm_prompt=MARKITDOWN_IMAGE_DESCRIPTION_PROMPT if is_direct_image else None,
        )
        result = converter.convert(str(source_path))

    markdown = getattr(result, "text_content", None) or getattr(result, "markdown", None)
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("MarkItDown 未返回 Markdown 内容")
    if is_direct_image:
        markdown = normalize_markitdown_image_markdown(markdown)
    return markdown


async def parse_document_with_markitdown(content: bytes, filename: str) -> str:
    return await asyncio.to_thread(_parse_document_with_markitdown_sync, content, filename)


async def _parse_document_content_legacy(content: bytes, filename: str) -> str:
    """Original parser implementation retained as the default and fallback."""
    if is_direct_text_file(filename):
        return decode_text_content(content)

    ext = Path(filename).suffix.lower()
    if ext in UNSUPPORTED_OFFICE_EXTENSIONS:
        raise_unsupported_office_format(filename)
    if ext in LEGACY_OFFICE_EXTENSIONS_REQUIRING_UPGRADE:
        raise_legacy_office_upgrade_required(filename)
    if ext in OOXML_EXTENSIONS_WITH_NATIVE_MARKDOWN:
        return await parse_ooxml_to_markdown(content, filename)
    if ext in WPS_EXTENSIONS_WITH_NATIVE_MARKDOWN:
        return await parse_wps_to_markdown(content, filename)

    if ext in OFD_EXTENSIONS_REQUIRING_PDF_CONVERSION:
        markdown = await parse_ofd_content_to_markdown(content, filename)
        if markdown:
            return markdown
        logger.warning("OFD 非发票或发票解析无结果，回退 OFD 转 PDF 解析: %s", filename)

    if ext in PDF_PIPELINE_EXTENSIONS:
        pdf_content = content
        pdf_filename = filename
        if ext in DOCUMENT_EXTENSIONS_REQUIRING_PDF_CONVERSION:
            pdf_content, pdf_filename = await asyncio.to_thread(
                convert_document_to_pdf_bytes,
                content,
                filename,
            )
        return await parse_pdf_content(pdf_content, pdf_filename)

    return await parse_document_with_markitdown(content, filename)


async def parse_document(
    content: bytes,
    filename: str,
    *,
    engine: str | None = None,
) -> ParsedDocument:
    """Return a unified parse result while preserving the original parser path."""
    selected_engine = (engine or settings.DOCUMENT_PARSE_ENGINE or "readable_pdf").strip().lower()
    source_content = content
    source_filename = filename
    ext = Path(filename).suffix.lower()
    office_converted = should_convert_office_to_pdf(filename)

    if office_converted:
        source_content, source_filename = await asyncio.to_thread(
            convert_document_to_pdf_bytes,
            content,
            filename,
        )

    if selected_engine == "mineru_vlm" and ext in OFD_EXTENSIONS_REQUIRING_PDF_CONVERSION:
        invoice_markdown = await parse_ofd_content_to_markdown(content, filename)
        if invoice_markdown:
            return ParsedDocument(
                markdown=invoice_markdown,
                pages=[],
                assets=[],
                parser="ofd_invoice_xml",
                parser_version="existing",
                model="",
                metadata={"requested_engine": "mineru_vlm", "fast_path": "ofd_invoice_xml"},
            )
        logger.info("OFD fast path returned empty; converting to PDF for MinerU VLM: %s", filename)
        source_content, source_filename = await asyncio.to_thread(
            convert_document_to_pdf_bytes,
            content,
            filename,
        )

    registry = ParserRegistry()
    parsed = await registry.parse(
        source_content,
        source_filename,
        legacy_parser=_parse_document_content_legacy,
        engine=selected_engine,
    )
    if office_converted:
        parsed.metadata.update(
            {
                "office_parse_mode": "pdf",
                "office_source_extension": ext,
                "office_converted_filename": source_filename,
            }
        )
    return parsed


async def parse_document_content(content: bytes, filename: str) -> str:
    """Backward-compatible API returning only Markdown."""
    return (await parse_document(content, filename)).markdown


async def parse_document_bytes_with_remote_service(content: bytes, filename: str) -> dict:
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    data = build_document_parse_form()

    files = {"files": (filename, BytesIO(content), media_type)}
    async with httpx.AsyncClient(
        timeout=settings.DOCUMENT_PARSE_TIMEOUT_SECONDS
    ) as client:
        response = await client.post(
            settings.DOCUMENT_PARSE_URL,
            data=data,
            files=files,
            headers={"accept": "application/json"},
        )
        response.raise_for_status()

    return response.json()


# ── 切片策略 ────────────────────────────────────────────

def chunk_text(
    text: str,
    strategy: str = "fixed_length",
    config: dict | None = None,
) -> list[str]:
    """Split text into chunks using the configured strategy."""
    config = config or {}

    if strategy == "sentence":
        return _chunk_by_sentence(text, config)
    elif strategy == "paragraph":
        return _chunk_by_paragraph(text, config)
    elif strategy == "recursive":
        return _chunk_recursive(text, config)
    else:
        return _chunk_fixed_length(text, config)


async def chunk_text_async(
    text: str,
    strategy: str = "fixed_length",
    config: dict | None = None,
) -> list[str]:
    """Split text, using Markdown-specific strategies when configured."""
    config = config or {}

    if strategy == "markdown_structure":
        config = normalize_chunk_config(strategy, config)
        return [item.content for item in _chunk_markdown_items_by_structure(text, config)]

    if strategy == "markdown_llm":
        chunks = await _chunk_markdown_by_llm(text, config)
        if chunks:
            return chunks
        logger.warning("LLM markdown chunking returned no chunks; falling back to paragraph chunking")
        return _chunk_by_paragraph(text, {"chunk_size": config.get("chunk_size", 1000)})

    return chunk_text(text, strategy=strategy, config=config)


def _coerce_positive_int(value: object, default: int) -> int:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def normalize_chunk_config(strategy: str, config: dict | None) -> dict:
    normalized = dict(config or {})
    if strategy != "markdown_structure":
        return normalized

    normalized = {**MARKDOWN_STRUCTURE_CHUNK_CONFIG, **normalized}
    max_chars = _coerce_positive_int(
        normalized.get(
            "max_chars",
            normalized.get("max_char", normalized.get("chunk_size")),
        ),
        MARKDOWN_STRUCTURE_MIN_MAX_CHARS,
    )
    normalized["max_chars"] = max(max_chars, MARKDOWN_STRUCTURE_MIN_MAX_CHARS)
    normalized["min_chars"] = _coerce_positive_int(
        normalized.get("min_chars"),
        MARKDOWN_STRUCTURE_CHUNK_CONFIG["min_chars"],
    )
    normalized["max_heading_level"] = min(
        3,
        _coerce_positive_int(
            normalized.get("max_heading_level"),
            MARKDOWN_STRUCTURE_CHUNK_CONFIG["max_heading_level"],
        ),
    )
    return normalized


def _detect_markdown_heading(
    line: str,
    max_heading_level: int = 3,
) -> tuple[int, str] | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 160:
        return None
    if stripped.startswith(("|", "![", "- ", "* ", "+ ", ">")):
        return None

    atx_match = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", stripped)
    if atx_match:
        level = len(atx_match.group(1))
        if level <= max_heading_level:
            return level, atx_match.group(2).strip()
        return None

    chapter_match = re.match(
        r"^(第[一二三四五六七八九十百千万零〇两\d]+章[^\n]*)$",
        stripped,
    )
    if chapter_match:
        return 1, chapter_match.group(1).strip()

    section_match = re.match(
        r"^(第[一二三四五六七八九十百千万零〇两\d]+节[^\n]*)$",
        stripped,
    )
    if section_match and max_heading_level >= 2:
        return 2, section_match.group(1).strip()

    numeric_match = re.match(r"^(\d+(?:\.\d+){0,2})[\.、\s]+(\S.*)$", stripped)
    if numeric_match:
        level = min(numeric_match.group(1).count(".") + 1, max_heading_level)
        return level, stripped

    chinese_number_match = re.match(
        r"^([一二三四五六七八九十百千万零〇两]+、\s*\S.*)$",
        stripped,
    )
    if chinese_number_match and max_heading_level >= 2:
        return min(3, max_heading_level), chinese_number_match.group(1).strip()

    parenthesized_match = re.match(
        r"^(（[一二三四五六七八九十百千万零〇两\d]+）\s*\S.*)$",
        stripped,
    )
    if parenthesized_match and max_heading_level >= 3:
        return 3, parenthesized_match.group(1).strip()

    return None


def _build_markdown_sections(
    lines: list[str],
    max_heading_level: int,
) -> list[MarkdownSection]:
    headings: list[tuple[int, int, str]] = []
    in_fence = False

    for index, line in enumerate(lines):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        heading = _detect_markdown_heading(line, max_heading_level)
        if heading:
            level, title = heading
            headings.append((index, level, title))

    if not headings:
        return []

    sections: list[MarkdownSection] = []
    stack: list[tuple[int, str]] = []

    if headings[0][0] > 0 and "\n".join(lines[: headings[0][0]]).strip():
        sections.append(
            MarkdownSection(
                level=1,
                title="文档开头",
                path="文档开头",
                start_line=0,
                end_line=headings[0][0],
            )
        )

    for position, (start_line, level, title) in enumerate(headings):
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        path = " > ".join(item_title for _, item_title in stack)
        end_line = len(lines)
        for next_start_line, next_level, _ in headings[position + 1 :]:
            if next_level <= level:
                end_line = next_start_line
                break
        sections.append(
            MarkdownSection(
                level=level,
                title=title,
                path=path,
                start_line=start_line,
                end_line=end_line,
            )
        )

    return sections


def _is_table_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2


def _markdown_blocks(text: str) -> list[str]:
    lines = text.splitlines()
    blocks: list[str] = []
    current: list[str] = []
    index = 0

    def flush_current() -> None:
        nonlocal current
        block = "\n".join(current).strip()
        if block:
            blocks.append(block)
        current = []

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if not stripped:
            flush_current()
            index += 1
            continue

        if stripped.startswith("```"):
            flush_current()
            fence = [line]
            index += 1
            while index < len(lines):
                fence.append(lines[index])
                if lines[index].strip().startswith("```"):
                    index += 1
                    break
                index += 1
            blocks.append("\n".join(fence).strip())
            continue

        if _is_table_line(line):
            flush_current()
            table = [line]
            index += 1
            while index < len(lines) and _is_table_line(lines[index]):
                table.append(lines[index])
                index += 1
            blocks.append("\n".join(table).strip())
            continue

        if re.match(r"^!\[[^\]]*\]\([^)]+\)\s*$", stripped):
            flush_current()
            blocks.append(line.strip())
            index += 1
            continue

        current.append(line)
        index += 1

    flush_current()
    return blocks


def _split_large_markdown_content(
    content: str,
    summary: str,
    max_chars: int,
) -> list[ChunkItem]:
    blocks = _markdown_blocks(content)
    if not blocks:
        return []

    items: list[ChunkItem] = []
    current = ""
    for block in blocks:
        if len(block) > max_chars:
            if current.strip():
                items.append(ChunkItem(summary=summary, content=current.strip()))
                current = ""
            for chunk in _chunk_fixed_length(
                block,
                {"chunk_size": max_chars, "chunk_overlap": 0},
            ):
                items.append(ChunkItem(summary=summary, content=chunk))
            continue

        candidate = f"{current}\n\n{block}" if current else block
        if len(candidate) > max_chars and current:
            items.append(ChunkItem(summary=summary, content=current.strip()))
            current = block
        else:
            current = candidate

    if current.strip():
        items.append(ChunkItem(summary=summary, content=current.strip()))

    return items


def _same_parent_path(left: str, right: str) -> bool:
    if " > " not in left or " > " not in right:
        return left == right
    return left.rsplit(" > ", 1)[0] == right.rsplit(" > ", 1)[0]


def _merge_small_markdown_chunks(
    items: list[ChunkItem],
    min_chars: int,
    max_chars: int,
) -> list[ChunkItem]:
    if not items:
        return []

    merged: list[ChunkItem] = []
    current = items[0]
    for item in items[1:]:
        combined = f"{current.content}\n\n{item.content}"
        can_merge = (
            len(current.content) < min_chars
            and len(combined) <= max_chars
            and _same_parent_path(current.summary, item.summary)
        )
        if can_merge:
            summary = (
                current.summary
                if current.summary == item.summary
                else f"{current.summary} / {item.summary}"
            )
            current = ChunkItem(summary=summary, content=combined.strip())
        else:
            merged.append(current)
            current = item

    merged.append(current)
    return merged


def _is_child_section(parent: MarkdownSection, child: MarkdownSection) -> bool:
    return parent.start_line < child.start_line < parent.end_line


def _immediate_child_sections(
    section: MarkdownSection,
    sections: list[MarkdownSection],
) -> list[MarkdownSection]:
    children = [item for item in sections if _is_child_section(section, item)]
    if not children:
        return []
    child_level = min(item.level for item in children)
    return [item for item in children if item.level == child_level]


def _top_level_sections(sections: list[MarkdownSection]) -> list[MarkdownSection]:
    top_level: list[MarkdownSection] = []
    for section in sections:
        if any(_is_child_section(parent, section) for parent in sections):
            continue
        top_level.append(section)
    return top_level


def _content_for_lines(lines: list[str], start_line: int, end_line: int) -> str:
    return "\n".join(lines[start_line:end_line]).strip()


def _split_markdown_section_by_structure(
    section: MarkdownSection,
    sections: list[MarkdownSection],
    lines: list[str],
    max_chars: int,
) -> list[ChunkItem]:
    content = _content_for_lines(lines, section.start_line, section.end_line)
    if not content:
        return []
    if len(content) <= max_chars:
        return [ChunkItem(summary=section.path, content=content)]

    children = _immediate_child_sections(section, sections)
    if not children:
        return _split_large_markdown_content(content, section.path, max_chars)

    items: list[ChunkItem] = []
    intro = _content_for_lines(lines, section.start_line, children[0].start_line)
    if intro:
        if len(intro) <= max_chars:
            items.append(ChunkItem(summary=section.path, content=intro))
        else:
            items.extend(_split_large_markdown_content(intro, section.path, max_chars))

    for child in children:
        items.extend(
            _split_markdown_section_by_structure(
                child,
                sections,
                lines,
                max_chars,
            )
        )

    return items


def _chunk_markdown_items_by_structure(text: str, config: dict) -> list[ChunkItem]:
    max_chars = _coerce_positive_int(
        config.get("max_chars", config.get("max_char", config.get("chunk_size"))),
        MARKDOWN_STRUCTURE_CHUNK_CONFIG["max_chars"],
    )
    min_chars = _coerce_positive_int(
        config.get("min_chars"),
        MARKDOWN_STRUCTURE_CHUNK_CONFIG["min_chars"],
    )
    max_heading_level = min(
        3,
        _coerce_positive_int(
            config.get("max_heading_level"),
            MARKDOWN_STRUCTURE_CHUNK_CONFIG["max_heading_level"],
        ),
    )
    lines = text.splitlines()
    if not lines:
        return []

    sections = _build_markdown_sections(lines, max_heading_level)
    if not sections:
        fallback_strategy = str(config.get("fallback_strategy") or "paragraph")
        fallback_config = {"chunk_size": max_chars}
        chunks = chunk_text(text, strategy=fallback_strategy, config=fallback_config)
        return [ChunkItem(summary="文档片段", content=chunk) for chunk in chunks]

    items: list[ChunkItem] = []
    for section in _top_level_sections(sections):
        items.extend(
            _split_markdown_section_by_structure(
                section,
                sections,
                lines,
                max_chars,
            )
        )

    return _merge_small_markdown_chunks(items, min_chars, max_chars)


async def query_llm_for_markdown_split(messages: list[dict[str, str]]) -> str:
    response = await create_chat_completion_with_retry(
        model=settings.LLM_TEXT_MODEL or settings.LLM_MODEL,
        messages=messages,
        temperature=settings.LLM_CHUNK_TEMPERATURE,
        stream=False,
        extra_body={
            "top_k": settings.LLM_CHUNK_TOP_K,
            "chat_template_kwargs": {
                "enable_thinking": settings.LLM_CHUNK_ENABLE_THINKING,
            },
        },
    )
    return response.choices[0].message.content or ""


def get_llm_chunk_semaphore() -> asyncio.Semaphore:
    global _llm_chunk_semaphore, _llm_chunk_semaphore_limit

    limit = min(
        _coerce_positive_int(settings.LLM_CHUNK_CONCURRENCY, MAX_LLM_CHUNK_CONCURRENCY),
        MAX_LLM_CHUNK_CONCURRENCY,
    )
    if _llm_chunk_semaphore is None or _llm_chunk_semaphore_limit != limit:
        _llm_chunk_semaphore = asyncio.Semaphore(limit)
        _llm_chunk_semaphore_limit = limit
    return _llm_chunk_semaphore


def _strip_json_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_llm_split_response(response: str) -> list[dict]:
    response = _strip_json_code_fence(response)
    try:
        data = json.loads(response)
    except json.JSONDecodeError:
        match = re.search(r"\[[\s\S]*\]", response)
        if not match:
            raise
        data = json.loads(match.group(0))

    if not isinstance(data, list):
        raise ValueError("LLM chunk response is not a JSON array")

    return [item for item in data if isinstance(item, dict)]


def _dedupe_segments(segments: list[dict]) -> list[dict]:
    seen: set[tuple[int, int]] = set()
    deduped = []
    for item in segments:
        index = item.get("index")
        if (
            not isinstance(index, list)
            or len(index) != 2
            or not all(isinstance(i, int) for i in index)
        ):
            continue
        key = (index[0], index[1])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return sorted(deduped, key=lambda item: item["index"][0])


def _segments_to_chunks(lines: list[str], segments: list[dict]) -> list[str]:
    return [item.content for item in _segments_to_chunk_items(lines, segments)]


def _segments_to_chunk_items(lines: list[str], segments: list[dict]) -> list[ChunkItem]:
    chunks = []
    total_lines = len(lines)
    normalized_segments = _normalize_segment_ranges(_dedupe_segments(segments), total_lines)
    for item in normalized_segments:
        start, end = item["index"]
        chunk = "\n".join(lines[start:end]).strip()
        if chunk:
            summary = item.get("summary")
            chunks.append(
                ChunkItem(
                    summary=summary.strip() if isinstance(summary, str) and summary.strip() else "文档片段",
                    content=chunk,
                )
            )
    return chunks


def _normalize_segment_ranges(segments: list[dict], total_lines: int) -> list[dict]:
    if not segments:
        return []

    inclusive_end_count = 0
    adjacent_pairs = 0
    for current, next_item in zip(segments, segments[1:]):
        current_end = current["index"][1]
        next_start = next_item["index"][0]
        if next_start == current_end + 1:
            inclusive_end_count += 1
            adjacent_pairs += 1
        elif next_start == current_end:
            adjacent_pairs += 1

    use_inclusive_end = adjacent_pairs > 0 and inclusive_end_count > adjacent_pairs / 2
    normalized = []
    for item in segments:
        start, end = item["index"]
        if use_inclusive_end:
            end += 1
        start = max(0, min(start, total_lines))
        end = max(start + 1, min(end, total_lines))
        normalized.append({**item, "index": [start, end]})

    last = normalized[-1]
    if last["index"][1] < total_lines:
        last["index"] = [last["index"][0], total_lines]

    return normalized


CHUNK_SUMMARY_PROMPT = """你是一个知识库切片摘要助手。请根据用户提供的文档片段或表格记录，生成一个简洁摘要。

要求：
- 摘要必须概括内容的核心问题、主题或对象。
- 50字以内。
- 不要输出编号、解释、Markdown或引号。
- 如果记录包含“问题”字段，优先围绕问题生成摘要。
"""


async def query_llm_for_chunk_summary(content: str) -> str:
    response = await create_chat_completion_with_retry(
        model=settings.LLM_TEXT_MODEL or settings.LLM_MODEL,
        messages=[
            {"role": "system", "content": CHUNK_SUMMARY_PROMPT},
            {"role": "user", "content": content[:4000]},
        ],
        temperature=settings.LLM_CHUNK_TEMPERATURE,
        stream=False,
        extra_body={
            "top_k": settings.LLM_CHUNK_TOP_K,
            "chat_template_kwargs": {
                "enable_thinking": settings.LLM_CHUNK_ENABLE_THINKING,
            },
        },
    )
    return (response.choices[0].message.content or "").strip()


async def populate_spreadsheet_chunk_summaries(items: list[ChunkItem]) -> list[ChunkItem]:
    if not items:
        return items

    concurrency = min(
        _coerce_positive_int(settings.LLM_CHUNK_CONCURRENCY, MAX_LLM_CHUNK_CONCURRENCY),
        MAX_LLM_CHUNK_CONCURRENCY,
    )
    semaphore = asyncio.Semaphore(concurrency)
    llm_chunk_semaphore = get_llm_chunk_semaphore()

    async def summarize(item: ChunkItem) -> ChunkItem:
        async with semaphore, llm_chunk_semaphore:
            try:
                summary = await query_llm_for_chunk_summary(item.content)
            except Exception:
                logger.exception("Failed to generate spreadsheet chunk summary")
                summary = ""
        return ChunkItem(summary=summary or item.summary or "表格记录", content=item.content)

    return list(await asyncio.gather(*(summarize(item) for item in items)))


async def _chunk_markdown_by_llm(text: str, config: dict) -> list[str]:
    return [item.content for item in await _chunk_markdown_items_by_llm(text, config)]


async def _chunk_markdown_items_by_llm(text: str, config: dict) -> list[ChunkItem]:
    lines = text.splitlines()
    if not lines:
        return []

    max_char = int(config.get("max_char") or settings.LLM_CHUNK_MAX_CHAR)
    overlap_lines = int(config.get("overlap_lines") or settings.LLM_CHUNK_OVERLAP_LINES)
    concurrency = min(
        _coerce_positive_int(
            config.get("concurrency") or settings.LLM_CHUNK_CONCURRENCY,
            MAX_LLM_CHUNK_CONCURRENCY,
        ),
        MAX_LLM_CHUNK_CONCURRENCY,
    )
    total_lines = len(lines)
    batches: list[list[tuple[int, str]]] = []
    current_idx = 0

    while current_idx < total_lines:
        current_batch: list[tuple[int, str]] = []
        current_len = 0
        batch_start_idx = current_idx

        while current_idx < total_lines:
            line = f"{current_idx}: {lines[current_idx]}\n"
            if current_batch and current_len + len(line) > max_char:
                break
            current_batch.append((current_idx, lines[current_idx]))
            current_len += len(line)
            current_idx += 1

        if current_idx < total_lines:
            current_idx = max(current_idx - overlap_lines, batch_start_idx + 1)

        if current_batch:
            batches.append(current_batch)

    semaphore = asyncio.Semaphore(concurrency)
    llm_chunk_semaphore = get_llm_chunk_semaphore()

    async def split_batch(batch: list[tuple[int, str]]) -> list[dict]:
        batch_text = "".join(f"{line_no}: {row}\n" for line_no, row in batch)
        if not batch_text.strip():
            return []

        messages = [
            {"role": "system", "content": LLM_MARKDOWN_CHUNK_PROMPT},
            {"role": "user", "content": "【输入文本】\n" + batch_text},
        ]
        async with semaphore, llm_chunk_semaphore:
            response = await query_llm_for_markdown_split(messages)

        try:
            return _parse_llm_split_response(response)
        except Exception:
            logger.exception(
                "Failed to parse LLM markdown split response for lines %s-%s",
                batch[0][0],
                batch[-1][0],
            )
            return []

    batch_segments = await asyncio.gather(*(split_batch(batch) for batch in batches))
    all_segments = [segment for segments in batch_segments for segment in segments]

    return _segments_to_chunk_items(lines, all_segments)


def format_search_chunk(filename: str, summary: str, chunk_content: str) -> str:
    display_filename = Path(filename).stem
    return (
        f"【文件名】\n{display_filename}\n\n"
        f"【切片摘要】\n{summary or '文档片段'}\n\n"
        f"【切片正文】\n{chunk_content}"
    )


async def build_document_chunk_items(
    text: str,
    strategy: str = "fixed_length",
    config: dict | None = None,
) -> list[ChunkItem]:
    text = text.strip()
    if not text:
        return []

    if len(text) <= SHORT_DOCUMENT_SINGLE_CHUNK_MAX_CHARS:
        try:
            summary = await query_llm_for_chunk_summary(text)
        except Exception:
            logger.exception("Failed to generate short document chunk summary")
            summary = ""
        return [ChunkItem(summary=summary or "文档片段", content=text)]

    config = normalize_chunk_config(strategy, config)
    items: list[ChunkItem]

    if strategy == "markdown_structure":
        items = _chunk_markdown_items_by_structure(text, config)
    elif strategy == "markdown_llm":
        items = await _chunk_markdown_items_by_llm(text, config)
        if not items:
            logger.warning("LLM markdown chunking returned no chunks; falling back to paragraph chunking")
            items = [
                ChunkItem(summary="文档片段", content=chunk)
                for chunk in _chunk_by_paragraph(text, {"chunk_size": config.get("chunk_size", 1000)})
            ]
    else:
        items = [
            ChunkItem(summary="文档片段", content=chunk)
            for chunk in chunk_text(text, strategy=strategy, config=config)
        ]

    return items


def _format_spreadsheet_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    text = str(value).strip()
    return text


def _normalize_spreadsheet_headers(row: list[object]) -> list[str]:
    headers = [_format_spreadsheet_cell(value) for value in row]
    return [header or f"第{index + 1}列" for index, header in enumerate(headers)]


def _is_empty_spreadsheet_row(row: list[object]) -> bool:
    return not any(_format_spreadsheet_cell(value) for value in row)


def _trim_spreadsheet_row(row: list[object]) -> list[object]:
    trimmed = list(row)
    while trimmed and not _format_spreadsheet_cell(trimmed[-1]):
        trimmed.pop()
    return trimmed


def _spreadsheet_row_to_dict(headers: list[str], row: list[object], sheet_name: str | None = None) -> dict[str, str]:
    item: dict[str, str] = {}
    width = max(len(headers), len(row))
    for index in range(width):
        header = headers[index] if index < len(headers) else f"第{index + 1}列"
        value = _format_spreadsheet_cell(row[index]) if index < len(row) else ""
        if not header:
            continue
        item[header] = value
    if sheet_name:
        item = {"工作表": sheet_name, **item}
    return item


def _spreadsheet_record_to_chunk_content(record: dict[str, str]) -> str:
    return json.dumps(record, ensure_ascii=False, indent=2)


def _spreadsheet_summary(filename: str, row_number: int, sheet_name: str | None = None) -> str:
    display_filename = Path(filename).stem
    if sheet_name:
        return f"{display_filename} {sheet_name} 第{row_number}行"
    return f"{display_filename} 第{row_number}行"


def _build_csv_chunk_items(content: bytes, filename: str) -> list[ChunkItem]:
    text = decode_text_content(content)
    rows = [
        _trim_spreadsheet_row(row)
        for row in csv.reader(StringIO(text))
    ]
    rows = [row for row in rows if not _is_empty_spreadsheet_row(row)]
    if not rows:
        return []
    if len(rows) == 1:
        headers = [f"第{index + 1}列" for index in range(len(rows[0]))]
        record = _spreadsheet_row_to_dict(headers, rows[0])
        chunk_content = _spreadsheet_record_to_chunk_content(record)
        return [
            ChunkItem(
                summary=_spreadsheet_summary(filename, 1),
                content=chunk_content,
            )
        ] if chunk_content else []

    headers = _normalize_spreadsheet_headers(rows[0])
    items: list[ChunkItem] = []
    for row_number, row in enumerate(rows[1:], start=2):
        record = _spreadsheet_row_to_dict(headers, _trim_spreadsheet_row(row))
        if any(record.values()):
            items.append(
                ChunkItem(
                    summary=_spreadsheet_summary(filename, row_number),
                    content=_spreadsheet_record_to_chunk_content(record),
                )
            )
    return items


def _build_xlsx_chunk_items_from_workbook(workbook, filename: str) -> list[ChunkItem]:
    items: list[ChunkItem] = []
    visible_sheets = [sheet for sheet in workbook.worksheets if sheet.sheet_state == "visible"]
    include_sheet_name = len(visible_sheets) > 1

    for sheet in visible_sheets:
        rows_with_numbers = [
            (row_number, _trim_spreadsheet_row(list(row)))
            for row_number, row in enumerate(sheet.iter_rows(values_only=True), start=1)
        ]
        rows_with_numbers = [
            (row_number, row)
            for row_number, row in rows_with_numbers
            if not _is_empty_spreadsheet_row(row)
        ]
        if not rows_with_numbers:
            continue

        sheet_name = sheet.title if include_sheet_name else None
        if len(rows_with_numbers) == 1:
            row_number, row = rows_with_numbers[0]
            headers = [f"第{index + 1}列" for index in range(len(row))]
            record = _spreadsheet_row_to_dict(headers, row, sheet_name)
            if any(record.values()):
                items.append(
                    ChunkItem(
                        summary=_spreadsheet_summary(filename, row_number, sheet_name),
                        content=_spreadsheet_record_to_chunk_content(record),
                    )
                )
            continue

        _, header_row = rows_with_numbers[0]
        headers = _normalize_spreadsheet_headers(header_row)
        for row_number, row in rows_with_numbers[1:]:
            record = _spreadsheet_row_to_dict(
                headers,
                row,
                sheet_name,
            )
            if any(record.values()):
                items.append(
                    ChunkItem(
                        summary=_spreadsheet_summary(
                            filename,
                            row_number,
                            sheet_name,
                        ),
                        content=_spreadsheet_record_to_chunk_content(record),
                    )
                )

    return items


def _workbook_contains_formula(workbook) -> bool:
    for sheet in workbook.worksheets:
        if sheet.sheet_state != "visible":
            continue
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    return True
    return False


def _build_xlsx_chunk_items(content: bytes, filename: str) -> list[ChunkItem]:
    from openpyxl import load_workbook

    workbook = load_workbook(BytesIO(content), read_only=False, data_only=True)
    try:
        items = _build_xlsx_chunk_items_from_workbook(workbook, filename)
    finally:
        workbook.close()

    formula_workbook = load_workbook(BytesIO(content), read_only=False, data_only=False)
    try:
        has_formula = _workbook_contains_formula(formula_workbook)
        formula_items = _build_xlsx_chunk_items_from_workbook(formula_workbook, filename) if has_formula else []
    finally:
        formula_workbook.close()

    if formula_items:
        return formula_items
    if items:
        return items

    return []


def build_spreadsheet_chunk_items(content: bytes, filename: str) -> list[ChunkItem]:
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        return _build_csv_chunk_items(content, filename)
    if ext == ".xlsx":
        return _build_xlsx_chunk_items(content, filename)
    raise ValueError(f"不支持的表格文件类型: {ext}")


def _chunk_fixed_length(text: str, config: dict) -> list[str]:
    chunk_size = config.get("chunk_size", 500)
    overlap = config.get("chunk_overlap", 50)
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start = end - overlap
        if start >= len(text):
            break
    return chunks


def _chunk_by_sentence(text: str, config: dict) -> list[str]:
    max_size = config.get("chunk_size", 500)
    sentences = re.split(r"(?<=[。！？.!?])\s*", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    chunks = []
    current = ""
    for s in sentences:
        if len(current) + len(s) > max_size and current:
            chunks.append(current.strip())
            current = s
        else:
            current = current + s if current else s
    if current.strip():
        chunks.append(current.strip())
    return chunks


def _chunk_by_paragraph(text: str, config: dict) -> list[str]:
    max_size = config.get("chunk_size", 1000)
    paragraphs = re.split(r"\n\s*\n", text)
    paragraphs = [p.strip() for p in paragraphs if p.strip()]
    chunks = []
    current = ""
    for p in paragraphs:
        if len(current) + len(p) > max_size and current:
            chunks.append(current.strip())
            current = p
        else:
            current = f"{current}\n\n{p}" if current else p
    if current.strip():
        chunks.append(current.strip())
    return chunks


def _chunk_recursive(text: str, config: dict) -> list[str]:
    chunk_size = config.get("chunk_size", 500)
    separators = config.get("separators", ["\n\n", "\n", "。", " ", ""])
    return _recursive_split(text, chunk_size, separators)


def _recursive_split(text: str, chunk_size: int, separators: list[str]) -> list[str]:
    if len(text) <= chunk_size:
        return [text.strip()] if text.strip() else []
    for sep in separators:
        if sep == "":
            return _chunk_fixed_length(text, {"chunk_size": chunk_size, "chunk_overlap": 2})
        parts = text.split(sep)
        if any(len(p) > chunk_size for p in parts):
            continue
        chunks = []
        current = ""
        for part in parts:
            candidate = f"{current}{sep}{part}" if current else part
            if len(candidate) > chunk_size and current:
                chunks.append(current.strip())
                current = part
            else:
                current = candidate
        if current.strip():
            chunks.append(current.strip())
        return chunks
    return _chunk_fixed_length(text, {"chunk_size": chunk_size, "chunk_overlap": 2})


# ── 文档入库 ────────────────────────────────────────────

async def save_uploaded_document(file, kb_id: int) -> DocumentResponse:
    """Save uploaded file and create a document record without parsing."""
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError(f"知识库 {kb_id} 不存在")

    content = await file.read()
    return await save_document_bytes(
        kb_id=kb_id,
        filename=file.filename,
        content=content,
        content_type=mimetypes.guess_type(file.filename)[0] or "application/octet-stream",
    )


async def save_document_bytes(
    kb_id: int,
    filename: str,
    content: bytes,
    content_type: str = "application/octet-stream",
) -> DocumentResponse:
    """Save document bytes and create a document record without parsing."""
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError(f"知识库 {kb_id} 不存在")

    validate_file(filename)
    ext = Path(filename).suffix.lower()
    saved_name = f"{uuid.uuid4().hex}{ext}"
    save_path = str(UPLOAD_DIR / saved_name)

    with open(save_path, "wb") as f:
        f.write(content)
    try:
        stored_object = await asyncio.to_thread(
            upload_file_bytes,
            content,
            filename,
            content_type,
        )
    except Exception as e:
        if os.path.exists(save_path):
            os.remove(save_path)
        logger.exception("Failed to upload document to MinIO: %s", filename)
        raise ValueError("对象存储上传失败，请检查 MinIO 配置或服务连通性") from e

    async with async_session() as session:
        doc = Document(
            knowledge_base_id=kb_id,
            filename=filename,
            file_type=ext.lstrip("."),
            file_path=save_path,
            minio_object_name=stored_object.object_name,
            minio_url=stored_object.url,
            status="uploaded",
            error_message=None,
            chunk_count=0,
            chunk_strategy=DEFAULT_DOCUMENT_CHUNK_STRATEGY,
            chunk_config=DEFAULT_DOCUMENT_CHUNK_CONFIG.copy(),
        )
        session.add(doc)
        await session.commit()
        await session.refresh(doc)
        return DocumentResponse.model_validate(doc)


def markdown_document_filename(title: str) -> str:
    safe_title = re.sub(r"[\\/:*?\"<>|\s]+", "_", title.strip())
    safe_title = safe_title.strip("._") or "新建知识"
    if not safe_title.lower().endswith((".md", ".markdown")):
        safe_title = f"{safe_title}.md"
    return safe_title


async def save_markdown_document(kb_id: int, title: str, content: str) -> DocumentResponse:
    filename = markdown_document_filename(title)
    return await save_document_bytes(
        kb_id=kb_id,
        filename=filename,
        content=content.encode("utf-8"),
        content_type="text/markdown; charset=utf-8",
    )


def clear_document_parsed_result(doc: Document) -> None:
    """Clear stale parser output before a new parse attempt starts."""
    doc.parsed_markdown = None
    doc.parse_engine = None
    doc.parse_model = None
    doc.parse_version = None
    doc.parse_metadata = {}
    doc.parsed_at = None


def apply_document_parsed_result(doc: Document, parsed: ParsedDocument) -> None:
    """Persist the parser output without coupling chunk storage to parser internals."""
    doc.parsed_markdown = parsed.markdown
    doc.parse_engine = parsed.parser or None
    doc.parse_model = parsed.model or None
    doc.parse_version = parsed.parser_version or None
    doc.parse_metadata = dict(parsed.metadata or {})
    doc.parsed_at = datetime.now(timezone.utc)


async def start_document_parse(doc_id: int, kb_id: int) -> DocumentResponse | None:
    """Mark a document as queued before the parse worker starts."""
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            return None
        if not doc.minio_object_name:
            doc.status = "failed"
            doc.error_message = "文档缺少 MinIO 对象信息，请重新上传后解析"
            await session.commit()
            raise ValueError("文档缺少 MinIO 对象信息，请重新上传后解析")
        if doc.status in ACTIVE_PARSE_STATUSES:
            return DocumentResponse.model_validate(doc)

        doc.status = "queued"
        doc.error_message = None
        doc.chunk_count = 0
        clear_document_parsed_result(doc)
        await session.commit()
        await session.refresh(doc)
        return DocumentResponse.model_validate(doc)


async def parse_document_to_kb(doc_id: int, kb_id: int) -> DocumentResponse | None:
    """Parse an uploaded document, chunk it, embed it, and store vectors."""
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            return None
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            return None

        doc.status = "queued"
        doc.chunk_count = 0
        clear_document_parsed_result(doc)
        await session.commit()
        await session.refresh(doc)

        minio_object_name = doc.minio_object_name
        filename = doc.filename
        chunk_strategy = DEFAULT_DOCUMENT_CHUNK_STRATEGY
        chunk_config = DEFAULT_DOCUMENT_CHUNK_CONFIG.copy()

    if not minio_object_name:
        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                doc.status = "failed"
                doc.error_message = "文档缺少 MinIO 对象信息，请重新上传后解析"
                await session.commit()
        raise ValueError("文档缺少 MinIO 对象信息，请重新上传后解析")

    try:
        content = await asyncio.to_thread(download_object_bytes, minio_object_name)
        async with get_document_parse_semaphore():
            async with async_session() as session:
                doc = await session.get(Document, doc_id)
                if doc:
                    doc.status = "parsing"
                    await session.commit()

            parsed: ParsedDocument | None = None
            if is_spreadsheet_file(filename):
                text = ""
            else:
                parsed = await parse_document(content, filename)
                text = parsed.markdown
                logger.info(
                    "Document parsed: doc_id=%s parser=%s version=%s model=%s fallback=%s",
                    doc_id,
                    parsed.parser,
                    parsed.parser_version,
                    parsed.model,
                    parsed.metadata.get("fallback", ""),
                )
        if not is_spreadsheet_file(filename) and not text.strip():
            raise ValueError("文档解析为空")

        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                doc.status = "chunking"
                if parsed is not None:
                    apply_document_parsed_result(doc, parsed)
                await session.commit()

        if is_spreadsheet_file(filename):
            chunk_items = await asyncio.to_thread(build_spreadsheet_chunk_items, content, filename)
            chunk_items = await populate_spreadsheet_chunk_summaries(chunk_items)
        else:
            chunk_items = await build_document_chunk_items(
                text,
                strategy=chunk_strategy,
                config=chunk_config,
            )
        if not chunk_items:
            raise ValueError("文档切片为空")

        search_chunks = [
            format_search_chunk(filename, item.summary, item.content)
            for item in chunk_items
        ]
        embeddings = await asyncio.to_thread(get_embeddings, search_chunks)
        if len(embeddings) != len(chunk_items):
            raise ValueError("切片向量化结果数量与切片数量不一致")

        async with async_session() as session:
            await session.execute(
                sa_delete(DocumentChunk).where(DocumentChunk.document_id == doc_id)
            )
            total_chunks = len(chunk_items)
            for idx, (item, search_chunk, embedding) in enumerate(zip(chunk_items, search_chunks, embeddings)):
                session.add(
                    DocumentChunk(
                        document_id=doc_id,
                        filename=filename,
                        chunk_index=idx,
                        total_chunks=total_chunks,
                        summary=item.summary or "文档片段",
                        chunk_content=item.content,
                        search_chunk=search_chunk,
                        embedding=embedding,
                    )
                )
            await session.commit()

        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            doc.status = "completed"
            doc.chunk_count = len(chunk_items)
            await session.commit()
            await session.refresh(doc)
            return DocumentResponse.model_validate(doc)

    except Exception as exc:
        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                doc.status = "failed"
                doc.error_message = str(exc) or "文档解析失败"
                await session.commit()
        raise


async def update_document_chunk_config(
    doc_id: int,
    kb_id: int,
    strategy: str,
    config: dict,
) -> DocumentResponse | None:
    """Update chunk configuration for a single document."""
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            return None
        doc.chunk_strategy = strategy
        doc.chunk_config = config
        await session.commit()
        await session.refresh(doc)
        return DocumentResponse.model_validate(doc)


async def ingest_document_to_kb(
    file, kb_id: int
) -> DocumentResponse:
    """Save uploaded file, parse, chunk, embed, and store."""

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError(f"知识库 {kb_id} 不存在")
        chunk_strategy = DEFAULT_DOCUMENT_CHUNK_STRATEGY
        chunk_config = DEFAULT_DOCUMENT_CHUNK_CONFIG.copy()

    # Save file to disk
    ext = Path(file.filename).suffix.lower()
    saved_name = f"{uuid.uuid4().hex}{ext}"
    save_path = str(UPLOAD_DIR / saved_name)

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)
    await asyncio.to_thread(
        upload_file_bytes,
        content,
        file.filename,
        mimetypes.guess_type(file.filename)[0] or "application/octet-stream",
    )

    # Create document record
    async with async_session() as session:
        doc = Document(
            knowledge_base_id=kb_id,
            filename=file.filename,
            file_type=ext.lstrip("."),
            file_path=save_path,
            status="processing",
            error_message=None,
            chunk_strategy=chunk_strategy,
            chunk_config=chunk_config,
        )
        session.add(doc)
        await session.commit()
        await session.refresh(doc)
        doc_id = doc.id

    try:
        # Parse document to text
        async with get_document_parse_semaphore():
            async with async_session() as session:
                doc = await session.get(Document, doc_id)
                if doc:
                    doc.status = "parsing"
                    await session.commit()

            parsed: ParsedDocument | None = None
            if is_spreadsheet_file(file.filename):
                text = ""
            else:
                parsed = await parse_document(content, file.filename)
                text = parsed.markdown
                logger.info(
                    "Document parsed: doc_id=%s parser=%s version=%s model=%s fallback=%s",
                    doc_id,
                    parsed.parser,
                    parsed.parser_version,
                    parsed.model,
                    parsed.metadata.get("fallback", ""),
                )

        if not is_spreadsheet_file(file.filename) and not text.strip():
            async with async_session() as session:
                doc = await session.get(Document, doc_id)
                doc.status = "failed"
                doc.error_message = "文档解析为空"
                await session.commit()
            raise ValueError("文档解析为空")

        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                doc.status = "chunking"
                if parsed is not None:
                    apply_document_parsed_result(doc, parsed)
                await session.commit()

        # Chunk text
        if is_spreadsheet_file(file.filename):
            chunk_items = await asyncio.to_thread(build_spreadsheet_chunk_items, content, file.filename)
            chunk_items = await populate_spreadsheet_chunk_summaries(chunk_items)
        else:
            chunk_items = await build_document_chunk_items(
                text,
                strategy=chunk_strategy,
                config=chunk_config,
            )

        if not chunk_items:
            async with async_session() as session:
                doc = await session.get(Document, doc_id)
                doc.status = "failed"
                doc.error_message = "文档切片为空"
                await session.commit()
            raise ValueError("文档切片为空")

        search_chunks = [
            format_search_chunk(file.filename, item.summary, item.content)
            for item in chunk_items
        ]
        embeddings = await asyncio.to_thread(get_embeddings, search_chunks)
        if len(embeddings) != len(chunk_items):
            raise ValueError("切片向量化结果数量与切片数量不一致")

        # Save chunks and embeddings to pgvector
        async with async_session() as session:
            total_chunks = len(chunk_items)
            for idx, (item, search_chunk, embedding) in enumerate(zip(chunk_items, search_chunks, embeddings)):
                chunk = DocumentChunk(
                    document_id=doc_id,
                    filename=file.filename,
                    chunk_index=idx,
                    total_chunks=total_chunks,
                    summary=item.summary or "文档片段",
                    chunk_content=item.content,
                    search_chunk=search_chunk,
                    embedding=embedding,
                )
                session.add(chunk)
            await session.commit()

        # Update document status
        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            doc.status = "completed"
            doc.chunk_count = len(chunk_items)
            await session.commit()
            await session.refresh(doc)

            return DocumentResponse.model_validate(doc)

    except Exception as exc:
        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                doc.status = "failed"
                doc.error_message = str(exc) or "文档解析失败"
                await session.commit()
        raise


# ── 文档列表 ────────────────────────────────────────────

async def list_kb_documents(
    kb_id: int,
    page: int = 1,
    page_size: int = 10,
    keyword: str = "",
) -> tuple[list[DocumentResponse], int, dict[str, int]]:
    offset = (page - 1) * page_size
    conditions = [Document.knowledge_base_id == kb_id]
    if keyword.strip():
        conditions.append(Document.filename.ilike(f"%{keyword.strip()}%"))

    async with async_session() as session:
        total_result = await session.execute(
            select(func.count(Document.id)).where(*conditions)
        )
        total = total_result.scalar_one()
        status_result = await session.execute(
            select(Document.status, func.count(Document.id))
            .where(*conditions)
            .group_by(Document.status)
        )
        status_counts = {
            status: count
            for status, count in status_result.all()
            if isinstance(status, str)
        }
        result = await session.execute(
            select(Document)
            .where(*conditions)
            .order_by(Document.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        docs = result.scalars().all()
        return [DocumentResponse.model_validate(d) for d in docs], total, status_counts


# ── 常见问题知识 ────────────────────────────────────────

def html_to_text(html: str) -> str:
    parser = _HtmlTextExtractor()
    parser.feed(html or "")
    return parser.get_text()


def normalize_similar_questions(items: list[str]) -> list[str]:
    normalized: list[str] = []
    for item in items:
        question = str(item).strip()
        if question and question not in normalized:
            normalized.append(question[:300])
    return normalized[:20]


def build_faq_chunk_content(title: str, answer: str, similar_questions: list[str]) -> str:
    answer_text = html_to_text(answer) or answer.strip()
    lines = [f"问题：{title.strip()}"]
    if similar_questions:
        lines.append("相似问：")
        lines.extend(f"- {item}" for item in similar_questions)
    lines.append("答案：")
    lines.append(answer_text)
    return "\n".join(lines).strip()


async def refresh_faq_chunk(faq_id: int) -> None:
    async with async_session() as session:
        faq = await session.get(KnowledgeFaq, faq_id)
        if not faq:
            return
        content = build_faq_chunk_content(
            faq.title,
            faq.answer,
            faq.similar_questions or [],
        )

    embedding = await asyncio.to_thread(get_embeddings, [content])
    vector = embedding[0] if embedding else None

    async with async_session() as session:
        await session.execute(
            sa_delete(KnowledgeFaqChunk).where(KnowledgeFaqChunk.faq_id == faq_id)
        )
        session.add(
            KnowledgeFaqChunk(
                faq_id=faq_id,
                content=content,
                embedding=vector,
            )
        )
        await session.commit()


async def list_kb_faqs(
    kb_id: int,
    page: int = 1,
    page_size: int = 10,
    keyword: str = "",
) -> tuple[list[FaqKnowledgeResponse], int]:
    offset = (page - 1) * page_size
    conditions = [KnowledgeFaq.knowledge_base_id == kb_id]
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        conditions.append(
            KnowledgeFaq.title.ilike(pattern)
            | KnowledgeFaq.answer.ilike(pattern)
        )

    async with async_session() as session:
        total_result = await session.execute(
            select(func.count(KnowledgeFaq.id)).where(*conditions)
        )
        total = total_result.scalar_one()
        result = await session.execute(
            select(KnowledgeFaq)
            .where(*conditions)
            .order_by(KnowledgeFaq.updated_at.desc(), KnowledgeFaq.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        faqs = result.scalars().all()
        return [FaqKnowledgeResponse.model_validate(faq) for faq in faqs], total


async def create_kb_faq(
    kb_id: int,
    title: str,
    answer: str,
    similar_questions: list[str],
) -> FaqKnowledgeResponse:
    title = title.strip()
    answer = answer.strip()
    if not title:
        raise ValueError("标题不能为空")
    if not answer:
        raise ValueError("答案不能为空")

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError("知识库不存在")
        faq = KnowledgeFaq(
            knowledge_base_id=kb_id,
            title=title[:300],
            answer=answer,
            similar_questions=normalize_similar_questions(similar_questions),
        )
        session.add(faq)
        await session.commit()
        await session.refresh(faq)
        faq_id = faq.id

    await refresh_faq_chunk(faq_id)

    async with async_session() as session:
        faq = await session.get(KnowledgeFaq, faq_id)
        return FaqKnowledgeResponse.model_validate(faq)


async def update_kb_faq(
    kb_id: int,
    faq_id: int,
    title: str,
    answer: str,
    similar_questions: list[str],
) -> FaqKnowledgeResponse | None:
    title = title.strip()
    answer = answer.strip()
    if not title:
        raise ValueError("标题不能为空")
    if not answer:
        raise ValueError("答案不能为空")

    async with async_session() as session:
        faq = await session.get(KnowledgeFaq, faq_id)
        if not faq or faq.knowledge_base_id != kb_id:
            return None
        faq.title = title[:300]
        faq.answer = answer
        faq.similar_questions = normalize_similar_questions(similar_questions)
        faq.updated_at = func.now()
        await session.commit()
        await session.refresh(faq)

    await refresh_faq_chunk(faq_id)

    async with async_session() as session:
        faq = await session.get(KnowledgeFaq, faq_id)
        return FaqKnowledgeResponse.model_validate(faq)


async def delete_kb_faq(kb_id: int, faq_id: int) -> bool:
    async with async_session() as session:
        faq = await session.get(KnowledgeFaq, faq_id)
        if not faq or faq.knowledge_base_id != kb_id:
            return False
        await session.delete(faq)
        await session.commit()
    return True


# ── 切片查询 ────────────────────────────────────────────

async def search_chunks_by_bm25(kb_id: int, query: str, top_k: int = 5) -> list[dict]:
    async with async_session() as session:
        doc_result = await session.execute(
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(Document.knowledge_base_id == kb_id)
            .where(Document.status == "completed")
            .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        )
        doc_rows = doc_result.scalars().all()

    rows = [
        {
            "id": chunk.id,
            "document_id": chunk.document_id,
            "filename": chunk.filename,
            "chunk_index": chunk.chunk_index,
            "total_chunks": chunk.total_chunks,
            "summary": chunk.summary,
            "chunk_content": chunk.chunk_content,
            "search_chunk": chunk.search_chunk,
            "source_type": "document",
            "source_url": f"/api/knowledge/public/documents/{chunk.document_id}/original",
        }
        for chunk in doc_rows
    ]

    if not rows:
        return []

    corpus_tokens = [tokenize_for_bm25(item["search_chunk"]) for item in rows]
    if not any(corpus_tokens):
        return []
    query_tokens = tokenize_for_bm25(query)
    if not query_tokens:
        return []

    bm25 = BM25Okapi(corpus_tokens)
    scores = bm25.get_scores(query_tokens)
    ranked = sorted(
        zip(rows, scores),
        key=lambda item: float(item[1]),
        reverse=True,
    )
    ranked = [item for item in ranked if float(item[1]) > 0.0][:top_k]

    return [
        {
            **item,
            "score": float(score),
        }
        for item, score in ranked
    ]


async def search_chunks_by_embedding(
    kb_id: int, query: str, top_k: int = 5
) -> list[dict]:
    query_embedding = get_embeddings([query])[0]
    async with async_session() as session:
        doc_distance = DocumentChunk.embedding.cosine_distance(query_embedding)
        doc_result = await session.execute(
            select(
                DocumentChunk,
                doc_distance.label("distance"),
            )
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(Document.knowledge_base_id == kb_id)
            .where(Document.status == "completed")
            .where(DocumentChunk.embedding.is_not(None))
            .order_by(doc_distance)
            .limit(top_k)
        )
        doc_rows = doc_result.all()

    results = [
        {
            "id": chunk.id,
            "document_id": chunk.document_id,
            "filename": chunk.filename,
            "chunk_index": chunk.chunk_index,
            "total_chunks": chunk.total_chunks,
            "summary": chunk.summary,
            "chunk_content": chunk.chunk_content,
            "search_chunk": chunk.search_chunk,
            "score": 1.0 - float(distance),
            "source_type": "document",
            "source_url": f"/api/knowledge/public/documents/{chunk.document_id}/original",
        }
        for chunk, distance in doc_rows
    ]
    return sorted(results, key=lambda item: item["score"], reverse=True)[:top_k]


async def get_chunk_by_document_and_index(
    kb_id: int,
    document_id: int,
    chunk_index: int,
) -> DocumentChunk | None:
    async with async_session() as session:
        result = await session.execute(
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(Document.knowledge_base_id == kb_id)
            .where(Document.status == "completed")
            .where(DocumentChunk.document_id == document_id)
            .where(DocumentChunk.chunk_index == chunk_index)
        )
        return result.scalar_one_or_none()


async def update_document_chunk_content(
    doc_id: int,
    chunk_id: int,
    chunk_content: str,
) -> DocumentChunk:
    content = chunk_content
    if not content.strip():
        raise ValueError("切片内容不能为空")

    async with async_session() as session:
        result = await session.execute(
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(DocumentChunk.document_id == doc_id)
            .where(DocumentChunk.id == chunk_id)
        )
        chunk = result.scalar_one_or_none()
        if not chunk:
            raise LookupError("切片不存在")

        try:
            summary = await query_llm_for_chunk_summary(content)
        except Exception:
            logger.exception("Failed to generate edited chunk summary")
            summary = chunk.summary or "文档片段"

        search_chunk = format_search_chunk(chunk.filename, summary, content)
        embedding = await asyncio.to_thread(lambda: get_embeddings([search_chunk])[0])

        chunk.summary = summary or "文档片段"
        chunk.chunk_content = content
        chunk.search_chunk = search_chunk
        chunk.embedding = embedding
        await session.commit()
        await session.refresh(chunk)
        return chunk


async def get_chunks_by_document_and_indices(
    kb_id: int,
    document_id: int,
    chunk_indices: list[int],
) -> list[DocumentChunk]:
    unique_indices = list(dict.fromkeys(chunk_indices))
    if not unique_indices:
        return []

    async with async_session() as session:
        result = await session.execute(
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(Document.knowledge_base_id == kb_id)
            .where(Document.status == "completed")
            .where(DocumentChunk.document_id == document_id)
            .where(DocumentChunk.chunk_index.in_(unique_indices))
            .order_by(DocumentChunk.chunk_index.asc())
        )
        return list(result.scalars().all())


async def get_chunk_search_items_by_document_and_indices(
    kb_id: int,
    document_id: int,
    chunk_indices: list[int],
) -> list[dict]:
    unique_indices = list(dict.fromkeys(chunk_indices))
    if not unique_indices:
        return []

    async with async_session() as session:
        result = await session.execute(
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(Document.knowledge_base_id == kb_id)
            .where(Document.status == "completed")
            .where(DocumentChunk.document_id == document_id)
            .where(DocumentChunk.chunk_index.in_(unique_indices))
            .order_by(DocumentChunk.chunk_index.asc())
        )
        rows = result.scalars().all()

    return [
        {
            "id": chunk.id,
            "document_id": chunk.document_id,
            "filename": chunk.filename,
            "chunk_index": chunk.chunk_index,
            "total_chunks": chunk.total_chunks,
            "summary": chunk.summary,
            "chunk_content": chunk.chunk_content,
            "search_chunk": chunk.search_chunk,
            "score": 1.0,
            "source_type": "document",
            "source_url": f"/api/knowledge/public/documents/{chunk.document_id}/original",
        }
        for chunk in rows
    ]


# ── 文档删除 ────────────────────────────────────────────

def best_effort_delete_minio_objects(object_names: set[str]) -> None:
    if not object_names:
        return
    try:
        delete_objects(sorted(object_names))
    except Exception:
        logger.exception("Failed to delete MinIO objects: %s", sorted(object_names))


def collect_document_minio_object_names(
    doc: Document,
    chunks: list[DocumentChunk],
) -> set[str]:
    object_names: set[str] = set()
    if doc.minio_object_name:
        object_names.add(doc.minio_object_name)
    for chunk in chunks:
        object_names.update(extract_minio_object_names_from_markdown(chunk.chunk_content))
    return object_names

async def delete_document(doc_id: int, kb_id: int | None = None) -> bool:
    """Delete a document, its chunks, and vector entries."""
    minio_object_names: set[str] = set()
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc:
            return False
        if kb_id is not None and doc.knowledge_base_id != kb_id:
            return False

        chunks_result = await session.execute(
            select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
        )
        chunks = list(chunks_result.scalars().all())
        minio_object_names = collect_document_minio_object_names(doc, chunks)

        # Delete chunks
        await session.execute(
            sa_delete(DocumentChunk).where(DocumentChunk.document_id == doc_id)
        )

        # Delete file from disk
        if doc.file_path and os.path.exists(doc.file_path):
            os.remove(doc.file_path)

        await session.delete(doc)
        await session.commit()

    best_effort_delete_minio_objects(minio_object_names)
    return True


async def delete_knowledge_base_documents(kb_id: int) -> bool:
    """Delete a knowledge base and all documents with shared cleanup behavior."""
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            return False
        docs_result = await session.execute(
            select(Document.id).where(Document.knowledge_base_id == kb_id)
        )
        doc_ids = list(docs_result.scalars().all())

    for doc_id in doc_ids:
        await delete_document(doc_id, kb_id)

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            return True
        await session.delete(kb)
        await session.commit()

    return True


# ── 向后兼容 ────────────────────────────────────────────

async def list_documents() -> list[DocumentResponse]:
    """List all documents (backward compat)."""
    async with async_session() as session:
        result = await session.execute(
            select(Document).order_by(Document.created_at.desc())
        )
        docs = result.scalars().all()
        return [DocumentResponse.model_validate(d) for d in docs]
