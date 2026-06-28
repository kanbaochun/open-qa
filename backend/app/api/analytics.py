from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, desc, func, or_, select

from app.core.security import require_permission
from app.api.consult_page import _load_db_config, _load_file_config, _normalize_config
from app.models.base import async_session
from app.models.chat import ConsultationMetric
from app.models.quality import MessageQualityFeedback

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

TZ = ZoneInfo("Asia/Shanghai")


def _day_range(days: int) -> tuple[datetime, list[date]]:
    today = datetime.now(TZ).date()
    start_day = today - timedelta(days=days - 1)
    start_at = datetime.combine(start_day, time.min, tzinfo=TZ)
    dates = [start_day + timedelta(days=i) for i in range(days)]
    return start_at, dates


def _parse_day(value: str | None) -> date | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _selected_range(days: int, start_date: str | None, end_date: str | None) -> tuple[datetime, datetime, list[date]]:
    today = datetime.now(TZ).date()
    end_day = _parse_day(end_date) or today
    start_day = _parse_day(start_date) or (end_day - timedelta(days=days - 1))
    if start_day > end_day:
        start_day, end_day = end_day, start_day
    if (end_day - start_day).days > 89:
        start_day = end_day - timedelta(days=89)
    start_at = datetime.combine(start_day, time.min, tzinfo=TZ)
    end_at = datetime.combine(end_day, time.max, tzinfo=TZ)
    dates = [start_day + timedelta(days=i) for i in range((end_day - start_day).days + 1)]
    return start_at, end_at, dates


def _round_ms(value) -> int:
    return int(round(float(value or 0)))


async def _default_robot_id() -> str:
    try:
        config = _normalize_config(await _load_db_config() or _load_file_config())
        return str(config.get("defaultRobotId") or "").strip()
    except Exception:
        return ""


def _metric_robot_filter(robot_id: str, default_robot_id: str):
    if robot_id and robot_id == default_robot_id:
        return or_(
            ConsultationMetric.robot_id == robot_id,
            ConsultationMetric.robot_id == "",
            ConsultationMetric.robot_id.is_(None),
        )
    if robot_id:
        return ConsultationMetric.robot_id == robot_id
    return None


