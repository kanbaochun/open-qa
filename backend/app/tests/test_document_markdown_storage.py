from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app.api import knowledge as knowledge_api
from app.models.knowledge import Document, KnowledgeBase
from app.schemas.knowledge import DocumentResponse
from app.services.doc_service import apply_document_parsed_result, clear_document_parsed_result
from app.services.document_parser.base import ParsedDocument


def _document(markdown: str | None = None) -> Document:
    return Document(
        id=7,
        knowledge_base_id=3,
        filename="示例.pdf",
        file_type="pdf",
        file_path="/tmp/example.pdf",
        status="completed",
        error_message=None,
        chunk_count=2,
        chunk_strategy="markdown_structure",
        chunk_config={},
        parsed_markdown=markdown,
        parse_engine="readable_pdf" if markdown else None,
        parse_model=None,
        parse_version="test-v1" if markdown else None,
        parse_metadata={"page_count": 2} if markdown else {},
        parsed_at=datetime.now(timezone.utc) if markdown else None,
        created_at=datetime.now(timezone.utc),
    )


def test_apply_and_clear_document_parsed_result():
    doc = _document()
    parsed = ParsedDocument(
        markdown="# 解析结果",
        pages=[],
        assets=[],
        parser="readable_pdf",
        parser_version="openqa-readable-pdf-1",
        model="",
        metadata={"page_count": 1},
    )

    apply_document_parsed_result(doc, parsed)

    assert doc.parsed_markdown == "# 解析结果"
    assert doc.parse_engine == "readable_pdf"
    assert doc.parse_model is None
    assert doc.parse_version == "openqa-readable-pdf-1"
    assert doc.parse_metadata == {"page_count": 1}
    assert doc.parsed_at is not None
    assert doc.has_parsed_markdown is True
    assert DocumentResponse.model_validate(doc).has_parsed_markdown is True

    clear_document_parsed_result(doc)

    assert doc.parsed_markdown is None
    assert doc.parse_metadata == {}
    assert doc.parsed_at is None
    assert doc.has_parsed_markdown is False


class _FakeSession:
    def __init__(self, doc: Document, visible: bool = True):
        self.doc = doc
        self.kb = KnowledgeBase(
            id=doc.knowledge_base_id,
            name="测试知识库",
            description="",
            collection_name="kb_test",
            chunk_strategy="markdown_structure",
            chunk_config={},
            visibility_mode="all" if visible else "custom",
            visible_user_ids=[] if visible else [999],
        )

    async def get(self, model, object_id):
        if model is Document and object_id == self.doc.id:
            return self.doc
        if model is KnowledgeBase and object_id == self.kb.id:
            return self.kb
        return None


class _SessionContext:
    def __init__(self, session: _FakeSession):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, traceback):
        return False


def _patch_session(monkeypatch, doc: Document, visible: bool = True):
    monkeypatch.setattr(
        knowledge_api,
        "async_session",
        lambda: _SessionContext(_FakeSession(doc, visible=visible)),
    )


async def test_markdown_preview_and_download_return_database_result(monkeypatch):
    doc = _document("# 完整 Markdown\n\n正文")
    _patch_session(monkeypatch, doc)
    user = {"id": 10, "is_super_admin": False}

    preview = await knowledge_api.get_document_parsed_markdown(doc.id, user)
    download = await knowledge_api.download_document_parsed_markdown(doc.id, user)

    assert preview.content == "# 完整 Markdown\n\n正文"
    assert preview.parse_engine == "readable_pdf"
    assert download.body.decode("utf-8") == preview.content
    assert download.media_type == "text/markdown; charset=utf-8"
    assert "-parsed.md" in download.headers["content-disposition"]
    assert download.headers["cache-control"] == "no-store"


async def test_markdown_preview_rejects_invisible_or_missing_result(monkeypatch):
    user = {"id": 10, "is_super_admin": False}
    hidden_doc = _document("# hidden")
    _patch_session(monkeypatch, hidden_doc, visible=False)
    with pytest.raises(HTTPException) as hidden_error:
        await knowledge_api.get_document_parsed_markdown(hidden_doc.id, user)
    assert hidden_error.value.status_code == 404

    empty_doc = _document()
    _patch_session(monkeypatch, empty_doc)
    with pytest.raises(HTTPException, match="Markdown 解析结果不存在"):
        await knowledge_api.get_document_parsed_markdown(empty_doc.id, user)
