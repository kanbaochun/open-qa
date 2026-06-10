import logging
import mimetypes
import os
import asyncio
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse, Response
from sqlalchemy import func, select

from app.core.security import get_current_user, require_admin
from app.core.minio_storage import download_object_bytes, object_name_from_public_url
from app.models.base import async_session
from app.models.knowledge import Document, DocumentChunk, KnowledgeBase
from app.schemas.knowledge import (
    ChunkConfigUpdate,
    ChunkListResponse,
    ChunkResponse,
    ChunkSearchRequest,
    ChunkSearchResponse,
    DocumentBatchParseRequest,
    DocumentBatchParseResponse,
    DocumentListResponse,
    DocumentResponse,
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
)
from app.services.doc_service import (
    DEFAULT_DOCUMENT_CHUNK_CONFIG,
    DEFAULT_DOCUMENT_CHUNK_STRATEGY,
    delete_document,
    delete_knowledge_base_documents,
    get_chunk_by_document_and_index,
    get_chunks_by_document_and_indices,
    list_kb_documents,
    save_uploaded_document,
    search_chunks_by_bm25,
    search_chunks_by_embedding,
    start_document_parse,
    update_document_chunk_config,
    validate_file,
    decode_text_content,
    is_direct_text_file,
)
from app.services.parse_queue import enqueue_document_parse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def get_preview_media_type(filename: str) -> str:
    media_type, _ = mimetypes.guess_type(filename)
    return media_type or "application/octet-stream"


def get_text_preview_media_type(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    if ext in {".md", ".markdown"}:
        return "text/markdown; charset=utf-8"
    return "text/plain; charset=utf-8"


@router.get("/images/preview")
async def preview_minio_image(
    url: str = Query(...),
    user: dict = Depends(get_current_user),
):
    object_name = object_name_from_public_url(url)
    if not object_name:
        raise HTTPException(status_code=400, detail="图片地址不属于当前知识库资源")

    try:
        content = await asyncio.wait_for(
            asyncio.to_thread(download_object_bytes, object_name),
            timeout=10,
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="图片服务响应超时") from exc
    except Exception as exc:
        logger.exception("Image preview failed")
        raise HTTPException(status_code=404, detail="图片未找到") from exc

    return Response(
        content=content,
        media_type=get_preview_media_type(object_name),
        headers={"Cache-Control": "private, max-age=300"},
    )


# ── 知识库 CRUD ────────────────────────────────────────

@router.post("/bases", response_model=KnowledgeBaseResponse)
async def create_knowledge_base(
    body: KnowledgeBaseCreate, user: dict = Depends(require_admin)
):
    async with async_session() as session:
        # Check for duplicate name
        existing = await session.execute(
            select(KnowledgeBase).where(KnowledgeBase.name == body.name)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="知识库名称已存在")

        kb = KnowledgeBase(
            name=body.name,
            description=body.description,
            collection_name=f"kb_{uuid.uuid4().hex[:12]}",
            chunk_strategy=DEFAULT_DOCUMENT_CHUNK_STRATEGY,
            chunk_config=DEFAULT_DOCUMENT_CHUNK_CONFIG.copy(),
        )
        session.add(kb)
        await session.commit()
        await session.refresh(kb)

        return KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            collection_name=kb.collection_name,
            chunk_strategy=kb.chunk_strategy,
            chunk_config=kb.chunk_config,
            created_at=kb.created_at,
            updated_at=kb.updated_at,
            document_count=0,
        )


@router.get("/bases", response_model=list[KnowledgeBaseResponse])
async def list_knowledge_bases(user: dict = Depends(get_current_user)):
    async with async_session() as session:
        doc_counts = (
            select(
                Document.knowledge_base_id.label("knowledge_base_id"),
                func.count(Document.id).label("doc_count"),
            )
            .group_by(Document.knowledge_base_id)
            .subquery()
        )
        result = await session.execute(
            select(
                KnowledgeBase,
                func.coalesce(doc_counts.c.doc_count, 0).label("doc_count"),
            )
            .outerjoin(doc_counts, doc_counts.c.knowledge_base_id == KnowledgeBase.id)
            .order_by(KnowledgeBase.created_at.desc())
        )
        rows = result.all()
        return [
            KnowledgeBaseResponse(
                id=kb.id,
                name=kb.name,
                description=kb.description,
                collection_name=kb.collection_name,
                chunk_strategy=kb.chunk_strategy,
                chunk_config=kb.chunk_config or {},
                created_at=kb.created_at,
                updated_at=kb.updated_at,
                document_count=doc_count,
            )
            for kb, doc_count in rows
        ]


