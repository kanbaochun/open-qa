from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    # 大模型配置
    LLM_API_KEY: str = "sk-6c597b5ce8d6467d93f602629a0df845"
    LLM_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    LLM_MODEL: str = "deepseek-v4-pro"

    # 向量模型配置
    EMBEDDING_URL: str = "http://models.prod.cai-inc.com/bge-m3/v1/embeddings"
    EMBEDDING_MODEL: str = "bge-m3"

    # Milvus 配置
    MILVUS_URI: str = "http://10.170.182.199:19530"
    MILVUS_DB_NAME: str = "smart_qa"
    COLLECTION_NAME: str = "finance_collection"

    # 数据库配置
    DB_URL: str = "postgresql+asyncpg://openqa:openqa123@localhost:5432/openqa"


settings = Settings()
