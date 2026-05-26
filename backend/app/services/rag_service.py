from collections.abc import AsyncGenerator

from app.core.embedding import get_embeddings
from app.core.llm import stream_chat
from app.core.vector_store import VectorStore


async def retrieve_context(question: str, top_k: int = 5) -> list[dict]:
    embeddings = await get_embeddings([question])
    store = VectorStore()
    store.ensure_collection()
    return store.search(embeddings[0], top_k=top_k)


def build_rag_prompt(
    question: str, context_chunks: list[dict], chat_history: list[dict] | None = None
) -> list[dict[str, str]]:
    context_text = "\n\n".join(c["text"] for c in context_chunks)
    system_prompt = (
        "You are a knowledgeable assistant. Answer the question based on the provided context.\n"
        "If the context does not contain relevant information, say so honestly.\n\n"
        f"Context:\n{context_text}"
    )

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if chat_history:
        messages.extend(chat_history)
    messages.append({"role": "user", "content": question})
    return messages


async def stream_rag_answer(
    question: str, top_k: int = 5, chat_history: list[dict] | None = None
) -> AsyncGenerator[str, None]:
    context_chunks = await retrieve_context(question, top_k)
    messages = build_rag_prompt(question, context_chunks, chat_history)
    async for chunk in stream_chat(messages):
        yield chunk