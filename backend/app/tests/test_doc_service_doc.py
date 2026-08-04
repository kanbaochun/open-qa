from app.services import doc_service


def test_validate_file_accepts_legacy_doc():
    doc_service.validate_file("legacy-document.doc")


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

    markdown = await doc_service.parse_document_content(
        b"legacy-doc-content",
        "legacy-document.doc",
    )

    assert markdown == "# Converted document"
    assert calls == [
        ("convert", b"legacy-doc-content", "legacy-document.doc"),
        ("parse_pdf", b"%PDF-converted", "legacy-document.pdf"),
    ]
