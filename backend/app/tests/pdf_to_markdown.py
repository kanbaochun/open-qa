#!/usr/bin/env python3
import argparse
import html
import re
from pathlib import Path

import pdfplumber
from pdfplumber.utils import extract_text
from pypdf import PdfReader


def slugify(value: str) -> str:
    value = re.sub(r"[^\w\-.]+", "-", value.strip(), flags=re.UNICODE)
    return value.strip("-") or "document"


def write_images(reader: PdfReader, assets_dir: Path, markdown_path: Path) -> dict[int, list[str]]:
    assets_dir.mkdir(parents=True, exist_ok=True)
    page_images: dict[int, list[str]] = {}

    for page_index, page in enumerate(reader.pages, start=1):
        images = []
        for image_index, image in enumerate(page.images, start=1):
            image_name = image.name or f"page-{page_index}-image-{image_index}.bin"
            suffix = Path(image_name).suffix or ".bin"
            output_name = f"page-{page_index:02d}-image-{image_index:02d}{suffix}"
            output_path = assets_dir / output_name
            output_path.write_bytes(image.data)
            images.append(output_path.relative_to(markdown_path.parent).as_posix())
        page_images[page_index] = images

    return page_images


def normalize_text(text: str) -> str:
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


def is_inside_bbox(item: dict, bbox: tuple[float, float, float, float]) -> bool:
    x0, top, x1, bottom = bbox
    item_x = (item["x0"] + item["x1"]) / 2
    item_y = (item["top"] + item["bottom"]) / 2
    return x0 <= item_x <= x1 and top <= item_y <= bottom


def extract_text_without_tables(page, tables) -> str:
    table_bboxes = [table.bbox for table in tables]
    chars = [
        char
        for char in page.chars
        if not any(is_inside_bbox(char, bbox) for bbox in table_bboxes)
    ]
    if not chars:
        return ""
    return extract_text(chars, layout=True) or ""


def table_to_html(table_data: list[list[str | None]]) -> str:
    rows = []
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


def is_probable_table(table) -> bool:
    table_data = table.extract()
    non_empty_rows = [
        row for row in table_data if row and any((cell or "").strip() for cell in row)
    ]
    max_columns = max((len(row) for row in non_empty_rows), default=0)
    return len(non_empty_rows) >= 2 and max_columns >= 2


def convert_pdf(pdf_path: Path, output_dir: Path) -> Path:
    reader = PdfReader(str(pdf_path))
    title = reader.metadata.title if reader.metadata and reader.metadata.title else pdf_path.stem

    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = output_dir / f"{pdf_path.stem}.md"
    assets_dir = output_dir / f"{pdf_path.stem}_assets"
    page_images = write_images(reader, assets_dir, markdown_path)

    parts = [f"# {title}", ""]

    with pdfplumber.open(str(pdf_path)) as pdf:
        for page_index, page in enumerate(pdf.pages, start=1):
            parts.extend([f"## Page {page_index}", ""])

            tables = [table for table in page.find_tables() if is_probable_table(table)]
            text = extract_text_without_tables(page, tables)
            text = normalize_text(text)
            if text:
                parts.extend([text, ""])
            else:
                parts.extend(["_No extractable text found on this page._", ""])

            for table_index, table in enumerate(tables, start=1):
                table_html = table_to_html(table.extract())
                if table_html:
                    parts.extend([f"### Table {table_index}", "", table_html, ""])

            for image_index, image_path in enumerate(page_images.get(page_index, []), start=1):
                parts.append(f"![Page {page_index} image {image_index}]({image_path})")
                parts.append("")

    markdown_path.write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8")
    return markdown_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert PDF files to Markdown with extracted images.")
    parser.add_argument("input", type=Path, help="PDF file or folder containing PDF files")
    parser.add_argument("-o", "--output-dir", type=Path, default=None, help="Output folder")
    args = parser.parse_args()

    input_path = args.input
    if input_path.is_dir():
        pdf_files = sorted(input_path.glob("*.pdf"))
        output_dir = args.output_dir or input_path
    else:
        pdf_files = [input_path]
        output_dir = args.output_dir or input_path.parent

    if not pdf_files:
        raise SystemExit(f"No PDF files found: {input_path}")

    for pdf_file in pdf_files:
        markdown_path = convert_pdf(pdf_file, output_dir)
        print(markdown_path)


if __name__ == "__main__":
    main()
