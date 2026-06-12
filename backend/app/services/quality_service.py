from __future__ import annotations

from typing import Any

from sqlalchemy import desc, or_, select

from app.models.base import async_session
from app.models.quality import MessageQualityFeedback


def _feedback_to_dict(item: MessageQualityFeedback) -> dict[str, Any]:
    return {
        "id": item.id,
        "robot_id": item.robot_id,
        "robot_name": item.robot_name,
        "service_id": item.service_id,
        "assistant_message_id": item.assistant_message_id,
        "feedback_type": item.feedback_type,
        "user_id": item.user_id,
        "user_type": item.user_type,
        "question": item.question,
        "answer": item.answer,
        "created_at": item.created_at.isoformat() if item.created_at else "",
        "updated_at": item.updated_at.isoformat() if item.updated_at else "",
    }


async def upsert_quality_feedback(payload: dict[str, Any]) -> dict[str, Any]:
    feedback_type = str(payload.get("feedback_type") or "").strip()
    if feedback_type not in {"like", "dislike"}:
        raise ValueError("反馈类型必须是 like 或 dislike")

    robot_id = str(payload.get("robot_id") or "").strip()[:100]
    service_id = str(payload.get("service_id") or "").strip()[:80]
    assistant_message_id = str(payload.get("assistant_message_id") or "").strip()[:120]
    if not robot_id or not service_id or not assistant_message_id:
        raise ValueError("机器人、服务和消息ID不能为空")

    values = {
        "robot_id": robot_id,
        "robot_name": str(payload.get("robot_name") or "").strip()[:120],
        "service_id": service_id,
        "assistant_message_id": assistant_message_id,
        "feedback_type": feedback_type,
        "user_id": str(payload.get("user_id") or "").strip()[:120],
        "user_type": str(payload.get("user_type") or "guest").strip()[:30] or "guest",
        "question": str(payload.get("question") or "").strip(),
        "answer": str(payload.get("answer") or "").strip(),
    }

    async with async_session() as session:
        existing = (
            await session.execute(
                select(MessageQualityFeedback).where(
                    MessageQualityFeedback.robot_id == robot_id,
                    MessageQualityFeedback.service_id == service_id,
                    MessageQualityFeedback.assistant_message_id == assistant_message_id,
                )
            )
        ).scalar_one_or_none()
        if existing:
            for key, value in values.items():
                setattr(existing, key, value)
            item = existing
        else:
            item = MessageQualityFeedback(**values)
            session.add(item)
        await session.commit()
        await session.refresh(item)
        return _feedback_to_dict(item)


async def list_quality_feedbacks(
    keyword: str = "",
    feedback_type: str = "",
    robot_id: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    keyword = keyword.strip()
    feedback_type = feedback_type.strip()
    robot_id = robot_id.strip()

    async with async_session() as session:
        stmt = select(MessageQualityFeedback).order_by(
            desc(MessageQualityFeedback.updated_at),
            desc(MessageQualityFeedback.id),
        )
        if feedback_type:
            stmt = stmt.where(MessageQualityFeedback.feedback_type == feedback_type)
        if robot_id:
            stmt = stmt.where(MessageQualityFeedback.robot_id == robot_id)
        if keyword:
            like = f"%{keyword}%"
            stmt = stmt.where(
                or_(
                    MessageQualityFeedback.robot_id.ilike(like),
                    MessageQualityFeedback.robot_name.ilike(like),
                    MessageQualityFeedback.service_id.ilike(like),
                    MessageQualityFeedback.assistant_message_id.ilike(like),
                    MessageQualityFeedback.user_id.ilike(like),
                    MessageQualityFeedback.question.ilike(like),
                    MessageQualityFeedback.answer.ilike(like),
                )
            )
        rows = (await session.execute(stmt.offset(offset).limit(limit))).scalars().all()
        total = len((await session.execute(stmt)).scalars().all())
    return {"items": [_feedback_to_dict(row) for row in rows], "total": total}
