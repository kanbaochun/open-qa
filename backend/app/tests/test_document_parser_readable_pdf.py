from io import BytesIO

from PIL import Image
import pytest
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.services.document_parser.base import ParsedDocument
from app.services.document_parser.errors import ReadablePdfError, UnreadablePdfError
from app.services.document_parser.readable_pdf.parser import ReadablePdfParser
from app.services.document_parser.registry import ParserRegistry
from app.services.doc_service import parse_document


def _text_pdf_bytes() -> bytes:
    output = BytesIO()
    document = canvas.Canvas(output, pagesize=(400, 600))
    document.setTitle("Readable PDF")
    for page_number in range(1, 3):
        document.setFont("Helvetica", 9)
        document.drawString(40, 575, "Repeated document header")
        document.setFont("Helvetica-Bold", 18)
        document.drawString(40, 530, f"Section {page_number}")
        document.setFont("Helvetica", 11)
        document.drawString(40, 500, "This is a readable native PDF text layer for local parsing.")
        document.drawString(40, 480, "- First list item")
        document.setFont("Helvetica", 9)
        document.drawCentredString(200, 20, str(page_number))
        document.showPage()
    document.save()
    return output.getvalue()


def _image_only_pdf_bytes() -> bytes:
    output = BytesIO()
    document = canvas.Canvas(output, pagesize=(400, 600))
    document.rect(40, 80, 320, 440, fill=1)
    document.showPage()
    document.save()
    return output.getvalue()


def _readable_pdf_with_image_bytes() -> bytes:
    image_buffer = BytesIO()
    Image.new("RGB", (80, 50), (90, 160, 220)).save(image_buffer, format="PNG")
    image_buffer.seek(0)
    output = BytesIO()
    document = canvas.Canvas(output, pagesize=(400, 600))
    document.drawString(40, 540, "This native PDF contains enough readable text and one embedded image.")
    document.drawImage(ImageReader(image_buffer), 40, 400, width=160, height=100)
    document.showPage()
    document.save()
    return output.getvalue()


def _readable_pdf_with_table_bytes() -> bytes:
    output = BytesIO()
    document = canvas.Canvas(output, pagesize=(400, 600))
    document.drawString(40, 540, "Readable text before a regular native PDF table.")
    left, bottom, cell_width, cell_height = 40, 400, 100, 35
    for column in range(3):
        x = left + column * cell_width
        document.line(x, bottom, x, bottom + 2 * cell_height)
    for row in range(3):
        y = bottom + row * cell_height
        document.line(left, y, left + 2 * cell_width, y)
    for row, values in enumerate((("Name", "Value"), ("Alpha", "42"))):
        y = bottom + (1 - row) * cell_height + 12
        document.drawString(left + 8, y, values[0])
        document.drawString(left + cell_width + 8, y, values[1])
    document.showPage()
    document.save()
    return output.getvalue()


def _readable_pdf_with_watermarks_bytes() -> bytes:
    output = BytesIO()
    document = canvas.Canvas(output, pagesize=(400, 600))
    for page_number in range(1, 4):
        document.saveState()
        if hasattr(document, "setFillAlpha"):
            document.setFillAlpha(0.1)
        document.setFont("Helvetica-Bold", 42)
        document.translate(200, 300)
        document.rotate(45)
        document.drawCentredString(0, 0, "CONFIDENTIAL")
        document.restoreState()

        document._code.append("/Artifact BMC")
        document.setFont("Helvetica-Bold", 30)
        document.drawCentredString(200, 380, "REMOVE-ME")
        document._code.append("EMC")

        document.setFont("Helvetica", 11)
        document.drawString(40, 520, "CONFIDENTIAL is a legitimate body term.")
        document.drawString(40, 495, f"Readable page {page_number} content must remain after filtering.")
        document.showPage()
    document.save()
    return output.getvalue()


async def test_readable_pdf_parser_returns_unified_structure_without_models():
    parser = ReadablePdfParser(extract_images=False)

    parsed = await parser.parse(_text_pdf_bytes(), "readable.pdf")

    assert parsed.parser == "readable_pdf"
    assert parsed.model == ""
    assert parsed.metadata["pipeline_used"] is False
    assert parsed.metadata["vlm_used"] is False
    assert parsed.metadata["page_count"] == 2
    assert len(parsed.pages) == 2
    assert "# Readable PDF" in parsed.markdown
    assert "This is a readable native PDF text layer" in parsed.markdown
    assert "Repeated document header" not in parsed.markdown
    assert "## 第 1 页" not in parsed.markdown
    assert "## 第 2 页" not in parsed.markdown
    assert any(block.type == "header" for block in parsed.pages[0].blocks)
    assert any(block.type == "page_number" for block in parsed.pages[0].blocks)


async def test_readable_pdf_parser_rejects_image_only_scan():
    parser = ReadablePdfParser(extract_images=False)

    with pytest.raises(UnreadablePdfError, match="mineru_vlm"):
        await parser.parse(_image_only_pdf_bytes(), "scan.pdf")


