#!/usr/bin/env python3
"""Convert Office/WPS files to Markdown.

Supported inputs:
- .doc  -> best-effort binary text extraction, then Markdown
- .docx -> Markdown
- .ppt  -> best-effort binary text extraction, then Markdown
- .pptx -> Markdown
- .wps/.wpt -> WPS writer, OOXML-style parse if possible, otherwise text extraction
- .dps/.dpt -> WPS presentation, OOXML-style parse if possible, otherwise text extraction
- .et/.ett  -> WPS spreadsheet, OOXML-style parse if possible, otherwise text extraction
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Iterable

from docx import Document
from docx.document import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


WORD_EXTENSIONS = {".docx"}
PRESENTATION_EXTENSIONS = {".pptx"}
SPREADSHEET_EXTENSIONS = {".xlsx"}
WPS_WORD_EXTENSIONS = {".wps", ".wpt"}
WPS_PRESENTATION_EXTENSIONS = {".dps", ".dpt"}
WPS_SPREADSHEET_EXTENSIONS = {".et", ".ett"}
LEGACY_EXTENSIONS = {".doc", ".ppt"}
SUPPORTED_EXTENSIONS = (
    WORD_EXTENSIONS
    | PRESENTATION_EXTENSIONS
    | SPREADSHEET_EXTENSIONS
    | WPS_WORD_EXTENSIONS
    | WPS_PRESENTATION_EXTENSIONS
    | WPS_SPREADSHEET_EXTENSIONS
    | LEGACY_EXTENSIONS
)
MIN_LEGACY_TEXT_LENGTH = 4
TEXT_SIGNAL_RE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff]")
NOISY_LEGACY_CHAR_RE = re.compile(
    r"[\u0590-\u08ff\u1000-\u2fff\ua000-\ud7ff\ue000-\uf8ff\ufff0-\uffff]"
)


def slugify(value: str) -> str:
    value = re.sub(r"[\\/:*?\"<>|]+", "-", value.strip())
    value = re.sub(r"\s+", "-", value)
    return value.strip(".-") or "document"


def escape_md_cell(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>")


def normalize_text(value: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", value.strip())


def has_text_signal(value: str) -> bool:
    return bool(TEXT_SIGNAL_RE.search(value))


def cleanup_legacy_line(value: str) -> str:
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


def cleanup_legacy_text(value: str) -> str:
    value = value.replace("\x00", "")
    value = value.replace("\x0b", "\n").replace("\x0c", "\n")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\u0000-\u0008\u000e-\u001f\u007f-\u009f]", "", value)
    value = re.sub(r"[ \t]{2,}", " ", value)
    value = re.sub(r"\n[ \t]+", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    lines = [cleanup_legacy_line(line) for line in value.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def is_useful_legacy_text(value: str) -> bool:
    value = cleanup_legacy_text(value)
    if not value or not has_text_signal(value):
        return False

    signal_chars = TEXT_SIGNAL_RE.findall(value)
    return len(signal_chars) / max(len(value), 1) >= 0.25


def iter_utf16le_strings(content: bytes) -> Iterable[tuple[int, str]]:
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
                try:
                    text = chars.decode("utf-16le", errors="ignore")
                except UnicodeDecodeError:
                    text = ""
                if is_useful_legacy_text(text):
                    yield start, cleanup_legacy_text(text)

            start = None
            chars.clear()

        if start is not None and len(chars) >= MIN_LEGACY_TEXT_LENGTH * 2:
            text = chars.decode("utf-16le", errors="ignore")
            if is_useful_legacy_text(text):
                yield start, cleanup_legacy_text(text)


def iter_ascii_strings(content: bytes) -> Iterable[tuple[int, str]]:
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
            if is_useful_legacy_text(text):
                yield start, cleanup_legacy_text(text)

        start = None
        chars.clear()

    if start is not None and len(chars) >= MIN_LEGACY_TEXT_LENGTH:
        text = chars.decode("utf-8", errors="ignore")
        if is_useful_legacy_text(text):
            yield start, cleanup_legacy_text(text)


def extract_legacy_text_chunks(input_path: Path) -> list[str]:
    content = input_path.read_bytes()
    candidates = [
        *iter_utf16le_strings(content),
        *iter_ascii_strings(content),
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


def legacy_chunks_to_markdown(input_path: Path, chunks: list[str]) -> str:
    title = input_path.stem
    body: list[str] = [f"# {title}"]
    previous = ""

    for chunk in chunks:
        chunk = cleanup_legacy_text(chunk)
        if not chunk or chunk == previous:
            continue

        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        if not lines:
            continue

        if len(lines) == 1:
            body.append(lines[0])
        else:
            body.append("\n".join(lines))

        previous = chunk

    return "\n\n".join(body).strip() + "\n"


def convert_legacy_binary_to_markdown(input_path: Path, output_path: Path) -> None:
    chunks = extract_legacy_text_chunks(input_path)
    if not chunks:
        raise RuntimeError(
            f"未能从老格式文件中抽取文本: {input_path}。"
            "该文件可能包含扫描图片、加密内容，或文本被复杂二进制结构压缩。"
        )

    output_path.write_text(legacy_chunks_to_markdown(input_path, chunks), encoding="utf-8")


def zip_members(input_path: Path) -> set[str]:
    if not zipfile.is_zipfile(input_path):
        return set()

    try:
        with zipfile.ZipFile(input_path) as archive:
            return set(archive.namelist())
    except zipfile.BadZipFile:
        return set()


def looks_like_docx(members: set[str]) -> bool:
    return "word/document.xml" in members


def looks_like_pptx(members: set[str]) -> bool:
    return any(name.startswith("ppt/slides/slide") and name.endswith(".xml") for name in members)


def looks_like_xlsx(members: set[str]) -> bool:
    return "xl/workbook.xml" in members


def make_markdown_table(rows: list[list[str]]) -> str:
    if not rows:
        return ""

    width = max(len(row) for row in rows)
    normalized = [row + [""] * (width - len(row)) for row in rows]
    header = [escape_md_cell(cell.strip()) for cell in normalized[0]]
    separator = ["---"] * width
    body = [
        [escape_md_cell(cell.strip()) for cell in row]
        for row in normalized[1:]
    ]

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


def iter_docx_blocks(parent: DocxDocument | _Cell) -> Iterable[Paragraph | Table]:
    if isinstance(parent, DocxDocument):
        parent_elm = parent.element.body
    else:
        parent_elm = parent._tc

    for child in parent_elm.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, parent)
        elif child.tag == qn("w:tbl"):
            yield Table(child, parent)


def paragraph_images(paragraph: Paragraph, media_dir: Path, image_state: dict[str, str]) -> list[str]:
    refs: list[str] = []
    blips = paragraph._p.xpath(".//a:blip")
    for blip in blips:
        rel_id = blip.get(qn("r:embed")) or blip.get(qn("r:link"))
        if not rel_id:
            continue

        if rel_id not in image_state:
            image_part = paragraph.part.related_parts[rel_id]
            ext = Path(image_part.partname).suffix or ".png"
            image_name = f"image-{len(image_state) + 1}{ext}"
            image_path = media_dir / image_name
            image_path.write_bytes(image_part.blob)
            image_state[rel_id] = image_name

        refs.append(image_state[rel_id])

    return refs


def docx_table_to_rows(table: Table) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            parts = [
                normalize_text(paragraph.text)
                for paragraph in cell.paragraphs
                if normalize_text(paragraph.text)
            ]
            cells.append("<br>".join(parts))
        rows.append(cells)
    return rows


def docx_paragraph_to_markdown(paragraph: Paragraph, media_dir: Path, image_state: dict[str, str]) -> str:
    text = normalize_text(paragraph.text)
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

    for image_name in paragraph_images(paragraph, media_dir, image_state):
        alt = Path(image_name).stem
        lines.append(f"![{alt}]({media_dir.name}/{image_name})")

    return "\n".join(lines)


def convert_docx_to_markdown(input_path: Path, output_path: Path, media_dir: Path) -> None:
    document = Document(input_path)
    media_dir.mkdir(parents=True, exist_ok=True)
    image_state: dict[str, str] = {}
    chunks: list[str] = []

    for block in iter_docx_blocks(document):
        if isinstance(block, Paragraph):
            chunk = docx_paragraph_to_markdown(block, media_dir, image_state)
        else:
            chunk = make_markdown_table(docx_table_to_rows(block))

        if chunk.strip():
            chunks.append(chunk.strip())

    markdown = "\n\n".join(chunks).strip() + "\n"
    output_path.write_text(markdown, encoding="utf-8")


def shape_position(shape) -> tuple[int, int]:
    return (int(getattr(shape, "top", 0) or 0), int(getattr(shape, "left", 0) or 0))


def shape_text(shape) -> str:
    if not getattr(shape, "has_text_frame", False):
        return ""
    return normalize_text(shape.text)


def pptx_table_to_rows(shape) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in shape.table.rows:
        rows.append([normalize_text(cell.text) for cell in row.cells])
    return rows


def extract_pptx_shape(shape, media_dir: Path, slide_index: int, image_counter: list[int]) -> list[str]:
    chunks: list[str] = []

    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        for child in sorted(shape.shapes, key=shape_position):
            chunks.extend(extract_pptx_shape(child, media_dir, slide_index, image_counter))
        return chunks

    if getattr(shape, "has_table", False):
        table_md = make_markdown_table(pptx_table_to_rows(shape))
        if table_md:
            chunks.append(table_md)
        return chunks

    if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
        image_counter[0] += 1
        ext = shape.image.ext or "png"
        image_name = f"slide-{slide_index}-image-{image_counter[0]}.{ext}"
        image_path = media_dir / image_name
        image_path.write_bytes(shape.image.blob)
        chunks.append(f"![{Path(image_name).stem}]({media_dir.name}/{image_name})")
        return chunks

    text = shape_text(shape)
    if text:
        chunks.append(text)

    return chunks


def slide_notes(slide) -> str:
    try:
        notes = slide.notes_slide.notes_text_frame.text
    except Exception:
        return ""
    return normalize_text(notes)


def convert_pptx_to_markdown(input_path: Path, output_path: Path, media_dir: Path) -> None:
    presentation = Presentation(input_path)
    media_dir.mkdir(parents=True, exist_ok=True)
    slide_chunks: list[str] = []

    for slide_index, slide in enumerate(presentation.slides, start=1):
        title = normalize_text(slide.shapes.title.text) if slide.shapes.title else ""
        header = f"# Slide {slide_index}: {title}" if title else f"# Slide {slide_index}"
        chunks = [header]
        image_counter = [0]

        for shape in sorted(slide.shapes, key=shape_position):
            if slide.shapes.title is not None and shape == slide.shapes.title:
                continue
            chunks.extend(extract_pptx_shape(shape, media_dir, slide_index, image_counter))

        notes = slide_notes(slide)
        if notes:
            chunks.append("## Notes\n\n" + notes)

        slide_chunks.append("\n\n".join(chunk for chunk in chunks if chunk.strip()))

    output_path.write_text("\n\n---\n\n".join(slide_chunks).strip() + "\n", encoding="utf-8")


def worksheet_rows_to_markdown(rows: list[list[str]]) -> str:
    normalized_rows: list[list[str]] = []
    for row in rows:
        values = ["" if value is None else str(value).strip() for value in row]
        while values and values[-1] == "":
            values.pop()
        if any(values):
            normalized_rows.append(values)

    if not normalized_rows:
        return ""

    return make_markdown_table(normalized_rows)


def convert_xlsx_to_markdown(input_path: Path, output_path: Path) -> None:
    workbook = load_workbook(BytesIO(input_path.read_bytes()), data_only=True, read_only=True)
    chunks: list[str] = [f"# {input_path.stem}"]

    for worksheet in workbook.worksheets:
        rows = [list(row) for row in worksheet.iter_rows(values_only=True)]
        table_md = worksheet_rows_to_markdown(rows)
        if table_md:
            chunks.append(f"## {worksheet.title}\n\n{table_md}")

    output_path.write_text("\n\n".join(chunks).strip() + "\n", encoding="utf-8")


def output_paths(input_path: Path, output_root: Path | None, disambiguate: bool = False) -> tuple[Path, Path]:
    output_name = f"{input_path.name}.md" if disambiguate else f"{input_path.stem}.md"
    if output_root is None:
        output_path = input_path.with_name(output_name)
    else:
        output_root.mkdir(parents=True, exist_ok=True)
        output_path = output_root / output_name

    media_dir = output_path.parent / f"{slugify(output_path.stem)}_assets"
    return output_path, media_dir


def pdf_output_path(input_path: Path, output_root: Path | None, disambiguate: bool = False) -> Path:
    output_name = f"{input_path.name}.pdf" if disambiguate else f"{input_path.stem}.pdf"
    if output_root is None:
        return input_path.with_name(output_name)
    output_root.mkdir(parents=True, exist_ok=True)
    return output_root / output_name


def register_pdf_fonts() -> tuple[str, str]:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    regular_candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
    ]
    bold_candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ]

    regular_font = "Helvetica"
    bold_font = "Helvetica-Bold"
    for path in regular_candidates:
        if Path(path).exists():
            pdfmetrics.registerFont(TTFont("OpenQAChinese", path))
            regular_font = "OpenQAChinese"
            break
    for path in bold_candidates:
        if Path(path).exists():
            pdfmetrics.registerFont(TTFont("OpenQAChineseBold", path))
            bold_font = "OpenQAChineseBold"
            break
    if bold_font == "Helvetica-Bold" and regular_font != "Helvetica":
        bold_font = regular_font
    return regular_font, bold_font


def strip_markdown_markup(value: str) -> str:
    value = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r"[图片] \1 \2", value)
    value = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", value)
    value = re.sub(r"[*_`~]+", "", value)
    return value.strip()


def wrap_pdf_text(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    from reportlab.pdfbase import pdfmetrics

    text = text.strip()
    if not text:
        return [""]

    lines: list[str] = []
    current = ""
    for char in text:
        candidate = current + char
        if current and pdfmetrics.stringWidth(candidate, font_name, font_size) > max_width:
            lines.append(current)
            current = char
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def markdown_to_pdf(markdown: str, output_path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    regular_font, bold_font = register_pdf_fonts()
    page_width, page_height = A4
    margin_x = 48
    margin_y = 48
    usable_width = page_width - margin_x * 2
    y = page_height - margin_y

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(output_path), pagesize=A4)

    def new_page() -> None:
        nonlocal y
        pdf.showPage()
        y = page_height - margin_y

    def draw_line(text: str, font_name: str = regular_font, font_size: float = 10.5, leading: float = 16) -> None:
        nonlocal y
        for wrapped in wrap_pdf_text(text, font_name, font_size, usable_width):
            if y < margin_y:
                new_page()
            pdf.setFont(font_name, font_size)
            pdf.drawString(margin_x, y, wrapped)
            y -= leading

    in_code_block = False
    for raw_line in markdown.splitlines():
        line = raw_line.rstrip()
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if not line.strip():
            y -= 8
            if y < margin_y:
                new_page()
            continue

        if in_code_block:
            draw_line(line, regular_font, 9.5, 14)
            continue

        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            level = len(heading.group(1))
            font_size = max(12, 20 - level * 1.5)
            y -= 6
            draw_line(strip_markdown_markup(heading.group(2)), bold_font, font_size, font_size + 6)
            y -= 4
            continue

        if line.lstrip().startswith("|"):
            draw_line(strip_markdown_markup(line), regular_font, 9, 14)
            continue

        bullet = re.match(r"^\s*[-*+]\s+(.+)$", line)
        if bullet:
            draw_line(f"• {strip_markdown_markup(bullet.group(1))}", regular_font, 10.5, 16)
            continue

        numbered = re.match(r"^\s*(\d+)\.\s+(.+)$", line)
        if numbered:
            draw_line(f"{numbered.group(1)}. {strip_markdown_markup(numbered.group(2))}", regular_font, 10.5, 16)
            continue

        draw_line(strip_markdown_markup(line), regular_font, 10.5, 16)

    pdf.save()


def convert_office_to_pdf(input_path: Path, output_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="office_to_pdf_") as tmp_dir:
        markdown_path = Path(tmp_dir) / "source.md"
        media_dir = Path(tmp_dir) / "source_assets"
        suffix = input_path.suffix.lower()
        if suffix in LEGACY_EXTENSIONS:
            convert_legacy_binary_to_markdown(input_path, markdown_path)
        elif suffix in WORD_EXTENSIONS:
            convert_docx_to_markdown(input_path, markdown_path, media_dir)
        elif suffix in PRESENTATION_EXTENSIONS:
            convert_pptx_to_markdown(input_path, markdown_path, media_dir)
        elif suffix in SPREADSHEET_EXTENSIONS:
            convert_xlsx_to_markdown(input_path, markdown_path)
        elif suffix in WPS_WORD_EXTENSIONS | WPS_PRESENTATION_EXTENSIONS | WPS_SPREADSHEET_EXTENSIONS:
            convert_wps_to_markdown(input_path, markdown_path, media_dir)
        else:
            raise ValueError(f"不支持转换为 PDF 的文件类型: {input_path}")
        markdown_to_pdf(markdown_path.read_text(encoding="utf-8"), output_path)


def convert_wps_to_markdown(input_path: Path, output_path: Path, media_dir: Path) -> None:
    members = zip_members(input_path)
    suffix = input_path.suffix.lower()
    errors: list[str] = []

    parser_order: list[str] = []
    if suffix in WPS_WORD_EXTENSIONS:
        parser_order = ["docx", "pptx", "xlsx"]
    elif suffix in WPS_PRESENTATION_EXTENSIONS:
        parser_order = ["pptx", "docx", "xlsx"]
    elif suffix in WPS_SPREADSHEET_EXTENSIONS:
        parser_order = ["xlsx", "docx", "pptx"]

    detected_parsers: list[str] = []
    if looks_like_docx(members):
        detected_parsers.append("docx")
    if looks_like_pptx(members):
        detected_parsers.append("pptx")
    if looks_like_xlsx(members):
        detected_parsers.append("xlsx")

    parsers = list(dict.fromkeys(detected_parsers + parser_order))
    for parser in parsers:
        try:
            if parser == "docx":
                convert_docx_to_markdown(input_path, output_path, media_dir)
                return
            if parser == "pptx":
                convert_pptx_to_markdown(input_path, output_path, media_dir)
                return
            if parser == "xlsx":
                convert_xlsx_to_markdown(input_path, output_path)
                return
        except Exception as exc:
            errors.append(f"{parser}: {exc}")

    try:
        convert_legacy_binary_to_markdown(input_path, output_path)
    except Exception as exc:
        details = "; ".join(errors)
        suffix_detail = f"；结构化解析失败: {details}" if details else ""
        raise RuntimeError(f"WPS 文件转换失败: {input_path}{suffix_detail}；文本抽取失败: {exc}") from exc


def convert_file(
    input_path: Path,
    output_root: Path | None,
    overwrite: bool,
    disambiguate: bool = False,
    output_format: str = "markdown",
) -> Path:
    suffix = input_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"不支持的文件类型: {input_path}")

    if output_format == "pdf":
        output_path = pdf_output_path(input_path, output_root, disambiguate)
        if output_path.exists() and not overwrite:
            raise FileExistsError(f"输出文件已存在，使用 --overwrite 覆盖: {output_path}")
        convert_office_to_pdf(input_path, output_path)
        return output_path

    output_path, media_dir = output_paths(input_path, output_root, disambiguate)
    if output_path.exists() and not overwrite:
        raise FileExistsError(f"输出文件已存在，使用 --overwrite 覆盖: {output_path}")

    if suffix in LEGACY_EXTENSIONS:
        convert_legacy_binary_to_markdown(input_path, output_path)
    elif suffix in WORD_EXTENSIONS:
        convert_docx_to_markdown(input_path, output_path, media_dir)
    elif suffix in PRESENTATION_EXTENSIONS:
        convert_pptx_to_markdown(input_path, output_path, media_dir)
    elif suffix in SPREADSHEET_EXTENSIONS:
        convert_xlsx_to_markdown(input_path, output_path)
    elif suffix in WPS_WORD_EXTENSIONS | WPS_PRESENTATION_EXTENSIONS | WPS_SPREADSHEET_EXTENSIONS:
        convert_wps_to_markdown(input_path, output_path, media_dir)
    else:
        raise ValueError(f"不支持的文件类型: {input_path}")

    return output_path


def collect_inputs(paths: list[Path], recursive: bool) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_file():
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                files.append(path)
            continue

        if path.is_dir():
            iterator = path.rglob("*") if recursive else path.iterdir()
            files.extend(
                item
                for item in iterator
                if item.is_file()
                and item.suffix.lower() in SUPPORTED_EXTENSIONS
                and not item.name.startswith("~$")
            )
            continue

        print(f"跳过不存在的路径: {path}", file=sys.stderr)

    return sorted(set(files))


def default_output_path(input_path: Path, output_root: Path | None, output_format: str = "markdown") -> Path:
    if output_format == "pdf":
        if output_root is None:
            return input_path.with_suffix(".pdf")
        return output_root / f"{input_path.stem}.pdf"
    if output_root is None:
        return input_path.with_suffix(".md")
    return output_root / f"{input_path.stem}.md"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="自动识别 Office/WPS 文件，并转换为 Markdown。"
    )
    parser.add_argument("inputs", nargs="+", type=Path, help="文件或目录路径")
    parser.add_argument("-o", "--output-dir", type=Path, help="输出目录，默认输出到源文件同目录")
    parser.add_argument("-r", "--recursive", action="store_true", help="递归扫描目录")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已存在的 Markdown 文件")
    parser.add_argument("--format", choices=("markdown", "pdf"), default="markdown", help="输出格式，默认 markdown")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    inputs = collect_inputs(args.inputs, args.recursive)
    if not inputs:
        print("没有找到可转换的 Office/WPS 文件。", file=sys.stderr)
        return 1

    output_counts: dict[Path, int] = {}
    for input_path in inputs:
        key = default_output_path(input_path.resolve(), args.output_dir, args.format).resolve()
        output_counts[key] = output_counts.get(key, 0) + 1

    failures = 0
    for input_path in inputs:
        try:
            default_key = default_output_path(input_path.resolve(), args.output_dir, args.format).resolve()
            output_path = convert_file(
                input_path.resolve(),
                args.output_dir,
                args.overwrite,
                disambiguate=output_counts[default_key] > 1,
                output_format=args.format,
            )
            print(f"OK: {input_path} -> {output_path}")
        except Exception as exc:
            failures += 1
            print(f"FAIL: {input_path}: {exc}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
