from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.security import require_admin
from app.services.service_record_service import clear_service_records, list_service_records

router = APIRouter(prefix="/api/service-records", tags=["service-records"])


@router.get("")
async def get_service_records(
    keyword: str = Query(default=""),
    user_type: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(require_admin),
):
    return await list_service_records(
        keyword=keyword,
        user_type=user_type,
        limit=limit,
        offset=offset,
    )


@router.delete("")
async def delete_service_records(user: dict = Depends(require_admin)):
    return await clear_service_records()
