from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.core.security import require_any_permission, require_permission
from app.services.annotation_service import (
    extract_manual_annotations,
    get_auto_annotation_setting,
    list_annotation_tasks,
    list_annotations,
    run_auto_annotation,
    start_auto_annotation,
    stop_auto_annotation,
    update_auto_annotation_setting,
    upsert_annotation,
)

router = APIRouter(prefix="/api/annotations", tags=["annotations"])


class AnnotationUpdatePayload(BaseModel):
    status: str
    correct_answer: str = ""
    recommended_answer: str = ""
    note: str = ""


class AutoAnnotationSettingPayload(BaseModel):
    schedule_time: str = "02:00"
    limit: int = 200
    recent_hours: int = 24
    robot_id: str = ""
    user_type: str = ""
    model_mode: str = "system"
    model_name: str = ""
    api_base_url: str = ""
    api_key: str = ""
    prompt: str = ""


@router.get("/auto/setting")
async def get_auto_setting(user: dict = Depends(require_permission("annotation:auto"))):
    return await get_auto_annotation_setting()


@router.put("/auto/setting")
async def update_auto_setting(
    payload: AutoAnnotationSettingPayload,
    user: dict = Depends(require_permission("annotation:auto")),
):
    return await update_auto_annotation_setting(payload.model_dump())


@router.post("/auto/start")
async def start_auto(user: dict = Depends(require_permission("annotation:auto"))):
    return await start_auto_annotation()


@router.post("/auto/stop")
async def stop_auto(user: dict = Depends(require_permission("annotation:auto"))):
    return await stop_auto_annotation()


@router.get("/tasks/{mode}")
async def get_annotation_tasks(
    mode: str,
    user: dict = Depends(require_any_permission(["annotation:auto", "annotation:manual"])),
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
    user: dict = Depends(require_any_permission(["annotation:auto", "annotation:manual"])),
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
async def run_auto(user: dict = Depends(require_permission("annotation:auto"))):
    return await run_auto_annotation()


@router.post("/manual/extract")
async def extract_manual(
    limit: int = Query(default=20, ge=1, le=200),
    user: dict = Depends(require_permission("annotation:manual")),
):
    return await extract_manual_annotations(limit=limit)


@router.put("/{annotation_id}")
async def update_annotation(
    annotation_id: int,
    payload: AnnotationUpdatePayload,
    user: dict = Depends(require_any_permission(["annotation:auto", "annotation:manual"])),
):
    return await upsert_annotation({
        "id": annotation_id,
        "status": payload.status,
        "correct_answer": payload.correct_answer,
        "recommended_answer": payload.recommended_answer,
        "note": payload.note,
        "annotated_by": user.get("username", "admin"),
    })
