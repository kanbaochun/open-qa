"""Reliable asynchronous delivery of completed chat turns to Hindsight."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.core.hindsight_memory import hindsight_should_retain, retain_memory_item
from app.models.base import async_session
from app.models.hindsight_memory import HindsightMemoryOutbox

logger = logging.getLogger(__name__)

_worker_task: asyncio.Task | None = None
_wake_event: asyncio.Event | None = None


def _operation_key(bank_id: str, assistant_message_id: str) -> str:
    raw = f"{bank_id}:{assistant_message_id}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


async def enqueue_turn_memory(
    *,
    bank_id: str | None,
    service_id: str,
    user_message_id: str,
    assistant_message_id: str,
    robot_id: str,
    user_id: str,
    user_type: str,
    question: str,
    answer: str,
) -> bool:
    if not bank_id or not hindsight_should_retain() or not question.strip() or not answer.strip():
        return False

    operation_key = _operation_key(bank_id, assistant_message_id)
    document_id = f"turn:{assistant_message_id}"[:240]
    content = f"用户：{question.strip()}\n\n助手：{answer.strip()}"
    metadata = {
        "source": "open-qa",
        "service_id": service_id,
        "user_message_id": user_message_id,
        "assistant_message_id": assistant_message_id,
        "robot_id": robot_id,
        "user_scope_hash": hashlib.sha256(user_id.encode("utf-8")).hexdigest(),
        "user_type": user_type,
    }
    tags = ["chat", "open-qa", f"robot:{robot_id}"[:120]]

    try:
        async with async_session() as session:
            session.add(
                HindsightMemoryOutbox(
                    operation_key=operation_key,
                    bank_id=bank_id,
                    document_id=document_id,
                    content=content,
                    context="Open QA 问答",
                    memory_metadata=metadata,
                    tags=tags,
                    status="pending",
                    attempts=0,
                )
            )
            await session.commit()
    except IntegrityError:
        logger.info("Hindsight retain already queued for message %s", assistant_message_id)
        return False
    except Exception:
        logger.exception("Failed to enqueue Hindsight retain; chat response is unaffected")
        return False

    if _wake_event is not None:
        _wake_event.set()
    return True


async def _claim_next_item() -> dict | None:
    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(minutes=10)
    async with async_session() as session:
        stmt = (
            select(HindsightMemoryOutbox)
            .where(
                or_(
                    and_(
                        HindsightMemoryOutbox.status.in_(["pending", "retry"]),
                        HindsightMemoryOutbox.next_attempt_at <= now,
                    ),
                    and_(
                        HindsightMemoryOutbox.status == "processing",
                        HindsightMemoryOutbox.updated_at < stale_before,
                    ),
                ),
                HindsightMemoryOutbox.attempts < max(1, settings.HINDSIGHT_OUTBOX_MAX_RETRIES),
            )
            .order_by(HindsightMemoryOutbox.created_at, HindsightMemoryOutbox.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        item = (await session.execute(stmt)).scalar_one_or_none()
        if item is None:
            return None
        item.status = "processing"
        item.attempts += 1
        item.updated_at = now
        payload = {
            "id": item.id,
            "operation_key": item.operation_key,
            "bank_id": item.bank_id,
            "document_id": item.document_id,
            "content": item.content,
            "context": item.context,
            "metadata": dict(item.memory_metadata or {}),
            "tags": list(item.tags or []),
            "timestamp": item.created_at,
            "attempts": item.attempts,
        }
        await session.commit()
        return payload


async def _finish_item(item_id: int, *, error: Exception | None, attempts: int) -> None:
    now = datetime.now(timezone.utc)
    max_retries = max(1, int(settings.HINDSIGHT_OUTBOX_MAX_RETRIES))
    async with async_session() as session:
        item = await session.get(HindsightMemoryOutbox, item_id)
        if item is None:
            return
        if error is None:
            item.status = "completed"
            item.last_error = None
        else:
            item.status = "failed" if attempts >= max_retries else "retry"
            item.last_error = str(error)[:4000]
            item.next_attempt_at = now + timedelta(seconds=min(300, 2 ** min(attempts, 8)))
        item.updated_at = now
        await session.commit()


async def _deliver_one() -> bool:
    item = await _claim_next_item()
    if item is None:
        return False
    try:
        await retain_memory_item(
            operation_key=item["operation_key"],
            bank_id=item["bank_id"],
            document_id=item["document_id"],
            content=item["content"],
            context=item["context"],
            metadata=item["metadata"],
            tags=item["tags"],
            timestamp=item["timestamp"],
        )
    except Exception as exc:
        logger.exception("Hindsight retain delivery failed for outbox %s", item["id"])
        await _finish_item(item["id"], error=exc, attempts=item["attempts"])
    else:
        await _finish_item(item["id"], error=None, attempts=item["attempts"])
    return True


async def _recover_interrupted_items() -> None:
    stale_before = datetime.now(timezone.utc) - timedelta(minutes=10)
    async with async_session() as session:
        await session.execute(
            update(HindsightMemoryOutbox)
            .where(
                HindsightMemoryOutbox.status == "processing",
                HindsightMemoryOutbox.updated_at < stale_before,
            )
            .values(status="retry", next_attempt_at=datetime.now(timezone.utc))
        )
        await session.commit()


async def _worker() -> None:
    try:
        await _recover_interrupted_items()
    except Exception:
        logger.warning("Hindsight outbox is not ready; worker will retry on the next poll")

    while True:
        try:
            delivered = await _deliver_one()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Hindsight outbox worker iteration failed")
            delivered = False

        if delivered:
            continue
        assert _wake_event is not None
        try:
            await asyncio.wait_for(
                _wake_event.wait(),
                timeout=max(0.2, float(settings.HINDSIGHT_OUTBOX_POLL_SECONDS)),
            )
        except asyncio.TimeoutError:
            pass
        _wake_event.clear()


def start_hindsight_memory_worker() -> None:
    global _worker_task, _wake_event
    if not hindsight_should_retain() or (_worker_task and not _worker_task.done()):
        return
    _wake_event = asyncio.Event()
    _worker_task = asyncio.create_task(_worker(), name="hindsight-memory-outbox")


async def stop_hindsight_memory_worker() -> None:
    global _worker_task, _wake_event
    if _worker_task is not None:
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
    _worker_task = None
    _wake_event = None
