"""Runtime configuration for embedding model access."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict

from app.config import settings


CONFIG_FILE = Path(__file__).resolve().parents[1] / "data" / "embedding-model-config.json"
DEFAULT_EMBEDDING_PROTOCOL = "openai"


class EmbeddingModelConfig(TypedDict):
    protocol: str
    base_url: str
    model: str
    api_key: str


def _default_config() -> EmbeddingModelConfig:
    return {
        "protocol": DEFAULT_EMBEDDING_PROTOCOL,
        "base_url": settings.EMBEDDING_BASE_URL.strip() or _base_url_from_embedding_url(settings.EMBEDDING_URL),
        "model": settings.EMBEDDING_MODEL,
        "api_key": settings.EMBEDDING_API_KEY.strip() or settings.LLM_API_KEY,
    }


def _base_url_from_embedding_url(value: str) -> str:
    url = value.strip()
    if url.endswith("/embeddings"):
        return url.removesuffix("/embeddings")
    return url


def normalize_embedding_config(raw: dict | None) -> EmbeddingModelConfig:
    config = _default_config()
    if not isinstance(raw, dict):
        return config

    protocol = str(raw.get("protocol") or config["protocol"]).strip().lower()
    base_url = str(raw.get("base_url") or raw.get("model_address") or config["base_url"]).strip()
    model = str(raw.get("model") or raw.get("model_name") or config["model"]).strip()
    api_key = str(raw.get("api_key") or raw.get("model_key") or config["api_key"]).strip()
    return {
        "protocol": protocol or DEFAULT_EMBEDDING_PROTOCOL,
        "base_url": _base_url_from_embedding_url(base_url),
        "model": model or config["model"],
        "api_key": api_key,
    }


def load_embedding_config() -> EmbeddingModelConfig:
    if not CONFIG_FILE.exists():
        return _default_config()
    try:
        return normalize_embedding_config(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except Exception:
        return _default_config()


def save_embedding_config(config: EmbeddingModelConfig) -> EmbeddingModelConfig:
    normalized = normalize_embedding_config(dict(config))
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return normalized
