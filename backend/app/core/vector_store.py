import logging
from pymilvus import MilvusClient
from app.config import settings
logger = logging.getLogger(__name__)

class VectorStore:
    def __init__(self):
        self.client = MilvusClient(uri=settings.MILVUS_URI, db_name=settings.MILVUS_DB_NAME)


if __name__ == "__main__":
    print(VectorStore().client.list_collections())