@router.get("/consultations")
async def consultation_analytics(
    days: int = Query(default=14, ge=1, le=90),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    robot_id: str = Query(default=""),
    limit: int = Query(default=10, ge=3, le=30),
    user: dict = Depends(require_permission("data:analytics:view")),
):
    try:
        limit = max(3, min(int(limit), 30))
    except (TypeError, ValueError):
        limit = 10
    start_at, end_at, dates = _selected_range(days, start_date, end_date)
    today = dates[-1]
    robot_id = robot_id.strip()
    default_robot_id = await _default_robot_id()

    async with async_session() as session:
        base_filters = [
            ConsultationMetric.created_at >= start_at,
            ConsultationMetric.created_at <= end_at,
            ConsultationMetric.source == "consult",
        ]
        robot_filter = _metric_robot_filter(robot_id, default_robot_id)
        if robot_filter is not None:
            base_filters.append(robot_filter)
        total_stmt = select(
            func.count(ConsultationMetric.id),
            func.avg(ConsultationMetric.response_ms),
            func.max(ConsultationMetric.response_ms),
            func.sum(case((ConsultationMetric.status == "success", 1), else_=0)),
        ).where(*base_filters)
        total_count, avg_ms, max_ms, success_count = (await session.execute(total_stmt)).one()

        today_stmt = select(func.count(ConsultationMetric.id)).where(
            ConsultationMetric.source == "consult",
            func.date(ConsultationMetric.created_at) == today,
        )
        if robot_filter is not None:
            today_stmt = today_stmt.where(robot_filter)
        today_count = (await session.execute(today_stmt)).scalar_one()

        metric_day = func.date(ConsultationMetric.created_at)
        daily_stmt = (
            select(
                metric_day.label("day"),
                func.count(ConsultationMetric.id).label("count"),
                func.avg(ConsultationMetric.response_ms).label("avg_ms"),
                func.sum(case((ConsultationMetric.status == "error", 1), else_=0)).label("error_count"),
            )
            .where(*base_filters)
            .group_by(metric_day)
            .order_by(metric_day)
        )
        daily_rows = (await session.execute(daily_stmt)).all()

        hot_stmt = (
            select(
                ConsultationMetric.question.label("question"),
                func.count(ConsultationMetric.id).label("count"),
                func.avg(ConsultationMetric.response_ms).label("avg_ms"),
                func.max(ConsultationMetric.created_at).label("last_asked_at"),
            )
            .where(*base_filters)
            .group_by(ConsultationMetric.question)
            .order_by(desc("count"), desc("last_asked_at"))
            .limit(limit)
        )
        hot_rows = (await session.execute(hot_stmt)).all()

        bucket_stmt = select(
            ConsultationMetric.response_ms,
        ).where(
            *base_filters,
            ConsultationMetric.response_ms.is_not(None),
        )
        response_times = [row[0] for row in (await session.execute(bucket_stmt)).all()]

        feedback_filters = [
            MessageQualityFeedback.updated_at >= start_at,
            MessageQualityFeedback.updated_at <= end_at,
        ]
        if robot_id:
            feedback_filters.append(MessageQualityFeedback.robot_id == robot_id)

        feedback_stmt = select(
            func.count(MessageQualityFeedback.id).label("total"),
            func.sum(case((MessageQualityFeedback.feedback_type == "like", 1), else_=0)).label("like_count"),
            func.sum(case((MessageQualityFeedback.feedback_type == "dislike", 1), else_=0)).label("dislike_count"),
        ).where(*feedback_filters)
        feedback_total, like_count, dislike_count = (await session.execute(feedback_stmt)).one()

        disliked_stmt = (
            select(
                MessageQualityFeedback.question.label("question"),
                MessageQualityFeedback.robot_id.label("robot_id"),
                MessageQualityFeedback.robot_name.label("robot_name"),
                func.count(MessageQualityFeedback.id).label("count"),
                func.max(MessageQualityFeedback.updated_at).label("last_feedback_at"),
            )
            .where(
                *feedback_filters,
                MessageQualityFeedback.feedback_type == "dislike",
                MessageQualityFeedback.question != "",
            )
            .group_by(
                MessageQualityFeedback.question,
                MessageQualityFeedback.robot_id,
                MessageQualityFeedback.robot_name,
            )
            .order_by(desc("count"), desc("last_feedback_at"))
            .limit(limit)
        )
        disliked_rows = (await session.execute(disliked_stmt)).all()

        robot_feedback_stmt = (
            select(
                MessageQualityFeedback.robot_id.label("robot_id"),
                MessageQualityFeedback.robot_name.label("robot_name"),
                func.count(MessageQualityFeedback.id).label("total"),
                func.sum(case((MessageQualityFeedback.feedback_type == "like", 1), else_=0)).label("like_count"),
                func.sum(case((MessageQualityFeedback.feedback_type == "dislike", 1), else_=0)).label("dislike_count"),
            )
            .where(*feedback_filters)
            .group_by(MessageQualityFeedback.robot_id, MessageQualityFeedback.robot_name)
            .order_by(desc("dislike_count"), desc("total"))
            .limit(limit)
        )
        robot_feedback_rows = (await session.execute(robot_feedback_stmt)).all()

    daily_by_day = {row.day: row for row in daily_rows}
    daily = []
    for item_date in dates:
        row = daily_by_day.get(item_date)
        daily.append(
            {
                "date": item_date.isoformat(),
                "count": int(row.count if row else 0),
                "avg_response_ms": _round_ms(row.avg_ms) if row else 0,
                "error_count": int(row.error_count or 0) if row else 0,
            }
        )

    buckets = [
        {"label": "1秒内", "min": 0, "max": 1000, "count": 0},
        {"label": "1-3秒", "min": 1000, "max": 3000, "count": 0},
        {"label": "3-10秒", "min": 3000, "max": 10000, "count": 0},
        {"label": "10秒以上", "min": 10000, "max": None, "count": 0},
    ]
    for response_ms in response_times:
        for bucket in buckets:
            upper = bucket["max"]
            if response_ms >= bucket["min"] and (upper is None or response_ms < upper):
                bucket["count"] += 1
                break

    total_count = int(total_count or 0)
    success_count = int(success_count or 0)
    success_rate = round((success_count / total_count) * 100, 1) if total_count else 0
    feedback_total = int(feedback_total or 0)
    like_count = int(like_count or 0)
    dislike_count = int(dislike_count or 0)
    dislike_rate = round((dislike_count / feedback_total) * 100, 1) if feedback_total else 0

    return {
        "range": {
            "days": len(dates),
            "start_date": dates[0].isoformat(),
            "end_date": dates[-1].isoformat(),
            "robot_id": robot_id,
        },
        "summary": {
            "total_consultations": total_count,
            "today_consultations": int(today_count or 0),
            "avg_response_ms": _round_ms(avg_ms),
            "max_response_ms": int(max_ms or 0),
            "success_rate": success_rate,
            "feedback_count": feedback_total,
            "like_count": like_count,
            "dislike_count": dislike_count,
            "dislike_rate": dislike_rate,
        },
        "daily": daily,
        "hot_questions": [
            {
                "question": row.question,
                "count": int(row.count or 0),
                "avg_response_ms": _round_ms(row.avg_ms),
                "last_asked_at": row.last_asked_at.isoformat() if row.last_asked_at else None,
            }
            for row in hot_rows
        ],
        "response_buckets": [
            {"label": item["label"], "count": item["count"]} for item in buckets
        ],
        "disliked_questions": [
            {
                "question": row.question,
                "robot_id": row.robot_id,
                "robot_name": row.robot_name,
                "count": int(row.count or 0),
                "last_feedback_at": row.last_feedback_at.isoformat() if row.last_feedback_at else None,
            }
            for row in disliked_rows
        ],
        "robot_feedbacks": [
            {
                "robot_id": row.robot_id,
                "robot_name": row.robot_name,
                "total": int(row.total or 0),
                "like_count": int(row.like_count or 0),
                "dislike_count": int(row.dislike_count or 0),
                "dislike_rate": round((int(row.dislike_count or 0) / int(row.total or 1)) * 100, 1)
                if int(row.total or 0)
                else 0,
            }
            for row in robot_feedback_rows
        ],
    }
