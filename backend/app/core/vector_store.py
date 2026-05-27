"""Milvus vector store operations — supports per-knowledge-base collections."""

import logging

from pymilvus import MilvusClient
from pymilvus import DataType, CollectionSchema, FieldSchema

from app.config import settings
from app.core.embedding import get_embedding_dim

logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self):
        self.client = MilvusClient(uri=settings.MILVUS_URI, db_name=settings.MILVUS_DB_NAME)

    def ensure_collection(self, collection_name: str | None = None):
        """Create collection if it doesn't exist."""
        col_name = collection_name or settings.COLLECTION_NAME
        if self.client.has_collection(col_name):
            return

        schema = self.client.create_schema(auto_id=True, enable_dynamic_field=True)
        schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
        schema.add_field(
            field_name="embeddings",
            datatype=DataType.FLOAT_VECTOR,
            dim=get_embedding_dim(),
        )
        schema.add_field(field_name="fileId", datatype=DataType.VARCHAR, max_length=256)
        schema.add_field(field_name="fileName", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="chunkId", datatype=DataType.VARCHAR, max_length=256)
        schema.add_field(field_name="chunk", datatype=DataType.VARCHAR, max_length=65535)

        index_params = self.client.prepare_index_params()
        index_params.add_index(field_name="embeddings", metric_type="COSINE")

        self.client.create_collection(
            collection_name=col_name,
            schema=schema,
            index_params=index_params,
        )
        logger.info("Created Milvus collection: %s", col_name)

    def insert(self, data: list[dict], collection_name: str | None = None):
        """Insert vectors into the specified collection."""
        col_name = collection_name or settings.COLLECTION_NAME
        self.ensure_collection(col_name)
        self.client.insert(collection_name=col_name, data=data)
        logger.info("Inserted %d vectors into %s", len(data), col_name)

    def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        collection_name: str | None = None,
    ) -> list[dict]:
        """Search for similar vectors."""
        col_name = collection_name or settings.COLLECTION_NAME
        results = self.client.search(
            collection_name=col_name,
            data=[query_vector],
            limit=top_k,
            output_fields=["fileId", "fileName", "chunkId", "chunk"],
        )
        return [hit["entity"] for hits in results for hit in hits]

    def delete_by_file_id(
        self, file_id: str, collection_name: str | None = None
    ):
        """Delete all vectors belonging to a file."""
        col_name = collection_name or settings.COLLECTION_NAME
        self.client.delete(
            collection_name=col_name,
            filter=f'fileId == "{file_id}"',
        )
        logger.info("Deleted vectors for fileId=%s from %s", file_id, col_name)
