"""In-process document parse queue.

This keeps document parsing bounded inside one backend process. For multi-worker
or multi-instance deployments, replace it with Redis/Celery or a DB-backed job
runner.
"""

import asyncio
import logging

from app.config import settings

logger = logging.getLogger(__name__)

_queue: asyncio.Queue[tuple[int, int]] = asyncio.Queue()
_queued_doc_ids: set[int] = set()
_worker_tasks: list[asyncio.Task] = []


async def enqueue_document_parse(doc_id: int, kb_id: int) -> None:
    if doc_id in _queued_doc_ids:
        return
    _queued_doc_ids.add(doc_id)
    await _queue.put((doc_id, kb_id))


async def enqueue_pending_document_parses() -> None:
    from sqlalchemy import select

    from app.models.base import async_session
    from app.models.knowledge import Document

    async with async_session() as session:
        result = await session.execute(
            select(Document.id, Document.knowledge_base_id).where(
                Document.status.in_(["queued", "parsing", "chunking"])
            )
        )
        rows = result.all()

    for doc_id, kb_id in rows:
        await enqueue_document_parse(doc_id, kb_id)

    if rows:
        logger.info("Requeued %d pending document parse job(s)", len(rows))


async def _parse_worker(worker_index: int) -> None:
    from app.services.doc_service import parse_document_to_kb

    while True:
        doc_id, kb_id = await _queue.get()
        try:
            await parse_document_to_kb(doc_id, kb_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "Queued document parse failed: worker=%s doc_id=%s kb_id=%s",
                worker_index,
                doc_id,
                kb_id,
            )
        finally:
            _queued_doc_ids.discard(doc_id)
            _queue.task_done()


def start_parse_worker() -> None:
    if any(not task.done() for task in _worker_tasks):
        return
    _worker_tasks.clear()
    concurrency = max(1, settings.DOCUMENT_CHUNK_WORKER_CONCURRENCY)
    for index in range(concurrency):
        _worker_tasks.append(asyncio.create_task(_parse_worker(index + 1)))
    logger.info("Started %d document parse/chunk worker(s)", concurrency)


async def stop_parse_worker() -> None:
    if not _worker_tasks:
        return
    for task in _worker_tasks:
        task.cancel()
    await asyncio.gather(*_worker_tasks, return_exceptions=True)
    _worker_tasks.clear()
