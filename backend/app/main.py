import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.knowledge import router as knowledge_router
from app.models.base import engine
from app.services.parse_queue import (
    enqueue_pending_document_parses,
    start_parse_worker,
    stop_parse_worker,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_parse_worker()

    try:
        async with engine.connect() as conn:
            await conn.close()
        logger.info("Database connection verified")
        await enqueue_pending_document_parses()
    except Exception:
        logger.warning("Database unavailable")

    yield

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
app.include_router(knowledge_router)
app.include_router(auth_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
