from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import require_permission
from app.services.quality_service import list_quality_feedbacks, upsert_quality_feedback

router = APIRouter(prefix="/api/quality", tags=["quality"])


@router.post("/feedback")
async def submit_quality_feedback(payload: dict):
    try:
        return await upsert_quality_feedback(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/feedbacks")
async def get_quality_feedbacks(
    keyword: str = Query(default=""),
    feedback_type: str = Query(default=""),
    robot_id: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(require_permission("data:quality:view")),
):
    return await list_quality_feedbacks(
        keyword=keyword,
        feedback_type=feedback_type,
        robot_id=robot_id,
        limit=limit,
        offset=offset,
    )
