from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.core.security import require_admin
from app.services.annotation_service import (
    extract_manual_annotations,
    list_annotation_tasks,
    list_annotations,
    run_auto_annotation,
    upsert_annotation,
)

router = APIRouter(prefix="/api/annotations", tags=["annotations"])


class AnnotationUpdatePayload(BaseModel):
    status: str
    correct_answer: str = ""
    recommended_answer: str = ""
    note: str = ""


@router.get("/tasks/{mode}")
async def get_annotation_tasks(
    mode: str,
    user: dict = Depends(require_admin),
):
    return await list_annotation_tasks(mode)


@router.get("/{mode}")
async def get_annotations(
    mode: str,
    task_id: str = Query(...),
    status: str = Query(default=""),
    keyword: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(require_admin),
):
    return await list_annotations(
        mode=mode,
        task_id=task_id,
        status=status,
        keyword=keyword,
        limit=limit,
        offset=offset,
    )


@router.post("/auto/run")
async def run_auto(user: dict = Depends(require_admin)):
    return await run_auto_annotation()


@router.post("/manual/extract")
async def extract_manual(
    limit: int = Query(default=20, ge=1, le=200),
    user: dict = Depends(require_admin),
):
    return await extract_manual_annotations(limit=limit)


@router.put("/{annotation_id}")
async def update_annotation(
    annotation_id: int,
    payload: AnnotationUpdatePayload,
    user: dict = Depends(require_admin),
):
    return await upsert_annotation({
        "id": annotation_id,
        "status": payload.status,
        "correct_answer": payload.correct_answer,
        "recommended_answer": payload.recommended_answer,
        "note": payload.note,
        "annotated_by": user.get("username", "admin"),
    })
