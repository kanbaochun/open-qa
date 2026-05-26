import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.core.security import get_current_user
from app.schemas.knowledge import DocumentListResponse
from app.services.doc_service import (
    delete_document,
    ingest_document,
    list_documents,
    validate_file,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


@router.post("/documents")
async def upload_document(
    file: UploadFile = File(...), user: dict = Depends(get_current_user)
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    try:
        validate_file(file.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        doc = await ingest_document(file)
        return doc
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Document ingestion failed")
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {e}")


@router.get("/documents", response_model=DocumentListResponse)
async def get_documents(user: dict = Depends(get_current_user)):
    docs = await list_documents()
    return DocumentListResponse(documents=docs, total=len(docs))


@router.get("/documents/{doc_id}")
async def get_document(doc_id: int, user: dict = Depends(get_current_user)):
    docs = await list_documents()
    for doc in docs:
        if doc.id == doc_id:
            return doc
    raise HTTPException(status_code=404, detail="Document not found")


@router.delete("/documents/{doc_id}")
async def remove_document(
    doc_id: int, user: dict = Depends(get_current_user)
):
    try:
        deleted = await delete_document(doc_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Document not found")
    except Exception as e:
        logger.exception("Document deletion failed")
        raise HTTPException(status_code=500, detail=str(e))
    return {"detail": "deleted"}


@router.get("/health")
async def knowledge_health(user: dict = Depends(get_current_user)):
    docs = await list_documents()
    return {"status": "ok", "document_count": len(docs)}