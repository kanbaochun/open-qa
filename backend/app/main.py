import logging
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.analytics import router as analytics_router
from app.api.annotations import router as annotations_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.consult_page import router as consult_page_router
from app.api.knowledge import router as knowledge_router
from app.api.llm_wiki import router as llm_wiki_router
from app.api.quality import router as quality_router
from app.api.service_records import router as service_records_router
from app.api.skills import router as skills_router
from app.api.sensitive_words import router as sensitive_words_router
from app.models.base import engine
from app.services.parse_queue import (
    enqueue_pending_document_parses,
    start_parse_worker,
    stop_parse_worker,
)
from app.services.annotation_service import run_auto_annotation

logger = logging.getLogger(__name__)
annotation_task: asyncio.Task | None = None


async def _annotation_scheduler():
    while True:
        now = datetime.now()
        next_run = now.replace(hour=2, minute=0, second=0, microsecond=0)
        if next_run <= now:
            next_run += timedelta(days=1)
        await asyncio.sleep((next_run - now).total_seconds())
        try:
            await run_auto_annotation()
        except Exception:
            logger.exception("Daily auto annotation failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global annotation_task
    start_parse_worker()
    annotation_task = asyncio.create_task(_annotation_scheduler())

    try:
        async with engine.connect() as conn:
            await conn.close()
        logger.info("Database connection verified")
        await enqueue_pending_document_parses()
    except Exception:
        logger.warning("Database unavailable")

    yield

    if annotation_task:
        annotation_task.cancel()
    await stop_parse_worker()
    await engine.dispose()


app = FastAPI(
    title="Open QA",
    description="通用知识问答系统",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(annotations_router)
app.include_router(knowledge_router)
app.include_router(llm_wiki_router)
app.include_router(auth_router)
app.include_router(analytics_router)
app.include_router(consult_page_router)
app.include_router(skills_router)
app.include_router(sensitive_words_router)
app.include_router(service_records_router)
app.include_router(quality_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
