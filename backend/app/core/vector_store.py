import logging

from pymilvus import (
    Collection,
    DataType,
    MilvusClient,
    connections,
)

from app.config import settings
from app.core.embedding import get_embedding_dim

logger = logging.getLogger(__name__)

COLLECTION_NAME = "openqa_knowledge"


class VectorStore:
    def __init__(self):
        self.client = MilvusClient(uri=settings.MILVUS_URI)

    def ensure_collection(self) -> None:
        if self.client.has_collection(COLLECTION_NAME):
            return

        schema = self.client.create_schema(auto_id=True, enable_dynamic_field=False)
        schema.add_field("id", DataType.INT64, is_primary=True)
        schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=get_embedding_dim())
        schema.add_field("text", DataType.VARCHAR, max_length=65535)
        schema.add_field("doc_id", DataType.INT64)
        schema.add_field("chunk_index", DataType.INT64)

        self.client.create_collection(
            collection_name=COLLECTION_NAME,
            schema=schema,
        )

        index_params = self.client.prepare_index_params()
        index_params.add_index(
            field_name="embedding",
            index_type="IVF_FLAT",
            metric_type="COSINE",
            params={"nlist": 128},
        )
        self.client.create_index(COLLECTION_NAME, index_params)
        self.client.load_collection(COLLECTION_NAME)
        logger.info("Milvus collection '%s' created and loaded", COLLECTION_NAME)

    def insert(
        self, texts: list[str], embeddings: list[list[float]], doc_id: int
    ) -> list[int]:
        data = [
            {
                "embedding": emb,
                "text": txt,
                "doc_id": doc_id,
                "chunk_index": i,
            }
            for i, (txt, emb) in enumerate(zip(texts, embeddings))
        ]
        result = self.client.insert(COLLECTION_NAME, data)
        return result["ids"]

    def search(
        self, query_embedding: list[float], top_k: int = 5, doc_id: int | None = None
    ) -> list[dict]:
        search_params = {"metric_type": "COSINE", "params": {"nprobe": 10}}
        filter_expr = f"doc_id == {doc_id}" if doc_id else None
        results = self.client.search(
            collection_name=COLLECTION_NAME,
            data=[query_embedding],
            anns_field="embedding",
            search_params=search_params,
            limit=top_k,
            output_fields=["text", "doc_id", "chunk_index"],
            filter=filter_expr,
        )
        return [
            {
                "text": hit["entity"]["text"],
                "doc_id": hit["entity"]["doc_id"],
                "chunk_index": hit["entity"]["chunk_index"],
                "distance": hit["distance"],
            }
            for hit in results[0]
        ]

    def delete_by_doc(self, doc_id: int) -> None:
        self.client.delete(
            collection_name=COLLECTION_NAME,
            filter=f"doc_id == {doc_id}",
        )