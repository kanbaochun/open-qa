from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, desc, func, or_, select

from app.models.base import async_session
from app.models.service_record import ServiceRecord

logger = logging.getLogger(__name__)

SERVICE_RECORDS_FILE = Path(__file__).resolve().parents[2] / "data" / "service-records.json"


def _now() -> str:
    return datetime.now().isoformat()


def _load_file_records() -> list[dict[str, Any]]:
    if not SERVICE_RECORDS_FILE.exists():
        return []
    try:
        data = json.loads(SERVICE_RECORDS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        logger.exception("Failed to load service records file")
        return []


def _save_file_records(records: list[dict[str, Any]]) -> None:
    SERVICE_RECORDS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SERVICE_RECORDS_FILE.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _record_to_dict(record: ServiceRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "service_id": record.service_id,
        "user_message_id": record.user_message_id,
        "assistant_message_id": record.assistant_message_id,
        "robot_id": record.robot_id,
        "robot_name": record.robot_name,
        "user_id": record.user_id,
        "user_type": record.user_type,
        "question": record.question,
        "answer": record.answer or "",
        "created_at": record.created_at.isoformat() if record.created_at else "",
    }


def _normalize_record(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(item.get("id") or 0),
        "service_id": str(item.get("service_id") or ""),
        "user_message_id": str(item.get("user_message_id") or f"legacy_user_{item.get('id') or 0}"),
        "assistant_message_id": str(item.get("assistant_message_id") or f"legacy_assistant_{item.get('id') or 0}"),
        "robot_id": str(item.get("robot_id") or ""),
        "robot_name": str(item.get("robot_name") or ""),
        "user_id": str(item.get("user_id") or ""),
        "user_type": str(item.get("user_type") or "guest"),
        "question": str(item.get("question") or ""),
        "answer": str(item.get("answer") or ""),
        "created_at": str(item.get("created_at") or _now()),
    }


async def create_service_record(
    service_id: str,
    user_message_id: str,
    assistant_message_id: str,
    user_id: str,
    user_type: str,
    question: str,
    answer: str | None,
    robot_id: str = "",
    robot_name: str = "",
) -> dict[str, Any]:
    payload = {
        "service_id": service_id.strip(),
        "user_message_id": user_message_id.strip(),
        "assistant_message_id": assistant_message_id.strip(),
        "robot_id": robot_id.strip()[:120],
        "robot_name": robot_name.strip()[:120],
        "user_id": user_id.strip(),
        "user_type": user_type.strip() or "guest",
        "question": question.strip(),
        "answer": (answer or "").strip(),
    }
    if (
        not payload["service_id"]
        or not payload["user_message_id"]
        or not payload["assistant_message_id"]
        or not payload["user_id"]
        or not payload["question"]
    ):
        raise ValueError("服务记录缺少必要字段")

    try:
        async with async_session() as session:
            record = ServiceRecord(**payload)
            session.add(record)
            await session.commit()
            await session.refresh(record)
            records = await list_service_records(limit=500, offset=0)
            _save_file_records(records["items"])
            return _record_to_dict(record)
    except Exception:
        logger.warning("Database unavailable for service records, saved to file fallback")

    records = [_normalize_record(item) for item in _load_file_records()]
    next_id = max([item["id"] for item in records] or [0]) + 1
    item = {
        "id": next_id,
        **payload,
        "created_at": _now(),
    }
    records.insert(0, item)
    _save_file_records(records[:1000])
    return item


async def list_service_records(
    keyword: str = "",
    user_type: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    keyword = keyword.strip()
    user_type = user_type.strip()

    try:
        async with async_session() as session:
            stmt = select(ServiceRecord).order_by(desc(ServiceRecord.created_at), desc(ServiceRecord.id))
            if user_type:
                stmt = stmt.where(ServiceRecord.user_type == user_type)
            if keyword:
                like = f"%{keyword}%"
                stmt = stmt.where(
                    or_(
                        ServiceRecord.user_id.ilike(like),
                        ServiceRecord.service_id.ilike(like),
                        ServiceRecord.user_message_id.ilike(like),
                        ServiceRecord.assistant_message_id.ilike(like),
                        ServiceRecord.robot_id.ilike(like),
                        ServiceRecord.robot_name.ilike(like),
                        ServiceRecord.question.ilike(like),
                        ServiceRecord.answer.ilike(like),
                    )
                )
            rows = (await session.execute(stmt.offset(offset).limit(limit))).scalars().all()
            return {
                "items": [_record_to_dict(row) for row in rows],
                "total": len((await session.execute(stmt)).scalars().all()),
            }
    except Exception:
        logger.warning("Database unavailable for service records, using file fallback")

    records = [_normalize_record(item) for item in _load_file_records()]
    if user_type:
        records = [item for item in records if item["user_type"] == user_type]
    if keyword:
        lowered = keyword.lower()
        records = [
            item for item in records
            if any(
                lowered in str(item.get(field, "")).lower()
                for field in (
                    "user_id", "service_id", "user_message_id", "assistant_message_id",
                    "robot_id", "robot_name", "question", "answer",
                )
            )
        ]
    records.sort(key=lambda item: (item.get("created_at", ""), item.get("id", 0)), reverse=True)
    return {"items": records[offset: offset + limit], "total": len(records)}


async def clear_service_records() -> dict[str, int]:
    deleted = 0
    try:
        async with async_session() as session:
            deleted = int(await session.scalar(select(func.count()).select_from(ServiceRecord)) or 0)
            await session.execute(delete(ServiceRecord))
            await session.commit()
            _save_file_records([])
            return {"deleted": deleted}
    except Exception:
        logger.warning("Database unavailable while clearing service records, clearing file fallback")

    records = [_normalize_record(item) for item in _load_file_records()]
    _save_file_records([])
    return {"deleted": len(records)}