async def test_registry_can_switch_directly_to_readable_pdf():
    legacy_calls = []

    async def legacy(content: bytes, filename: str) -> str:
        legacy_calls.append(filename)
        return "legacy"

    parsed = await ParserRegistry().parse(
        _text_pdf_bytes(),
        "readable.pdf",
        legacy_parser=legacy,
        engine="readable_pdf",
    )

    assert parsed.parser == "readable_pdf"
    assert legacy_calls == []


async def test_registry_routes_scanned_pdf_to_qwen_vlm(monkeypatch):
    calls = []

    class ScanParser:
        async def parse(self, content: bytes, filename: str):
            calls.append(("readable_pdf", filename))
            raise UnreadablePdfError("no text layer")

    class QwenVlmParser:
        async def parse(self, content: bytes, filename: str):
            calls.append(("mineru_vlm", filename))
            return ParsedDocument(
                markdown="scan markdown",
                pages=[],
                assets=[],
                parser="mineru_vlm",
                parser_version="test",
                model="qwen3.6-flash",
            )

    async def legacy(content: bytes, filename: str) -> str:
        calls.append(("legacy", filename))
        return "legacy"

    monkeypatch.setattr("app.services.document_parser.registry.settings.DOCUMENT_READABLE_PDF_FALLBACK", "mineru_vlm")
    parsed = await ParserRegistry(
        mineru_factory=QwenVlmParser,
        readable_pdf_factory=ScanParser,
    ).parse(b"scan", "scan.pdf", legacy_parser=legacy, engine="readable_pdf")

    assert parsed.parser == "mineru_vlm"
    assert parsed.model == "qwen3.6-flash"
    assert parsed.metadata["initial_engine"] == "readable_pdf"
    assert parsed.metadata["routed_engine"] == "mineru_vlm"
    assert parsed.metadata["routing_reason"] == "UnreadablePdfError"
    assert calls == [("readable_pdf", "scan.pdf"), ("mineru_vlm", "scan.pdf")]


async def test_registry_does_not_route_readable_parser_faults_to_vlm(monkeypatch):
    class BrokenParser:
        async def parse(self, content: bytes, filename: str):
            raise ReadablePdfError("parser bug")

    class MustNotRunVlm:
        async def parse(self, content: bytes, filename: str):
            raise AssertionError("VLM must not run")

    async def legacy(content: bytes, filename: str) -> str:
        return "legacy"

    monkeypatch.setattr("app.services.document_parser.registry.settings.DOCUMENT_READABLE_PDF_FALLBACK", "mineru_vlm")
    with pytest.raises(ReadablePdfError, match="parser bug"):
        await ParserRegistry(
            mineru_factory=MustNotRunVlm,
            readable_pdf_factory=BrokenParser,
        ).parse(b"pdf", "broken.pdf", legacy_parser=legacy, engine="readable_pdf")


async def test_doc_service_uses_readable_pdf_engine_without_changing_ingestion_contract():
    parsed = await parse_document(_text_pdf_bytes(), "readable.pdf", engine="readable_pdf")

    assert parsed.parser == "readable_pdf"
    assert parsed.markdown.startswith("# Readable PDF")


async def test_readable_pdf_engine_leaves_non_pdf_on_legacy_path():
    async def legacy(content: bytes, filename: str) -> str:
        return content.decode()

    parsed = await ParserRegistry().parse(
        b"# unchanged",
        "sample.md",
        legacy_parser=legacy,
        engine="readable_pdf",
    )

    assert parsed.parser == "legacy"
    assert parsed.markdown == "# unchanged"


async def test_readable_pdf_parser_crops_and_uploads_embedded_images():
    uploads = []

    def fake_upload(content, extension, content_type, *, folder, filename, compact_name):
        uploads.append((content, extension, content_type, folder, filename, compact_name))
        return f"https://files.test/{folder}/{filename}"

    parser = ReadablePdfParser(asset_uploader=fake_upload)
    parsed = await parser.parse(_readable_pdf_with_image_bytes(), "with-image.pdf")

    assert len(uploads) == 1
    assert len(parsed.assets) == 1
    assert parsed.assets[0].block_type == "image"
    assert "![图片](https://files.test/" in parsed.markdown
    assert "第 1 页" not in parsed.markdown


async def test_readable_pdf_parser_extracts_regular_tables_without_duplicate_cell_text():
    parser = ReadablePdfParser(extract_images=False)

    parsed = await parser.parse(_readable_pdf_with_table_bytes(), "table.pdf")

    assert "<table>" in parsed.markdown
    assert "<td>Name</td><td>Value</td>" in parsed.markdown
    assert parsed.markdown.count("Alpha") == 1
    assert any(block.type == "table" for block in parsed.pages[0].blocks)


async def test_readable_pdf_parser_filters_artifact_and_repeated_watermarks_only():
    parser = ReadablePdfParser(extract_images=False)

    parsed = await parser.parse(_readable_pdf_with_watermarks_bytes(), "watermarked.pdf")

    assert parsed.markdown.count("CONFIDENTIAL") == 3
    assert "REMOVE-ME" not in parsed.markdown
    assert "Readable page 3 content must remain" in parsed.markdown
    assert parsed.metadata["watermark_filter"]["artifact_char_count"] > 0
    assert parsed.metadata["watermark_filter"]["repeated_char_count"] > 0
    assert parsed.metadata["watermark_filter"]["affected_page_count"] == 3
