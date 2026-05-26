import logging
import tempfile
from pathlib import Path

import aiofiles
from fastapi import UploadFile

from app.core.embedding import get_embeddings
from app.core.vector_store import VectorStore
from app.models import Document
from app.models.base import async_session
from app.schemas.knowledge import DocumentResponse

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


def validate_file(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {ext}. Allowed: {ALLOWED_EXTENSIONS}")
    return ext


async def parse_file(file: UploadFile) -> tuple[str, str]:
    ext = Path(file.filename).suffix.lower()  # type: ignore[union-attr]

    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        content = await file.read()
        if len(content) > MAX_FILE_SIZE:
            raise ValueError(f"File too large (max {MAX_FILE_SIZE // 1024 // 1024}MB)")
        tmp.write(content)
        tmp_path = tmp.name

    try:
        if ext == ".pdf":
            from PyPDF2 import PdfReader

            reader = PdfReader(tmp_path)
            text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
        elif ext == ".docx":
            from docx import Document as DocxDocument

            doc = DocxDocument(tmp_path)
            text = "\n".join(p.text for p in doc.paragraphs if p.text)
        elif ext in (".md", ".txt"):
            async with aiofiles.open(tmp_path, encoding="utf-8") as f:
                text = await f.read()
        else:
            raise ValueError(f"Unsupported file type: {ext}")
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    return text, ext


def split_text(
    text: str, chunk_size: int = 500, chunk_overlap: int = 50
) -> list[str]:
    paragraphs = text.split("\n\n")
    chunks: list[str] = []

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(para) <= chunk_size:
            chunks.append(para)
        else:
            sentences = para.replace("\n", " ").split("。")
            current = ""
            for sentence in sentences:
                sentence = sentence.strip() + "。"
                if len(current) + len(sentence) <= chunk_size:
                    current += sentence
                else:
                    if current:
                        chunks.append(current.strip())
                    current = sentence if len(sentence) <= chunk_size else sentence[:chunk_size]
            if current.strip():
                chunks.append(current.strip())

    overlapped: list[str] = []
    for i, chunk in enumerate(chunks):
        if i > 0:
            prev = chunks[i - 1]
            overlap_text = prev[-chunk_overlap:] if len(prev) > chunk_overlap else prev
            chunk = overlap_text + chunk
        overlapped.append(chunk)

    return overlapped


async def ingest_document(file: UploadFile) -> DocumentResponse:
    text, ext = await parse_file(file)

    async with async_session() as session:
        doc = Document(
            filename=file.filename,  # type: ignore[arg-type]
            file_type=ext.lstrip("."),
            status="parsing",
        )
        session.add(doc)
        await session.commit()
        await session.refresh(doc)
        doc_id = doc.id

    try:
        chunks = split_text(text)
        if not chunks:
            raise ValueError("No text content extracted from file")

        embeddings = await get_embeddings(chunks)
        store = VectorStore()
        store.ensure_collection()
        store.insert(chunks, embeddings, doc_id)

        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                doc.status = "ready"
                doc.chunk_count = len(chunks)
                await session.commit()
                return DocumentResponse(
                    id=doc.id,
                    filename=doc.filename,
                    file_type=doc.file_type,
                    status=doc.status,
                    chunk_count=doc.chunk_count,
                    created_at=doc.created_at,
                )
    except Exception:
        async with async_session() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                doc.status = "error"
                await session.commit()
        raise


async def list_documents() -> list[DocumentResponse]:
    from sqlalchemy import desc, select

    async with async_session() as session:
        result = await session.execute(
            select(Document).order_by(desc(Document.created_at))
        )
        docs = result.scalars().all()
        return [
            DocumentResponse(
                id=d.id,
                filename=d.filename,
                file_type=d.file_type,
                status=d.status,
                chunk_count=d.chunk_count,
                created_at=d.created_at,
            )
            for d in docs
        ]


async def delete_document(doc_id: int) -> bool:
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if doc is None:
            return False
        await session.delete(doc)
        await session.commit()

    store = VectorStore()
    store.delete_by_doc(doc_id)
    return True