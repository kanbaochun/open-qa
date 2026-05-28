"""Document ingestion, parsing, chunking, and deletion service."""

import logging
import os
import re
import uuid
from pathlib import Path

from markitdown import MarkItDown
from sqlalchemy import delete as sa_delete, select

from app.core.embedding import get_embeddings
from app.core.vector_store import VectorStore
from app.models.base import async_session
from app.models.knowledge import Document, DocumentChunk, KnowledgeBase
from app.schemas.knowledge import DocumentResponse

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt", ".markdown"}
DEFAULT_DOCUMENT_CHUNK_STRATEGY = "fixed_length"
DEFAULT_DOCUMENT_CHUNK_CONFIG = {"chunk_size": 500, "chunk_overlap": 50}

UPLOAD_DIR = Path(__file__).parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


def validate_file(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"不支持的文件类型: {ext}，仅支持 {', '.join(ALLOWED_EXTENSIONS)}"
        )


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
            return _chunk_fixed_length(text, {"chunk_size": chunk_size, "chunk_overlap": 0})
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
    return _chunk_fixed_length(text, {"chunk_size": chunk_size, "chunk_overlap": 0})


# ── 文档入库 ────────────────────────────────────────────

async def save_uploaded_document(file, kb_id: int) -> DocumentResponse:
    """Save uploaded file and create a document record without parsing."""
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise ValueError(f"知识库 {kb_id} 不存在")

    ext = Path(file.filename).suffix.lower()
    saved_name = f"{uuid.uuid4().hex}{ext}"
    save_path = str(UPLOAD_DIR / saved_name)

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    async with async_session() as session:
        doc = Document(
            knowledge_base_id=kb_id,
            filename=file.filename,
            file_type=ext.lstrip("."),
            file_path=save_path,
            status="uploaded",
            chunk_count=0,
            chunk_strategy=DEFAULT_DOCUMENT_CHUNK_STRATEGY,
            chunk_config=DEFAULT_DOCUMENT_CHUNK_CONFIG.copy(),
        )
        session.add(doc)
        await session.commit()
        await session.refresh(doc)
        return DocumentResponse.model_validate(doc)


async def mark_document_parsing(doc_id: int, kb_id: int) -> DocumentResponse | None:
    """Placeholder parse trigger: mark the document as parsing."""
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            return None
        doc.status = "parsing"
        await session.commit()
        await session.refresh(doc)
        return DocumentResponse.model_validate(doc)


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
        chunk_strategy = kb.chunk_strategy
        chunk_config = kb.chunk_config or {}
        collection_name = kb.collection_name

    # Save file to disk
    ext = Path(file.filename).suffix.lower()
    saved_name = f"{uuid.uuid4().hex}{ext}"
    save_path = str(UPLOAD_DIR / saved_name)

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    # Create document record
    async with async_session() as session:
        doc = Document(
            knowledge_base_id=kb_id,
            filename=file.filename,
            file_type=ext.lstrip("."),
            file_path=save_path,
            status="processing",
            chunk_strategy=chunk_strategy,
            chunk_config=chunk_config,
        )
        session.add(doc)
        await session.commit()
        await session.refresh(doc)
        doc_id = doc.id

    try:
        # Parse document to text
        md = MarkItDown()
        result = md.convert(save_path)
        text = result.text_content

        if not text.strip():
            async with async_session() as session:
                doc = await session.get(Document, doc_id)
                doc.status = "failed"
                await session.commit()
            raise ValueError("文档解析为空")

        # Chunk text
        chunks = chunk_text(text, strategy=chunk_strategy, config=chunk_config)

        if not chunks:
            async with async_session() as session:
                doc = await session.get(Document, doc_id)
                doc.status = "failed"
                await session.commit()
            raise ValueError("文档切片为空")

        # Save chunks to DB
        async with async_session() as session:
            for idx, chunk_content in enumerate(chunks):
                chunk = DocumentChunk(
                    document_id=doc_id,
                    chunk_index=idx,
                    content=chunk_content,
                )
                session.add(chunk)
            await session.commit()

        # Get embeddings and store to Milvus
        embeddings = get_embeddings(chunks)

        store = VectorStore()
        data = []
        for i, (emb, chunk) in enumerate(zip(embeddings, chunks)):
            data.append({
                "embeddings": emb,
                "fileId": str(doc_id),
                "fileName": file.filename,
                "chunkId": str(i),
                "chunk": chunk,
            })
        store.insert(data, collection_name=collection_name)

        # Update document status
        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            doc.status = "completed"
            doc.chunk_count = len(chunks)
            await session.commit()
            await session.refresh(doc)

            return DocumentResponse.model_validate(doc)

    except Exception:
        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                doc.status = "failed"
                await session.commit()
        raise


# ── 文档列表 ────────────────────────────────────────────

async def list_kb_documents(kb_id: int) -> list[DocumentResponse]:
    async with async_session() as session:
        result = await session.execute(
            select(Document)
            .where(Document.knowledge_base_id == kb_id)
            .order_by(Document.created_at.desc())
        )
        docs = result.scalars().all()
        return [DocumentResponse.model_validate(d) for d in docs]


# ── 文档删除 ────────────────────────────────────────────

async def delete_document(doc_id: int, kb_id: int | None = None) -> bool:
    """Delete a document, its chunks, and vector entries."""
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc:
            return False
        if kb_id is not None and doc.knowledge_base_id != kb_id:
            return False

        # Get collection name
        kb = await session.get(KnowledgeBase, doc.knowledge_base_id)
        collection_name = kb.collection_name if kb else None

        # Delete chunks
        await session.execute(
            sa_delete(DocumentChunk).where(DocumentChunk.document_id == doc_id)
        )

        # Delete vector entries
        if collection_name:
            try:
                store = VectorStore()
                store.delete_by_file_id(str(doc_id), collection_name=collection_name)
            except Exception:
                logger.exception("Failed to delete vectors for doc %s", doc_id)

        # Delete file from disk
        if doc.file_path and os.path.exists(doc.file_path):
            os.remove(doc.file_path)

        await session.delete(doc)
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