@router.get("/bases/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(kb_id: int, user: dict = Depends(get_current_user)):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

        doc_count_result = await session.execute(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb_id)
        )
        doc_count = doc_count_result.scalar() or 0

        return KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            collection_name=kb.collection_name,
            chunk_strategy=kb.chunk_strategy,
            chunk_config=kb.chunk_config or {},
            created_at=kb.created_at,
            updated_at=kb.updated_at,
            document_count=doc_count,
        )


@router.put("/bases/{kb_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    kb_id: int,
    body: KnowledgeBaseUpdate,
    user: dict = Depends(require_admin),
):
    new_name = body.name.strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="知识库名称不能为空")

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

        existing = await session.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.name == new_name,
                KnowledgeBase.id != kb_id,
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="知识库名称已存在")

        kb.name = new_name
        kb.updated_at = func.now()
        await session.commit()
        await session.refresh(kb)

        doc_count_result = await session.execute(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb_id)
        )
        doc_count = doc_count_result.scalar() or 0

        return KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            collection_name=kb.collection_name,
            chunk_strategy=kb.chunk_strategy,
            chunk_config=kb.chunk_config or {},
            created_at=kb.created_at,
            updated_at=kb.updated_at,
            document_count=doc_count,
        )


@router.delete("/bases/{kb_id}")
async def delete_knowledge_base(kb_id: int, user: dict = Depends(require_admin)):
    deleted = await delete_knowledge_base_documents(kb_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return {"detail": "deleted"}


@router.put("/bases/{kb_id}/chunk-config", response_model=KnowledgeBaseResponse)
async def update_chunk_config(
    kb_id: int,
    body: ChunkConfigUpdate,
    user: dict = Depends(require_admin),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

        kb.chunk_strategy = body.chunk_strategy
        kb.chunk_config = body.chunk_config
        kb.updated_at = func.now()
        await session.commit()
        await session.refresh(kb)

        doc_count_result = await session.execute(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb_id)
        )
        doc_count = doc_count_result.scalar() or 0

        return KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            collection_name=kb.collection_name,
            chunk_strategy=kb.chunk_strategy,
            chunk_config=kb.chunk_config or {},
            created_at=kb.created_at,
            updated_at=kb.updated_at,
            document_count=doc_count,
        )


# ── 文档管理 ────────────────────────────────────────────

@router.post("/bases/{kb_id}/documents", response_model=DocumentResponse)
async def upload_document(
    kb_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_admin),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    try:
        validate_file(file.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        doc = await save_uploaded_document(file, kb_id)
        return doc
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Document upload failed")
        raise HTTPException(status_code=500, detail=f"Upload failed: {e}")


@router.get("/bases/{kb_id}/documents", response_model=DocumentListResponse)
async def get_kb_documents(
    kb_id: int,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    keyword: Annotated[str, Query(max_length=200)] = "",
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    docs, total, status_counts = await list_kb_documents(
        kb_id,
        page=page,
        page_size=page_size,
        keyword=keyword,
    )
    return DocumentListResponse(
        documents=docs,
        total=total,
        page=page,
        page_size=page_size,
        status_counts=status_counts,
    )


@router.post(
    "/bases/{kb_id}/documents/{doc_id}/parse",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def parse_kb_document(
    kb_id: int,
    doc_id: int,
    user: dict = Depends(require_admin),
):
    try:
        doc = await start_document_parse(doc_id, kb_id)
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")
        await enqueue_document_parse(doc_id, kb_id)
        return doc
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Document parse failed")
        raise HTTPException(status_code=500, detail=f"Parse failed: {e}")


@router.post(
    "/bases/{kb_id}/documents/parse-batch",
    response_model=DocumentBatchParseResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def parse_kb_documents_batch(
    kb_id: int,
    body: DocumentBatchParseRequest,
    user: dict = Depends(require_admin),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

        query = select(Document.id).where(Document.knowledge_base_id == kb_id)
        if body.document_ids:
            query = query.where(Document.id.in_(list(dict.fromkeys(body.document_ids))))
        else:
            query = query.where(Document.status.in_(["uploaded", "failed"]))
        result = await session.execute(query.order_by(Document.created_at.asc()))
        doc_ids = list(result.scalars().all())

    docs: list[DocumentResponse] = []
    queued = 0
    for doc_id in doc_ids:
        doc = await start_document_parse(doc_id, kb_id)
        if not doc:
            continue
        docs.append(doc)
        if doc.status in {"queued", "parsing", "chunking"}:
            await enqueue_document_parse(doc.id, kb_id)
            queued += 1

    return DocumentBatchParseResponse(
        documents=docs,
        total=len(docs),
        queued=queued,
    )


@router.put(
    "/bases/{kb_id}/documents/{doc_id}/chunk-config",
    response_model=DocumentResponse,
)
async def update_document_config(
    kb_id: int,
    doc_id: int,
    body: ChunkConfigUpdate,
    user: dict = Depends(require_admin),
):
    doc = await update_document_chunk_config(
        doc_id,
        kb_id,
        body.chunk_strategy,
        body.chunk_config,
    )
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc


@router.delete("/bases/{kb_id}/documents/{doc_id}")
async def delete_kb_document(
    kb_id: int, doc_id: int, user: dict = Depends(require_admin)
):
    try:
        deleted = await delete_document(doc_id, kb_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="文档不存在")
    except Exception as e:
        logger.exception("Document deletion failed")
        raise HTTPException(status_code=500, detail=str(e))
    return {"detail": "deleted"}


@router.get("/bases/{kb_id}/documents/{doc_id}/preview")
async def preview_document(
    kb_id: int, doc_id: int, user: dict = Depends(get_current_user)
):
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=404, detail="文档不存在")

    if is_direct_text_file(doc.filename):
        if doc.minio_object_name:
            content = await asyncio.to_thread(download_object_bytes, doc.minio_object_name)
        else:
            if not os.path.exists(doc.file_path):
                raise HTTPException(status_code=404, detail="文件未找到")
            content = await asyncio.to_thread(Path(doc.file_path).read_bytes)
        return PlainTextResponse(
            decode_text_content(content),
            media_type=get_text_preview_media_type(doc.filename),
        )

    if doc.minio_url:
        return RedirectResponse(url=doc.minio_url)

    if not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="文件未找到")

    return FileResponse(
        doc.file_path,
        filename=doc.filename,
        media_type=get_preview_media_type(doc.filename),
        content_disposition_type="inline",
    )


@router.get("/bases/{kb_id}/documents/{doc_id}/download")
async def download_document(
    kb_id: int, doc_id: int, user: dict = Depends(get_current_user)
):
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=404, detail="文档不存在")

    if not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="文件未找到")

    return FileResponse(
        doc.file_path,
        filename=doc.filename,
        media_type="application/octet-stream",
    )


# ── 切片详情 ────────────────────────────────────────────

@router.get("/documents/{doc_id}/chunks", response_model=ChunkListResponse)
async def get_document_chunks(
    doc_id: int, user: dict = Depends(get_current_user)
):
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")

        result = await session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == doc_id)
            .order_by(DocumentChunk.chunk_index.asc())
        )
        chunks = result.scalars().all()

        return ChunkListResponse(
            chunks=[ChunkResponse.model_validate(c) for c in chunks],
            total=len(chunks),
        )


