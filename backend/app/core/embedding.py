import requests

from app.config import settings


class EmbeddingError(RuntimeError):
    """Raised when the embedding service cannot return valid vectors."""


def get_embedding_dim() -> int:
    return 1024


def truncate_embedding_text(text: str) -> str:
    max_chars = settings.EMBEDDING_MAX_CHARS
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[:max_chars]


def get_embeddings(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    embedding_texts = [truncate_embedding_text(text) for text in texts]

    try:
        response = requests.post(
            settings.EMBEDDING_URL,
            json={"input": embedding_texts, "model": settings.EMBEDDING_MODEL},
            timeout=settings.EMBEDDING_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as exc:
        raise EmbeddingError("向量化服务不可用，请稍后重试") from exc
    except ValueError as exc:
        raise EmbeddingError("向量化服务返回了无效 JSON") from exc

    items = data.get("data")
    if not isinstance(items, list):
        raise EmbeddingError("向量化服务响应缺少 data 字段")

    if any(not isinstance(item, dict) for item in items):
        raise EmbeddingError("向量化服务 data 字段格式不正确")

    sorted_items = sorted(items, key=lambda x: x.get("index", 0))
    embeddings = [item.get("embedding") for item in sorted_items]
    if len(embeddings) != len(texts) or any(not isinstance(item, list) for item in embeddings):
        raise EmbeddingError("向量化服务返回的向量数量或格式不正确")

    expected_dim = get_embedding_dim()
    if any(len(item) != expected_dim for item in embeddings):
        raise EmbeddingError("向量化服务返回的向量维度不正确")

    return embeddings


if __name__ == "__main__":
    print(get_embeddings(["hello world"]))
