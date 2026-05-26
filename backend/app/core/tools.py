"""Tool functions for the DeepAgent — synchronous functions for LangChain compatibility."""

from app.config import settings
from app.core.embedding import get_embedding_dim
from app.core.vector_store import COLLECTION_NAME, VectorStore

_store = VectorStore()


def vector_search(query: str, top_k: int = 5) -> str:
    """Search the knowledge base using semantic vector similarity.

    Use this to find documents semantically related to the query.

    Args:
        query: The search query text.
        top_k: Number of results to return (default 5).

    Returns:
        Formatted search results with document content.
    """
    import httpx

    try:
        resp = httpx.post(
            settings.EMBEDDING_URL,
            json={"input": [query], "model": settings.EMBEDDING_MODEL},
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()
        sorted_items = sorted(data["data"], key=lambda x: x["index"])
        embedding = sorted_items[0]["embedding"]
    except Exception as e:
        return f"[Vector search error: embedding failed — {e}]"

    try:
        _store.ensure_collection()
        results = _store.search(embedding, top_k=top_k)
    except Exception as e:
        return f"[Vector search error: Milvus search failed — {e}]"

    if not results:
        return "[No relevant documents found in the knowledge base.]"

    lines = []
    for i, r in enumerate(results):
        lines.append(f"--- Result {i + 1} (score: {r['distance']:.4f}) ---")
        lines.append(r["text"])
        lines.append("")

    return "\n".join(lines)


def search_knowledge(query: str, top_k: int = 5) -> str:
    """Search the knowledge base for relevant information.

    A general-purpose search that uses vector similarity to find
    the most relevant document chunks matching the query.

    Args:
        query: The search query text.
        top_k: Number of results to return (default 5).

    Returns:
        Formatted search results with document content.
    """
    return vector_search(query, top_k=top_k)