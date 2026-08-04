import uuid

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from pgvector.sqlalchemy import Vector

from app.models.base import Base
from app.core.embedding import get_embedding_dim


class KnowledgeBase(Base):
    __tablename__ = "knowledge_bases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="")
    collection_name: Mapped[str] = mapped_column(
        String(200), unique=True, nullable=False,
        default=lambda: f"kb_{uuid.uuid4().hex[:12]}",
    )
    chunk_strategy: Mapped[str] = mapped_column(String(50), default="markdown_llm")
    chunk_config: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        server_default="{}",
    )
    visibility_mode: Mapped[str] = mapped_column(String(20), default="all", nullable=False)
    visible_user_ids: Mapped[list[int]] = mapped_column(
        JSONB,
        default=list,
        nullable=False,
        server_default="[]",
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    knowledge_base_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    minio_object_name: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    minio_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="uploaded")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    chunk_strategy: Mapped[str] = mapped_column(String(50), default="markdown_llm")
    chunk_config: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        server_default="{}",
    )
    parsed_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    parse_engine: Mapped[str | None] = mapped_column(String(50), nullable=True)
    parse_model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    parse_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    parse_metadata: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
        server_default="{}",
    )
    parsed_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def has_parsed_markdown(self) -> bool:
        return bool((self.parsed_markdown or "").strip())


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    total_chunks: Mapped[int] = mapped_column(Integer, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_content: Mapped[str] = mapped_column(Text, nullable=False)
    search_chunk: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(get_embedding_dim()), nullable=True
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class KnowledgeFaq(Base):
    __tablename__ = "knowledge_faqs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    knowledge_base_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    similar_questions: Mapped[list[str]] = mapped_column(
        JSONB,
        default=list,
        nullable=False,
        server_default="[]",
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class KnowledgeFaqChunk(Base):
    __tablename__ = "knowledge_faq_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    faq_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_faqs.id", ondelete="CASCADE"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(get_embedding_dim()), nullable=True
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class KnowledgeGraphEntity(Base):
    __tablename__ = "knowledge_graph_entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    knowledge_base_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False
    )
    entity_type: Mapped[str] = mapped_column(String(80), default="subject")
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(get_embedding_dim()), nullable=True
    )
    meta: Mapped[dict] = mapped_column(
        "metadata",
        JSONB,
        default=dict,
        nullable=False,
        server_default="{}",
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class KnowledgeGraphEvent(Base):
    __tablename__ = "knowledge_graph_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    knowledge_base_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    document_chunk_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("document_chunks.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    title_embedding: Mapped[list[float] | None] = mapped_column(
        Vector(get_embedding_dim()), nullable=True
    )
    content_embedding: Mapped[list[float] | None] = mapped_column(
        Vector(get_embedding_dim()), nullable=True
    )
    meta: Mapped[dict] = mapped_column(
        "metadata",
        JSONB,
        default=dict,
        nullable=False,
        server_default="{}",
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class KnowledgeGraphEventEntity(Base):
    __tablename__ = "knowledge_graph_event_entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_graph_events.id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("knowledge_graph_entities.id", ondelete="CASCADE"), nullable=False
    )
    weight: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict] = mapped_column(
        "metadata",
        JSONB,
        default=dict,
        nullable=False,
        server_default="{}",
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


Index("ix_documents_knowledge_base_id", Document.knowledge_base_id)
Index("ix_document_chunks_document_id", DocumentChunk.document_id)
Index("ix_knowledge_faqs_knowledge_base_id", KnowledgeFaq.knowledge_base_id)
Index("ix_knowledge_faq_chunks_faq_id", KnowledgeFaqChunk.faq_id)
Index("ix_kg_entities_kb", KnowledgeGraphEntity.knowledge_base_id)
Index(
    "uq_kg_entities_kb_type_name",
    KnowledgeGraphEntity.knowledge_base_id,
    KnowledgeGraphEntity.entity_type,
    KnowledgeGraphEntity.normalized_name,
    unique=True,
)
Index("ix_kg_events_kb", KnowledgeGraphEvent.knowledge_base_id)
Index("ix_kg_events_document", KnowledgeGraphEvent.document_id)
Index(
    "uq_kg_events_chunk",
    KnowledgeGraphEvent.document_chunk_id,
    unique=True,
)
Index("ix_kg_event_entities_event", KnowledgeGraphEventEntity.event_id)
Index("ix_kg_event_entities_entity", KnowledgeGraphEventEntity.entity_id)
Index(
    "uq_kg_event_entities_pair",
    KnowledgeGraphEventEntity.event_id,
    KnowledgeGraphEventEntity.entity_id,
    unique=True,
)
