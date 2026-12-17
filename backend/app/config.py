from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    # 大模型配置
    LLM_API_KEY: str = "sk-9d4a585383054bb2abd1c1dc24993062"
    LLM_BASE_URL: str = "https://llm-6rmmi4c7gxwie1de.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
    LLM_MODEL: str = "deepseek-v4.1-flash-1214"
    LLM_TEXT_API_KEY: str = "sk-9d4a585383054bb2abd1c1dc24993062"
    LLM_TEXT_BASE_URL: str = "https://llm-6rmmi4c7gxwie1de.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
    LLM_TEXT_MODEL: str = "deepseek-v4.1-flash-1214"
    LLM_MULTIMODAL_API_KEY: str = "sk-9d4a585383054bb2abd1c1dc24993062"
    LLM_MULTIMODAL_BASE_URL: str = "https://llm-6rmmi4c7gxwie1de.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
    LLM_MULTIMODAL_MODEL: str = "deepseek-v4.1-flash-1214"
    LLM_MAX_RETRIES: int = 3
    LLM_TIMEOUT_SECONDS: float = 30.0
    LLM_REWRITE_TIMEOUT_SECONDS: float = 30.0
    LLM_STREAM_IDLE_TIMEOUT_SECONDS: float = 60.0

    # Hindsight 长期记忆
    HINDSIGHT_ENABLED: bool = True
    HINDSIGHT_MODE: str = "full"
    HINDSIGHT_BASE_URL: str = "http://127.0.0.1:8888"
    HINDSIGHT_API_KEY: str = ""
    HINDSIGHT_BANK_NAMESPACE: str = "openqa"
    HINDSIGHT_BANK_SECRET: str = "open-qa-local-memory-secret"
    HINDSIGHT_TIMEOUT_SECONDS: float = 3.0
    HINDSIGHT_RECALL_BUDGET: str = "low"
    HINDSIGHT_RECALL_MAX_TOKENS: int = 1200
    HINDSIGHT_RECALL_MAX_RESULTS: int = 8
    HINDSIGHT_RECENT_TURNS: int = 6
    HINDSIGHT_AGENT_RECALL_TOOL: bool = True
    HINDSIGHT_RETAIN_ASYNC: bool = True
    HINDSIGHT_RETAIN_EXTRACTION_MODE: str = "concise"
    HINDSIGHT_ENABLE_OBSERVATIONS: bool = True
    HINDSIGHT_PERSIST_GUESTS: bool = False
    HINDSIGHT_PUBLIC_LONG_TERM_ENABLED: bool = False
    HINDSIGHT_OUTBOX_POLL_SECONDS: float = 2.0
    HINDSIGHT_OUTBOX_MAX_RETRIES: int = 5

    # 向量模型配置
    # EMBEDDING_URL: str = "http://models.test.cai-inc.com/bge-m3/v1/embeddings"
    EMBEDDING_URL: str = "https://llm-6rmmi4c7gxwie1de.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/embeddings"
    EMBEDDING_API_KEY: str = "sk-9d4a585383054bb2abd1c1dc24993062"
    EMBEDDING_BASE_URL: str = "https://llm-6rmmi4c7gxwie1de.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
    EMBEDDING_MODEL: str = "qwen3.7-text-embedding"
    EMBEDDING_DIM: int = 1024
    EMBEDDING_TIMEOUT_SECONDS: float = 30.0
    EMBEDDING_MAX_CHARS: int = 8000
    EMBEDDING_BATCH_SIZE: int = 10

    # 数据库配置
    DB_URL: str = "postgresql+asyncpg://openqa:openqa123@127.0.0.1:5432/openqa"

    # MinIO 配置
    MINIO_ENDPOINT: str = "127.0.0.1:9000"
    MINIO_ACCESS_KEY: str = "admin"
    MINIO_SECRET_KEY: str = "gm0Hp7RMfhxQKiYaiUFkNXd"
    MINIO_BUCKET: str = "open-qa"
    MINIO_FILE_PREFIX: str = "files"
    MINIO_IMAGE_PREFIX: str = "images"
    MINIO_SECURE: bool = False
    MINIO_PUBLIC_BASE_URL: str = "http://101.201.52.136:9000"   # 外网可访问ip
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
    DOCUMENT_PARSE_ENGINE: str = "readable_pdf"
    DOCUMENT_OFFICE_PARSE_MODE: str = "pdf"
    DOCUMENT_PARSE_MARKITDOWN_ENABLE_PLUGINS: bool = True
    DOCUMENT_PARSE_MARKITDOWN_ENABLE_THINKING: bool = False
    DOCUMENT_PARSE_EXTRACT_PDF_IMAGES: bool = True

    # 可读 PDF 本地解析（不依赖 MinerU Pipeline、OCR 或 VLM）
    DOCUMENT_READABLE_PDF_MAX_PAGES: int = 500
    DOCUMENT_READABLE_PDF_MAX_FILE_MB: int = 200
    DOCUMENT_READABLE_PDF_MIN_TEXT_CHARS: int = 20
    DOCUMENT_READABLE_PDF_MIN_READABLE_PAGE_RATIO: float = 0.5
    DOCUMENT_READABLE_PDF_EXTRACT_IMAGES: bool = True
    DOCUMENT_READABLE_PDF_IMAGE_DPI: int = 144
    DOCUMENT_READABLE_PDF_FALLBACK: str = "mineru_vlm"

    # 扫描 PDF 使用通用多模态模型解析
    DOCUMENT_VLM_PROTOCOL: str = "generic_json"
    DOCUMENT_VLM_BASE_URL: str = ""
    DOCUMENT_VLM_API_KEY: str = ""
    DOCUMENT_VLM_MODEL: str = "qwen3.6-flash"
    DOCUMENT_VLM_TIMEOUT_SECONDS: float = 180.0
    DOCUMENT_VLM_MAX_RETRIES: int = 2
    DOCUMENT_VLM_PAGE_WINDOW: int = 8
    DOCUMENT_VLM_CONCURRENCY: int = 4
    DOCUMENT_VLM_RENDER_DPI: int = 200
    DOCUMENT_VLM_RENDER_TIMEOUT_SECONDS: float = 60.0
    DOCUMENT_VLM_MAX_PAGES: int = 300
    DOCUMENT_VLM_MAX_FILE_MB: int = 200
    DOCUMENT_VLM_MAX_PAGE_PIXELS: int = 25_000_000
    DOCUMENT_VLM_MAX_TOTAL_PIXELS: int = 1_000_000_000
    DOCUMENT_VLM_IMAGE_ANALYSIS: bool = True
    DOCUMENT_VLM_TABLE_ENABLE: bool = True
    DOCUMENT_VLM_FORMULA_ENABLE: bool = True
    DOCUMENT_VLM_FALLBACK: str = "markitdown"
    DOCUMENT_VLM_STORE_MIDDLE_JSON: bool = False
    DOCUMENT_VLM_SKIP_FAILED_PAGES: bool = False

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
