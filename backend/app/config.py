from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DB_URL: str = "postgresql+asyncpg://openqa:openqa123@localhost:5432/openqa"
    LLM_API_KEY: str = "sk-6c597b5ce8d6467d93f602629a0df845"
    LLM_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    LLM_MODEL: str = "deepseek-v4-pro"
    EMBEDDING_URL: str = "http://models.prod.cai-inc.com/bge-m3/v1/embeddings"
    EMBEDDING_MODEL: str = "bge-m3"
    MILVUS_URI: str = "http://10.170.182.199:19530"


settings = Settings()
