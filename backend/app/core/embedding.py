import logging

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI

from app.config import settings
from app.core.embedding_config import load_embedding_config

logger = logging.getLogger(__name__)
MAX_EMBEDDING_BATCH_SIZE = 10


class EmbeddingError(RuntimeError):
    """Raised when the embedding service cannot return valid vectors."""


def get_embedding_dim() -> int:
    return settings.EMBEDDING_DIM


def truncate_embedding_text(text: str) -> str:
    max_chars = settings.EMBEDDING_MAX_CHARS
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[:max_chars]


def get_embedding_base_url() -> str:
    config = load_embedding_config()
    if config["base_url"]:
        return config["base_url"]
    if settings.EMBEDDING_BASE_URL.strip():
        return settings.EMBEDDING_BASE_URL.strip()
    if settings.LLM_BASE_URL.strip():
        return settings.LLM_BASE_URL.strip()
    embedding_url = settings.EMBEDDING_URL.strip()
    if embedding_url.endswith("/embeddings"):
        return embedding_url.removesuffix("/embeddings")
    return embedding_url


def get_embedding_api_key() -> str:
    return load_embedding_config()["api_key"].strip() or settings.EMBEDDING_API_KEY.strip() or settings.LLM_API_KEY


def get_embedding_model() -> str:
    return load_embedding_config()["model"].strip() or settings.EMBEDDING_MODEL


def get_embedding_protocol() -> str:
    return load_embedding_config()["protocol"].strip().lower() or "openai"


def get_embedding_batch_size() -> int:
    return max(1, min(settings.EMBEDDING_BATCH_SIZE, MAX_EMBEDDING_BATCH_SIZE))


def _parse_embedding_response(data: dict, expected_count: int) -> list[list[float]]:
    items = data.get("data")
    if not isinstance(items, list):
        raise EmbeddingError("向量化服务响应缺少 data 字段")

    if any(not isinstance(item, dict) for item in items):
        raise EmbeddingError("向量化服务 data 字段格式不正确")

    sorted_items = sorted(items, key=lambda x: x.get("index", 0))
    embeddings = [item.get("embedding") for item in sorted_items]
    if len(embeddings) != expected_count or any(not isinstance(item, list) for item in embeddings):
        raise EmbeddingError("向量化服务返回的向量数量或格式不正确")

    expected_dim = get_embedding_dim()
    if any(len(item) != expected_dim for item in embeddings):
        raise EmbeddingError("向量化服务返回的向量维度不正确")

    return embeddings


def get_embeddings(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    embedding_texts = [truncate_embedding_text(text) for text in texts]
    batch_size = get_embedding_batch_size()
    if len(embedding_texts) > batch_size:
        logger.info(
            "Embedding %d texts in batches of %d",
            len(embedding_texts),
            batch_size,
        )
    embeddings: list[list[float]] = []
    protocol = get_embedding_protocol()
    if protocol not in {"openai", "openai-compatible"}:
        raise EmbeddingError(f"暂不支持的向量化模型协议: {protocol}")

    try:
        client = OpenAI(
            api_key=get_embedding_api_key(),
            base_url=get_embedding_base_url(),
            timeout=settings.EMBEDDING_TIMEOUT_SECONDS,
        )
        for start in range(0, len(embedding_texts), batch_size):
            batch = embedding_texts[start : start + batch_size]
            response = client.embeddings.create(
                model=get_embedding_model(),
                input=batch,
            )
            embeddings.extend(_parse_embedding_response(response.model_dump(), len(batch)))
    except (APIConnectionError, APITimeoutError) as exc:
        raise EmbeddingError("向量化服务不可用，请稍后重试") from exc
    except APIError as exc:
        raise EmbeddingError("向量化服务调用失败") from exc

    if len(embeddings) != len(texts):
        raise EmbeddingError("向量化服务返回的向量数量不正确")
    return embeddings


if __name__ == "__main__":
    print(get_embeddings(["hello world"]))
