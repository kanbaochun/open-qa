from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# ── 知识库 ──────────────────────────────────────────────

class KnowledgeBaseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""


class KnowledgeBaseUpdate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""


class ChunkConfigUpdate(BaseModel):
    chunk_strategy: str = Field(
        ...,
        pattern="^(markdown_structure|markdown_llm|fixed_length|sentence|paragraph|recursive)$",
    )
    chunk_config: dict


class KnowledgeBaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    collection_name: str
    chunk_strategy: str
    chunk_config: dict
    visibility_mode: str = "all"
    visible_user_ids: list[int] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    document_count: int = 0


class ResourceVisibilityUpdate(BaseModel):
    visibility_mode: str = Field(default="all", pattern="^(all|custom)$")
    visible_user_ids: list[int] = Field(default_factory=list)


# ── 文档 ────────────────────────────────────────────────

class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    knowledge_base_id: int
    filename: str
    file_type: str
    minio_object_name: str | None = None
    minio_url: str | None = None
    status: str
    error_message: str | None = None
    chunk_count: int
    chunk_strategy: str
    chunk_config: dict
    has_parsed_markdown: bool = False
    parse_engine: str | None = None
    parse_model: str | None = None
    parse_version: str | None = None
    parsed_at: datetime | None = None
    created_at: datetime


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse]
    total: int
    page: int = 1
    page_size: int = 10
    status_counts: dict[str, int] = Field(default_factory=dict)


class DocumentBatchParseRequest(BaseModel):
    document_ids: list[int] | None = None


class DocumentBatchParseResponse(BaseModel):
    documents: list[DocumentResponse]
    total: int
    queued: int


class DocumentMarkdownResponse(BaseModel):
    document_id: int
    filename: str
    content: str
    parse_engine: str | None = None
    parse_model: str | None = None
    parse_version: str | None = None
    parse_metadata: dict = Field(default_factory=dict)
    parsed_at: datetime | None = None


# ── 常见问题知识 ────────────────────────────────────────

class FaqKnowledgePayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    answer: str = Field(..., min_length=1)
    similar_questions: list[str] = Field(default_factory=list)


class FaqKnowledgeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    knowledge_base_id: int
    title: str
    answer: str
    similar_questions: list[str]
    created_at: datetime
    updated_at: datetime


class FaqKnowledgeListResponse(BaseModel):
    faqs: list[FaqKnowledgeResponse]
    total: int
    page: int = 1
    page_size: int = 10


class FaqKnowledgeImportResponse(BaseModel):
    total: int
    imported: int
    failed: int
    errors: list[str] = Field(default_factory=list)


# ── 文档切片 ────────────────────────────────────────────

class ChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    filename: str
    chunk_index: int
    total_chunks: int
    summary: str
    chunk_content: str
    search_chunk: str
    created_at: datetime


class ChunkUpdateRequest(BaseModel):
    chunk_content: str = Field(..., min_length=1)


class ChunkListResponse(BaseModel):
    chunks: list[ChunkResponse]
    total: int


class ChunkSearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=50)


class ChunkSearchItem(BaseModel):
    id: int
    document_id: int
    filename: str
    chunk_index: int
    total_chunks: int
    summary: str
    chunk_content: str
    score: float
    source_type: str = "document"
    source_url: str = ""


class ChunkSearchResponse(BaseModel):
    results: list[ChunkSearchItem]
    total: int


# ── RAG ─────────────────────────────────────────────────

class RagQueryRequest(BaseModel):
    question: str
    conversation_id: int | None = None
    top_k: int = Field(default=5, ge=1, le=20)
