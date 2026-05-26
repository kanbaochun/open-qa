import httpx

from app.config import settings


def get_embedding_dim() -> int:
    return 1024


async def get_embeddings(texts: list[str]) -> list[list[float]]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            settings.EMBEDDING_URL,
            json={"input": texts, "model": settings.EMBEDDING_MODEL},
        )
        response.raise_for_status()
        data = response.json()
    sorted_items = sorted(data["data"], key=lambda x: x["index"])
    return [item["embedding"] for item in sorted_items]