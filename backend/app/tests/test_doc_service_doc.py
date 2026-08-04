import pytest

from app.services import doc_service
from app.services.document_parser.base import ParsedDocument


def test_validate_file_accepts_legacy_doc():
    doc_service.validate_file("legacy-document.doc")


@pytest.mark.parametrize("extension", ["doc", "docx", "docm", "ppt", "pptx", "pptm"])
def test_validate_file_accepts_office_pdf_formats(extension):
    doc_service.validate_file(f"office-document.{extension}")


def test_convert_document_to_pdf_routes_doc_through_libreoffice(monkeypatch):
    calls: list[tuple[bytes, str]] = []

    def fake_convert(content: bytes, filename: str) -> tuple[bytes, str]:
        calls.append((content, filename))
        return b"%PDF-converted", "legacy-document.pdf"

    monkeypatch.setattr(doc_service, "convert_office_to_pdf_bytes", fake_convert)

    result = doc_service.convert_document_to_pdf_bytes(
        b"legacy-doc-content",
        "legacy-document.doc",
    )

    assert result == (b"%PDF-converted", "legacy-document.pdf")
    assert calls == [(b"legacy-doc-content", "legacy-document.doc")]


async def test_parse_doc_converts_to_pdf_then_uses_pdf_pipeline(monkeypatch):
    calls: list[tuple[str, bytes, str]] = []

    def fake_convert(content: bytes, filename: str) -> tuple[bytes, str]:
        calls.append(("convert", content, filename))
        return b"%PDF-converted", "legacy-document.pdf"

    async def fake_parse_pdf(content: bytes, filename: str) -> str:
        calls.append(("parse_pdf", content, filename))
        return "# Converted document"

    monkeypatch.setattr(doc_service, "convert_document_to_pdf_bytes", fake_convert)
    monkeypatch.setattr(doc_service, "parse_pdf_content", fake_parse_pdf)
    monkeypatch.setattr(doc_service.settings, "DOCUMENT_OFFICE_PARSE_MODE", "legacy")

    markdown = await doc_service.parse_document_content(
        b"legacy-doc-content",
        "legacy-document.doc",
    )

    assert markdown == "# Converted document"
    assert calls == [
        ("convert", b"legacy-doc-content", "legacy-document.doc"),
        ("parse_pdf", b"%PDF-converted", "legacy-document.pdf"),
    ]


@pytest.mark.parametrize("extension", ["doc", "docx", "docm", "ppt", "pptx", "pptm"])
async def test_office_pdf_mode_converts_then_uses_selected_pdf_parser(monkeypatch, extension):
    calls = []

    def fake_convert(content: bytes, filename: str) -> tuple[bytes, str]:
        calls.append(("convert", content, filename))
        return b"%PDF-converted", "office-document.pdf"

    class FakeRegistry:
        async def parse(self, content, filename, *, legacy_parser, engine):
            calls.append(("parse", content, filename, engine))
            return ParsedDocument(
                markdown="# Converted Office",
                pages=[],
                assets=[],
                parser="readable_pdf",
                parser_version="test",
                model="",
            )

    monkeypatch.setattr(doc_service.settings, "DOCUMENT_OFFICE_PARSE_MODE", "pdf")
    monkeypatch.setattr(doc_service, "convert_document_to_pdf_bytes", fake_convert)
    monkeypatch.setattr(doc_service, "ParserRegistry", FakeRegistry)

    parsed = await doc_service.parse_document(
        b"office-content",
        f"office-document.{extension}",
        engine="readable_pdf",
    )

    assert calls == [
        ("convert", b"office-content", f"office-document.{extension}"),
        ("parse", b"%PDF-converted", "office-document.pdf", "readable_pdf"),
    ]
    assert parsed.metadata["office_parse_mode"] == "pdf"
    assert parsed.metadata["office_source_extension"] == f".{extension}"
    assert parsed.metadata["office_converted_filename"] == "office-document.pdf"


async def test_office_legacy_mode_keeps_original_parser_input(monkeypatch):
    calls = []

    def must_not_convert(content: bytes, filename: str) -> tuple[bytes, str]:
        raise AssertionError("legacy mode must not pre-convert Office files")

    class FakeRegistry:
        async def parse(self, content, filename, *, legacy_parser, engine):
            calls.append((content, filename, engine))
            return ParsedDocument(
                markdown="# Native DOCX",
                pages=[],
                assets=[],
                parser="legacy",
                parser_version="existing",
                model="",
            )

    monkeypatch.setattr(doc_service.settings, "DOCUMENT_OFFICE_PARSE_MODE", "legacy")
    monkeypatch.setattr(doc_service, "convert_document_to_pdf_bytes", must_not_convert)
    monkeypatch.setattr(doc_service, "ParserRegistry", FakeRegistry)

    parsed = await doc_service.parse_document(b"docx-content", "document.docx")

    assert calls == [(b"docx-content", "document.docx", "readable_pdf")]
    assert parsed.parser == "legacy"
    assert "office_parse_mode" not in parsed.metadata
