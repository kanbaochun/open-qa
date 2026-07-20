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
    LLM_TEXT_API_KEY: str = "sk-6c597b5ce8d6467d93f602629a0df845"
    LLM_TEXT_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    LLM_TEXT_MODEL: str = "deepseek-v4-pro"
    LLM_MULTIMODAL_API_KEY: str = "sk-6c597b5ce8d6467d93f602629a0df845"
    LLM_MULTIMODAL_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    LLM_MULTIMODAL_MODEL: str = "qwen3.6-flash"
    LLM_MAX_RETRIES: int = 3
    LLM_TIMEOUT_SECONDS: float = 30.0
    LLM_REWRITE_TIMEOUT_SECONDS: float = 30.0
    LLM_STREAM_IDLE_TIMEOUT_SECONDS: float = 60.0

    # 向量模型配置
    # EMBEDDING_URL: str = "http://models.test.cai-inc.com/bge-m3/v1/embeddings"
    EMBEDDING_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"
    EMBEDDING_API_KEY: str = "sk-6c597b5ce8d6467d93f602629a0df845"
    EMBEDDING_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    EMBEDDING_MODEL: str = "text-embedding-v4"
    EMBEDDING_DIM: int = 1024
    EMBEDDING_TIMEOUT_SECONDS: float = 30.0
    EMBEDDING_MAX_CHARS: int = 8000
    EMBEDDING_BATCH_SIZE: int = 10

    # 数据库配置
    DB_URL: str = "postgresql+asyncpg://openqa:openqa123@openqa-postgres:5432/openqa"

    # MinIO 配置
    MINIO_ENDPOINT: str = "openqa-minio:9000"
    MINIO_ACCESS_KEY: str = "admin"
    MINIO_SECRET_KEY: str = "gm0Hp7RMfhxQKiYaiUFkNXd"
    MINIO_BUCKET: str = "open-qa"
    MINIO_FILE_PREFIX: str = "files"
    MINIO_IMAGE_PREFIX: str = "images"
    MINIO_SECURE: bool = False
    MINIO_PUBLIC_BASE_URL: str = "http://10.200.3.128:9000"   # 外网可访问ip
    MINIO_CONNECT_TIMEOUT_SECONDS: float = 5.0
    MINIO_READ_TIMEOUT_SECONDS: float = 600.0
    MINIO_MAX_RETRIES: int = 3
    MINIO_SINGLE_PUT_MAX_MB: int = 256
    MINIO_MULTIPART_PART_SIZE_MB: int = 64

    # 文档解析服务配置
    DOCUMENT_PARSE_URL: str = ""
    DOCUMENT_PARSE_IMAGE_ANALYSIS: bool = True
    DOCUMENT_PARSE_RETURN_MIDDLE_JSON: bool = False
    DOCUMENT_PARSE_RETURN_MODEL_OUTPUT: bool = False
    DOCUMENT_PARSE_RETURN_MD: bool = True
    DOCUMENT_PARSE_RETURN_IMAGES: bool = True
    DOCUMENT_PARSE_END_PAGE_ID: int = 99999
    DOCUMENT_PARSE_PARSE_METHOD: str = "auto"
    DOCUMENT_PARSE_START_PAGE_ID: int = 0
    DOCUMENT_PARSE_LANG_LIST: str = "ch"
    DOCUMENT_PARSE_SERVER_URL: str = "string"
    DOCUMENT_PARSE_RETURN_CONTENT_LIST: bool = False
    DOCUMENT_PARSE_BACKEND: str = "hybrid-auto-engine"
    DOCUMENT_PARSE_TABLE_ENABLE: bool = True
    DOCUMENT_PARSE_RESPONSE_FORMAT_ZIP: bool = False
    DOCUMENT_PARSE_RETURN_ORIGINAL_FILE: bool = False
    DOCUMENT_PARSE_FORMULA_ENABLE: bool = True
    DOCUMENT_PARSE_TIMEOUT_SECONDS: float = 300.0
    DOCUMENT_PARSE_WORKER_CONCURRENCY: int = 2
    DOCUMENT_CHUNK_WORKER_CONCURRENCY: int = 10
    DOCUMENT_PARSE_ENGINE: str = "markitdown"
    DOCUMENT_PARSE_MARKITDOWN_ENABLE_PLUGINS: bool = True
    DOCUMENT_PARSE_MARKITDOWN_ENABLE_THINKING: bool = False
    DOCUMENT_PARSE_EXTRACT_PDF_IMAGES: bool = False

    # LLM 文档切分配置
    LLM_CHUNK_MAX_CHAR: int = 20000
    LLM_CHUNK_OVERLAP_LINES: int = 1
    LLM_CHUNK_TEMPERATURE: float = 0.0
    LLM_CHUNK_TOP_K: int = 20
    LLM_CHUNK_ENABLE_THINKING: bool = False
    LLM_CHUNK_CONCURRENCY: int = 10

    # 图谱检索配置
    GRAPH_RETRIEVAL_ENABLED: bool = False
    GRAPH_RETRIEVAL_TOP_K: int = 5
    GRAPH_RETRIEVAL_MAX_HOPS: int = 1
    GRAPH_RETRIEVAL_EVENT_TOP_K: int = 30


settings = Settings()