@router.post(
    "/bases/{kb_id}/chunks/search/bm25",
    response_model=ChunkSearchResponse,
)
async def search_chunks_bm25(
    kb_id: int,
    body: ChunkSearchRequest,
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    results = await search_chunks_by_bm25(kb_id, body.query, body.top_k)
    return ChunkSearchResponse(results=results, total=len(results))


@router.post(
    "/bases/{kb_id}/chunks/search/vector",
    response_model=ChunkSearchResponse,
)
async def search_chunks_vector(
    kb_id: int,
    body: ChunkSearchRequest,
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    results = await search_chunks_by_embedding(kb_id, body.query, body.top_k)
    return ChunkSearchResponse(results=results, total=len(results))


@router.get(
    "/bases/{kb_id}/documents/{document_id}/chunks",
    response_model=ChunkListResponse,
)
async def get_document_chunks_by_indices(
    kb_id: int,
    document_id: int,
    chunk_index: Annotated[list[int], Query(min_length=1)],
    user: dict = Depends(get_current_user),
):
    chunks = await get_chunks_by_document_and_indices(
        kb_id,
        document_id,
        chunk_index,
    )
    if not chunks:
        raise HTTPException(status_code=404, detail="切片不存在")
    return ChunkListResponse(
        chunks=[ChunkResponse.model_validate(chunk) for chunk in chunks],
        total=len(chunks),
    )


@router.get(
    "/bases/{kb_id}/documents/{document_id}/chunks/{chunk_index}",
    response_model=ChunkResponse,
)
async def get_document_chunk_by_index(
    kb_id: int,
    document_id: int,
    chunk_index: int,
    user: dict = Depends(get_current_user),
):
    chunk = await get_chunk_by_document_and_index(kb_id, document_id, chunk_index)
    if not chunk:
        raise HTTPException(status_code=404, detail="切片不存在")
    return ChunkResponse.model_validate(chunk)


@router.get("/health")
async def knowledge_health(user: dict = Depends(get_current_user)):
    async with async_session() as session:
        result = await session.execute(select(func.count(KnowledgeBase.id)))
        kb_count = result.scalar() or 0
        doc_result = await session.execute(select(func.count(Document.id)))
        doc_count = doc_result.scalar() or 0
    return {"status": "ok", "knowledge_base_count": kb_count, "document_count": doc_count}
